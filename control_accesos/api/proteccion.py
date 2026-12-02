"""Protección de las operaciones que modifican permisos (tarea 5.6).

Change `fronted-mejorado-base`, spec `app-web-api`, «Protección de las
operaciones que modifican permisos»; design.md D4.

La App se sirve detrás del proxy de Databricks Apps, que autentica por la
sesión del navegador. Una página de otro sitio podría intentar una escritura
aprovechando esa sesión (falsificación de petición entre sitios). Por eso
toda operación que otorga, revoca o modifica permisos exige, además del
método POST que fija su ruta:

1. cuerpo JSON (`Content-Type: application/json`): un formulario de otro
   sitio no puede enviarlo sin una consulta previa de CORS;
2. la marca propia de la interfaz (encabezado y valor configurados en
   `marca_peticion_interfaz`): un encabezado propio también obliga a esa
   consulta previa, y la App no habilita CORS, así que el navegador la
   bloquea;
3. si el navegador declara el origen, que sea el mismo sitio:
   `Sec-Fetch-Site` debe ser `same-origin` y el anfitrión de `Origin` debe
   coincidir con el de la petición (o con `X-Forwarded-Host` detrás del proxy).

Un cliente que no es un navegador (sin `Origin` ni `Sec-Fetch-Site`) debe
cumplir igualmente 1 y 2 y, como toda operación, llevar la identidad
on-behalf-of válida.
"""

from urllib.parse import urlsplit

from fastapi import Request

from control_accesos.api.errores import RespuestaError

# Atributo del archivo de propiedades con la marca de la interfaz.
ATRIBUTO_MARCA_PETICION_INTERFAZ = "marca_peticion_interfaz"

CODIGO_ESCRITURA_NO_PERMITIDA = "escritura_no_permitida"
MENSAJE_ESCRITURA_NO_PERMITIDA = (
    "La operación solo puede solicitarse desde la propia interfaz de la aplicación."
)
TIPO_CONTENIDO_JSON = "application/json"
SITIO_MISMO_ORIGEN = "same-origin"


class ErrorEscrituraNoPermitida(Exception):
    """La petición de escritura no proviene de la propia interfaz."""


def CrearDependenciaProteccionEscritura(configuracion):
    """Dependencia de FastAPI que valida una petición de escritura.

    Args:
        configuracion (ConfiguracionApp): aporta la marca de la interfaz.

    Returns:
        callable: dependencia que lanza `ErrorEscrituraNoPermitida` si la
            petición no cumple las condiciones.
    """
    marca = configuracion.ObtenerAtributo(ATRIBUTO_MARCA_PETICION_INTERFAZ)
    nombre_marca, valor_marca = marca["encabezado"], marca["valor"]

    def ProtegerEscritura(peticion: Request):
        encabezados = peticion.headers
        tipo_contenido = encabezados.get("content-type", "").split(";")[0].strip().lower()
        if tipo_contenido != TIPO_CONTENIDO_JSON:
            raise ErrorEscrituraNoPermitida()
        if encabezados.get(nombre_marca) != valor_marca:
            raise ErrorEscrituraNoPermitida()
        sitio = encabezados.get("sec-fetch-site")
        if sitio is not None and sitio != SITIO_MISMO_ORIGEN:
            raise ErrorEscrituraNoPermitida()
        origen = encabezados.get("origin")
        if origen is not None:
            anfitriones = {
                valor.split(",")[0].strip().lower()
                for valor in (encabezados.get("x-forwarded-host"), encabezados.get("host"))
                if valor
            }
            if urlsplit(origen).netloc.lower() not in anfitriones:
                raise ErrorEscrituraNoPermitida()

    return ProtegerEscritura


def RegistrarManejadorProteccion(aplicacion):
    """Responde 403 uniforme ante una escritura no permitida."""

    @aplicacion.exception_handler(ErrorEscrituraNoPermitida)
    async def ResponderEscrituraNoPermitida(peticion, excepcion):
        return RespuestaError(403, CODIGO_ESCRITURA_NO_PERMITIDA, MENSAJE_ESCRITURA_NO_PERMITIDA)
