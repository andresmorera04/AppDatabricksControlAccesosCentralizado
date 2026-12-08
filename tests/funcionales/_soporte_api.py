"""Soporte de las pruebas funcionales del API de otorgamiento (change `fronted-mejorado-base`).

Construye la App con una vertical simulada por petición: un controlador real
con servicios simulados (descubrimiento configurable, previsualización y
ejecución espías) y la identidad simulada por token. Sin red.
"""

from dataclasses import dataclass, field

from fastapi.testclient import TestClient

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.autenticacion.modelos import ContextoLlamante, IdentidadLlamante
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import EstadoItem, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.pipeline.pre_flight import ClasificacionPreFlight
from control_accesos.pipeline.reportador import (
    TRAZABILIDAD_ITINERARIO_COMPLETO,
    LineaReporte,
    ReporteGrant,
)
from control_accesos.ui.composicion import VerticalUi
from control_accesos.ui.controlador import ControladorGrantsUi
from control_accesos.ui.presentador import PresentadorGrantsUi
from control_accesos.ui.servicio_descubrimiento import ErrorDescubrimientoOpciones
from control_accesos.ui.servicio_solicitud import ServicioSolicitudGrantsUi

TOKEN_ANA = "token-ana-0123456789"
TOKEN_BETO = "token-beto-0123456789"
# Token ficticio con la forma de uno de Databricks. Se arma al ejecutar para que el
# archivo no contenga ninguna cadena con forma de secreto (escáneres de secretos).
SECRETO = "dapi" + "0123456789abcdef" * 2


def ContextoDe(identificador):
    return ContextoLlamante(tipo=TipoPrincipal.USUARIO, identificador=identificador, grupos=())


@dataclass
class DescubrimientoFalso:
    """Descubrimiento con listados fijos; `fallo` hace fallar todo listado."""

    usuarios: tuple = (Principal("ana@empresa.com", TipoPrincipal.USUARIO),)
    grupos: tuple = (Principal("analistas", TipoPrincipal.GRUPO),)
    service_principals: tuple = ()
    catalogos: tuple = (ObjetoSecurable("ventas", TipoObjeto.CATALOGO),)
    esquemas: dict = field(default_factory=lambda: {"ventas": (ObjetoSecurable("ventas.core", TipoObjeto.ESQUEMA),)})
    tablas: dict = field(
        default_factory=lambda: {
            ("ventas", "core"): (
                ObjetoSecurable("ventas.core.clientes", TipoObjeto.TABLA_DELTA),
                ObjetoSecurable("ventas.core.resumen", TipoObjeto.VISTA_SQL),
            )
        }
    )
    warehouses: tuple = (ObjetoSecurable("abc123", TipoObjeto.SQL_WAREHOUSE),)
    etiquetas: dict = field(default_factory=lambda: {"abc123": "Warehouse de ventas"})
    fallo: Exception = None
    llamadas: list = field(default_factory=list)
    # Change `fronted-mejorado-seleccion`: recorte y fallos parciales simulados.
    truncado: bool = False
    tipos_fallidos: tuple = ()

    def _Responder(self, nombre, valor):
        self.llamadas.append(nombre)
        if self.fallo is not None:
            raise self.fallo
        return valor

    def EtiquetaDe(self, objeto):
        return self.etiquetas.get(objeto.identificador, objeto.identificador)

    def DescubrirUsuarios(self):
        return self._Responder("usuarios", self.usuarios)

    def DescubrirGrupos(self):
        return self._Responder("grupos", self.grupos)

    def DescubrirServicePrincipals(self):
        return self._Responder("service_principals", self.service_principals)

    def DescubrirPrincipales(self):
        return self._Responder("principales", self.usuarios + self.grupos + self.service_principals)

    def DescubrirPrincipalesMixtos(self):
        from control_accesos.canales.reales.descubrimiento_principales import ListadoPrincipalesMixto

        por_tipo = {
            TipoPrincipal.USUARIO: self.usuarios,
            TipoPrincipal.GRUPO: self.grupos,
            TipoPrincipal.SERVICE_PRINCIPAL: self.service_principals,
        }
        principales = tuple(p for tipo, lista in por_tipo.items() if tipo not in self.tipos_fallidos for p in lista)
        return self._Responder(
            "principales_mixtos",
            ListadoPrincipalesMixto(principales=principales, tipos_fallidos=self.tipos_fallidos, truncado=self.truncado),
        )

    def UltimoListadoTruncado(self):
        return self.truncado

    def DescubrirCatalogos(self):
        return self._Responder("catalogos", self.catalogos)

    def DescubrirEsquemas(self, catalogo):
        return self._Responder(f"esquemas:{catalogo}", self.esquemas.get(catalogo, ()))

    def DescubrirTablas(self, catalogo, esquema):
        return self._Responder(f"tablas:{catalogo}.{esquema}", self.tablas.get((catalogo, esquema), ()))

    def DescubrirVolumenes(self, catalogo, esquema):
        return self._Responder("volumenes", ())

    def DescubrirModelosMl(self, catalogo, esquema):
        return self._Responder("modelos", ())

    def DescubrirExternalLocations(self):
        return self._Responder("external_locations", ())

    def DescubrirConexiones(self):
        return self._Responder("conexiones", ())

    def DescubrirClusters(self):
        return self._Responder("clusters", ())

    def DescubrirServerless(self):
        return self._Responder("serverless", ())

    def DescubrirWarehouses(self):
        return self._Responder("warehouses", self.warehouses)

    def DescubrirApps(self):
        return self._Responder("apps", ())

    def DescubrirUsoTokens(self):
        return self._Responder("uso_tokens", ())


class DisponibilidadPassthrough:
    def Evaluar(self, objetos, privilegios, identidad):
        return ()


class PrevisualizacionTodoEjecutable:
    """Clasifica como ejecutables todos los ítems de la solicitud."""

    def __init__(self):
        self.solicitudes = []

    def Previsualizar(self, solicitud, identidad):
        self.solicitudes.append(solicitud)
        return ClasificacionPreFlight(
            items_ejecutables=tuple(_Items(solicitud)), items_bloqueados=(), mensajes_por_item={}
        )


class EjecucionEspia:
    """Otorga todos los ítems y registra cada solicitud ejecutada."""

    def __init__(self):
        self.solicitudes = []

    def Ejecutar(self, solicitud, identidad_llamante=None):
        self.solicitudes.append(solicitud)
        return ReporteGrant(
            lineas=tuple(
                LineaReporte(
                    item=item, estado=EstadoItem.OTORGADO, detalle=None,
                    trazabilidad=TRAZABILIDAD_ITINERARIO_COMPLETO,
                )
                for item in _Items(solicitud)
            )
        )


def _Items(solicitud):
    if hasattr(solicitud, "NormalizarAItems"):
        return solicitud.NormalizarAItems()
    return [
        ItemGrant(principal=solicitud.principal, privilegio=privilegio, objeto=solicitud.objeto)
        for privilegio in solicitud.privilegios
    ]


@dataclass
class EntornoApi:
    """App de pruebas con sus dobles para inspeccionar."""

    cliente: TestClient
    configuracion: ConfiguracionApp
    descubrimiento: DescubrimientoFalso
    previsualizacion: PrevisualizacionTodoEjecutable
    ejecucion: EjecucionEspia
    verticales_creadas: list

    def Ruta(self, nombre):
        rutas = self.configuracion.ObtenerAtributo("api")
        return f"{rutas['prefijo']}{rutas[nombre]}"

    def Encabezados(self, token=TOKEN_ANA, escritura=False):
        encabezados = {self.configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): token}
        if escritura:
            marca = self.configuracion.ObtenerAtributo("marca_peticion_interfaz")
            encabezados.update(
                {marca["encabezado"]: marca["valor"], "Content-Type": "application/json"}
            )
        return encabezados


def MontarApi(descubrimiento=None, fabrica_resolucion=None, fabrica_busqueda=None, fabrica_inventario=None, fabrica_revocacion=None, **opciones):
    """Construye la App con una vertical simulada por petición.

    Args:
        fabrica_resolucion (callable | None): token OBO -> servicio de
            resolución de nombres de esa petición (change
            `fronted-mejorado-seleccion`); permite simular la visibilidad de
            cada llamante.
        fabrica_busqueda (callable | None): token OBO -> servicio de búsqueda
            remota de opciones de esa petición.
        fabrica_inventario (callable | None): token OBO -> servicio de
            inventario de esa petición (change `fronted-mejorado-revocar`).
        fabrica_revocacion (callable | None): token OBO -> pipeline de
            revocación de esa petición.
    """
    configuracion = ConfiguracionApp.Cargar()
    descubrimiento = descubrimiento or DescubrimientoFalso()
    previsualizacion = PrevisualizacionTodoEjecutable()
    ejecucion = EjecucionEspia()
    verticales = []

    def FabricaVertical(acceso_encabezados):
        controlador = ControladorGrantsUi(
            servicio_descubrimiento=descubrimiento,
            servicio_solicitud=ServicioSolicitudGrantsUi(),
            servicio_disponibilidad=DisponibilidadPassthrough(),
            servicio_previsualizacion=previsualizacion,
            servicio_ejecucion=ejecucion,
            presentador=PresentadorGrantsUi(),
            consultora=ConsultoraMatrizPrivilegios(),
        )
        verticales.append(controlador)
        token = acceso_encabezados().get(configuracion.ObtenerAtributo("nombre_encabezado_token_obo"))
        resolucion = fabrica_resolucion(token) if fabrica_resolucion is not None else None
        busqueda = fabrica_busqueda(token) if fabrica_busqueda is not None else None
        inventario = fabrica_inventario(token) if fabrica_inventario is not None else None
        revocacion = fabrica_revocacion(token) if fabrica_revocacion is not None else None
        return VerticalUi(
            controlador=controlador,
            identidad=None,
            resolucion=resolucion,
            busqueda=busqueda,
            inventario=inventario,
            revocacion=revocacion,
        )

    aplicacion = CrearAplicacion(
        configuracion,
        fabrica_servicio_identidad=FabricaIdentidadSimulada(
            contextos={TOKEN_ANA: ContextoDe("ana@empresa.com"), TOKEN_BETO: ContextoDe("beto@empresa.com")},
            configuracion=configuracion,
        ),
        fabrica_vertical=FabricaVertical,
        **opciones,
    )
    return EntornoApi(
        cliente=TestClient(aplicacion, raise_server_exceptions=False),
        configuracion=configuracion,
        descubrimiento=descubrimiento,
        previsualizacion=previsualizacion,
        ejecucion=ejecucion,
        verticales_creadas=verticales,
    )


def ErrorDeDescubrimiento():
    """Fallo de descubrimiento con un secreto en el mensaje (para probar la redacción)."""
    return ErrorDescubrimientoOpciones(f"PERMISSION_DENIED Authorization: Bearer {SECRETO}")
