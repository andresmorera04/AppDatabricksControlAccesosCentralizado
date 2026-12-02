"""Obtención del logo de la marca (capability `ui-branding`, tarea 4.5).

Change `fronted-mejorado-base`, design.md D8. `ObtenedorLogo` resuelve el logo
único configurado en `marca_visual.logo`:

- **URL `https`:** no se descarga en el servidor. Se entrega su URL para que
  la cargue el navegador; si falla, la interfaz presenta el nombre de la
  aplicación.
- **Ruta de Volumes:** se lee con la identidad de la App por la Files API del
  SDK (verificado en el spike, tarea 2.5).
- **Ubicación `abfss`:** el contenedor de la App no tiene Spark ni
  credenciales de almacenamiento; se lee por SQL en el warehouse con la
  identidad de la App, con `read_files` en formato binario.

Un logo local se valida por su **firma** y no por el tipo que informe el
almacenamiento (la Files API devuelve `application/octet-stream`, hallazgo del
spike), y por su tamaño. Se guarda en memoria: la configuración solo cambia al
reiniciar la App, así que el logo se resuelve una vez por proceso, también
cuando falla, para no reintentar ni registrar el mismo error en cada petición.
Ningún fallo se propaga: se degrada al nombre de la aplicación y se registra
en la bitácora de errores sin credenciales. La ruta de almacenamiento nunca se
entrega a la interfaz.
"""

import base64
import threading
from dataclasses import dataclass

from control_accesos.marca.errores import ErrorLogoNoDisponible
from control_accesos.ui.redaccion import RedactorSecretos

# Identificador del módulo para la bitácora de errores.
MODULO_LOGO = "marca.logo"

# Tipos de imagen admitidos, identificados por su firma.
TIPO_PNG = "image/png"
TIPO_JPEG = "image/jpeg"
TIPO_WEBP = "image/webp"
TIPO_SVG = "image/svg+xml"
FIRMA_PNG = b"\x89PNG\r\n\x1a\n"
FIRMA_JPEG = b"\xff\xd8\xff"
FIRMA_RIFF = b"RIFF"
MARCA_WEBP = b"WEBP"
# Bytes iniciales que se inspeccionan para reconocer un SVG.
BYTES_INSPECCION_SVG = 4096

# Origen del logo en el contrato con la interfaz: la URL remota, o la propia
# aplicación (que lo sirve por su operación de logo).
ORIGEN_REMOTO = "remoto"
ORIGEN_APLICACION = "aplicacion"

# Sentencia de lectura de un archivo binario de una ubicación externa. Se
# devuelve en base64 para recibirlo como texto por la Statement Execution API.
SENTENCIA_LECTURA_ABFSS = (
    "SELECT BASE64(content) FROM READ_FILES({ubicacion}, FORMAT => 'binaryFile') LIMIT 1"
)


@dataclass(frozen=True)
class InformacionLogo:
    """Resultado de la obtención del logo.

    Attributes:
        disponible (bool): si la interfaz puede mostrar el logo.
        tipo_referencia (str | None): `remoto`, `volumen` o `abfss`.
        texto_alternativo (str): texto alternativo, o el nombre de la
            aplicación cuando no hay logo.
        url (str | None): URL del logo remoto.
        contenido (bytes | None): bytes del logo local.
        tipo_contenido (str | None): tipo MIME del logo local.
        motivo (str | None): motivo de la no disponibilidad.
    """

    disponible: bool
    tipo_referencia: str | None
    texto_alternativo: str
    url: str | None = None
    contenido: bytes | None = None
    tipo_contenido: str | None = None
    motivo: str | None = None

    def ComoDiccionario(self):
        """Descripción del logo para la interfaz, sin bytes ni ruta local.

        Returns:
            dict: disponibilidad, origen (`remoto` o `aplicacion`), URL remota
                y texto alternativo.
        """
        if not self.disponible:
            origen = None
        elif self.tipo_referencia == "remoto":
            origen = ORIGEN_REMOTO
        else:
            origen = ORIGEN_APLICACION
        return {
            "disponible": self.disponible,
            "origen": origen,
            "url": self.url,
            "texto_alternativo": self.texto_alternativo,
        }


def DetectarTipoImagen(contenido):
    """Tipo MIME de una imagen admitida según su firma, o None.

    Args:
        contenido (bytes): bytes del archivo.

    Returns:
        str | None: `image/png`, `image/jpeg`, `image/webp`,
            `image/svg+xml`, o None si no es un formato admitido.
    """
    if contenido.startswith(FIRMA_PNG):
        return TIPO_PNG
    if contenido.startswith(FIRMA_JPEG):
        return TIPO_JPEG
    if contenido.startswith(FIRMA_RIFF) and contenido[8:12] == MARCA_WEBP:
        return TIPO_WEBP
    try:
        inicio = contenido[:BYTES_INSPECCION_SVG].decode("utf-8-sig").lstrip()
    except UnicodeDecodeError:
        return None
    if inicio.startswith("<") and "<svg" in inicio.lower():
        return TIPO_SVG
    return None


def _LiteralSqlConBarra(texto):
    """Literal de cadena de Databricks SQL con escape por barra invertida.

    En Databricks SQL dos literales contiguos se concatenan, por lo que una
    comilla duplicada no la escapa: se usa la barra invertida.
    """
    return "'" + texto.replace("\\", "\\\\").replace("'", "\\'") + "'"


class ObtenedorLogo:
    """Obtiene y guarda en memoria el logo de la marca."""

    def __init__(self, marca, cliente_app=None, sesion_sql_app=None, registrador_errores=None):
        """Inicializa el obtenedor.

        Args:
            marca (ConfiguracionMarca): marca validada.
            cliente_app: cliente del workspace con la identidad de la App
                (servicio `files`), para logos en Volumes.
            sesion_sql_app: sesión SQL con la identidad de la App (método
                `sql`), para logos en `abfss`.
            registrador_errores: bitácora de errores; None no registra.
        """
        self._marca = marca
        self._cliente_app = cliente_app
        self._sesion_sql_app = sesion_sql_app
        self._registrador_errores = registrador_errores
        self._redactor = RedactorSecretos()
        self._candado = threading.Lock()
        self._resultado = None

    def Obtener(self):
        """Devuelve el logo, obteniéndolo la primera vez.

        Returns:
            InformacionLogo: logo disponible o la degradación al nombre.
        """
        with self._candado:
            if self._resultado is None:
                self._resultado = self._Resolver()
            return self._resultado

    def _Resolver(self):
        """Resuelve el logo según el tipo de referencia, sin propagar fallos."""
        logo = self._marca.logo
        if logo is None:
            return InformacionLogo(
                disponible=False,
                tipo_referencia=None,
                texto_alternativo=self._marca.nombre_aplicacion,
                motivo="No hay logo configurado.",
            )
        if logo.tipo == "remoto":
            return InformacionLogo(
                disponible=True,
                tipo_referencia="remoto",
                texto_alternativo=logo.texto_alternativo,
                url=logo.referencia,
            )
        try:
            contenido = (
                self._LeerDeVolumen(logo) if logo.tipo == "volumen" else self._LeerDeAbfss(logo)
            )
            return self._Validar(logo, contenido)
        except Exception as excepcion:  # noqa: BLE001 - el logo nunca detiene la App
            return self._Degradar(logo, f"no pudo leerse: {excepcion}")

    def _LeerDeVolumen(self, logo):
        """Lee hasta el tamaño máximo más un byte por la Files API."""
        if self._cliente_app is None:
            raise RuntimeError("no hay cliente con la identidad de la App para leer Volumes")
        respuesta = self._cliente_app.files.download(logo.referencia)
        return respuesta.contents.read(logo.tamano_maximo_bytes + 1)

    def _LeerDeAbfss(self, logo):
        """Lee el archivo por SQL con la identidad de la App."""
        if self._sesion_sql_app is None:
            raise RuntimeError("no hay sesión SQL con la identidad de la App para leer abfss")
        filas = self._sesion_sql_app.sql(
            SENTENCIA_LECTURA_ABFSS.format(ubicacion=_LiteralSqlConBarra(logo.referencia))
        )
        if not filas or not filas[0] or filas[0][0] is None:
            raise RuntimeError("la lectura no devolvió contenido")
        return base64.b64decode(filas[0][0])

    def _Validar(self, logo, contenido):
        """Valida tamaño y tipo del logo local."""
        if len(contenido) > logo.tamano_maximo_bytes:
            return self._Degradar(
                logo,
                f"supera el tamaño máximo configurado de {logo.tamano_maximo_bytes} bytes.",
            )
        tipo = DetectarTipoImagen(contenido)
        if tipo is None:
            return self._Degradar(
                logo, "su tipo no está admitido: se aceptan SVG, PNG, JPEG y WebP."
            )
        return InformacionLogo(
            disponible=True,
            tipo_referencia=logo.tipo,
            texto_alternativo=logo.texto_alternativo,
            contenido=contenido,
            tipo_contenido=tipo,
        )

    def _Degradar(self, logo, motivo):
        """Degrada al nombre de la aplicación y registra el motivo redactado."""
        motivo_redactado = self._redactor.Redactar(f"El logo configurado {motivo}")
        if self._registrador_errores is not None:
            try:
                self._registrador_errores.Registrar(
                    ErrorLogoNoDisponible(motivo_redactado),
                    MODULO_LOGO,
                    contexto=f"Obtención del logo ({logo.tipo}).",
                )
            except Exception:  # noqa: BLE001 - la bitácora nunca detiene la App
                pass
        return InformacionLogo(
            disponible=False,
            tipo_referencia=logo.tipo,
            texto_alternativo=logo.texto_alternativo,
            motivo=motivo_redactado,
        )
