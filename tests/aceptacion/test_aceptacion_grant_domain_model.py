"""Pruebas de aceptación del capability `grant-domain-model`.

Trazabilidad 1:1 con los escenarios del spec
`openspec/specs/grant-domain-model/spec.md`, con el delta del change
`fronted-mejorado-seleccion` (N a M de un mismo tipo aceptado; grupos de tipos):

- Representación de principals:
  - Principal de usuario válido -> TestEscenarioPrincipalDeUsuarioValido
  - Tipo de principal no soportado -> TestEscenarioTipoDePrincipalNoSoportado
  - Principal sin identificador -> TestEscenarioPrincipalSinIdentificador
- Representación de objetos securables tipados:
  - Objeto del plano de datos -> TestEscenarioObjetoDelPlanoDeDatos
  - Objeto del plano de control -> TestEscenarioObjetoDelPlanoDeControl
  - Tipo de objeto no soportado -> TestEscenarioTipoDeObjetoNoSoportado
- Solicitud de grant cardinalidad 1 a 1:
  - Solicitud válida -> TestEscenarioSolicitudValida
  - Solicitud sin privilegios -> TestEscenarioSolicitudSinPrivilegios
  - Solicitud con cardinalidad 1 a N -> TestEscenarioSolicitudConCardinalidad1aN
  - Solicitud con cardinalidad N a 1 -> TestEscenarioSolicitudConCardinalidadNa1
  - Solicitud con cardinalidad N a M -> TestEscenarioSolicitudConCardinalidadNM
  - Solicitud con cardinalidad N a M de tipos distintos -> TestEscenarioSolicitudConCardinalidadNaMDeTiposDistintos
- Grupo de tipos de objeto:
  - Tipos de un mismo grupo -> TestEscenarioTiposDeUnMismoGrupo
  - Tipos de grupos distintos -> TestEscenarioTiposDeGruposDistintos
  - Tipo real conservado -> TestEscenarioTipoRealConservado
- Resultado por ítem (requisito MODIFICADO por el delta del change
  `fronted-mejorado-revocar`,
  `openspec/changes/fronted-mejorado-revocar/specs/grant-domain-model/spec.md`:
  añade el estado `revocado`, exclusivo de las revocaciones, y `otorgado`
  queda solo para los otorgamientos):
  - Ítem otorgado -> TestEscenarioItemOtorgado
  - Ítem fallido -> TestEscenarioItemFallido
  - Ítem con privilegios insuficientes -> TestEscenarioItemConPrivilegiosInsuficientes
  - Ítem revocado -> TestEscenarioItemRevocado
  - Revocación que nunca se reporta como otorgado -> TestEscenarioRevocacionQueNuncaSeReportaComoOtorgado
  - Estado no soportado -> TestEscenarioEstadoNoSoportado
- Normalización de identificadores de objetos:
  - Dos referencias al mismo catálogo -> TestEscenarioDosReferenciasAlMismoCatalogo
"""

import pytest

from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
    EscenarioSimulacion,
)
from control_accesos.dominio.enumeraciones import (
    ESTADOS_OTORGAMIENTO,
    ESTADOS_REVOCACION,
    EstadoItem,
    Plano,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import (
    MismoGrupoDeTipo,
    ObjetoSecurable,
    Principal,
    SolicitudGrant,
    SolicitudLoteGrant,
)
from control_accesos.pipeline.pipeline_grants import PipelineGrants


def TestEscenarioPrincipalDeUsuarioValido():
    """Escenario: Principal de usuario válido.

    WHEN se registra el principal `usuario_demo` con tipo `usuario`
    THEN el sistema acepta el principal y lo identifica por su identificador
         y su tipo.
    """
    principal = Principal(
        identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
    )
    assert principal.identificador == "usuario_demo"
    assert principal.tipo is TipoPrincipal.USUARIO


def TestEscenarioTipoDePrincipalNoSoportado():
    """Escenario: Tipo de principal no soportado.

    WHEN se registra un principal con tipo no perteneciente a la enumeración
    THEN el sistema lo rechaza con un error explícito que indica el tipo
         recibido y los tipos válidos.
    """
    with pytest.raises(ErrorDominio) as error:
        Principal(identificador="robot_demo", tipo="robot")

    mensaje = str(error.value)
    assert "robot" in mensaje
    assert "usuario" in mensaje
    assert "grupo" in mensaje
    assert "service_principal" in mensaje


def TestEscenarioPrincipalSinIdentificador():
    """Escenario: Principal sin identificador.

    WHEN se registra un principal cuyo identificador está vacío o es nulo
    THEN el sistema rechaza el principal con un error explícito.
    """
    with pytest.raises(ErrorDominio):
        Principal(identificador="", tipo=TipoPrincipal.USUARIO)
    with pytest.raises(ErrorDominio):
        Principal(identificador=None, tipo=TipoPrincipal.USUARIO)


def TestEscenarioObjetoDelPlanoDeDatos():
    """Escenario: Objeto del plano de datos.

    WHEN se registra un objeto de tipo `catalogo`
    THEN el sistema acepta el objeto y lo clasifica automáticamente en el
         plano de datos.
    """
    objeto = ObjetoSecurable(identificador="control", tipo=TipoObjeto.CATALOGO)
    assert objeto.plano is Plano.DATOS


def TestEscenarioObjetoDelPlanoDeControl():
    """Escenario: Objeto del plano de control.

    WHEN se registra un objeto de tipo `sql_warehouse`
    THEN el sistema acepta el objeto y lo clasifica automáticamente en el
         plano de control.
    """
    objeto = ObjetoSecurable(
        identificador="a1b2c3d4e5f6", tipo=TipoObjeto.SQL_WAREHOUSE
    )
    assert objeto.plano is Plano.CONTROL


def TestEscenarioTipoDeObjetoNoSoportado():
    """Escenario: Tipo de objeto no soportado.

    WHEN se registra un objeto cuyo tipo no pertenece a la enumeración
    THEN el sistema lo rechaza con un error explícito que indica el tipo
         recibido y la lista de tipos soportados.
    """
    with pytest.raises(ErrorDominio) as error:
        ObjetoSecurable(identificador="demo", tipo="impresora")

    mensaje = str(error.value)
    assert "impresora" in mensaje
    assert "catalogo" in mensaje
    assert "sql_warehouse" in mensaje


def TestEscenarioSolicitudValida():
    """Escenario: Solicitud válida.

    WHEN se crea una solicitud con un principal, dos privilegios y un objeto
    THEN el sistema acepta la solicitud y la deja lista para su procesamiento.
    """
    solicitud = SolicitudGrant.Crear(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["SELECT", "MODIFY"],
        objeto=ObjetoSecurable(
            identificador="control.produccion.ventas",
            tipo=TipoObjeto.TABLA_DELTA,
        ),
    )
    assert len(solicitud.privilegios) == 2
    # Lista para procesamiento: el pipeline la expande sin errores.
    pipeline = PipelineGrants(
        canal_datos=CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
    )
    reporte = pipeline.Procesar(solicitud)
    assert len(reporte.lineas) == 2


def TestEscenarioSolicitudSinPrivilegios():
    """Escenario: Solicitud sin privilegios.

    WHEN se crea una solicitud cuya lista de privilegios está vacía
    THEN el sistema la rechaza con un error explícito antes de ejecutar
         cualquier operación.
    """
    with pytest.raises(ErrorDominio):
        SolicitudGrant.Crear(
            principal=Principal(
                identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
            ),
            privilegios=[],
            objeto=ObjetoSecurable(
                identificador="control", tipo=TipoObjeto.CATALOGO
            ),
        )


def TestEscenarioSolicitudConCardinalidadNM():
    """Escenario: Solicitud con cardinalidad N a M.

    WHEN se crea una solicitud con varios principals y varios objetos que
         pertenecen todos a un mismo tipo de objeto
    THEN el sistema la acepta como solicitud por lote, lista para su
         normalización en ítems atómicos 1 a 1.
    """
    lote = SolicitudLoteGrant(
        principales=[
            Principal(identificador="usuario_a", tipo=TipoPrincipal.USUARIO),
            Principal(identificador="usuario_b", tipo=TipoPrincipal.USUARIO),
        ],
        privilegios=["USE_CATALOG"],
        objetos=[
            ObjetoSecurable(identificador="control", tipo=TipoObjeto.CATALOGO),
            ObjetoSecurable(identificador="produccion", tipo=TipoObjeto.CATALOGO),
        ],
    )

    items = lote.NormalizarAItems()

    assert len(items) == 4
    assert {(i.principal.identificador, i.objeto.identificador) for i in items} == {
        ("usuario_a", "control"),
        ("usuario_a", "produccion"),
        ("usuario_b", "control"),
        ("usuario_b", "produccion"),
    }


def TestEscenarioSolicitudConCardinalidadNaMDeTiposDistintos():
    """Escenario: Solicitud con cardinalidad N a M de tipos distintos.

    WHEN se crea una solicitud que involucra varios principals y varios objetos
         de tipos de objeto distintos
    THEN el sistema rechaza la solicitud con un mensaje explícito que indica que
         una solicitud N a M admite un único tipo de objeto y nombra los tipos
         recibidos.
    """
    principales = [
        Principal(identificador="usuario_a", tipo=TipoPrincipal.USUARIO),
        Principal(identificador="usuario_b", tipo=TipoPrincipal.USUARIO),
    ]
    objetos = [
        ObjetoSecurable(identificador="control", tipo=TipoObjeto.CATALOGO),
        ObjetoSecurable(identificador="control.ventas.clientes", tipo=TipoObjeto.TABLA_DELTA),
    ]

    for construir in (SolicitudLoteGrant, SolicitudGrant.CrearDesdeConjuntos):
        with pytest.raises(ErrorDominio) as error:
            construir(principales=principales, privilegios=["SELECT"], objetos=objetos)
        mensaje = str(error.value)
        assert "N a M" in mensaje
        assert "único tipo de objeto" in mensaje
        assert TipoObjeto.CATALOGO.value in mensaje
        assert TipoObjeto.TABLA_DELTA.value in mensaje


def TestEscenarioItemOtorgado():
    """Escenario: Ítem otorgado.

    WHEN un ítem de grant se procesa y el canal de ejecución confirma el
         otorgamiento
    THEN el resultado del ítem registra el estado `otorgado` con la referencia
         completa al principal, privilegio y objeto.
    """
    pipeline = PipelineGrants(
        canal_datos=CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
    )

    reporte = pipeline.ProcesarDesdeEntradas(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["SELECT"],
        objeto=ObjetoSecurable(
            identificador="control.produccion.ventas",
            tipo=TipoObjeto.TABLA_DELTA,
        ),
    )

    linea = reporte.lineas[0]
    assert linea.estado is EstadoItem.OTORGADO
    # `revocado` nunca aparece en una operación de otorgamiento (requisito
    # modificado por `fronted-mejorado-revocar`).
    assert linea.estado in ESTADOS_OTORGAMIENTO
    # Referencia completa al ítem procesado.
    assert linea.item.principal.identificador == "usuario_demo"
    assert linea.item.privilegio == "SELECT"
    assert linea.item.objeto.identificador == "control.produccion.ventas"


def TestEscenarioItemFallido():
    """Escenario: Ítem fallido.

    WHEN un ítem de grant se procesa y el canal de ejecución reporta un error
    THEN el resultado del ítem registra el estado `fallido` con el detalle del
         error ocurrido.
    """
    canal_datos = CanalDatosSimulado(
        escenario_por_defecto=EscenarioSimulacion.OBJETO_INEXISTENTE
    )
    pipeline = PipelineGrants(
        canal_datos=canal_datos, canal_control=CanalControlSimulado()
    )

    reporte = pipeline.ProcesarDesdeEntradas(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["SELECT"],
        objeto=ObjetoSecurable(
            identificador="control.inexistente", tipo=TipoObjeto.TABLA_DELTA
        ),
    )

    linea = reporte.lineas[0]
    assert linea.estado is EstadoItem.FALLIDO
    assert "no existe" in linea.detalle


def TestEscenarioItemConPrivilegiosInsuficientes():
    """Escenario: Ítem con privilegios insuficientes.

    WHEN un ítem de grant se procesa y el ejecutor carece de privilegios para
         otorgarlo
    THEN el resultado del ítem registra el estado `privilegios_insuficientes`
         con el detalle de la causa.
    """
    canal_datos = CanalDatosSimulado(
        escenario_por_defecto=EscenarioSimulacion.PERMISO_DENEGADO
    )
    pipeline = PipelineGrants(
        canal_datos=canal_datos, canal_control=CanalControlSimulado()
    )

    reporte = pipeline.ProcesarDesdeEntradas(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["SELECT"],
        objeto=ObjetoSecurable(
            identificador="control.produccion.ventas",
            tipo=TipoObjeto.TABLA_DELTA,
        ),
    )

    linea = reporte.lineas[0]
    assert linea.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert "PERMISSION_DENIED" in linea.detalle


def TestEscenarioDosReferenciasAlMismoCatalogo():
    """Escenario: Dos referencias al mismo catálogo.

    WHEN una referencia usa `Control` y otra usa `control` para el mismo
         catálogo dentro del procesamiento de una solicitud
    THEN el sistema las trata como el mismo objeto securable en la validación
         y en el reporte.
    """
    # El estado previo del workspace se configura con la referencia en
    # minúsculas y sin registro automático de grants...
    canal_datos = CanalDatosSimulado(registrar_grants_otorgados=False)
    referencia_minusculas = ObjetoSecurable(
        identificador="control", tipo=TipoObjeto.CATALOGO
    )
    from control_accesos.dominio.modelos import ItemGrant

    grant_previo = ItemGrant(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegio="USE CATALOG",
        objeto=referencia_minusculas,
    )
    canal_datos.ConfigurarGrantsVigentes(referencia_minusculas, [grant_previo])

    pipeline = PipelineGrants(
        canal_datos=canal_datos, canal_control=CanalControlSimulado()
    )

    # ...mientras la solicitud usa la referencia con mayúscula inicial.
    reporte = pipeline.ProcesarDesdeEntradas(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["USE CATALOG"],
        objeto=ObjetoSecurable(
            identificador="Control", tipo=TipoObjeto.CATALOGO
        ),
    )

    # La verificación encontró el grant vigente configurado bajo la otra
    # escritura: ambas referencias resolvieron al mismo objeto securable.
    assert reporte.lineas[0].estado is EstadoItem.OTORGADO
    assert reporte.lineas[0].item.objeto.identificador == "control"


def TestEscenarioSolicitudConCardinalidad1aN():
    """Escenario: Solicitud con cardinalidad 1 a N.

    WHEN se crea una solicitud con un principal, uno o más privilegios y varios objetos
    THEN el sistema la acepta como solicitud por lote, lista para su normalización en ítems atómicos 1 a 1.
    """
    principal = Principal(identificador="usuario_demo", tipo=TipoPrincipal.USUARIO)
    privilegios = ["SELECT"]
    objetos = [
        ObjetoSecurable(identificador="tabla1", tipo=TipoObjeto.TABLA_DELTA),
        ObjetoSecurable(identificador="tabla2", tipo=TipoObjeto.TABLA_DELTA),
    ]
    lote = SolicitudLoteGrant(
        principales=[principal], privilegios=privilegios, objetos=objetos
    )
    items = lote.NormalizarAItems()
    assert len(items) == 2


def TestEscenarioSolicitudConCardinalidadNa1():
    """Escenario: Solicitud con cardinalidad N a 1.

    WHEN se crea una solicitud con varios principals, uno o más privilegios y un objeto
    THEN el sistema la acepta como solicitud por lote, lista para su normalización en ítems atómicos 1 a 1.
    """
    principales = [
        Principal(identificador="usuario1_demo", tipo=TipoPrincipal.USUARIO),
        Principal(identificador="usuario2_demo", tipo=TipoPrincipal.USUARIO),
    ]
    privilegios = ["SELECT"]
    objeto = ObjetoSecurable(identificador="tabla1", tipo=TipoObjeto.TABLA_DELTA)
    lote = SolicitudLoteGrant(
        principales=principales, privilegios=privilegios, objetos=[objeto]
    )
    items = lote.NormalizarAItems()
    assert len(items) == 2


def TestEscenarioTiposDeUnMismoGrupo():
    """Escenario: Tipos de un mismo grupo.

    WHEN se compara una tabla delta con una vista materializada para la regla de
         un único tipo
    THEN el sistema las considera del mismo tipo de objeto.
    """
    assert MismoGrupoDeTipo([TipoObjeto.TABLA_DELTA, TipoObjeto.VISTA_MATERIALIZADA])
    # La regla se aplica igual a una solicitud N a M real.
    lote = SolicitudLoteGrant(
        principales=[
            Principal(identificador="usuario_a", tipo=TipoPrincipal.USUARIO),
            Principal(identificador="usuario_b", tipo=TipoPrincipal.USUARIO),
        ],
        privilegios=["SELECT"],
        objetos=[
            ObjetoSecurable(identificador="control.ventas.clientes", tipo=TipoObjeto.TABLA_DELTA),
            ObjetoSecurable(identificador="control.ventas.resumen", tipo=TipoObjeto.VISTA_MATERIALIZADA),
        ],
    )
    assert len(lote.NormalizarAItems()) == 4


def TestEscenarioTiposDeGruposDistintos():
    """Escenario: Tipos de grupos distintos.

    WHEN se compara una tabla delta con un volumen
    THEN el sistema las considera de tipos de objeto distintos.
    """
    assert not MismoGrupoDeTipo([TipoObjeto.TABLA_DELTA, TipoObjeto.VOLUMEN])


def TestEscenarioTipoRealConservado():
    """Escenario: Tipo real conservado.

    WHEN un objeto pertenece al grupo «Tablas / Vistas»
    THEN el objeto conserva su tipo real (por ejemplo, vista SQL) y su plano de
         datos en la validación, la ejecución y el reporte.
    """
    vista = ObjetoSecurable(identificador="control.ventas.activos", tipo=TipoObjeto.VISTA_SQL)
    tabla = ObjetoSecurable(identificador="control.ventas.clientes", tipo=TipoObjeto.TABLA_DELTA)
    principales = [
        Principal(identificador="usuario_a", tipo=TipoPrincipal.USUARIO),
        Principal(identificador="usuario_b", tipo=TipoPrincipal.USUARIO),
    ]
    pipeline = PipelineGrants(canal_datos=CanalDatosSimulado(), canal_control=CanalControlSimulado())

    reporte = pipeline.ProcesarLoteDesdeEntradas(
        principales=principales, privilegios=["SELECT"], objetos=[vista, tabla]
    )

    assert vista.plano is Plano.DATOS
    lineas_vista = [linea for linea in reporte.lineas if linea.item.objeto.identificador == vista.identificador]
    assert len(lineas_vista) == 2
    for linea in lineas_vista:
        assert linea.item.objeto.tipo is TipoObjeto.VISTA_SQL
        assert linea.item.objeto.plano is Plano.DATOS
        assert linea.estado is EstadoItem.OTORGADO


# ===================================================================== #
# Resultado por ítem: estado `revocado` (change fronted-mejorado-revocar)
# Requisito MODIFICADO por el delta
# `openspec/changes/fronted-mejorado-revocar/specs/grant-domain-model/spec.md`
# (tarea 8.1). Recorre el pipeline real de revocación con canales simulados.
# ===================================================================== #

import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "tests" / "unitarias") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "unitarias"))

from _soporte_revocacion import LUIS, TABLA, Canales, CrearPreFlight, Identidad, Item  # noqa: E402

from control_accesos.dominio.modelos import ItemGrant, ResultadoItem  # noqa: E402
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion  # noqa: E402


def _PipelineRevocacion(canal_datos, canal_control):
    """Pipeline real de revocación con pre-flight y canales simulados."""
    return PipelineRevocacion(
        canal_datos=canal_datos,
        canal_control=canal_control,
        pre_flight=CrearPreFlight(canal_datos, canal_control),
    )


def TestEscenarioItemRevocado():
    """Scenario: Ítem revocado.

    WHEN un ítem de revocación se procesa y se verifica que el privilegio dejó de estar vigente
    THEN el resultado del ítem registra el estado `revocado` con la referencia completa al principal, privilegio y objeto
    """
    item = Item(LUIS, "SELECT", TABLA)
    canal_datos, canal_control = Canales(datos={TABLA: [item]})

    reporte = _PipelineRevocacion(canal_datos, canal_control).ProcesarLote([item], Identidad(grupos=["admins"]))

    (linea,) = reporte.lineas
    # Verificación: el privilegio ya no figura entre los directos del objeto.
    assert item not in canal_datos.ListarGrantsDirectos(TABLA)
    assert linea.estado is EstadoItem.REVOCADO
    assert linea.item.principal.identificador == "luis@empresa.com"
    assert linea.item.privilegio == "SELECT"
    assert linea.item.objeto.identificador == "control.produccion.ventas"


def TestEscenarioRevocacionQueNuncaSeReportaComoOtorgado():
    """Scenario: Revocación que nunca se reporta como otorgado.

    WHEN una operación de revocación termina sin error
    THEN el estado del resultado es `revocado` y no `otorgado`
    """
    item_datos = Item(LUIS, "SELECT", TABLA)
    item_control = ItemGrant(
        principal=Principal(identificador="Desarrollador", tipo=TipoPrincipal.GRUPO),
        privilegio="CAN_USE",
        objeto=ObjetoSecurable(identificador="wh-1", tipo=TipoObjeto.SQL_WAREHOUSE),
    )

    # Contrato del canal, en ambos planos.
    for canal, item in ((CanalDatosSimulado(), item_datos), (CanalControlSimulado(), item_control)):
        canal.ConfigurarGrantsVigentes(item.objeto, [item])
        resultado = canal.Revocar(item)
        assert resultado.estado is EstadoItem.REVOCADO
        assert resultado.estado is not EstadoItem.OTORGADO

    # Pipeline de revocación de punta a punta.
    canal_datos, canal_control = Canales(datos={TABLA: [item_datos]})
    reporte = _PipelineRevocacion(canal_datos, canal_control).ProcesarLote([item_datos], Identidad(grupos=["admins"]))
    assert [linea.estado for linea in reporte.lineas] == [EstadoItem.REVOCADO]
    assert EstadoItem.OTORGADO not in ESTADOS_REVOCACION
    assert reporte.totales_por_estado.get(EstadoItem.OTORGADO, 0) == 0


def TestEscenarioEstadoNoSoportado():
    """Scenario: Estado no soportado.

    WHEN se intenta registrar un resultado con un estado fuera de la enumeración
    THEN el sistema lo rechaza con un error explícito que indica el estado recibido y los estados válidos
    """
    item = Item(LUIS, "SELECT", TABLA)

    with pytest.raises(ErrorDominio) as error:
        ResultadoItem(item=item, estado="retirado", detalle=None)

    mensaje = str(error.value)
    assert "retirado" in mensaje
    for estado in EstadoItem:
        assert estado.value in mensaje
