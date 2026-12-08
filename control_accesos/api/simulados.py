"""Identidad simulada para pruebas y desarrollo local (change `fronted-mejorado-base`).

Se usa en las pruebas funcionales del API y, con `modo_canales_simulados`
activo, en el servidor local de las pruebas de navegador (tareas 5.4 y 6.8).
Nunca se activa en el despliegue: el archivo de propiedades distribuido tiene
el modo desactivado y una prueba de configuración lo verifica (tarea 9.1).

`FabricaIdentidadSimulada` resuelve la identidad a partir del token del
encabezado on-behalf-of, sin red:

- con `contextos`, cada token se asocia a un contexto de llamante o a una
  excepción (por ejemplo, un token expirado); un token desconocido falla;
- sin `contextos`, cualquier token no vacío corresponde al usuario de
  demostración con grupos.
"""

from control_accesos.autenticacion.errores import ErrorAutenticacionLlamante
from control_accesos.autenticacion.proveedores import ProveedorIdentidadLlamante
from control_accesos.autenticacion.servicio import ServicioIdentidadLlamante
from control_accesos.autenticacion.simulados import IdentidadUsuarioConGrupos
from control_accesos.ui.proveedor_identidad_app import LeerTokenObo


class ProveedorIdentidadPorToken(ProveedorIdentidadLlamante):
    """Proveedor que traduce el token de la petición en un contexto simulado."""

    def __init__(self, acceso_encabezados, configuracion, contextos=None):
        """Inicializa el proveedor.

        Args:
            acceso_encabezados (callable): acceso a los encabezados de la petición.
            configuracion (ConfiguracionApp): aporta el nombre del encabezado OBO.
            contextos (dict | None): token -> ContextoLlamante o excepción.
        """
        self._acceso_encabezados = acceso_encabezados
        self._configuracion = configuracion
        self._contextos = contextos

    def ObtenerContexto(self):
        """Contexto asociado al token de la petición.

        Raises:
            ErrorContextoLlamanteAusente: si falta el encabezado o está vacío.
            ErrorAutenticacionLlamante: si el token no se reconoce, o la
                excepción asociada al token.
        """
        token = LeerTokenObo(self._acceso_encabezados, self._configuracion)
        if self._contextos is None:
            return IdentidadUsuarioConGrupos()
        if token not in self._contextos:
            raise ErrorAutenticacionLlamante("El token del llamante no es válido.")
        resultado = self._contextos[token]
        if isinstance(resultado, BaseException):
            raise resultado
        return resultado


class FabricaIdentidadSimulada:
    """Servicio de identidad simulado por petición."""

    def __init__(self, contextos=None, registrador_errores=None, configuracion=None):
        """Inicializa la fábrica.

        Args:
            contextos (dict | None): token -> ContextoLlamante o excepción.
            registrador_errores: bitácora de errores; None usa la salida local.
            configuracion (ConfiguracionApp | None): None carga la del proyecto.
        """
        if configuracion is None:
            from control_accesos.configuracion import ConfiguracionApp

            configuracion = ConfiguracionApp.Cargar()
        self._contextos = contextos
        self._registrador_errores = registrador_errores
        self._configuracion = configuracion

    def __call__(self, acceso_encabezados):
        """Crea el servicio de identidad simulado de una petición."""
        return ServicioIdentidadLlamante(
            ProveedorIdentidadPorToken(acceso_encabezados, self._configuracion, self._contextos),
            registrador_errores=self._registrador_errores,
        )


# ---------------------------------------------------------------------------
# Vertical simulada (tarea 6.8): descubrimiento con datos de demostración y
# pipeline real sobre los canales simulados, sin conexión a ningún workspace.
# ---------------------------------------------------------------------------

from control_accesos.canales.simulados.canales_simulados import (  # noqa: E402
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal  # noqa: E402
from control_accesos.dominio.modelos import ObjetoSecurable, Principal  # noqa: E402
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios  # noqa: E402
from control_accesos.pipeline.pipeline_grants import PipelineGrants  # noqa: E402
from control_accesos.pipeline.planificador import Planificador  # noqa: E402
from control_accesos.pipeline.pre_flight import PreFlight  # noqa: E402
from control_accesos.pipeline.reporte_lote import AgregadorReporteLotePython  # noqa: E402
from control_accesos.ui.composicion import ATRIBUTO_LIMITE_ITEMS_POR_LOTE, VerticalUi  # noqa: E402
from control_accesos.ui.controlador import ControladorGrantsUi  # noqa: E402
from control_accesos.ui.presentador import PresentadorGrantsUi  # noqa: E402
from control_accesos.ui.servicio_ejecucion import ServicioEjecucionGrantsUi  # noqa: E402
from control_accesos.ui.servicio_previsualizacion import ServicioPrevisualizacionGrants  # noqa: E402
from control_accesos.ui.servicio_solicitud import ServicioSolicitudGrantsUi  # noqa: E402
from control_accesos.api.simulados_seleccion import (  # noqa: E402
    SERVICE_PRINCIPALS_SIMULADOS,
    USUARIOS_EN_LISTADO,
    USUARIOS_SIMULADOS,
    GRUPOS_SIMULADOS,
    ClienteScimSimulado,
    WorkspaceSimulado,
)
from control_accesos.canales.reales.descubrimiento_principales import ListadoPrincipalesMixto  # noqa: E402
from control_accesos.seleccion.busqueda import (  # noqa: E402
    BuscadorObjetos,
    BuscadorPrincipales,
    ServicioBusquedaOpciones,
)
from control_accesos.seleccion.etiquetas import EtiquetadorPrincipales, EtiquetaServicePrincipal  # noqa: E402
from control_accesos.seleccion.reglas import ReglasSeleccion  # noqa: E402
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos  # noqa: E402
from control_accesos.seleccion.resolucion_principales import ResolutorPrincipales  # noqa: E402
from control_accesos.seleccion.servicio_resolucion import ServicioResolucionNombres  # noqa: E402
from control_accesos.api.simulados_revocacion import (  # noqa: E402
    CrearPipelineRevocacionSimulado,
    InventarioSimulado,
    MundoSimulado,
)

# Atributo de configuración del tope de los listados (también acota la búsqueda remota).
ATRIBUTO_LIMITE_OPCIONES = "limite_opciones_descubrimiento"

# Cantidad de tablas del esquema de demostración extenso (listas virtualizadas).
TABLAS_ESQUEMA_EXTENSO = 300


def _Objetos(tipo, identificadores):
    return tuple(ObjetoSecurable(identificador, tipo) for identificador in identificadores)


class DescubrimientoSimulado:
    """Descubrimiento con datos de demostración fijos para desarrollo y pruebas."""

    # El listado ofrece los primeros usuarios del workspace simulado; el resto
    # solo se halla por nombre (listado truncado, change `fronted-mejorado-seleccion`).
    USUARIOS = tuple(correo for correo, _ in USUARIOS_SIMULADOS[:USUARIOS_EN_LISTADO])
    GRUPOS = GRUPOS_SIMULADOS
    SERVICE_PRINCIPALS = tuple(client_id for client_id, _ in SERVICE_PRINCIPALS_SIMULADOS)
    ESQUEMAS = {"ventas": ("core", "historico", "staging"), "finanzas": ("contabilidad",)}
    TABLAS_CORE = (
        ("ventas.core.clientes", TipoObjeto.TABLA_DELTA),
        ("ventas.core.pedidos", TipoObjeto.TABLA_DELTA),
        ("ventas.core.eventos", TipoObjeto.STREAMING_TABLE),
        ("ventas.core.resumen_mensual", TipoObjeto.VISTA_MATERIALIZADA),
        ("ventas.core.clientes_activos", TipoObjeto.VISTA_SQL),
    )
    NOMBRES_CONTROL = {
        "0123-456789-demo": "Cluster de análisis",
        "id-interactivo": "Default Interactive Compute",
        "id-automatizado": "Default Automated Compute",
        "abc123def456": "Warehouse de ventas",
    }

    def EtiquetaDe(self, objeto):
        return self.NOMBRES_CONTROL.get(objeto.identificador, objeto.identificador)

    def DescubrirUsuarios(self):
        return tuple(Principal(nombre, TipoPrincipal.USUARIO) for nombre in self.USUARIOS)

    def DescubrirGrupos(self):
        return tuple(Principal(nombre, TipoPrincipal.GRUPO) for nombre in self.GRUPOS)

    def DescubrirServicePrincipals(self):
        return tuple(Principal(nombre, TipoPrincipal.SERVICE_PRINCIPAL) for nombre in self.SERVICE_PRINCIPALS)

    def DescubrirPrincipales(self):
        return self.DescubrirUsuarios() + self.DescubrirGrupos() + self.DescubrirServicePrincipals()

    def DescubrirPrincipalesMixtos(self):
        """Listado mixto truncado: el workspace simulado tiene más usuarios de los listados."""
        return ListadoPrincipalesMixto(
            principales=self.DescubrirPrincipales(),
            tipos_fallidos=(),
            truncado=len(USUARIOS_SIMULADOS) > len(self.USUARIOS),
        )

    def EtiquetaDePrincipal(self, principal):
        nombres = dict(SERVICE_PRINCIPALS_SIMULADOS)
        if principal.tipo is TipoPrincipal.SERVICE_PRINCIPAL:
            return EtiquetaServicePrincipal(principal.identificador, nombres.get(principal.identificador))
        return principal.identificador

    def UltimoListadoTruncado(self):
        return False

    def DescubrirCatalogos(self):
        return _Objetos(TipoObjeto.CATALOGO, self.ESQUEMAS)

    def DescubrirEsquemas(self, catalogo):
        return _Objetos(TipoObjeto.ESQUEMA, (f"{catalogo}.{e}" for e in self.ESQUEMAS.get(catalogo, ())))

    def DescubrirTablas(self, catalogo, esquema):
        if (catalogo, esquema) == ("ventas", "core"):
            return tuple(ObjetoSecurable(identificador, tipo) for identificador, tipo in self.TABLAS_CORE)
        if (catalogo, esquema) == ("ventas", "historico"):
            return _Objetos(
                TipoObjeto.TABLA_DELTA,
                (f"ventas.historico.tabla_{indice:03d}" for indice in range(1, TABLAS_ESQUEMA_EXTENSO + 1)),
            )
        if esquema in self.ESQUEMAS.get(catalogo, ()):
            return _Objetos(TipoObjeto.TABLA_DELTA, (f"{catalogo}.{esquema}.movimientos",))
        return ()

    def DescubrirVolumenes(self, catalogo, esquema):
        return _Objetos(TipoObjeto.VOLUMEN, (f"{catalogo}.{esquema}.archivos",))

    def DescubrirModelosMl(self, catalogo, esquema):
        return _Objetos(TipoObjeto.MODELO_ML, (f"{catalogo}.{esquema}.modelo_churn",))

    def DescubrirExternalLocations(self):
        return _Objetos(TipoObjeto.EXTERNAL_LOCATION, ("zona_externa_ventas",))

    def DescubrirConexiones(self):
        # «finanzas» coincide con un catálogo: caso ambiguo de la resolución sin tipo.
        return _Objetos(TipoObjeto.CONNECTION, ("conexion_sqlserver", "finanzas"))

    def DescubrirClusters(self):
        return _Objetos(TipoObjeto.COMPUTO_CLASICO, ("0123-456789-demo",))

    def DescubrirServerless(self):
        return _Objetos(TipoObjeto.COMPUTO_SERVERLESS, ("id-interactivo", "id-automatizado"))

    def DescubrirWarehouses(self):
        return _Objetos(TipoObjeto.SQL_WAREHOUSE, ("abc123def456",))

    def DescubrirApps(self):
        return _Objetos(TipoObjeto.DATABRICK_APP, ("securitymanager",))

    def DescubrirUsoTokens(self):
        return _Objetos(TipoObjeto.USO_TOKEN, ("workspace",))


class DisponibilidadSimulada:
    """Disponibilidad sin bloqueos previos: decide la previsualización."""

    def Evaluar(self, objetos, privilegios, identidad):
        return ()


class FabricaVerticalSimulada:
    """Vertical por petición con la identidad simulada y los canales simulados."""

    def __init__(self, configuracion):
        self._fabrica_identidad = FabricaIdentidadSimulada(configuracion=configuracion)
        # Límite de ítems de una solicitud, igual que en la vertical real
        # (change `fronted-mejorado-seleccion`, design.md D9).
        self._limite_items_por_lote = configuracion.ObtenerAtributo(
            ATRIBUTO_LIMITE_ITEMS_POR_LOTE
        )
        # Selección por nombres (change `fronted-mejorado-seleccion`, tarea 5.6).
        self._reglas_seleccion = ReglasSeleccion.DesdeConfiguracion(configuracion)
        self._limite_opciones = configuracion.ObtenerAtributo(ATRIBUTO_LIMITE_OPCIONES)
        # Revocación e inventario (change `fronted-mejorado-revocar`): un mundo
        # simulado por aplicación, compartido entre peticiones.
        self._configuracion = configuracion
        self._mundo = MundoSimulado()

    def __call__(self, acceso_encabezados):
        identidad = self._fabrica_identidad(acceso_encabezados).ObtenerIdentidadLlamante()
        consultora = ConsultoraMatrizPrivilegios()
        pipeline = PipelineGrants(
            canal_datos=CanalDatosSimulado(),
            canal_control=CanalControlSimulado(),
            consultora=consultora,
            identidad_llamante=identidad,
            agregador_lote=AgregadorReporteLotePython(),
            limite_items_por_lote=self._limite_items_por_lote,
        )
        controlador = ControladorGrantsUi(
            servicio_descubrimiento=DescubrimientoSimulado(),
            servicio_solicitud=ServicioSolicitudGrantsUi(
                consultora=consultora, limite_items_por_lote=self._limite_items_por_lote
            ),
            servicio_disponibilidad=DisponibilidadSimulada(),
            servicio_previsualizacion=ServicioPrevisualizacionGrants(
                Planificador(limite_items_por_lote=self._limite_items_por_lote),
                PreFlight(consultora=consultora),
            ),
            servicio_ejecucion=ServicioEjecucionGrantsUi(pipeline),
            presentador=PresentadorGrantsUi(
                etiquetador_principales=EtiquetadorPrincipales(cliente_sp=ClienteScimSimulado())
            ),
            consultora=consultora,
        )
        return VerticalUi(
            controlador=controlador,
            identidad=identidad,
            resolucion=self._Resolucion(identidad),
            busqueda=self._Busqueda(),
            inventario=InventarioSimulado(self._mundo),
            revocacion=CrearPipelineRevocacionSimulado(
                self._mundo, self._configuracion, self._limite_items_por_lote
            ),
            etiquetador=EtiquetadorPrincipales(cliente_sp=ClienteScimSimulado()),
        )

    def _Resolucion(self, identidad):
        """Resolutores reales sobre el workspace simulado."""
        workspace = WorkspaceSimulado(DescubrimientoSimulado())
        usuario = identidad.principal.identificador if identidad is not None else None
        return ServicioResolucionNombres(
            resolutor_principales=ResolutorPrincipales(
                reglas=self._reglas_seleccion, cliente_sp=ClienteScimSimulado(), usuario=usuario
            ),
            resolutor_objetos=ResolutorObjetos(
                reglas=self._reglas_seleccion,
                cliente_obo=workspace.cliente_obo,
                sesion_sql=workspace,
                descubridor_control=workspace,
                usuario=usuario,
            ),
            reglas=self._reglas_seleccion,
        )

    def _Busqueda(self):
        """Buscadores reales sobre el workspace simulado."""
        workspace = WorkspaceSimulado(DescubrimientoSimulado())
        return ServicioBusquedaOpciones(
            buscador_principales=BuscadorPrincipales(cliente_sp=ClienteScimSimulado(), limite=self._limite_opciones),
            buscador_objetos=BuscadorObjetos(
                cliente_obo=workspace.cliente_obo,
                sesion_sql=workspace,
                descubridor_control=workspace,
                limite=self._limite_opciones,
            ),
        )
