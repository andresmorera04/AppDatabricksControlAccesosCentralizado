"""Pruebas de aceptación del capability `privilege-matrix`.

Trazabilidad 1:1 con los escenarios del spec
`openspec/specs/privilege-matrix/spec.md`:

- Cobertura de tipos de objeto soportados:
  - Consulta de privilegios de un tipo de datos
    -> TestEscenarioConsultaDePrivilegiosDeUnTipoDeDatos
  - Consulta de privilegios de un tipo de control
    -> TestEscenarioConsultaDePrivilegiosDeUnTipoDeControl
  - Consulta de un tipo de objeto inexistente en la matriz
    -> TestEscenarioConsultaDeUnTipoDeObjetoInexistenteEnLaMatriz
- Validación de compatibilidad privilegio-objeto:
  - Combinación válida -> TestEscenarioCombinacionValida
  - Combinación inválida -> TestEscenarioCombinacionInvalida
- Mensajes de error precisos:
  - Mensaje con alternativas -> TestEscenarioMensajeConAlternativas
- Filtrado de opciones para la UI:
  - Obtención de opciones para un tipo
    -> TestEscenarioObtencionDeOpcionesParaUnTipo
- Declarativa y extensible sin modificar el comportamiento:
  - Extensión con un nuevo tipo -> TestEscenarioExtensionConUnNuevoTipo
- Privilegios seleccionables de un grupo de tipos (change
  `fronted-mejorado-seleccion`):
  - Unión de privilegios de Tablas / Vistas
    -> TestEscenarioUnionDePrivilegiosDeTablasVistas
  - Sin privilegios de otros tipos -> TestEscenarioSinPrivilegiosDeOtrosTipos
  - Privilegio de la unión inválido para una variante
    -> TestEscenarioPrivilegioDeLaUnionInvalidoParaUnaVariante
  - Grupo de un solo tipo -> TestEscenarioGrupoDeUnSoloTipo
"""

import pytest

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.dominio.modelos import TiposDelGrupo
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.matriz.errores import ErrorCombinacionInvalida
from control_accesos.matriz.matriz_privilegios import MATRIZ_PRIVILEGIOS


def TestEscenarioConsultaDePrivilegiosDeUnTipoDeDatos():
    """Escenario: Consulta de privilegios de un tipo de datos.

    WHEN se consulta la matriz por el tipo `catalogo`
    THEN la matriz devuelve el conjunto de privilegios válidos para catálogos
         (incluyendo al menos `SELECT` y `USE CATALOG`).
    """
    consultora = ConsultoraMatrizPrivilegios()

    privilegios = consultora.ObtenerPrivilegios(TipoObjeto.CATALOGO)

    assert "SELECT" in privilegios
    assert "USE CATALOG" in privilegios


def TestEscenarioConsultaDePrivilegiosDeUnTipoDeControl():
    """Escenario: Consulta de privilegios de un tipo de control.

    WHEN se consulta la matriz por el tipo `sql_warehouse`
    THEN la matriz devuelve el conjunto de privilegios válidos para SQL
         warehouses (incluyendo al menos `CAN_USE`).
    """
    consultora = ConsultoraMatrizPrivilegios()

    privilegios = consultora.ObtenerPrivilegios(TipoObjeto.SQL_WAREHOUSE)

    assert "CAN_USE" in privilegios


def TestEscenarioConsultaDeUnTipoDeObjetoInexistenteEnLaMatriz():
    """Escenario: Consulta de un tipo de objeto inexistente en la matriz.

    WHEN se consulta la matriz por un tipo de objeto que no está declarado
    THEN la matriz responde que el tipo no tiene privilegios declarados, sin
         causar un error del sistema.
    """
    # Matriz parcial inyectada: el tipo TABLA_DELTA no está declarado.
    matriz_parcial = {
        tipo: privilegios
        for tipo, privilegios in MATRIZ_PRIVILEGIOS.items()
        if tipo is not TipoObjeto.TABLA_DELTA
    }
    consultora = ConsultoraMatrizPrivilegios(matriz=matriz_parcial)

    # Sin excepción del sistema: conjunto vacío y opciones vacías.
    assert consultora.ObtenerPrivilegios(TipoObjeto.TABLA_DELTA) == frozenset()
    assert consultora.ListarOpcionesParaUi(TipoObjeto.TABLA_DELTA) == []
    assert not consultora.EsCombinacionValida(
        "SELECT", TipoObjeto.TABLA_DELTA
    )


def TestEscenarioCombinacionValida():
    """Escenario: Combinación válida.

    WHEN se valida el privilegio `SELECT` contra el tipo `tabla_delta`
    THEN la matriz responde que la combinación es válida.
    """
    consultora = ConsultoraMatrizPrivilegios()

    assert consultora.EsCombinacionValida("SELECT", TipoObjeto.TABLA_DELTA)
    # Validar no lanza ninguna excepción.
    consultora.ValidarCombinacion("SELECT", TipoObjeto.TABLA_DELTA)


def TestEscenarioCombinacionInvalida():
    """Escenario: Combinación inválida.

    WHEN se valida el privilegio `CAN_USE` contra el tipo `catalogo`
    THEN la matriz responde que la combinación es inválida.
    """
    consultora = ConsultoraMatrizPrivilegios()

    assert not consultora.EsCombinacionValida("CAN_USE", TipoObjeto.CATALOGO)
    with pytest.raises(ErrorCombinacionInvalida):
        consultora.ValidarCombinacion("CAN_USE", TipoObjeto.CATALOGO)


def TestEscenarioMensajeConAlternativas():
    """Escenario: Mensaje con alternativas.

    WHEN se valida el privilegio `CAN_USE` contra el tipo `catalogo` y la
         combinación es inválida
    THEN el mensaje de error menciona el privilegio `CAN_USE`, el tipo
         `catalogo` y lista los privilegios válidos para catálogos.
    """
    consultora = ConsultoraMatrizPrivilegios()

    with pytest.raises(ErrorCombinacionInvalida) as error:
        consultora.ValidarCombinacion("CAN_USE", TipoObjeto.CATALOGO)

    mensaje = str(error.value)
    assert "CAN_USE" in mensaje
    assert TipoObjeto.CATALOGO.value in mensaje
    for privilegio_valido in MATRIZ_PRIVILEGIOS[TipoObjeto.CATALOGO]:
        assert privilegio_valido in mensaje


def TestEscenarioObtencionDeOpcionesParaUnTipo():
    """Escenario: Obtención de opciones para un tipo.

    WHEN se solicita la lista de privilegios seleccionables para el tipo
         `volumen`
    THEN la matriz devuelve exactamente los privilegios válidos para volúmenes,
         sin privilegios de otros tipos.
    """
    consultora = ConsultoraMatrizPrivilegios()

    opciones = consultora.ListarOpcionesParaUi(TipoObjeto.VOLUMEN)

    assert set(opciones) == MATRIZ_PRIVILEGIOS[TipoObjeto.VOLUMEN]
    # Ningún privilegio ajeno al tipo se cuela en las opciones.
    assert "SELECT" not in opciones
    assert "CAN_USE" not in opciones


def TestEscenarioExtensionConUnNuevoTipo():
    """Escenario: Extensión con un nuevo tipo.

    WHEN se agrega una nueva entrada tipo de objeto -> privilegios a la
         declaración de la matriz
    THEN las consultas y validaciones existentes siguen comportándose igual y
         el nuevo tipo responde a consultas y validaciones sin cambios
         adicionales en la lógica.
    """
    # Matriz parcial sin TABLA_DELTA: la validación existente funciona igual
    # para los demás tipos...
    matriz_parcial = {
        tipo: privilegios
        for tipo, privilegios in MATRIZ_PRIVILEGIOS.items()
        if tipo is not TipoObjeto.TABLA_DELTA
    }
    consultora = ConsultoraMatrizPrivilegios(matriz=matriz_parcial)
    assert consultora.EsCombinacionValida(
        "USE CATALOG", TipoObjeto.CATALOGO
    )
    assert not consultora.EsCombinacionValida(
        "SELECT", TipoObjeto.TABLA_DELTA
    )

    # ...y al agregar la nueva entrada (dato, no lógica), la misma consultora
    # responde a consultas y validaciones del tipo agregado sin ningún cambio
    # adicional en el código.
    matriz_ampliada = dict(matriz_parcial)
    matriz_ampliada[TipoObjeto.TABLA_DELTA] = frozenset({"SELECT", "MODIFY"})

    consultora_ampliada = ConsultoraMatrizPrivilegios(matriz=matriz_ampliada)
    assert consultora_ampliada.EsCombinacionValida(
        "SELECT", TipoObjeto.TABLA_DELTA
    )
    assert consultora_ampliada.ListarOpcionesParaUi(
        TipoObjeto.TABLA_DELTA
    ) == ["MODIFY", "SELECT"]
    # El comportamiento de los tipos preexistentes no cambió.
    assert consultora_ampliada.EsCombinacionValida(
        "USE CATALOG", TipoObjeto.CATALOGO
    )


# Variantes del grupo «Tablas / Vistas», según el dominio.
TIPOS_TABLAS_VISTAS = (
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
    TipoObjeto.VISTA_SQL,
    TipoObjeto.VISTA_MATERIALIZADA,
)


def _UnionTablasVistas():
    return set().union(*(MATRIZ_PRIVILEGIOS[tipo] for tipo in TIPOS_TABLAS_VISTAS))


def TestEscenarioUnionDePrivilegiosDeTablasVistas():
    """Escenario: Unión de privilegios de Tablas / Vistas.

    WHEN se solicitan los privilegios seleccionables del grupo «Tablas / Vistas»
    THEN la matriz devuelve la unión de los privilegios de tabla delta,
         streaming table, vista SQL y vista materializada, cada uno una sola vez.
    """
    consultora = ConsultoraMatrizPrivilegios()

    opciones = consultora.ListarOpcionesDelGrupoParaUi(GrupoTipoObjeto.TABLAS_VISTAS)

    assert set(TiposDelGrupo(GrupoTipoObjeto.TABLAS_VISTAS)) == set(TIPOS_TABLAS_VISTAS)
    assert set(opciones) == _UnionTablasVistas()
    assert len(opciones) == len(set(opciones))


def TestEscenarioSinPrivilegiosDeOtrosTipos():
    """Escenario: Sin privilegios de otros tipos.

    WHEN se solicitan los privilegios seleccionables del grupo «Tablas / Vistas»
    THEN la lista no incluye privilegios exclusivos de catálogos, volúmenes ni
         tipos del plano de control.
    """
    consultora = ConsultoraMatrizPrivilegios()
    union = _UnionTablasVistas()
    ajenos = {
        privilegio
        for tipo, privilegios in MATRIZ_PRIVILEGIOS.items()
        if tipo not in TIPOS_TABLAS_VISTAS
        for privilegio in privilegios
        if privilegio not in union
    }

    opciones = set(consultora.ObtenerPrivilegiosDelGrupo(GrupoTipoObjeto.TABLAS_VISTAS))

    assert ajenos, "La matriz declara privilegios exclusivos de otros tipos"
    assert opciones.isdisjoint(ajenos)
    for tipo in (TipoObjeto.CATALOGO, TipoObjeto.VOLUMEN, TipoObjeto.SQL_WAREHOUSE, TipoObjeto.COMPUTO_CLASICO):
        assert opciones.isdisjoint(set(MATRIZ_PRIVILEGIOS[tipo]) - union)


def TestEscenarioPrivilegioDeLaUnionInvalidoParaUnaVariante():
    """Escenario: Privilegio de la unión inválido para una variante.

    WHEN se valida contra el tipo vista SQL un privilegio que figura en la unión
         del grupo pero que la matriz no declara para vistas SQL
    THEN la matriz responde que la combinación es inválida y el mensaje lista los
         privilegios válidos de vista SQL.
    """
    consultora = ConsultoraMatrizPrivilegios()
    candidatos = sorted(_UnionTablasVistas() - set(MATRIZ_PRIVILEGIOS[TipoObjeto.VISTA_SQL]))
    assert candidatos, "La unión del grupo tiene privilegios que no aplican a vistas SQL"
    privilegio = candidatos[0]

    assert consultora.EsValidoParaElGrupo(privilegio, GrupoTipoObjeto.TABLAS_VISTAS)
    assert not consultora.EsCombinacionValida(privilegio, TipoObjeto.VISTA_SQL)
    with pytest.raises(ErrorCombinacionInvalida) as error:
        consultora.ValidarCombinacion(privilegio, TipoObjeto.VISTA_SQL)
    for privilegio_valido in MATRIZ_PRIVILEGIOS[TipoObjeto.VISTA_SQL]:
        assert privilegio_valido in str(error.value)


def TestEscenarioGrupoDeUnSoloTipo():
    """Escenario: Grupo de un solo tipo.

    WHEN se solicitan los privilegios seleccionables de un tipo que forma un
         grupo por sí mismo
    THEN la matriz devuelve exactamente los privilegios válidos de ese tipo.
    """
    consultora = ConsultoraMatrizPrivilegios()

    for grupo in GrupoTipoObjeto:
        tipos = TiposDelGrupo(grupo)
        if len(tipos) == 1:
            assert consultora.ObtenerPrivilegiosDelGrupo(grupo) == frozenset(MATRIZ_PRIVILEGIOS[tipos[0]])
    assert TiposDelGrupo(GrupoTipoObjeto.SQL_WAREHOUSE) == (TipoObjeto.SQL_WAREHOUSE,)
