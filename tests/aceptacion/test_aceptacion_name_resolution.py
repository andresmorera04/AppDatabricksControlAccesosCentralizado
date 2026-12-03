"""Pruebas de aceptación de la spec `name-resolution` (change `fronted-mejorado-seleccion`, tarea 7.1).

Una prueba por escenario, con el mismo nombre. Ejercitan la lógica real de
resolución (`ResolutorObjetos`, `ResolutorPrincipales`,
`ServicioResolucionNombres` y la separación de nombres) sobre dobles del
workspace sin conexión: el cliente de Unity Catalog y la sesión SQL OBO del
llamante, el cliente SCIM de la App y el descubridor del plano de control.
Los dobles compartidos viven en `tests/unitarias/_soporte_resolucion.py`.
"""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "tests" / "unitarias") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "unitarias"))

from _soporte_resolucion import (  # noqa: E402
    ClienteScimFalso,
    ClienteUcFalso,
    Reglas,
    RegistradorErroresFalso,
    SesionSqlFalsa,
)

from control_accesos.canales.reales.descubrimiento_control import ObjetoControlDescubierto  # noqa: E402
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto, TipoPrincipal  # noqa: E402
from control_accesos.seleccion.errores import ErrorSeleccionNombres  # noqa: E402
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos  # noqa: E402
from control_accesos.seleccion.resolucion_principales import ResolutorPrincipales  # noqa: E402
from control_accesos.seleccion.resultados import EstadoResolucion  # noqa: E402
from control_accesos.seleccion.servicio_resolucion import ServicioResolucionNombres  # noqa: E402

USUARIO_LLAMANTE = "ana@empresa.com"
TOKEN_OBO = "dapi_token_secreto_aceptacion"
CLIENT_ID = "aaaaaa878a67d67ad7uahudha878a687a"
LIMITE_DESCUBRIMIENTO = 3

CATALOGOS = ("ventas", "finanzas")
TABLAS = {
    ("ventas", "core", "clientes"): "MANAGED",
    ("ventas", "core", "facturas"): "MANAGED",
    ("ventas", "core", "eventos"): "STREAMING_TABLE",
    ("ventas", "core", "v_clientes"): "VIEW",
    ("ventas", "core", "resumen_mensual"): "MATERIALIZED_VIEW",
    ("finanzas", "oro", "balances"): "MANAGED",
}
ESQUEMAS = {("ventas", "core"), ("finanzas", "oro")}
VOLUMENES = {("ventas", "core", "archivos")}
MODELOS = (("ventas", "core", "modelo_churn"),)

USUARIOS = (("ana@empresa.com", "Ana"), ("beto@empresa.com", "Beto"))
GRUPOS = ("Equipo de Datos", "Compartido")
SERVICE_PRINCIPALS = (
    (CLIENT_ID, "SP-Databricks-Jobs"),
    ("bbbb-1111", "Compartido"),
    ("cccc-2222", "Robot ETL"),
    ("dddd-3333", "Robot ETL"),
)


class _DescubridorControlFalso:
    """Doble del `DescubridorControl` sin límite, como lo construye la composición."""

    def __init__(self, objetos):
        self._objetos = tuple(objetos)

    def _Listar(self, tipo):
        return tuple(objeto for objeto in self._objetos if objeto.tipo is tipo)

    def ListarClusters(self):
        return self._Listar(TipoObjeto.COMPUTO_CLASICO)

    def ListarServerless(self):
        return self._Listar(TipoObjeto.COMPUTO_SERVERLESS)

    def ListarWarehouses(self):
        return self._Listar(TipoObjeto.SQL_WAREHOUSE)

    def ListarApps(self):
        return self._Listar(TipoObjeto.DATABRICK_APP)

    def ListarUsoTokens(self):
        return self._Listar(TipoObjeto.USO_TOKEN)


OBJETOS_CONTROL = (
    ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, "a1b2c3", "Warehouse Principal"),
    ObjetoControlDescubierto(TipoObjeto.COMPUTO_CLASICO, "0101-abc", "cluster-etl"),
    ObjetoControlDescubierto(TipoObjeto.DATABRICK_APP, "securitymanager", "securitymanager"),
)


def _Sesion(**cambios):
    datos = {"tablas": TABLAS, "esquemas": ESQUEMAS, "volumenes": VOLUMENES, "external_locations": ["ubicacion_cruda"]}
    return SesionSqlFalsa(**{**datos, **cambios})


def _ResolutorObjetos(sesion=None, cliente=None, registrador=None, usuario=USUARIO_LLAMANTE, **reglas):
    return ResolutorObjetos(
        reglas=Reglas(**reglas),
        cliente_obo=cliente or ClienteUcFalso(catalogos=CATALOGOS, modelos=MODELOS, conexiones=("conexion_sqlserver",)),
        sesion_sql=sesion or _Sesion(),
        descubridor_control=_DescubridorControlFalso(OBJETOS_CONTROL),
        registrador_errores=registrador,
        usuario=usuario,
    )


def _ResolutorPrincipales(cliente=None):
    return ResolutorPrincipales(
        reglas=Reglas(),
        cliente_sp=cliente or ClienteScimFalso(usuarios=USUARIOS, grupos=GRUPOS, service_principals=SERVICE_PRINCIPALS),
        usuario=USUARIO_LLAMANTE,
    )


def _Tablas(nombres, **opciones):
    return _ResolutorObjetos(**opciones).Resolver(nombres, GrupoTipoObjeto.TABLAS_VISTAS)


def _Estados(resultados):
    return [resultado.estado for resultado in resultados]


# ===================================================================== #
# Resolución en lote con resultado por nombre
# ===================================================================== #


def TestEscenarioListaConResultadosMixtos():
    """Scenario: Lista con resultados mixtos.

    WHEN se resuelve una lista con un nombre existente, uno inexistente y uno mal formado
    THEN el resultado contiene tres entradas en el mismo orden, con los estados válido, inexistente y formato inválido
    """
    nombres = ["ventas.core.clientes", "ventas.core.no_existe", "clientes"]

    resultados = _Tablas(nombres)

    assert [resultado.nombre for resultado in resultados] == nombres
    assert _Estados(resultados) == [
        EstadoResolucion.VALIDO,
        EstadoResolucion.INEXISTENTE,
        EstadoResolucion.FORMATO_INVALIDO,
    ]


def TestEscenarioNombreNoVerificable():
    """Scenario: Nombre no verificable.

    WHEN la comprobación de un nombre falla por un error del workspace
    THEN ese nombre se devuelve como no verificable con su motivo, y los demás conservan su propio resultado
    """
    sesion = _Sesion(catalogos_con_error={"finanzas"})

    resultados = _Tablas(["finanzas.oro.balances", "ventas.core.clientes", "ventas.core.nada"], sesion=sesion)

    assert _Estados(resultados) == [
        EstadoResolucion.NO_VERIFICABLE,
        EstadoResolucion.VALIDO,
        EstadoResolucion.INEXISTENTE,
    ]
    assert resultados[0].motivo


def TestEscenarioListaPorEncimaDelMaximo():
    """Scenario: Lista por encima del máximo.

    WHEN se solicita resolver más nombres que el máximo configurado por operación
    THEN el sistema rechaza la solicitud con un mensaje que indica el máximo y la cantidad recibida, sin consultar el workspace
    """
    sesion = _Sesion()
    cliente = ClienteUcFalso(catalogos=CATALOGOS)
    nombres = [f"ventas.core.tabla_{indice}" for indice in range(5)]

    with pytest.raises(ErrorSeleccionNombres) as error:
        _ResolutorObjetos(sesion=sesion, cliente=cliente, maximo_nombres_por_pegado=4).Resolver(
            nombres, GrupoTipoObjeto.TABLAS_VISTAS
        )

    assert "4" in str(error.value) and "5" in str(error.value)
    assert sesion.consultas == []
    assert cliente.catalogs.llamadas == []


# ===================================================================== #
# Formato exigido por tipo de objeto
# ===================================================================== #


def TestEscenarioTablaConNombreCompleto():
    """Scenario: Tabla con nombre completo.

    WHEN se resuelve `ventas.core.clientes` como Tablas / Vistas
    THEN el formato es aceptado y se comprueba su existencia
    """
    sesion = _Sesion()

    (resultado,) = _Tablas(["ventas.core.clientes"], sesion=sesion)

    assert resultado.estado is EstadoResolucion.VALIDO
    assert any("information_schema.tables" in sentencia for sentencia, _ in sesion.consultas)


def TestEscenarioTablaSinCatalogoNiEsquema():
    """Scenario: Tabla sin catálogo ni esquema.

    WHEN se resuelve `clientes` como Tablas / Vistas
    THEN el resultado es formato inválido e indica que se espera `catalogo.esquema.objeto`
    """
    (resultado,) = _Tablas(["clientes"])

    assert resultado.estado is EstadoResolucion.FORMATO_INVALIDO
    assert "catalogo.esquema.objeto" in resultado.motivo


def TestEscenarioEsquemaConNombreCompleto():
    """Scenario: Esquema con nombre completo.

    WHEN se resuelve `ventas.core` como esquema
    THEN el formato es aceptado y se comprueba su existencia
    """
    sesion = _Sesion()

    (resultado,) = _ResolutorObjetos(sesion=sesion).Resolver(["ventas.core"], GrupoTipoObjeto.ESQUEMA)

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoObjeto.ESQUEMA
    assert any("information_schema.schemata" in sentencia for sentencia, _ in sesion.consultas)


def TestEscenarioEsquemaConTresPartes():
    """Scenario: Esquema con tres partes.

    WHEN se resuelve `ventas.core.clientes` como esquema
    THEN el resultado es formato inválido e indica que se espera `catalogo.esquema`
    """
    (resultado,) = _ResolutorObjetos().Resolver(["ventas.core.clientes"], GrupoTipoObjeto.ESQUEMA)

    assert resultado.estado is EstadoResolucion.FORMATO_INVALIDO
    assert "catalogo.esquema" in resultado.motivo
    assert "catalogo.esquema.objeto" not in resultado.motivo


def TestEscenarioVolumenYModeloDeMl():
    """Scenario: Volumen y modelo de ML.

    WHEN se resuelve un volumen o un modelo de ML con `catalogo.esquema.nombre`
    THEN el formato es aceptado y se comprueba su existencia
    """
    resolutor = _ResolutorObjetos()

    volumenes = resolutor.Resolver(["ventas.core.archivos", "ventas.core.otro"], GrupoTipoObjeto.VOLUMEN)
    modelos = resolutor.Resolver(["ventas.core.modelo_churn", "ventas.core.otro"], GrupoTipoObjeto.MODELO_ML)

    assert _Estados(volumenes) == [EstadoResolucion.VALIDO, EstadoResolucion.INEXISTENTE]
    assert volumenes[0].elemento.tipo is TipoObjeto.VOLUMEN
    assert _Estados(modelos) == [EstadoResolucion.VALIDO, EstadoResolucion.INEXISTENTE]
    assert modelos[0].elemento.tipo is TipoObjeto.MODELO_ML


@pytest.mark.parametrize(
    "grupo, nombre, tipo",
    [
        (GrupoTipoObjeto.SQL_WAREHOUSE, "Warehouse Principal", TipoObjeto.SQL_WAREHOUSE),
        (GrupoTipoObjeto.COMPUTO_CLASICO, "cluster-etl", TipoObjeto.COMPUTO_CLASICO),
        (GrupoTipoObjeto.DATABRICK_APP, "securitymanager", TipoObjeto.DATABRICK_APP),
        (GrupoTipoObjeto.EXTERNAL_LOCATION, "ubicacion_cruda", TipoObjeto.EXTERNAL_LOCATION),
        (GrupoTipoObjeto.CONNECTION, "conexion_sqlserver", TipoObjeto.CONNECTION),
    ],
)
def TestEscenarioTipoDeUnSoloNombre(grupo, nombre, tipo):
    """Scenario: Tipo de un solo nombre.

    WHEN se resuelve el nombre de un SQL warehouse, un cómputo, una Databricks App, una external location o una connection
    THEN se acepta el nombre simple y se comprueba su existencia
    """
    resultados = _ResolutorObjetos().Resolver([nombre, "no_existe_en_el_workspace"], grupo)

    assert _Estados(resultados) == [EstadoResolucion.VALIDO, EstadoResolucion.INEXISTENTE]
    assert resultados[0].elemento.tipo is tipo


def TestEscenarioParteVacia():
    """Scenario: Parte vacía.

    WHEN se resuelve `ventas..clientes`
    THEN el resultado es formato inválido
    """
    (resultado,) = _Tablas(["ventas..clientes"])

    assert resultado.estado is EstadoResolucion.FORMATO_INVALIDO


# ===================================================================== #
# Normalización de los nombres recibidos
# ===================================================================== #


def TestEscenarioBarraInclinadaEntrePartes():
    """Scenario: Barra inclinada entre partes.

    WHEN se resuelve `ventas/core/facturas` como Tablas / Vistas
    THEN se comprueba `ventas.core.facturas` y, si existe, se devuelve con ese nombre canónico
    """
    (resultado,) = _Tablas(["ventas/core/facturas"])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.nombre == "ventas/core/facturas"
    assert resultado.elemento.identificador == "ventas.core.facturas"


def TestEscenarioDistintaEscrituraDeMayusculas():
    """Scenario: Distinta escritura de mayúsculas.

    WHEN se resuelve `Ventas.Core.Clientes` y el objeto existe como `ventas.core.clientes`
    THEN el resultado es válido y devuelve el nombre canónico del objeto
    """
    (resultado,) = _Tablas(["Ventas.Core.Clientes"])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.identificador == "ventas.core.clientes"


def TestEscenarioPartesEntreAcentosGraves():
    """Scenario: Partes entre acentos graves.

    WHEN se resuelve un nombre cuyas partes vienen delimitadas por acentos graves
    THEN se comprueba el nombre sin los delimitadores
    """
    sesion = _Sesion()

    (resultado,) = _Tablas(["`ventas`.`core`.`clientes`"], sesion=sesion)

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.identificador == "ventas.core.clientes"
    parametros = [valores for _, valores in sesion.consultas if valores]
    assert {"esquema_0": "core", "nombre_0": "clientes"} in parametros


def TestEscenarioEspaciosExteriores():
    """Scenario: Espacios exteriores.

    WHEN un nombre llega con espacios al inicio o al final
    THEN se comprueba sin esos espacios
    """
    (resultado,) = _Tablas(["   ventas.core.clientes  "])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.identificador == "ventas.core.clientes"


# ===================================================================== #
# Existencia comprobada contra el workspace y no contra los listados
# ===================================================================== #


def TestEscenarioObjetoExistenteFueraDelLimiteDeListado():
    """Scenario: Objeto existente fuera del límite de listado.

    WHEN un esquema contiene más objetos que el límite de descubrimiento y se resuelve uno que queda fuera de las opciones listadas
    THEN el resultado es válido
    """
    tablas = {("ventas", "historico", f"tabla_{indice:03d}"): "MANAGED" for indice in range(1, 11)}
    listadas = sorted(tabla for _, _, tabla in tablas)[:LIMITE_DESCUBRIMIENTO]
    fuera = "tabla_010"
    assert fuera not in listadas

    (resultado,) = _Tablas([f"ventas.historico.{fuera}"], sesion=SesionSqlFalsa(tablas=tablas))

    assert resultado.estado is EstadoResolucion.VALIDO


def TestEscenarioPrincipalExistenteFueraDelLimiteDeListado():
    """Scenario: Principal existente fuera del límite de listado.

    WHEN el workspace tiene más usuarios que el límite de descubrimiento y se resuelve uno que queda fuera de las opciones listadas
    THEN el resultado es válido
    """
    usuarios = tuple((f"usuario{indice:02d}@empresa.com", f"Usuario {indice}") for indice in range(1, 11))
    listados = [correo for correo, _ in usuarios][:LIMITE_DESCUBRIMIENTO]
    fuera = "usuario10@empresa.com"
    assert fuera not in listados

    (resultado,) = _ResolutorPrincipales(ClienteScimFalso(usuarios=usuarios)).Resolver([fuera])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.USUARIO


def TestEscenarioNombreInexistente():
    """Scenario: Nombre inexistente.

    WHEN se resuelve un nombre bien formado que no corresponde a ningún elemento
    THEN el resultado es inexistente
    """
    (objeto,) = _Tablas(["ventas.core.no_existe"])
    (principal,) = _ResolutorPrincipales().Resolver(["nadie@empresa.com"])

    assert objeto.estado is EstadoResolucion.INEXISTENTE
    assert principal.estado is EstadoResolucion.INEXISTENTE


# ===================================================================== #
# Tipo real de los objetos de Tablas / Vistas
# ===================================================================== #


def TestEscenarioVistaMaterializada():
    """Scenario: Vista materializada.

    WHEN se resuelve como Tablas / Vistas un nombre que corresponde a una vista materializada
    THEN el resultado es válido y el objeto resuelto tiene el tipo vista materializada
    """
    (resultado,) = _Tablas(["ventas.core.resumen_mensual"])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoObjeto.VISTA_MATERIALIZADA


def TestEscenarioMezclaDeVariantes():
    """Scenario: Mezcla de variantes.

    WHEN se resuelven a la vez una tabla delta, una vista SQL y una streaming table
    THEN cada resultado es válido y lleva el tipo real de su objeto
    """
    resultados = _Tablas(["ventas.core.clientes", "ventas.core.v_clientes", "ventas.core.eventos"])

    assert _Estados(resultados) == [EstadoResolucion.VALIDO] * 3
    assert [resultado.elemento.tipo for resultado in resultados] == [
        TipoObjeto.TABLA_DELTA,
        TipoObjeto.VISTA_SQL,
        TipoObjeto.STREAMING_TABLE,
    ]


def TestEscenarioObjetoDeOtroTipo():
    """Scenario: Objeto de otro tipo.

    WHEN se resuelve como Tablas / Vistas un nombre que corresponde a un volumen
    THEN el resultado indica que no existe una tabla o vista con ese nombre
    """
    (resultado,) = _Tablas(["ventas.core.archivos"])

    assert resultado.estado is EstadoResolucion.INEXISTENTE
    assert "una tabla o vista" in resultado.motivo


# ===================================================================== #
# Resolución de principals de tipos mixtos
# ===================================================================== #


def TestEscenarioUsuarioPorCorreo():
    """Scenario: Usuario por correo.

    WHEN se resuelve el correo de un usuario existente
    THEN el resultado es válido con tipo usuario
    """
    (resultado,) = _ResolutorPrincipales().Resolver(["beto@empresa.com"])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.USUARIO


def TestEscenarioGrupoPorNombre():
    """Scenario: Grupo por nombre.

    WHEN se resuelve el nombre de un grupo existente
    THEN el resultado es válido con tipo grupo
    """
    (resultado,) = _ResolutorPrincipales().Resolver(["Equipo de Datos"])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.GRUPO


def TestEscenarioServicePrincipalPorClientId():
    """Scenario: Service principal por Client Id.

    WHEN se resuelve el Client Id de un service principal existente
    THEN el resultado es válido con tipo service principal y su nombre para mostrar
    """
    (resultado,) = _ResolutorPrincipales().Resolver([CLIENT_ID])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.SERVICE_PRINCIPAL
    assert resultado.elemento.identificador == CLIENT_ID
    assert resultado.etiqueta == f"{CLIENT_ID} (SP-Databricks-Jobs)"


def TestEscenarioServicePrincipalPorNombreParaMostrar():
    """Scenario: Service principal por nombre para mostrar.

    WHEN se resuelve el nombre para mostrar de un único service principal
    THEN el resultado es válido con tipo service principal y devuelve su Client Id como identificador
    """
    (resultado,) = _ResolutorPrincipales().Resolver(["SP-Databricks-Jobs"])

    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.SERVICE_PRINCIPAL
    assert resultado.elemento.identificador == CLIENT_ID


def TestEscenarioListaConLosTresTipos():
    """Scenario: Lista con los tres tipos.

    WHEN se resuelve una lista con un usuario, un grupo y un service principal
    THEN los tres resultados son válidos, cada uno con su tipo
    """
    resultados = _ResolutorPrincipales().Resolver(["ana@empresa.com", "Equipo de Datos", CLIENT_ID])

    assert _Estados(resultados) == [EstadoResolucion.VALIDO] * 3
    assert [resultado.elemento.tipo for resultado in resultados] == [
        TipoPrincipal.USUARIO,
        TipoPrincipal.GRUPO,
        TipoPrincipal.SERVICE_PRINCIPAL,
    ]


# ===================================================================== #
# Nombres ambiguos
# ===================================================================== #


def TestEscenarioNombreCompartidoPorUnGrupoYUnServicePrincipal():
    """Scenario: Nombre compartido por un grupo y un service principal.

    WHEN se resuelve un nombre que coincide con el nombre de un grupo y con el nombre para mostrar de un service principal
    THEN el resultado es ambiguo y lista ambos candidatos con su tipo
    """
    (resultado,) = _ResolutorPrincipales().Resolver(["Compartido"])

    assert resultado.estado is EstadoResolucion.AMBIGUO
    assert resultado.elemento is None
    assert {(candidato.elemento.tipo, candidato.elemento.identificador) for candidato in resultado.candidatos} == {
        (TipoPrincipal.GRUPO, "Compartido"),
        (TipoPrincipal.SERVICE_PRINCIPAL, "bbbb-1111"),
    }


def TestEscenarioDosServicePrincipalsConElMismoNombreParaMostrar():
    """Scenario: Dos service principals con el mismo nombre para mostrar.

    WHEN se resuelve un nombre para mostrar que comparten dos service principals
    THEN el resultado es ambiguo y lista ambos con su Client Id
    """
    (resultado,) = _ResolutorPrincipales().Resolver(["Robot ETL"])

    assert resultado.estado is EstadoResolucion.AMBIGUO
    assert {candidato.elemento.identificador for candidato in resultado.candidatos} == {"cccc-2222", "dddd-3333"}
    assert all(candidato.elemento.tipo is TipoPrincipal.SERVICE_PRINCIPAL for candidato in resultado.candidatos)


# ===================================================================== #
# Resolución con la visibilidad del llamante
# ===================================================================== #


def TestEscenarioObjetoNoVisibleParaElLlamante():
    """Scenario: Objeto no visible para el llamante.

    WHEN se resuelve el nombre de una tabla que existe pero que el llamante no puede ver
    THEN el resultado es inexistente, igual que para un nombre que no existe
    """
    # La sesión OBO del llamante no ve `finanzas.oro.balances` (sí existe en el workspace).
    visibles = {clave: tipo for clave, tipo in TABLAS.items() if clave[0] != "finanzas"}
    sesion = SesionSqlFalsa(tablas=visibles)

    no_visible, inexistente = _Tablas(["finanzas.oro.balances", "finanzas.oro.nada"], sesion=sesion)

    assert no_visible.estado is inexistente.estado is EstadoResolucion.INEXISTENTE
    assert no_visible.motivo.replace("balances", "X") == inexistente.motivo.replace("nada", "X")


def TestEscenarioDosLlamantesConVisibilidadDistinta():
    """Scenario: Dos llamantes con visibilidad distinta.

    WHEN dos usuarios resuelven el mismo nombre y solo uno puede ver el objeto
    THEN el primero obtiene válido y el segundo inexistente
    """
    sin_finanzas = {clave: tipo for clave, tipo in TABLAS.items() if clave[0] != "finanzas"}

    (primero,) = _Tablas(["finanzas.oro.balances"], sesion=SesionSqlFalsa(tablas=TABLAS), usuario="ana@empresa.com")
    (segundo,) = _Tablas(
        ["finanzas.oro.balances"],
        sesion=SesionSqlFalsa(tablas=sin_finanzas),
        cliente=ClienteUcFalso(catalogos=("ventas",)),
        usuario="beto@empresa.com",
    )

    assert primero.estado is EstadoResolucion.VALIDO
    assert segundo.estado is EstadoResolucion.INEXISTENTE


def TestEscenarioResolucionDeSoloLectura():
    """Scenario: Resolución de solo lectura.

    WHEN se resuelve cualquier lista de nombres
    THEN ningún permiso resulta otorgado, revocado ni modificado
    """
    sesion = _Sesion()
    cliente_scim = ClienteScimFalso(usuarios=USUARIOS, grupos=GRUPOS, service_principals=SERVICE_PRINCIPALS)
    servicio = ServicioResolucionNombres(_ResolutorPrincipales(cliente_scim), _ResolutorObjetos(sesion=sesion))

    servicio.ResolverPrincipales(["ana@empresa.com", "Equipo de Datos", CLIENT_ID, "nadie"])
    for grupo, nombres in (
        (GrupoTipoObjeto.TABLAS_VISTAS, ["ventas.core.clientes", "finanzas.oro.balances"]),
        (GrupoTipoObjeto.ESQUEMA, ["ventas.core"]),
        (GrupoTipoObjeto.VOLUMEN, ["ventas.core.archivos"]),
        (GrupoTipoObjeto.EXTERNAL_LOCATION, ["ubicacion_cruda"]),
    ):
        servicio.ResolverObjetos(nombres, grupo)

    sentencias = [sentencia.strip().upper() for sentencia, _ in sesion.consultas]
    assert sentencias
    assert all(sentencia.startswith(("SELECT", "SHOW")) for sentencia in sentencias)
    for palabra in ("GRANT", "REVOKE", "ALTER", "DROP", "INSERT", "UPDATE", "DELETE"):
        assert not any(palabra in sentencia.split() for sentencia in sentencias)


# ===================================================================== #
# Errores de resolución controlados y registrados
# ===================================================================== #


def TestEscenarioFalloDeLaConsultaDeExistencia():
    """Scenario: Fallo de la consulta de existencia.

    WHEN la consulta de existencia falla por un error del workspace
    THEN los nombres afectados se devuelven como no verificables y el error queda registrado con el usuario llamante, sin credenciales
    """
    registrador = RegistradorErroresFalso()
    sesion = _Sesion(catalogos_con_error={"ventas"})

    resultados = _Tablas(["ventas.core.clientes", "ventas.core.facturas"], sesion=sesion, registrador=registrador)

    assert _Estados(resultados) == [EstadoResolucion.NO_VERIFICABLE] * 2
    assert registrador.errores
    for error in registrador.errores:
        assert error["usuario"] == USUARIO_LLAMANTE
        assert TOKEN_OBO not in error["contexto"]
    assert all(TOKEN_OBO not in resultado.motivo for resultado in resultados)
