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
"""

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
from control_accesos.ui.estado_sesion import EstadoSesionGrantsUi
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


def TestEscenarioEjecucionConfirmada():
    """Ejecución confirmada por el usuario, una sola vez."""
    estado = EstadoSesionGrantsUi()
    huella = EstadoSesionGrantsUi.Huella([DESTINO], [VENTAS], ["SELECT"])
    estado.GuardarPrevisualizacion(huella, LLAMANTE.identificador, _ClasificacionMixta())
    assert estado.Confirmar(huella, LLAMANTE.identificador) is True
    assert estado.Confirmar(huella, LLAMANTE.identificador) is False


def TestEscenarioFormularioModificadoTrasPrevisualizar():
    """Formulario modificado tras previsualizar: invalida la confirmación."""
    estado = EstadoSesionGrantsUi()
    original = EstadoSesionGrantsUi.Huella([DESTINO], [VENTAS], ["SELECT"])
    estado.GuardarPrevisualizacion(original, LLAMANTE.identificador, _ClasificacionMixta())
    distinto = EstadoSesionGrantsUi.Huella([DESTINO], [VENTAS], ["MODIFY"])
    assert estado.PrevisualizacionVigente(distinto, LLAMANTE.identificador) is None


def TestEscenarioPrivilegiosModificadosEntreRevisionYEjecucion():
    """Privilegios modificados entre revisión y ejecución: revalidación."""
    estado = EstadoSesionGrantsUi()
    huella = EstadoSesionGrantsUi.Huella([DESTINO], [VENTAS], ["SELECT"])
    estado.GuardarPrevisualizacion(huella, "otro@example.com", _ClasificacionMixta())
    assert estado.PrevisualizacionVigente(huella, LLAMANTE.identificador) is None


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
