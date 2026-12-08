"""Construcción de la aplicación FastAPI (change `fronted-mejorado-base`).

La fábrica `CrearAplicacion` recibe la configuración y los servicios ya
compuestos (inyección de dependencias), de modo que las pruebas usan
servicios simulados y producción usa los reales (`control_accesos.api.composicion`).

Operaciones disponibles (rutas desde `config/app_properties.json`, atributo
`api`):

- salud: verificación consultada por la plataforma sin autenticación de
  usuario (tarea 3.1);
- sesión: identidad visible del llamante (tarea 5.4);
- marca y logo: tema resuelto y logo de la marca visual (tarea 4.7).

Toda operación salvo la salud exige la identidad on-behalf-of de la propia
petición (tarea 5.4, spec `app-web-api`). Las operaciones del flujo de
otorgamiento y el manejo uniforme de errores se añaden en los grupos 5 y 6.
"""

from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from control_accesos.api.almacen_previsualizaciones import AlmacenPrevisualizaciones
from control_accesos.api.cache_descubrimiento import CacheDescubrimiento
from control_accesos.api.esquemas import LimitesEntrada
from control_accesos.api.rutas_otorgamiento import RegistrarRutasOtorgamiento
from control_accesos.api.errores import RegistrarManejadoresDeErrores
from control_accesos.api.rutas_catalogos import RegistrarRutasCatalogos
from control_accesos.api.rutas_descubrimiento import RegistrarRutasDescubrimiento
from control_accesos.api.rutas_busqueda import RegistrarRutasBusqueda
from control_accesos.api.rutas_inventario import RegistrarRutasInventario
from control_accesos.api.rutas_revocacion import RegistrarRutasRevocacion
from control_accesos.api.rutas_resolucion import RegistrarRutasResolucion
from control_accesos.api.proteccion import (
    CrearDependenciaProteccionEscritura,
    RegistrarManejadorProteccion,
)
from control_accesos.api.identidad import (
    ErrorNoAutenticado,
    FabricaServicioIdentidadDatabricks,
    IdentidadVisible,
)
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.marca.servicio import CrearServicioMarca
from control_accesos.ui.proveedor_identidad_app import CrearAccesoEncabezados

# Identificador del módulo para trazas y mensajes (convención del proyecto).
MODULO_APLICACION = "api.aplicacion"

# Atributo del archivo de propiedades con las rutas del API.
ATRIBUTO_API = "api"

# Raíz del proyecto, derivada de este módulo (control_accesos/api/ -> raíz).
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]

# Atributo del archivo de propiedades con los parámetros del servidor.
ATRIBUTO_SERVIDOR = "servidor"

# Estado que informa la salud cuando el servicio responde. No incluye
# configuración, identidades ni datos del workspace (spec `app-web-api`).
ESTADO_OPERATIVO = "operativo"

# Respuesta uniforme cuando no hay logo que servir (spec `app-web-api`,
# «Respuestas de error controladas y sin secretos»).
CODIGO_LOGO_NO_DISPONIBLE = "logo_no_disponible"
MENSAJE_LOGO_NO_DISPONIBLE = (
    "La aplicación no sirve un logo: no hay logo local disponible. La interfaz "
    "muestra el logo remoto o el nombre de la aplicación."
)

# Cabeceras del logo servido (design.md D8). La política de contenido impide
# que un SVG ejecute scripts o cargue recursos, incluso si se abre directamente
# en el navegador; `nosniff` impide que el navegador reinterprete el tipo.
POLITICA_CONTENIDO_LOGO = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


def CrearAplicacion(
    configuracion,
    servicio_marca=None,
    fabrica_servicio_identidad=None,
    registrador_errores=None,
    fabrica_vertical=None,
    cache_descubrimiento=None,
    almacen_previsualizaciones=None,
    directorio_estaticos=None,
):
    """Construye la aplicación FastAPI de la App.

    Args:
        configuracion (ConfiguracionApp): configuración cargada del proyecto.
        servicio_marca (ServicioMarca | None): servicio de marca; None lo
            compone desde la configuración sin clientes del workspace (válido
            para un logo remoto o ausente).
        fabrica_servicio_identidad (callable | None): recibe el acceso a los
            encabezados de una petición y devuelve su `ServicioIdentidadLlamante`;
            None usa la identidad real de Databricks (encabezado OBO + SCIM).
        registrador_errores: bitácora de errores para los errores inesperados;
            None los deja en la salida local.
        fabrica_vertical (callable | None): recibe el acceso a los encabezados
            de una petición y devuelve su `VerticalUi` (controlador con los
            servicios OBO y broker); None usa `CrearVerticalUi` real.
        cache_descubrimiento (CacheDescubrimiento | None): caché de los
            listados; None la crea con la vigencia configurada.
        almacen_previsualizaciones (AlmacenPrevisualizaciones | None):
            previsualizaciones vigentes; None lo crea con la configuración.
        directorio_estaticos (Path | None): frontend compilado a servir en la
            raíz; None usa `servidor.directorio_estaticos` de la configuración.
            Si el directorio no existe (por ejemplo, en pruebas sin compilar),
            solo se sirve el API.

    Returns:
        FastAPI: aplicación lista para servirse con uvicorn o probarse con el
            cliente de pruebas.

    Raises:
        ErrorConfiguracionMarca: si la marca configurada no es válida.
    """
    rutas_api = configuracion.ObtenerAtributo(ATRIBUTO_API)
    prefijo = rutas_api["prefijo"]
    servicio_marca = servicio_marca or CrearServicioMarca(configuracion)
    fabrica_servicio_identidad = fabrica_servicio_identidad or FabricaServicioIdentidadDatabricks(
        configuracion
    )

    def IdentidadDeLaPeticion(peticion: Request):
        """Identidad on-behalf-of de la petición en curso, o «no autenticado»."""
        servicio = fabrica_servicio_identidad(CrearAccesoEncabezados(peticion.headers))
        identidad = servicio.ObtenerIdentidadLlamante()
        if identidad is None:
            raise ErrorNoAutenticado()
        # Solo para atribuir errores inesperados de esta petición en la bitácora.
        peticion.state.identidad = identidad
        return identidad
    cabeceras_logo = {
        "Content-Security-Policy": POLITICA_CONTENIDO_LOGO,
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": f"private, max-age={int(rutas_api['segundos_cache_logo'])}",
    }

    aplicacion = FastAPI(
        title="SecurityManager",
        # La documentación interactiva no se publica: la App solo expone la
        # interfaz y su API, no un explorador de operaciones.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    RegistrarManejadoresDeErrores(aplicacion, registrador_errores)
    RegistrarManejadorProteccion(aplicacion)
    # Dependencias disponibles para las operaciones de otros módulos: identidad
    # por petición y protección de las escrituras (design.md D4).
    aplicacion.state.dependencia_identidad = IdentidadDeLaPeticion
    aplicacion.state.dependencia_proteccion_escritura = CrearDependenciaProteccionEscritura(
        configuracion
    )

    RegistrarRutasCatalogos(aplicacion, rutas_api, configuracion=configuracion)
    if fabrica_vertical is None:
        from control_accesos.ui.composicion import CrearVerticalUi

        def fabrica_vertical(acceso_encabezados):
            return CrearVerticalUi(configuracion, acceso_encabezados=acceso_encabezados)

    RegistrarRutasDescubrimiento(
        aplicacion,
        rutas_api,
        fabrica_vertical,
        cache_descubrimiento or CacheDescubrimiento.DesdeConfiguracion(configuracion),
    )
    RegistrarRutasResolucion(aplicacion, rutas_api)
    RegistrarRutasBusqueda(aplicacion, rutas_api, configuracion)
    limites = LimitesEntrada.DesdeConfiguracion(configuracion)
    almacen = almacen_previsualizaciones or AlmacenPrevisualizaciones.DesdeConfiguracion(configuracion)
    RegistrarRutasOtorgamiento(aplicacion, rutas_api, almacen, limites)
    # Change `fronted-mejorado-revocar` (design.md D7): inventario de solo lectura.
    RegistrarRutasInventario(aplicacion, rutas_api, limites)
    # Revocación sobre el mismo almacén de confirmaciones (design.md D6).
    RegistrarRutasRevocacion(aplicacion, rutas_api, almacen, limites, configuracion)

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_salud']}")
    def Salud():
        """Verificación de salud consultada por la plataforma sin autenticación."""
        return {"estado": ESTADO_OPERATIVO}

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_sesion']}")
    def Sesion(identidad=Depends(IdentidadDeLaPeticion)):
        """Identidad visible del llamante de la petición."""
        return IdentidadVisible(identidad)

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_marca']}", dependencies=[Depends(IdentidadDeLaPeticion)])
    def Marca():
        """Tema resuelto de la marca visual y descripción del logo."""
        return servicio_marca.Tema()

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_logo']}", dependencies=[Depends(IdentidadDeLaPeticion)])
    def Logo():
        """Logo local servido por la App, sin revelar su ruta de almacenamiento."""
        logo = servicio_marca.Logo()
        if not logo.disponible or logo.contenido is None:
            return JSONResponse(
                status_code=404,
                content={
                    "codigo": CODIGO_LOGO_NO_DISPONIBLE,
                    "mensaje": MENSAJE_LOGO_NO_DISPONIBLE,
                },
            )
        return Response(
            content=logo.contenido, media_type=logo.tipo_contenido, headers=cabeceras_logo
        )

    # El frontend compilado se monta al final: las rutas del API tienen
    # prioridad y una ruta inexistente del API sigue respondiendo con el error
    # uniforme (la entrega de estáticos lanza un 404 que lo convierte el
    # manejador de errores).
    if directorio_estaticos is None:
        directorio_estaticos = RAIZ_PROYECTO / configuracion.ObtenerAtributo(ATRIBUTO_SERVIDOR)["directorio_estaticos"]
    if Path(directorio_estaticos).is_dir():
        aplicacion.mount("/", StaticFiles(directory=directorio_estaticos, html=True), name="frontend")

    return aplicacion


def CrearAplicacionDesdeConfiguracion(ruta_propiedades=None):
    """Fábrica para arrancar la App con uvicorn (``--factory``).

    Carga el archivo de propiedades y compone los servicios según
    `modo_canales_simulados`: desactivado (valor distribuido), servicios
    reales; activado, servicios simulados para desarrollo y pruebas de
    navegador (tareas 5.4 y 6.8).

    Args:
        ruta_propiedades (str | Path | None): ruta del archivo de propiedades;
            None usa la del proyecto.

    Returns:
        FastAPI: aplicación construida con la configuración indicada.
    """
    from control_accesos.api.composicion import CrearDependenciasAplicacion

    configuracion = ConfiguracionApp.Cargar(ruta_propiedades)
    return CrearAplicacion(configuracion, **CrearDependenciasAplicacion(configuracion))
