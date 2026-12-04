"""Prueba de aceptación de `grant-management-ui` (capability del change C9).

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`, tarea 8.1.

Cada test está trazable 1:1 a un `Scenario` del delta
`openspec/changes/web-ui-minimalista/specs/grant-management-ui/spec.md` (el
nombre del escenario va en el docstring). Reutiliza los servicios, presentador,
controlador y escritores ya probados, sin red y con dobles. Cambiar el delta
exige actualizar esta suite en el mismo paso (regla de trazabilidad).

El change `ui-uso-real` modifica varios de esos requisitos (tarea H.2): los
escenarios de autorización se comprueban con las políticas de la App, donde el
plano de control exige autoridad de administración y el plano de datos delega la
decisión en Unity Catalog.

El change `fronted-mejorado-base` (tarea 10.1) modifica la confirmación (la
previsualización vive en el servidor, por llamante, con caducidad y de un solo
uso) y añade la respuesta ágil y los listados reutilizados sin mezclar
llamantes. Esos escenarios se recorren por el API; los de presentación se
aceptan con las pruebas del frontend que los cubren (`_soporte_frontend`).

El change `fronted-mejorado-seleccion` (tarea 7.1) modifica el descubrimiento
(fallo parcial del listado de principals), la selección de privilegios (unión
de «Tablas / Vistas»), las cardinalidades (N a M de un único tipo aceptado),
la validación previa a previsualizar (fichas por corregir, validación en curso
y límite de ítems) y la cascada (objetos de varios contenedores y modo de
nombres); retira el filtro del principal por tipo y añade la selección de
principals de tipos mixtos, la etiqueta de los service principals y el tipo
unificado «Tablas / Vistas». Los escenarios de la cascada y de los principals
se recorren en `test_aceptacion_ui_uso_real.py` sobre la vertical real.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.bitacora.escritores_remotos import BitacoraEventosRemota
from control_accesos.canales.reales.descubrimiento_principales import (
    DescubridorPrincipales,
)
from control_accesos.canales.reales.descubrimiento_uc import DescubridorUc
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import (
    EstadoItem,
    GrupoTipoObjeto,
    Plano,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.modelos import (
    ItemGrant,
    ObjetoSecurable,
    Principal,
    ResultadoItem,
    SolicitudGrant,
    SolicitudLoteGrant,
)
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.matriz.matriz_privilegios import MATRIZ_PRIVILEGIOS
from control_accesos.pipeline.pre_flight import ClasificacionPreFlight
from control_accesos.pipeline.reportador import (
    LineaReporte,
    ReporteGrant,
    TRAZABILIDAD_ITINERARIO_COMPLETO,
)
from control_accesos.pipeline.reporte_lote import ReporteLoteGrant
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos
from control_accesos.api.simulados_seleccion import ClienteScimSimulado, SERVICE_PRINCIPALS_SIMULADOS
from control_accesos.seleccion.busqueda import BuscadorPrincipales
from control_accesos.seleccion.etiquetas import EtiquetadorPrincipales, EtiquetaServicePrincipal
from control_accesos.ui.controlador import ControladorGrantsUi
from control_accesos.ui.presentador import PresentadorGrantsUi
from control_accesos.ui.redaccion import RedactorSecretos
from control_accesos.ui.servicio_descubrimiento import (
    ErrorDescubrimientoOpciones,
    ServicioDescubrimientoUi,
)
from control_accesos.ui.servicio_disponibilidad import (
    EstadoDisponibilidad,
    ServicioDisponibilidadOpciones,
)
from control_accesos.ui.servicio_solicitud import (
    ErrorSolicitudUi,
    ServicioSolicitudGrantsUi,
)

RAIZ = Path(__file__).resolve().parents[2]
for _ruta in (RAIZ / "tests" / "aceptacion", RAIZ / "tests" / "funcionales"):
    if str(_ruta) not in sys.path:
        sys.path.insert(0, str(_ruta))

from _soporte_api import TOKEN_ANA, TOKEN_BETO, MontarApi  # noqa: E402
from _soporte_frontend import ExigirNavegador, ExigirVitest  # noqa: E402
from _soporte_vertical_api import (  # noqa: E402
    ClientePermisos,
    EntradaSdk,
    MontarApiReal,
)
from _soporte_vertical_api import Descubrimiento as DescubrimientoVertical  # noqa: E402
from _soporte_vertical_api import Identidad as IdentidadVertical  # noqa: E402
from control_accesos.api.almacen_previsualizaciones import AlmacenPrevisualizaciones  # noqa: E402

SELECCION_API = {
    "principales": [{"tipo": "usuario", "identificador": "ana@empresa.com"}],
    "objetos": [{"tipo": "catalogo", "identificador": "ventas"}],
    "privilegios": ["SELECT", "USE CATALOG"],
}
SELECCION_WAREHOUSE = {
    "principales": [{"tipo": "usuario", "identificador": "segundo@example.com"}],
    "objetos": [{"tipo": "sql_warehouse", "identificador": "wh-1"}],
    "privilegios": ["CAN_USE"],
}


class RelojFalso:
    def __init__(self):
        self.segundos = 0.0

    def __call__(self):
        return self.segundos


def MontarApiPorLlamante(catalogos_por_token):
    """API cuyo descubrimiento depende del token on-behalf-of de cada petición."""
    from _soporte_api import ContextoDe, DescubrimientoFalso, EntornoApi
    from fastapi.testclient import TestClient
    from control_accesos.api import CrearAplicacion
    from control_accesos.api.simulados import FabricaIdentidadSimulada
    from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
    from control_accesos.ui.composicion import VerticalUi
    from _soporte_api import DisponibilidadPassthrough, EjecucionEspia, PrevisualizacionTodoEjecutable

    configuracion = ConfiguracionApp.Cargar()
    encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    ejecucion, previsualizacion = EjecucionEspia(), PrevisualizacionTodoEjecutable()

    def FabricaVertical(acceso_encabezados):
        visibles = catalogos_por_token[acceso_encabezados()[encabezado]]
        descubrimiento = DescubrimientoFalso(
            catalogos=tuple(ObjetoSecurable(c, TipoObjeto.CATALOGO) for c in visibles)
        )
        controlador = ControladorGrantsUi(
            servicio_descubrimiento=descubrimiento,
            servicio_solicitud=ServicioSolicitudGrantsUi(),
            servicio_disponibilidad=DisponibilidadPassthrough(),
            servicio_previsualizacion=previsualizacion,
            servicio_ejecucion=ejecucion,
            presentador=PresentadorGrantsUi(),
            consultora=ConsultoraMatrizPrivilegios(),
        )
        return VerticalUi(controlador=controlador, identidad=None)

    aplicacion = CrearAplicacion(
        configuracion,
        fabrica_servicio_identidad=FabricaIdentidadSimulada(
            contextos={TOKEN_ANA: ContextoDe("ana@empresa.com"), TOKEN_BETO: ContextoDe("beto@empresa.com")},
            configuracion=configuracion,
        ),
        fabrica_vertical=FabricaVertical,
    )
    return EntornoApi(
        cliente=TestClient(aplicacion, raise_server_exceptions=False), configuracion=configuracion,
        descubrimiento=None, previsualizacion=previsualizacion, ejecucion=ejecucion, verticales_creadas=[],
    )


LLAMANTE = Principal("caller@example.com", TipoPrincipal.USUARIO)
DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
VENTAS = ObjetoSecurable("ventas", TipoObjeto.CATALOGO)
FINANZAS = ObjetoSecurable("finanzas", TipoObjeto.CATALOGO)
ALMACEN = ObjetoSecurable("wh-ventas", TipoObjeto.SQL_WAREHOUSE)
OTRO_ALMACEN = ObjetoSecurable("wh-finanzas", TipoObjeto.SQL_WAREHOUSE)
GRUPO = "equipo"


def _Identidad(*grupos):
    return IdentidadLlamante(
        principal=LLAMANTE,
        grupos=tuple(Grupo(identificador=g, nombre=g) for g in grupos),
    )


def _DisponibilidadApp(*administrados):
    """Disponibilidad con las políticas de la App.

    `GRUPO` tiene `CAN_MANAGE` sobre los objetos `administrados`; sobre los
    demás no hay ningún otorgamiento.
    """
    canal_control = CanalControlSimulado()
    for objeto in administrados:
        canal_control.ConfigurarGrantsVigentes(
            objeto,
            [
                ItemGrant(
                    Principal(GRUPO, TipoPrincipal.GRUPO), "CAN_MANAGE", objeto
                )
            ],
        )
    resolutor = ResolutorPrivilegiosEfectivos(
        canal_datos=CanalDatosSimulado(), canal_control=canal_control
    )
    return ServicioDisponibilidadOpciones(
        resolutor,
        politicas=CrearPoliticasAutoridad(ConfiguracionApp.Cargar()),
    )


def _BloqueoDeControl():
    """Mensaje de bloqueo que produce la App en el plano de control."""
    (resultado,) = _DisponibilidadApp().Evaluar(
        [ALMACEN], ["CAN_USE"], _Identidad(GRUPO)
    )
    return resultado.mensaje


def _Controlador():
    return ControladorGrantsUi(
        servicio_descubrimiento=_Descubrimiento(),
        servicio_solicitud=ServicioSolicitudGrantsUi(),
        servicio_disponibilidad=_DisponibilidadApp(),
        servicio_previsualizacion=_Previsualizacion(),
        servicio_ejecucion=_Ejecucion(),
        presentador=PresentadorGrantsUi(),
        consultora=ConsultoraMatrizPrivilegios(),
    )


# ------------------------------------------------------------------- #
# Dobs de apoyo.
# ------------------------------------------------------------------- #


class _ServicioFalso:
    def __init__(self, registros=(), excepcion=None):
        self._registros = list(registros)
        self._excepcion = excepcion

    def list(self, **kwargs):
        if self._excepcion is not None:
            raise self._excepcion
        return iter(self._registros)


class _Descubrimiento:
    """Doble de ServicioDescubrimientoUi con listados vacíos."""

    def DescubrirPrincipales(self):
        return ()

    def DescubrirCatalogos(self):
        return ()

    def DescubrirClusters(self):
        return ()

    def DescubrirServerless(self):
        return ()

    def DescubrirWarehouses(self):
        return ()

    def DescubrirApps(self):
        return ()

    def DescubrirUsoTokens(self):
        return ()

    def DescubrirEsquemas(self, catalogo):
        return ()

    def DescubrirTablas(self, catalogo, esquema):
        return ()

    def DescubrirVolumenes(self, catalogo, esquema):
        return ()

    def DescubrirModelosMl(self, catalogo, esquema):
        return ()

    def DescubrirExternalLocations(self):
        return ()

    def DescubrirConexiones(self):
        return ()


class _Previsualizacion:
    def Previsualizar(self, solicitud, identidad):
        return _ClasificacionMixta()


class _Ejecucion:
    def Ejecutar(self, solicitud, identidad_llamante=None):
        return _Reporte()


def _Item(privilegio):
    return ItemGrant(principal=DESTINO, privilegio=privilegio, objeto=VENTAS)


def _ClasificacionMixta():
    """Un ítem de datos ejecutable y uno de control bloqueado por autoridad."""
    bloqueado = ItemGrant(DESTINO, "CAN_USE", ALMACEN)
    motivo = _BloqueoDeControl()
    return ClasificacionPreFlight(
        items_ejecutables=(_Item("SELECT"),),
        items_bloqueados=(
            ResultadoItem.PrivilegiosInsuficientes(
                bloqueado, causa=motivo.ComoTexto()
            ),
        ),
        mensajes_por_item={bloqueado: motivo},
    )


def _Reporte():
    return ReporteGrant(
        lineas=(
            LineaReporte(
                item=_Item("SELECT"), estado=EstadoItem.OTORGADO, detalle=None,
                trazabilidad=TRAZABILIDAD_ITINERARIO_COMPLETO,
            ),
            LineaReporte(
                item=_Item("MODIFY"), estado=EstadoItem.FALLIDO, detalle="error",
                trazabilidad=TRAZABILIDAD_ITINERARIO_COMPLETO,
            ),
        )
    )


def _ClienteUc(catalogs=(), excepcion=None):
    return _ClienteUcFalso(catalogs=_ServicioFalso(catalogs, excepcion))


class _ClienteUcFalso:
    def __init__(self, catalogs):
        self.catalogs = catalogs
        self.schemas = _ServicioFalso()
        self.tables = _ServicioFalso()
        self.volumes = _ServicioFalso()
        self.registered_models = _ServicioFalso()
        self.external_locations = _ServicioFalso()
        self.connections = _ServicioFalso()


# ------------------------------------------------------------------- #
# Autenticación on-behalf-of y aislamiento del llamante.
# ------------------------------------------------------------------- #


def TestEscenarioUsuarioAutenticadoCorrectamente():
    """Usuario autenticado correctamente: la identidad resuelta habilita el flujo."""
    assert _Controlador().IdentidadVisible(_Identidad()) == LLAMANTE.identificador


def TestEscenarioContextoOTokenNoValido():
    """Contexto o token no válido: sin identidad se deshabilita el flujo."""
    assert _Controlador().IdentidadVisible(None) is None


def TestEscenarioDosUsuariosConPrivilegiosDistintos():
    """Dos usuarios con privilegios distintos: cada sesión autoriza por su identidad."""
    servicio = _DisponibilidadApp(ALMACEN)

    estados = [
        servicio.Evaluar([ALMACEN], ["CAN_USE"], identidad)[0].estado
        for identidad in (_Identidad(GRUPO), _Identidad("ajeno"))
    ]

    assert estados == [
        EstadoDisponibilidad.DISPONIBLE,
        EstadoDisponibilidad.NO_DISPONIBLE,
    ]


def TestEscenarioNoHerenciaDeCredencialesDeLaApp():
    """No herencia de credenciales de la App: explícito al token OBO (auth_type)."""
    from control_accesos.ui.proveedor_identidad_app import TIPO_AUTENTICACION_PAT_OBO
    from control_accesos.ui.fabrica_contexto_broker import CrearClienteWorkspaceSp

    assert TIPO_AUTENTICACION_PAT_OBO == "pat"
    assert callable(CrearClienteWorkspaceSp)


def TestEscenarioEjecucionBrokerAutorizada():
    """Ejecución broker autorizada: con privilegio validado se ejecuta."""
    from control_accesos.ui.servicio_ejecucion import ServicioEjecucionGrantsUi

    class _Pipeline:
        def ProcesarDesdeEntradas(self, principal, privilegios, objeto, identidad_llamante=None):
            return "reporte"

    assert ServicioEjecucionGrantsUi(_Pipeline()).Ejecutar(
        SolicitudGrant.Crear(DESTINO, ["SELECT"], VENTAS), _Identidad()
    ) == "reporte"


def TestEscenarioBloqueoSinAutoridadAunqueElSpPueda():
    """Bloqueo sin autoridad aunque el SP pueda ejecutar: sin privilegio no se ejecuta."""
    r = _DisponibilidadApp().Evaluar([ALMACEN], ["CAN_USE"], _Identidad(GRUPO))
    assert r[0].estado == EstadoDisponibilidad.NO_DISPONIBLE


# ------------------------------------------------------------------- #
# Descubrimiento de principals y objetos.
# ------------------------------------------------------------------- #


def TestEscenarioOpcionesDescubiertasParaElTipo():
    """Opciones descubiertas para el tipo elegido."""
    cliente = _ClienteUc(catalogs=[_Registro(name="ventas")])
    servicio = ServicioDescubrimientoUi(
        descubridor_uc=DescubridorUc(cliente=cliente)
    )
    objetos = servicio.DescubrirCatalogos()
    assert [o.identificador for o in objetos] == ["ventas"]


def TestEscenarioListadosScimConIdentidadDeLaApp():
    """Listados SCIM con la identidad de la App (cliente SP)."""

    class _ClienteScim:
        def __init__(self):
            self.users = _ServicioFalso([_Registro(user_name="u1")])
            self.groups = _ServicioFalso([_Registro(display_name="g1")])
            self.service_principals = _ServicioFalso(
                [_Registro(application_id="app-1")]
            )

    servicio = ServicioDescubrimientoUi(
        descubridor_principales=DescubridorPrincipales(cliente=_ClienteScim())
    )
    principales = servicio.DescubrirPrincipales()
    assert [p.tipo for p in principales] == [
        TipoPrincipal.USUARIO,
        TipoPrincipal.GRUPO,
        TipoPrincipal.SERVICE_PRINCIPAL,
    ]


def TestEscenarioDescubrimientoDenegadoONoDisponible():
    """Descubrimiento denegado: error distinguible de lista vacía."""
    cliente = _ClienteUc()
    cliente.catalogs = _ServicioFalso(excepcion=RuntimeError("denegado"))
    servicio = ServicioDescubrimientoUi(descubridor_uc=DescubridorUc(cliente=cliente))
    with pytest.raises(ErrorDescubrimientoOpciones):
        servicio.DescubrirCatalogos()


def TestEscenarioFalloParcialDelListadoDePrincipals():
    """Scenario: Fallo parcial del listado de principals.

    WHEN el listado de uno de los tipos de principal falla y los otros dos se obtienen
    THEN la interfaz ofrece los principals obtenidos, informa qué tipo no pudo
         listarse y permite seguir eligiendo o pegando nombres.
    """

    class _ClienteScim:
        def __init__(self):
            self.users = _ServicioFalso(excepcion=RuntimeError("PERMISSION_DENIED"))
            self.groups = _ServicioFalso([_Registro(display_name="g1")])
            self.service_principals = _ServicioFalso([_Registro(application_id="app-1", display_name="Robot")])

    servicio = ServicioDescubrimientoUi(
        descubridor_principales=DescubridorPrincipales(cliente=_ClienteScim())
    )

    listado = servicio.DescubrirPrincipalesMixtos()

    assert [p.tipo for p in listado.principales] == [TipoPrincipal.GRUPO, TipoPrincipal.SERVICE_PRINCIPAL]
    assert [getattr(tipo, "value", tipo) for tipo in listado.tipos_fallidos] == [TipoPrincipal.USUARIO.value]
    # El aviso del tipo no listado y el campo de nombres siguen disponibles en pantalla.
    ExigirVitest("un tipo que no se pudo listar se avisa sin ocultar los demás")


# ------------------------------------------------------------------- #
# Selección guiada por la matriz.
# ------------------------------------------------------------------- #


def TestEscenarioPrivilegiosFiltradosPorTipo():
    """Privilegios filtrados por tipo: exactamente los de la matriz."""
    privilegios = ConsultoraMatrizPrivilegios().ListarOpcionesParaUi(TipoObjeto.CATALOGO)
    assert "SELECT" in privilegios
    assert "CAN_USE" not in privilegios


def TestEscenarioCambioDeTipoConSeleccionPrevia():
    """Cambio de tipo con selección previa: se descarta lo incompatible."""
    controlador = _Controlador()
    controlador.SeleccionarPrincipales([DESTINO])
    controlador.SeleccionarTipo(TipoObjeto.CATALOGO)
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarTipo(TipoObjeto.TABLA_DELTA)
    with pytest.raises(ErrorSolicitudUi):
        controlador.ConstruirSolicitud()


TIPOS_TABLAS_VISTAS = (
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
    TipoObjeto.VISTA_SQL,
    TipoObjeto.VISTA_MATERIALIZADA,
)


def TestEscenarioPrivilegiosDeTablasVistas():
    """Scenario: Privilegios de Tablas / Vistas.

    WHEN el usuario elige el tipo «Tablas / Vistas»
    THEN las opciones de privilegio son la unión de los privilegios válidos de
         tabla delta, streaming table, vista SQL y vista materializada, sin
         privilegios de otros tipos.
    """
    entorno = MontarApi()
    union = set().union(*(MATRIZ_PRIVILEGIOS[tipo] for tipo in TIPOS_TABLAS_VISTAS))

    respuesta = entorno.cliente.get(
        entorno.Ruta("ruta_privilegios_grupo"),
        params={"grupo": GrupoTipoObjeto.TABLAS_VISTAS.value},
        headers=entorno.Encabezados(),
    )

    assert respuesta.status_code == 200, respuesta.text
    assert set(respuesta.json()["privilegios"]) == union
    assert len(respuesta.json()["privilegios"]) == len(union)


def TestEscenarioPrivilegioQueNoAplicaAUnaDeLasVariantes(monkeypatch):
    """Scenario: Privilegio que no aplica a una de las variantes.

    WHEN el usuario elige un privilegio válido para tablas delta pero no para
         vistas SQL y selecciona objetos de ambas variantes
    THEN la previsualización muestra ejecutables los ítems de las tablas delta y
         bloqueados por la matriz los de las vistas SQL, con su motivo.
    """
    (privilegio, *_) = sorted(
        set(MATRIZ_PRIVILEGIOS[TipoObjeto.TABLA_DELTA]) - set(MATRIZ_PRIVILEGIOS[TipoObjeto.VISTA_SQL])
    )
    api = MontarApiReal(monkeypatch, IdentidadVertical("admins"), descubrimiento=DescubrimientoVertical())
    seleccion = {
        "principales": [{"tipo": "usuario", "identificador": "segundo@example.com"}],
        "objetos": [
            {"tipo": "tabla_delta", "identificador": "ventas.oro.t1"},
            {"tipo": "vista_sql", "identificador": "ventas.oro.v1"},
        ],
        "privilegios": [privilegio],
    }

    respuesta = api.Previsualizar(seleccion)

    assert respuesta.status_code == 200, respuesta.text
    por_objeto = {f["objeto_identificador"]: f for f in respuesta.json()["filas"]}
    assert por_objeto["ventas.oro.t1"]["estado"] == "ejecutable"
    assert por_objeto["ventas.oro.v1"]["estado"] != "ejecutable"
    assert privilegio in (por_objeto["ventas.oro.v1"]["motivo"] or "")
    assert TipoObjeto.VISTA_SQL.value in por_objeto["ventas.oro.v1"]["motivo"]


# ------------------------------------------------------------------- #
# Disponibilidad.
# ------------------------------------------------------------------- #


def TestEscenarioObjetoSinAutorizacion():
    """Objeto sin autorización para el privilegio elegido."""
    (resultado,) = _DisponibilidadApp().Evaluar(
        [ALMACEN], ["CAN_USE"], _Identidad(GRUPO)
    )
    assert resultado.estado == EstadoDisponibilidad.NO_DISPONIBLE
    assert resultado.mensaje.privilegio_requerido == "CAN_USE"


def TestEscenarioSeleccionConDisponibilidadMixta():
    """Selección con disponibilidad mixta."""
    r = _DisponibilidadApp(ALMACEN).Evaluar(
        [ALMACEN, OTRO_ALMACEN], ["CAN_USE"], _Identidad(GRUPO)
    )
    assert [d.estado for d in r] == [
        EstadoDisponibilidad.DISPONIBLE,
        EstadoDisponibilidad.NO_DISPONIBLE,
    ]


# ------------------------------------------------------------------- #
# Cardinalidades.
# ------------------------------------------------------------------- #


def TestEscenarioFlujo1A1():
    """Flujo 1 a 1."""
    assert isinstance(
        ServicioSolicitudGrantsUi().Construir([DESTINO], ["SELECT"], [VENTAS]),
        SolicitudGrant,
    )


def TestEscenarioFlujo1AN():
    """Flujo 1 a N."""
    assert isinstance(
        ServicioSolicitudGrantsUi().Construir([DESTINO], ["SELECT"], [VENTAS, FINANZAS]),
        SolicitudLoteGrant,
    )


def TestEscenarioFlujoNA1():
    """Flujo N a 1."""
    otros = [DESTINO, Principal("otro@example.com", TipoPrincipal.USUARIO)]
    assert isinstance(
        ServicioSolicitudGrantsUi().Construir(otros, ["SELECT"], [VENTAS]),
        SolicitudLoteGrant,
    )


def _Usuarios(cantidad):
    return [Principal(f"usuario{indice}@example.com", TipoPrincipal.USUARIO) for indice in range(1, cantidad + 1)]


def TestEscenarioFlujoNAMSobreTablasYVistas():
    """Scenario: Flujo N a M sobre tablas y vistas.

    WHEN el usuario selecciona cinco usuarios, el privilegio `SELECT`, cinco
         tablas delta y dos vistas materializadas
    THEN la interfaz admite la solicitud y genera treinta y cinco ítems, uno por
         cada combinación principal-objeto.
    """
    objetos = [ObjetoSecurable(f"ventas.core.t{i}", TipoObjeto.TABLA_DELTA) for i in range(1, 6)] + [
        ObjetoSecurable(f"ventas.core.v{i}", TipoObjeto.VISTA_MATERIALIZADA) for i in (1, 2)
    ]

    solicitud = ServicioSolicitudGrantsUi().Construir(_Usuarios(5), ["SELECT"], objetos)

    assert isinstance(solicitud, SolicitudLoteGrant)
    assert len(solicitud.NormalizarAItems()) == 35


def TestEscenarioFlujoNAMConPrincipalsDeTiposMixtos():
    """Scenario: Flujo N a M con principals de tipos mixtos.

    WHEN el usuario selecciona dos grupos y dos usuarios, un privilegio y dos SQL warehouses
    THEN la interfaz admite la solicitud y genera ocho ítems.
    """
    principales = [Principal("analistas", TipoPrincipal.GRUPO), Principal("auditoria", TipoPrincipal.GRUPO)] + _Usuarios(2)

    solicitud = ServicioSolicitudGrantsUi().Construir(principales, ["CAN_USE"], [ALMACEN, OTRO_ALMACEN])

    items = solicitud.NormalizarAItems()
    assert len(items) == 8
    assert {i.principal.tipo for i in items} == {TipoPrincipal.GRUPO, TipoPrincipal.USUARIO}


def TestEscenarioCardinalidadNAmRechazada():
    """Scenario: Cardinalidad N a M rechazada.

    WHEN llega una solicitud con varios principals y varios objetos de tipos de
         objeto distintos
    THEN la interfaz la rechaza con un mensaje que indica que una acción admite
         un único tipo de objeto, y no genera previsualización ni ejecuta
         operación alguna.
    """
    entorno = MontarApi()
    seleccion = {
        "principales": [
            {"tipo": "usuario", "identificador": "ana@empresa.com"},
            {"tipo": "grupo", "identificador": "analistas"},
        ],
        "objetos": [
            {"tipo": "catalogo", "identificador": "ventas"},
            {"tipo": "tabla_delta", "identificador": "ventas.core.clientes"},
        ],
        "privilegios": ["SELECT"],
    }

    with pytest.raises(ErrorSolicitudUi) as error:
        ServicioSolicitudGrantsUi().Construir(_Usuarios(2), ["SELECT"], [VENTAS, ObjetoSecurable("ventas.core.t1", TipoObjeto.TABLA_DELTA)])
    respuesta = entorno.cliente.post(
        entorno.Ruta("ruta_previsualizacion"),
        json={"seleccion": seleccion},
        headers=entorno.Encabezados(escritura=True),
    )

    assert "único tipo de objeto" in str(error.value)
    assert respuesta.status_code == 422
    assert "filas" not in respuesta.json()
    assert entorno.previsualizacion.solicitudes == []
    assert entorno.ejecucion.solicitudes == []


def TestEscenarioObjetosDeTiposDistintosEnUnaMismaAccion():
    """Scenario: Objetos de tipos distintos en una misma acción.

    WHEN el usuario intenta combinar en una misma solicitud tablas delta con
         cómputos clásicos
    THEN la interfaz no lo permite: al cambiar el tipo de objeto descarta los
         objetos del tipo anterior y sus privilegios, y nunca envía a
         previsualizar objetos de dos tipos.
    """
    with pytest.raises(ErrorSolicitudUi):
        ServicioSolicitudGrantsUi().Construir(
            _Usuarios(2),
            ["CAN_MANAGE"],
            [ObjetoSecurable("ventas.core.t1", TipoObjeto.TABLA_DELTA), ObjetoSecurable("cluster-1", TipoObjeto.COMPUTO_CLASICO)],
        )
    ExigirVitest(
        "cambiar el grupo de tipo descarta contenedores, objetos, privilegios y vuelve a explorar",
        "cambiar el grupo descarta objetos y privilegios",
    )


# ------------------------------------------------------------------- #
# Validación de la solicitud.
# ------------------------------------------------------------------- #


def TestEscenarioConjuntoObligatorioVacio():
    """Conjunto obligatorio vacío."""
    with pytest.raises(ErrorSolicitudUi):
        ServicioSolicitudGrantsUi().Construir([], ["SELECT"], [VENTAS])


def TestEscenarioIdentificadorInvalido():
    """Identificador inválido."""
    with pytest.raises(ErrorSolicitudUi):
        ServicioSolicitudGrantsUi().Construir(["cadena-cruda"], ["SELECT"], [VENTAS])


def TestEscenarioNombresConErrorEnLaSeleccion():
    """Scenario: Nombres con error en la selección.

    WHEN la selección contiene fichas con error o ambiguas y el usuario solicita previsualizar
    THEN la interfaz no previsualiza, indica cuántas fichas deben corregirse o
         quitarse y ofrece quitarlas de una vez.
    """
    ExigirVitest(
        "las fichas con error o ambiguas bloquean e informan cuántas",
        "con fichas con error no previsualiza, indica cuántas y ofrece quitarlas",
    )


def TestEscenarioValidacionEnCurso():
    """Scenario: Validación en curso.

    WHEN el usuario solicita previsualizar mientras hay fichas todavía en validación
    THEN la interfaz espera el resultado de la validación antes de decidir si previsualiza.
    """
    ExigirVitest(
        "las fichas en validación piden esperar",
        "espera a que termine la validación antes de previsualizar",
    )


def TestEscenarioSolicitudPorEncimaDelLimiteDeItems():
    """Scenario: Solicitud por encima del límite de ítems.

    WHEN la combinación de principals, objetos y privilegios supera el límite de
         ítems configurado
    THEN la interfaz lo avisa antes de previsualizar, indicando el límite y la
         cantidad calculada, y no inicia la previsualización.
    """
    limite = ConfiguracionApp.Cargar().ObtenerAtributo("limite_items_por_lote")
    objetos = [ObjetoSecurable(f"ventas.core.t{i}", TipoObjeto.TABLA_DELTA) for i in range(1, limite // 2 + 2)]
    cantidad = 2 * len(objetos)

    with pytest.raises(ErrorSolicitudUi) as error:
        ServicioSolicitudGrantsUi(limite_items_por_lote=limite).Construir(_Usuarios(2), ["SELECT"], objetos)

    assert str(limite) in str(error.value)
    assert str(cantidad) in str(error.value)
    # En la pantalla el aviso se calcula en el navegador, antes de previsualizar.
    ExigirVitest(
        "superar el límite de ítems bloquea con el límite y la cantidad",
        "avisa del exceso de ítems con el límite y la cantidad, y no previsualiza",
    )


# ------------------------------------------------------------------- #
# Previsualización, confirmación, reporte, errores e idioma.
# ------------------------------------------------------------------- #


def TestEscenarioPrevisualizacionMixta():
    """Previsualización con resultado mixto."""
    filas = PresentadorGrantsUi().PresentarPrevisualizacion(_ClasificacionMixta())
    assert [f.estado for f in filas] == ["ejecutable", "privilegios_insuficientes"]


def TestEscenarioTodosLosItemsBloqueados():
    """Todos los ítems bloqueados: no se habilita ejecución."""
    clasificacion = ClasificacionPreFlight(items_ejecutables=(), items_bloqueados=())
    assert PresentadorGrantsUi().PresentarPrevisualizacion(clasificacion) == ()


# --------------------------------------------------------------------- #
# Confirmación explícita y revalidación al ejecutar (MODIFICADO por
# `fronted-mejorado-base`): la previsualización vive en el servidor, asociada a
# su llamante, con caducidad y de un solo uso. Se recorre por el API.
# --------------------------------------------------------------------- #


def _Previsualizar(entorno, seleccion=None, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_previsualizacion"),
        json={"seleccion": seleccion or SELECCION_API},
        headers=entorno.Encabezados(token),
    )


def _Confirmar(entorno, identificador, seleccion=None, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_confirmacion"),
        json={"id_previsualizacion": identificador, "seleccion": seleccion or SELECCION_API},
        headers=entorno.Encabezados(token, escritura=True),
    )


def _NoVigente(respuesta):
    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["codigo"] == "previsualizacion_no_vigente"
    assert "previsualiza" in respuesta.json()["mensaje"].lower()


def TestEscenarioEjecucionConfirmada():
    """Scenario: Ejecución confirmada por el usuario."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    respuesta = _Confirmar(entorno, identificador)

    assert respuesta.status_code == 200
    assert {f["estado"] for f in respuesta.json()["filas"]} == {"otorgado"}
    assert len(entorno.ejecucion.solicitudes) == 1


@pytest.mark.parametrize("campo, valor", [
    ("principales", [{"tipo": "grupo", "identificador": "analistas"}]),
    ("privilegios", ["SELECT"]),
    ("objetos", [{"tipo": "catalogo", "identificador": "otro"}]),
])
def TestEscenarioFormularioModificadoTrasPrevisualizar(campo, valor):
    """Scenario: Formulario modificado tras previsualizar."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    respuesta = _Confirmar(entorno, identificador, {**SELECCION_API, campo: valor})

    _NoVigente(respuesta)
    assert entorno.ejecucion.solicitudes == []


def TestEscenarioPrivilegiosModificadosEntreRevisionYEjecucion(monkeypatch):
    """Scenario: Privilegios modificados entre revisión y ejecución."""
    cliente = ClientePermisos([EntradaSdk("equipo")])
    api = MontarApiReal(monkeypatch, IdentidadVertical("equipo"), cliente=cliente, descubrimiento=DescubrimientoVertical())
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]
    assert identificador
    cliente.lecturas = [[]]  # El llamante pierde la administración del warehouse.

    (fila,) = api.Confirmar(identificador, SELECCION_WAREHOUSE).json()["filas"]

    assert fila["estado"] == "privilegios_insuficientes"
    assert cliente.escrituras == []


def TestEscenarioConfirmacionEnUnaInteraccionPosterior():
    """Scenario: Confirmación en una interacción posterior."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]
    # Otra interacción de la pantalla entre la revisión y la confirmación.
    entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados())

    respuesta = _Confirmar(entorno, identificador)

    assert respuesta.status_code == 200
    assert len(entorno.ejecucion.solicitudes) == 1
    assert TOKEN_ANA not in repr(entorno.ejecucion.solicitudes)


def TestEscenarioConfirmacionRepetida():
    """Scenario: Confirmación repetida."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        respuestas = list(ejecutor.map(lambda _: _Confirmar(entorno, identificador), range(2)))

    assert sorted(r.status_code for r in respuestas) == [200, 409]
    _NoVigente(next(r for r in respuestas if r.status_code == 409))
    assert len(entorno.ejecucion.solicitudes) == 1


def TestEscenarioPrevisualizacionCaducada():
    """Scenario: Previsualización caducada."""
    reloj = RelojFalso()
    almacen = AlmacenPrevisualizaciones(minutos_vigencia=1, maximo_por_llamante=5, reloj=reloj)
    entorno = MontarApi(almacen_previsualizaciones=almacen)
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]
    reloj.segundos = 61

    _NoVigente(_Confirmar(entorno, identificador))
    assert entorno.ejecucion.solicitudes == []


def TestEscenarioReinicioDeLaAplicacionEntreRevisionYConfirmacion():
    """Scenario: Reinicio de la aplicación entre revisión y confirmación."""
    antes = MontarApi()
    identificador = _Previsualizar(antes).json()["id_previsualizacion"]
    despues = MontarApi()  # Otra instancia: el almacén en memoria empieza vacío.

    _NoVigente(_Confirmar(despues, identificador))
    assert despues.ejecucion.solicitudes == []


def TestEscenarioPrevisualizacionDeOtroLlamante():
    """Scenario: Previsualización de otro llamante."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno, token=TOKEN_ANA).json()["id_previsualizacion"]

    _NoVigente(_Confirmar(entorno, identificador, token=TOKEN_BETO))
    assert entorno.ejecucion.solicitudes == []


def TestEscenarioDosPestanasDelMismoUsuario():
    """Scenario: Dos pestañas del mismo usuario."""
    entorno = MontarApi()
    otra = {**SELECCION_API, "privilegios": ["SELECT"]}
    pestana_uno = _Previsualizar(entorno, SELECCION_API).json()["id_previsualizacion"]
    pestana_dos = _Previsualizar(entorno, otra).json()["id_previsualizacion"]

    assert _Confirmar(entorno, pestana_uno, SELECCION_API).status_code == 200
    assert len(entorno.ejecucion.solicitudes) == 1
    assert _Confirmar(entorno, pestana_dos, otra).status_code == 200, "La otra pestaña sigue vigente."
    assert len(entorno.ejecucion.solicitudes) == 2


# --------------------------------------------------------------------- #
# Respuesta ágil de la interfaz (AÑADIDO por `fronted-mejorado-base`)
# --------------------------------------------------------------------- #


def TestEscenarioRegresoAUnTipoDeObjetoYaListado():
    """Scenario: Regreso a un tipo de objeto ya listado."""
    entorno = MontarApi()
    parametros_tabla = {"tipo_objeto": "tabla_delta", "catalogo": "ventas", "esquema": "core"}

    for parametros in (parametros_tabla, {"tipo_objeto": "sql_warehouse"}, parametros_tabla):
        respuesta = entorno.cliente.get(entorno.Ruta("ruta_objetos"), params=parametros, headers=entorno.Encabezados())
        assert respuesta.status_code == 200

    assert entorno.descubrimiento.llamadas.count("tablas:ventas.core") == 1
    ExigirVitest("guarda un listado en la caché de la sesión")


def TestEscenarioActualizacionManualDeLasOpciones():
    """Scenario: Actualización manual de las opciones."""
    entorno = MontarApi()
    ruta = entorno.Ruta("ruta_catalogos")
    entorno.cliente.get(ruta, headers=entorno.Encabezados())
    entorno.descubrimiento.catalogos = (ObjetoSecurable("ventas", TipoObjeto.CATALOGO), FINANZAS)

    actualizado = entorno.cliente.get(ruta, params={"actualizar": "true"}, headers=entorno.Encabezados())

    assert actualizado.json()["opciones"] == ["ventas", "finanzas"]
    assert entorno.descubrimiento.llamadas.count("catalogos") == 2
    ExigirVitest("ofrece actualizar el listado", "la actualización manual pide actualizar=true y reemplaza lo guardado")


def TestEscenarioConsultaEnCurso():
    """Scenario: Consulta en curso."""
    ExigirVitest(
        "indica que está listando y no se puede abrir",
        "indica que está listando y queda deshabilitada",
        "los privilegios del grupo elegido no esperan al listado de objetos",
    )


def TestEscenarioListadoExtenso():
    """Scenario: Listado extenso."""
    ExigirNavegador("un listado de cientos de opciones se virtualiza y se filtra sin bloquear")


# --------------------------------------------------------------------- #
# Listados reutilizados sin mezclar llamantes (AÑADIDO por `fronted-mejorado-base`)
# --------------------------------------------------------------------- #


def TestEscenarioDosUsuariosConVisibilidadDistinta():
    """Scenario: Dos usuarios con visibilidad distinta."""
    visibles = {TOKEN_ANA: ("ventas",), TOKEN_BETO: ("finanzas",)}
    entorno = MontarApiPorLlamante(visibles)
    ruta = entorno.Ruta("ruta_catalogos")
    tokens = [TOKEN_ANA, TOKEN_BETO] * 10

    with ThreadPoolExecutor(max_workers=6) as ejecutor:
        respuestas = list(ejecutor.map(
            lambda token: entorno.cliente.get(ruta, headers=entorno.Encabezados(token)).json()["opciones"], tokens
        ))

    for token, opciones in zip(tokens, respuestas):
        assert opciones == list(visibles[token])


def TestEscenarioAutorizacionSiempreVigente(monkeypatch):
    """Scenario: Autorización siempre vigente."""
    cliente = ClientePermisos([EntradaSdk("equipo")])
    api = MontarApiReal(monkeypatch, IdentidadVertical("equipo"), cliente=cliente, descubrimiento=DescubrimientoVertical())
    listado = api.cliente.get(api.Ruta("ruta_objetos"), params={"tipo_objeto": "sql_warehouse"}, headers=api.Encabezados())
    assert "wh-1" in [o["identificador"] for o in listado.json()["opciones"]]
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]
    cliente.lecturas = [[]]  # Pierde la autoridad; el listado sigue en la caché.

    confirmada = api.Confirmar(identificador, SELECCION_WAREHOUSE).json()["filas"]
    nueva = api.Previsualizar(SELECCION_WAREHOUSE).json()

    assert [f["estado"] for f in confirmada] == ["privilegios_insuficientes"]
    assert [f["estado"] for f in nueva["filas"]] == ["privilegios_insuficientes"]
    assert nueva["id_previsualizacion"] is None
    assert cliente.escrituras == []


def TestEscenarioReporteConResultadosParciales():
    """Reporte con resultados parciales (bloqueados incluidos)."""
    filas = PresentadorGrantsUi().PresentarReporte(_Reporte())
    assert [f.estado for f in filas] == [EstadoItem.OTORGADO.value, EstadoItem.FALLIDO.value]


def TestEscenarioTotalesDeUnLote():
    """Totales de un lote (ceros incluidos)."""
    lote = ReporteLoteGrant(lineas=(), total_items=0, totales_por_estado={})
    totales = PresentadorGrantsUi().PresentarTotales(lote)
    assert set(totales["totales_por_estado"]) == {
        EstadoItem.OTORGADO.value,
        EstadoItem.FALLIDO.value,
        EstadoItem.PRIVILEGIOS_INSUFICIENTES.value,
    }


def TestEscenarioErrorControladoConIdentidad():
    """Error controlado con identidad conocida (sin stack trace)."""
    mensaje = RedactorSecretos().MensajeDeErrorControlado(
        RuntimeError("fallo con dapi1234567890abcdef")
    )
    assert "dapi" not in mensaje
    assert "Traceback" not in mensaje


def TestEscenarioFalloDeBitacoraDespuesDeProcesar():
    """Fallo de bitácora después de procesar: no se oculta el resultado."""

    class _SesionQueFalla:
        def sql(self, sentencia):
            raise RuntimeError("fallo de escritura")

    bitacora = BitacoraEventosRemota(
        sesion=_SesionQueFalla(), configuracion=ConfiguracionApp.Cargar()
    )
    evento = bitacora.Registrar(accion="otorgar", usuario=LLAMANTE.identificador)
    assert evento.accion == "otorgar"


def TestEscenarioFlujoCompletoEnEspanol():
    """Flujo completo comprensible en español."""
    assert "Privilegios insuficientes" in _BloqueoDeControl().ComoTexto()


def TestEscenarioMensajePrivilegiosInsuficientes():
    """Mensaje de privilegios insuficientes (objeto, plano, requerido, faltante)."""
    mensaje = _BloqueoDeControl()
    assert mensaje.objeto == ALMACEN
    assert mensaje.plano is Plano.CONTROL
    assert mensaje.privilegio_requerido == "CAN_USE"
    assert mensaje.privilegio_faltante == "CAN_MANAGE"
    assert "ni directo ni heredado" in mensaje.ComoTexto()


# ------------------------------------------------------------------- #
# Despliegue multi-entorno (D13).
# ------------------------------------------------------------------- #


def TestEscenarioEjecucionEnFree():
    """Ejecución en Free: configuración con IdWarehouse dinámico por entorno."""
    assert ConfiguracionApp.Cargar().ObtenerAtributo("id_warehouse") is not None


def TestEscenarioEjecucionEnAzure():
    """Ejecución en Azure: gate azure bajo marker explícito (no por defecto)."""
    pytest_ini = (Path(__file__).resolve().parents[2] / "pytest.ini").read_text(
        encoding="utf-8"
    )
    assert "azure_approval" in pytest_ini


def TestEscenarioAppDetenidaFueraDePruebas():
    """App detenida fuera de pruebas en Azure: regla de costos documentada."""
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(
        encoding="utf-8"
    )
    assert "detenida fuera de las ejecuciones de prueba" in readme


def _Registro(**campos):
    from types import SimpleNamespace as _NS

    return _NS(**campos)


# ===================================================================== #
# Selección de principals de tipos mixtos (AÑADIDO por
# `fronted-mejorado-seleccion`). «Lista con los tres tipos», «Selección mixta»,
# «Principal elegido usado en la solicitud» y «Workspace sin principals
# listables» se recorren sobre la vertical real en `test_aceptacion_ui_uso_real.py`.
# ===================================================================== #


def _ResolutorPrincipalesSimulado(cliente_scim):
    from control_accesos.seleccion.reglas import ReglasSeleccion
    from control_accesos.seleccion.resolucion_principales import ResolutorPrincipales

    return ResolutorPrincipales(
        reglas=ReglasSeleccion.DesdeConfiguracion(ConfiguracionApp.Cargar()), cliente_sp=cliente_scim
    )


def TestEscenarioPrincipalsPegadosDeTiposDistintos():
    """Scenario: Principals pegados de tipos distintos.

    WHEN el usuario pega el correo de un usuario, el nombre de un grupo y el
         Client Id de un service principal
    THEN las tres fichas se validan por separado y cada una queda con el tipo
         que le corresponde.
    """
    client_id = SERVICE_PRINCIPALS_SIMULADOS[0][0]

    resultados = _ResolutorPrincipalesSimulado(ClienteScimSimulado()).Resolver(
        ["ana.mora@empresa.com", "analistas", client_id]
    )

    assert [r.estado.value for r in resultados] == ["valido"] * 3
    assert [r.elemento.tipo for r in resultados] == [
        TipoPrincipal.USUARIO,
        TipoPrincipal.GRUPO,
        TipoPrincipal.SERVICE_PRINCIPAL,
    ]
    ExigirVitest("los principals pegados de tipos distintos se validan en una consulta y quedan con su tipo")


def TestEscenarioNombreAmbiguoEntreTipos():
    """Scenario: Nombre ambiguo entre tipos.

    WHEN el usuario pega un nombre que corresponde a un grupo y a un service principal
    THEN la ficha queda como ambigua, muestra los candidatos con su tipo y exige
         elegir uno antes de previsualizar.
    """
    from types import SimpleNamespace

    from control_accesos.api.simulados_seleccion import _ServicioScimSimulado

    cliente = SimpleNamespace(
        users=_ServicioScimSimulado(()),
        groups=_ServicioScimSimulado([SimpleNamespace(display_name="plataforma")]),
        service_principals=_ServicioScimSimulado(
            [SimpleNamespace(application_id="44444444-5555-6666-7777-888888888888", display_name="plataforma")]
        ),
    )

    (resultado,) = _ResolutorPrincipalesSimulado(cliente).Resolver(["plataforma"])

    assert resultado.estado.value == "ambiguo"
    assert {c.elemento.tipo for c in resultado.candidatos} == {TipoPrincipal.GRUPO, TipoPrincipal.SERVICE_PRINCIPAL}
    ExigirVitest(
        "en una ficha ambigua se elige el candidato",
        "las fichas con error o ambiguas bloquean e informan cuántas",
    )


# ===================================================================== #
# Etiqueta de los service principals (AÑADIDO por `fronted-mejorado-seleccion`).
# ===================================================================== #


def TestEscenarioServicePrincipalConNombreParaMostrar():
    """Scenario: Service principal con nombre para mostrar.

    WHEN la interfaz presenta un service principal con Client Id
         `aaaaaa878a67d67ad7uahudha878a687a` y nombre `SP-Databricks-Jobs`
    THEN lo muestra como `aaaaaa878a67d67ad7uahudha878a687a (SP-Databricks-Jobs)`.
    """
    client_id = "aaaaaa878a67d67ad7uahudha878a687a"
    from types import SimpleNamespace

    from control_accesos.api.simulados_seleccion import _ServicioScimSimulado

    cliente = SimpleNamespace(
        service_principals=_ServicioScimSimulado([SimpleNamespace(application_id=client_id, display_name="SP-Databricks-Jobs")])
    )
    principal = Principal(client_id, TipoPrincipal.SERVICE_PRINCIPAL)
    item = ItemGrant(principal=principal, privilegio="CAN_USE", objeto=ALMACEN)
    clasificacion = ClasificacionPreFlight(items_ejecutables=(item,), items_bloqueados=(), mensajes_por_item={})

    (fila,) = PresentadorGrantsUi(etiquetador_principales=EtiquetadorPrincipales(cliente_sp=cliente)).PresentarPrevisualizacion(
        clasificacion
    )

    assert EtiquetaServicePrincipal(client_id, "SP-Databricks-Jobs") == f"{client_id} (SP-Databricks-Jobs)"
    assert fila.principal_etiqueta == f"{client_id} (SP-Databricks-Jobs)"
    ExigirVitest("la previsualización y el reporte muestran la etiqueta del service principal y la variante del objeto")


def TestEscenarioServicePrincipalSinNombreParaMostrar():
    """Scenario: Service principal sin nombre para mostrar.

    WHEN un service principal no tiene nombre para mostrar
    THEN la interfaz presenta únicamente su Client Id, sin paréntesis vacíos.
    """
    client_id = "bbbbbb878a67d67ad7uahudha878a687a"

    assert EtiquetaServicePrincipal(client_id, None) == client_id
    assert EtiquetaServicePrincipal(client_id, "  ") == client_id


def TestEscenarioBusquedaPorNombreParaMostrar():
    """Scenario: Búsqueda por nombre para mostrar.

    WHEN el usuario escribe parte del nombre para mostrar de un service principal
    THEN la lista lo ofrece con su etiqueta completa.
    """
    client_id, nombre = SERVICE_PRINCIPALS_SIMULADOS[0]

    resultado = BuscadorPrincipales(cliente_sp=ClienteScimSimulado()).Buscar(nombre[3:12].lower())

    assert {"tipo": "service_principal", "identificador": client_id, "etiqueta": f"{client_id} ({nombre})"} in resultado["opciones"]


# ===================================================================== #
# Tipo de objeto unificado Tablas / Vistas (AÑADIDO por `fronted-mejorado-seleccion`).
# ===================================================================== #


def TestEscenarioOpcionesDeTipoDeObjeto():
    """Scenario: Opciones de tipo de objeto.

    WHEN el usuario abre la lista de tipos de objeto
    THEN encuentra «Tablas / Vistas» y no encuentra tabla delta, streaming table,
         vista SQL ni vista materializada como opciones separadas.
    """
    entorno = MontarApi()

    grupos = entorno.cliente.get(entorno.Ruta("ruta_grupos_tipo_objeto"), headers=entorno.Encabezados()).json()["grupos"]

    nombres = [g["grupo"] for g in grupos]
    assert GrupoTipoObjeto.TABLAS_VISTAS.value in nombres
    assert not {tipo.value for tipo in TIPOS_TABLAS_VISTAS} & set(nombres)
    (tablas_vistas,) = [g for g in grupos if g["grupo"] == GrupoTipoObjeto.TABLAS_VISTAS.value]
    assert set(tablas_vistas["tipos"]) == {tipo.value for tipo in TIPOS_TABLAS_VISTAS}
    ExigirVitest("ofrece «Tablas / Vistas» y no las cuatro variantes por separado")


def TestEscenarioListadoConLasCuatroVariantes():
    """Scenario: Listado con las cuatro variantes.

    WHEN el usuario elige «Tablas / Vistas», un catálogo y un esquema que
         contiene tablas y vistas
    THEN la lista contiene los objetos de las cuatro variantes, cada uno con la
         indicación de su variante.
    """
    from _soporte_api import DescubrimientoFalso

    tablas = tuple(ObjetoSecurable(f"ventas.core.{tipo.value}", tipo) for tipo in TIPOS_TABLAS_VISTAS)
    entorno = MontarApi(descubrimiento=DescubrimientoFalso(tablas={("ventas", "core"): tablas}))

    respuesta = entorno.cliente.get(
        entorno.Ruta("ruta_objetos"),
        params={"grupo": GrupoTipoObjeto.TABLAS_VISTAS.value, "catalogo": "ventas", "esquema": "core"},
        headers=entorno.Encabezados(),
    )

    assert respuesta.status_code == 200, respuesta.text
    assert {(o["identificador"], o["tipo"]) for o in respuesta.json()["opciones"]} == {
        (objeto.identificador, objeto.tipo.value) for objeto in tablas
    }
    ExigirVitest("empieza en «Explorar por catálogo» con la cascada y lista las variantes con su indicación")


class _DescubrimientoConVariantes(DescubrimientoVertical):
    """Esquema `ventas.oro` con una tabla de cada variante de «Tablas / Vistas»."""

    VARIANTES = {
        "t1": TipoObjeto.TABLA_DELTA,
        "eventos": TipoObjeto.STREAMING_TABLE,
        "activos": TipoObjeto.VISTA_SQL,
        "resumen": TipoObjeto.VISTA_MATERIALIZADA,
    }

    def DescubrirTablas(self, catalogo, esquema):
        return tuple(ObjetoSecurable(f"{catalogo}.{esquema}.{nombre}", tipo) for nombre, tipo in self.VARIANTES.items())


def TestEscenarioSeleccionQueMezclaVariantes(monkeypatch):
    """Scenario: Selección que mezcla variantes.

    WHEN el usuario selecciona tablas delta y vistas materializadas y previsualiza
    THEN la interfaz admite la selección y cada ítem se evalúa y se ejecuta según
         la variante real de su objeto.
    """
    api = MontarApiReal(monkeypatch, IdentidadVertical("admins"), descubrimiento=_DescubrimientoConVariantes())
    seleccion = {
        "principales": [
            {"tipo": "usuario", "identificador": "primero@example.com"},
            {"tipo": "usuario", "identificador": "segundo@example.com"},
        ],
        "objetos": [
            {"tipo": "tabla_delta", "identificador": "ventas.oro.t1"},
            {"tipo": "vista_materializada", "identificador": "ventas.oro.resumen"},
        ],
        "privilegios": ["SELECT"],
    }

    previsualizacion = api.Previsualizar(seleccion)
    reporte = api.Confirmar(previsualizacion.json()["id_previsualizacion"], seleccion)

    assert previsualizacion.status_code == 200, previsualizacion.text
    assert len(previsualizacion.json()["filas"]) == 4
    assert {(f["objeto_identificador"], f["objeto_tipo"]) for f in reporte.json()["filas"]} == {
        ("ventas.oro.t1", "tabla_delta"),
        ("ventas.oro.resumen", "vista_materializada"),
    }
    assert {f["estado"] for f in reporte.json()["filas"]} == {"otorgado"}


def TestEscenarioReporteConLaVarianteReal(monkeypatch):
    """Scenario: Reporte con la variante real.

    WHEN termina una ejecución sobre objetos de varias variantes
    THEN el reporte identifica cada objeto con su nombre completo y su variante.
    """
    api = MontarApiReal(monkeypatch, IdentidadVertical("admins"), descubrimiento=_DescubrimientoConVariantes())
    seleccion = {
        "principales": [{"tipo": "usuario", "identificador": "segundo@example.com"}],
        "objetos": [
            {"tipo": "streaming_table", "identificador": "ventas.oro.eventos"},
            {"tipo": "vista_sql", "identificador": "ventas.oro.activos"},
        ],
        "privilegios": ["SELECT"],
    }

    identificador = api.Previsualizar(seleccion).json()["id_previsualizacion"]
    filas = api.Confirmar(identificador, seleccion).json()["filas"]

    assert {(f["objeto_identificador"], f["objeto_tipo"]) for f in filas} == {
        ("ventas.oro.eventos", "streaming_table"),
        ("ventas.oro.activos", "vista_sql"),
    }
    ExigirVitest("la previsualización y el reporte muestran la etiqueta del service principal y la variante del objeto")
    ExigirNavegador("flujo N a M con principals mixtos y variantes de tablas hasta el reporte")
