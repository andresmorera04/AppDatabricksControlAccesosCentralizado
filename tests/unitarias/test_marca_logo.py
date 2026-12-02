"""Pruebas unitarias de la obtención del logo (tarea 4.5).

Change `fronted-mejorado-base`, capability `ui-branding`, requisitos «Logo
único con referencia remota o local» y «Degradación controlada ante un logo
no disponible»; design.md D8.

`ObtenedorLogo` resuelve el logo configurado:

- URL `https`: no se descarga en el servidor; el navegador la carga y, si
  falla, la interfaz degrada al nombre de la aplicación.
- Ruta de Volumes: se lee con la identidad de la App por la Files API.
- Ubicación `abfss`: se lee con la identidad de la App por SQL en el
  warehouse (`read_files` en formato binario).

Un logo local se valida por su firma (no por el tipo que informe el
almacenamiento: el spike mostró que la Files API devuelve
`application/octet-stream`) y por su tamaño, se guarda en memoria y nunca
expone su ruta. Todo fallo degrada sin excepción y se registra sin
credenciales.
"""

import base64
import io

import pytest

from control_accesos.marca import ConfiguracionMarca, ErrorLogoNoDisponible
from control_accesos.marca.logo import ObtenedorLogo

# Firmas mínimas de cada formato admitido.
CONTENIDO_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
CONTENIDO_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
CONTENIDO_WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32
CONTENIDO_SVG = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"></svg>'
CONTENIDO_GIF = b"GIF89a" + b"\x00" * 32

RUTA_VOLUMEN = "/Volumes/control/marca/archivos/logo.png"
UBICACION_ABFSS = "abfss://marca@cuenta.dfs.core.windows.net/logo.svg"
# Token ficticio con la forma de uno de Databricks. Se arma al ejecutar para que el
# archivo no contenga ninguna cadena con forma de secreto (escáneres de secretos).
TOKEN_FALSO = "dapi" + "0123456789abcdef" * 2


class RespuestaDescargaFalsa:
    """Respuesta de `files.download` con el contenido indicado."""

    def __init__(self, contenido):
        self.contents = io.BytesIO(contenido)
        self.content_type = "application/octet-stream"


class ServicioArchivosFalso:
    """Servicio `files` del SDK que devuelve un contenido o lanza un error."""

    def __init__(self, contenido=None, error=None):
        self._contenido = contenido
        self._error = error
        self.rutas_descargadas = []

    def download(self, ruta):
        self.rutas_descargadas.append(ruta)
        if self._error is not None:
            raise self._error
        return RespuestaDescargaFalsa(self._contenido)


class ClienteWorkspaceFalso:
    """Cliente del workspace con identidad de la App (solo `files`)."""

    def __init__(self, servicio_archivos):
        self.files = servicio_archivos


class SesionSqlFalsa:
    """Sesión SQL de la App que devuelve el contenido en base64."""

    def __init__(self, contenido=None, error=None):
        self._contenido = contenido
        self._error = error
        self.sentencias = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        if self._error is not None:
            raise self._error
        return [[base64.b64encode(self._contenido).decode("ascii")]]


class RegistradorErroresFalso:
    """Bitácora de errores que guarda lo que recibe."""

    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, modulo, usuario=None, contexto="", marca_tiempo=None):
        self.registros.append((excepcion, modulo, contexto))


def _Marca(referencia=None, tamano_maximo=1024):
    datos = {
        "nombre_aplicacion": "SecurityManager",
        "paleta_colores": [{"rol": "primario", "color": "#1F5F8B"}],
        "tipografia": [{"rol": "cuerpo", "familia": "Inter"}],
    }
    if referencia is not None:
        datos["logo"] = {
            "referencia": referencia,
            "texto_alternativo": "Logo",
            "tamano_maximo_bytes": tamano_maximo,
        }
    return ConfiguracionMarca.DesdeDiccionario(datos)


def _Obtener(marca, archivos=None, sesion=None, registrador=None):
    obtenedor = ObtenedorLogo(
        marca,
        cliente_app=ClienteWorkspaceFalso(archivos) if archivos else None,
        sesion_sql_app=sesion,
        registrador_errores=registrador,
    )
    return obtenedor, obtenedor.Obtener()


# --------------------------------------------------------------------------
# Logo ausente y remoto
# --------------------------------------------------------------------------


def TestSinLogoConfiguradoNoEsUnError():
    """Sin logo configurado, la interfaz usa el nombre sin registrar errores."""
    registrador = RegistradorErroresFalso()

    _, logo = _Obtener(_Marca(), registrador=registrador)

    assert logo.disponible is False
    assert logo.texto_alternativo == "SecurityManager"
    assert registrador.registros == []


def TestLogoRemotoNoSeDescargaEnElServidor():
    """Un logo https se entrega como URL para que lo cargue el navegador."""
    archivos = ServicioArchivosFalso(CONTENIDO_PNG)

    _, logo = _Obtener(_Marca("https://www.ejemplo.com/logo.svg"), archivos=archivos)

    assert logo.disponible is True
    assert logo.tipo_referencia == "remoto"
    assert logo.url == "https://www.ejemplo.com/logo.svg"
    assert logo.contenido is None
    assert archivos.rutas_descargadas == []


# --------------------------------------------------------------------------
# Logo en un volumen
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("contenido", "tipo"),
    [
        (CONTENIDO_PNG, "image/png"),
        (CONTENIDO_JPEG, "image/jpeg"),
        (CONTENIDO_WEBP, "image/webp"),
        (CONTENIDO_SVG, "image/svg+xml"),
    ],
)
def TestLogoLegibleEnVolumen(contenido, tipo):
    """Un logo legible se sirve con el tipo deducido de su firma."""
    archivos = ServicioArchivosFalso(contenido)

    _, logo = _Obtener(_Marca(RUTA_VOLUMEN), archivos=archivos)

    assert logo.disponible is True
    assert logo.tipo_referencia == "volumen"
    assert logo.contenido == contenido
    assert logo.tipo_contenido == tipo
    assert logo.url is None
    assert archivos.rutas_descargadas == [RUTA_VOLUMEN]


def TestLogoLocalNoExponeSuRuta():
    """La información del logo local no contiene la ruta de almacenamiento."""
    _, logo = _Obtener(_Marca(RUTA_VOLUMEN), archivos=ServicioArchivosFalso(CONTENIDO_PNG))

    assert RUTA_VOLUMEN not in repr(logo.ComoDiccionario())
    assert "/Volumes" not in repr(logo.ComoDiccionario())


def TestLogoSinPermisoDegradaYRegistraSinCredenciales():
    """Sin permiso de lectura se degrada al nombre y se registra sin el token."""
    registrador = RegistradorErroresFalso()
    error = PermissionError(f"PERMISSION_DENIED: Authorization: Bearer {TOKEN_FALSO}")

    _, logo = _Obtener(
        _Marca(RUTA_VOLUMEN), archivos=ServicioArchivosFalso(error=error), registrador=registrador
    )

    assert logo.disponible is False
    assert logo.texto_alternativo == "Logo"
    assert len(registrador.registros) == 1
    excepcion, modulo, contexto = registrador.registros[0]
    assert isinstance(excepcion, ErrorLogoNoDisponible)
    assert TOKEN_FALSO not in str(excepcion) and TOKEN_FALSO not in contexto


def TestLogoConTipoNoAdmitido():
    """Un archivo que no es SVG, PNG, JPEG ni WebP no se muestra."""
    registrador = RegistradorErroresFalso()

    _, logo = _Obtener(
        _Marca(RUTA_VOLUMEN), archivos=ServicioArchivosFalso(CONTENIDO_GIF), registrador=registrador
    )

    assert logo.disponible is False
    assert "tipo" in logo.motivo
    assert len(registrador.registros) == 1


def TestLogoQueSuperaElTamanoMaximo():
    """Un archivo mayor que el tamaño configurado no se muestra."""
    registrador = RegistradorErroresFalso()
    grande = CONTENIDO_PNG + b"\x00" * 2048

    _, logo = _Obtener(
        _Marca(RUTA_VOLUMEN, tamano_maximo=1024),
        archivos=ServicioArchivosFalso(grande),
        registrador=registrador,
    )

    assert logo.disponible is False
    assert "tamaño" in logo.motivo
    assert len(registrador.registros) == 1


def TestLogoInaccesible():
    """Un fallo cualquiera del almacenamiento degrada sin excepción."""
    registrador = RegistradorErroresFalso()

    _, logo = _Obtener(
        _Marca(RUTA_VOLUMEN),
        archivos=ServicioArchivosFalso(error=ConnectionError("tiempo agotado")),
        registrador=registrador,
    )

    assert logo.disponible is False
    assert len(registrador.registros) == 1


def TestLogoLocalSinClienteDegrada():
    """Sin cliente de la App configurado, el logo local degrada y se registra."""
    registrador = RegistradorErroresFalso()

    _, logo = _Obtener(_Marca(RUTA_VOLUMEN), registrador=registrador)

    assert logo.disponible is False
    assert len(registrador.registros) == 1


def TestLogoSeGuardaEnMemoria():
    """El logo se obtiene una sola vez por proceso."""
    archivos = ServicioArchivosFalso(CONTENIDO_PNG)
    obtenedor, _ = _Obtener(_Marca(RUTA_VOLUMEN), archivos=archivos)

    obtenedor.Obtener()
    obtenedor.Obtener()

    assert archivos.rutas_descargadas == [RUTA_VOLUMEN]


def TestFalloSeGuardaEnMemoriaYSeRegistraUnaVez():
    """Un logo que falla no se reintenta en cada petición ni llena la bitácora."""
    registrador = RegistradorErroresFalso()
    archivos = ServicioArchivosFalso(error=ConnectionError("caído"))
    obtenedor, _ = _Obtener(_Marca(RUTA_VOLUMEN), archivos=archivos, registrador=registrador)

    obtenedor.Obtener()

    assert len(archivos.rutas_descargadas) == 1
    assert len(registrador.registros) == 1


def TestFalloDeLaBitacoraNoDetieneLaDegradacion():
    """Si la bitácora falla, el logo igualmente degrada sin excepción."""

    class RegistradorRoto:
        def Registrar(self, *argumentos, **opciones):
            raise RuntimeError("bitácora caída")

    _, logo = _Obtener(
        _Marca(RUTA_VOLUMEN),
        archivos=ServicioArchivosFalso(error=ConnectionError("caído")),
        registrador=RegistradorRoto(),
    )

    assert logo.disponible is False


# --------------------------------------------------------------------------
# Logo en una ubicación abfss
# --------------------------------------------------------------------------


def TestLogoLegibleEnAbfss():
    """Un logo en abfss se lee por SQL con la identidad de la App."""
    sesion = SesionSqlFalsa(CONTENIDO_SVG)

    _, logo = _Obtener(_Marca(UBICACION_ABFSS), sesion=sesion)

    assert logo.disponible is True
    assert logo.tipo_referencia == "abfss"
    assert logo.tipo_contenido == "image/svg+xml"
    assert len(sesion.sentencias) == 1
    sentencia = sesion.sentencias[0]
    assert "READ_FILES" in sentencia.upper() and "BINARYFILE" in sentencia.upper()
    assert UBICACION_ABFSS in sentencia


def TestUbicacionAbfssConComillaSeEscapa():
    """Una comilla en la ubicación se escapa en la sentencia SQL."""
    sesion = SesionSqlFalsa(CONTENIDO_SVG)

    _Obtener(_Marca("abfss://marca@cuenta.dfs.core.windows.net/lo'go.svg"), sesion=sesion)

    assert "lo''go.svg" in sesion.sentencias[0] or "lo\\'go.svg" in sesion.sentencias[0]


def TestLogoAbfssSinPermisoDegrada():
    """Un fallo de la lectura SQL degrada y se registra."""
    registrador = RegistradorErroresFalso()

    _, logo = _Obtener(
        _Marca(UBICACION_ABFSS),
        sesion=SesionSqlFalsa(error=RuntimeError("PERMISSION_DENIED READ FILES")),
        registrador=registrador,
    )

    assert logo.disponible is False
    assert len(registrador.registros) == 1


# --------------------------------------------------------------------------
# Contrato con la interfaz
# --------------------------------------------------------------------------


def TestDiccionarioDelLogoLocalApuntaALaOperacionDelApi():
    """El logo local se describe sin bytes ni ruta: la interfaz lo pide al API."""
    _, logo = _Obtener(_Marca(RUTA_VOLUMEN), archivos=ServicioArchivosFalso(CONTENIDO_PNG))

    datos = logo.ComoDiccionario()

    assert datos == {
        "disponible": True,
        "origen": "aplicacion",
        "url": None,
        "texto_alternativo": "Logo",
    }


def TestDiccionarioDelLogoRemoto():
    """El logo remoto se describe con su URL."""
    _, logo = _Obtener(_Marca("https://www.ejemplo.com/logo.svg"))

    assert logo.ComoDiccionario() == {
        "disponible": True,
        "origen": "remoto",
        "url": "https://www.ejemplo.com/logo.svg",
        "texto_alternativo": "Logo",
    }
