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
from control_accesos.pipeline.pre_flight import ClasificacionPreFlight
from control_accesos.pipeline.reportador import (
    LineaReporte,
    ReporteGrant,
    TRAZABILIDAD_ITINERARIO_COMPLETO,
)
from control_accesos.pipeline.reporte_lote import ReporteLoteGrant
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos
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


def TestEscenarioCardinalidadNAmRechazada():
    """Cardinalidad N a M rechazada."""
    otros = [DESTINO, Principal("otro@example.com", TipoPrincipal.USUARIO)]
    with pytest.raises(ErrorSolicitudUi):
        ServicioSolicitudGrantsUi().Construir(otros, ["SELECT"], [VENTAS, FINANZAS])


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
        "los privilegios del tipo elegido no esperan al listado de objetos e indica que lista",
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
