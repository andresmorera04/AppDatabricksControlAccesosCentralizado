"""Pruebas funcionales de las operaciones de marca y de logo (tarea 4.7).

Change `fronted-mejorado-base`, capabilities `ui-branding` y `app-web-api`;
design.md D7 y D8.

Recorren el API por HTTP con el cliente de pruebas de FastAPI:

- la operación de marca devuelve el tema resuelto completo y la descripción
  del logo, sin la ruta de almacenamiento;
- la operación de logo sirve un logo local con su tipo y con cabeceras
  restrictivas;
- sin logo, o con logo remoto, la operación de logo responde «no disponible»
  con la estructura de error uniforme, sin fallar.

Las peticiones llevan el encabezado on-behalf-of, como las de la interfaz
real: desde la tarea 5.4 toda operación salvo la salud exige identidad, que
aquí resuelve la identidad simulada (`FabricaIdentidadSimulada`).
"""

import io

from fastapi.testclient import TestClient

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.marca import ConfiguracionMarca
from control_accesos.marca.logo import ObtenedorLogo
from control_accesos.marca.resolucion import ResolutorMarcaVisual
from control_accesos.marca.servicio import ServicioMarca

CONTENIDO_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
CONTENIDO_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
RUTA_VOLUMEN = "/Volumes/control/marca/archivos/logo.png"
ROLES_COLOR = {"primario", "secundario", "acento", "fondo", "superficie", "texto", "exito",
               "advertencia", "error"}


class ServicioArchivosFalso:
    """Servicio `files` que devuelve siempre el mismo contenido."""

    def __init__(self, contenido):
        self._contenido = contenido

    def download(self, ruta):
        respuesta = type("Respuesta", (), {})()
        respuesta.contents = io.BytesIO(self._contenido)
        return respuesta


class ClienteAppFalso:
    def __init__(self, contenido):
        self.files = ServicioArchivosFalso(contenido)


def _Configuracion():
    return ConfiguracionApp.Cargar()


def _Ruta(configuracion, nombre):
    rutas = configuracion.ObtenerAtributo("api")
    return f"{rutas['prefijo']}{rutas[nombre]}"


def _Encabezados(configuracion):
    return {configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): "token-de-prueba"}


def _Cliente(logo=None, contenido=None):
    """Cliente de pruebas con una marca de prueba y el logo indicado."""
    configuracion = _Configuracion()
    datos = {
        "nombre_aplicacion": "SecurityManager",
        "paleta_colores": [{"rol": "primario", "color": "#1F5F8B"}],
        "tipografia": [{"rol": "cuerpo", "familia": "Inter"}],
    }
    if logo is not None:
        datos["logo"] = {"referencia": logo, "texto_alternativo": "Logo", "tamano_maximo_bytes": 4096}
    marca = ConfiguracionMarca.DesdeDiccionario(datos)
    servicio = ServicioMarca(
        marca=marca,
        resolutor=ResolutorMarcaVisual(),
        obtenedor_logo=ObtenedorLogo(
            marca, cliente_app=ClienteAppFalso(contenido) if contenido else None
        ),
    )
    aplicacion = CrearAplicacion(
        configuracion,
        servicio_marca=servicio,
        fabrica_servicio_identidad=FabricaIdentidadSimulada(configuracion=configuracion),
    )
    return configuracion, TestClient(aplicacion)


def TestMarcaDevuelveElTemaResueltoCompleto():
    """La marca trae los nueve roles con estados y los tres roles tipográficos."""
    configuracion, cliente = _Cliente()

    respuesta = cliente.get(_Ruta(configuracion, "ruta_marca"), headers=_Encabezados(configuracion))

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["nombre_aplicacion"] == "SecurityManager"
    assert set(datos["colores"]) == ROLES_COLOR
    assert datos["colores"]["primario"]["base"] == "#1F5F8B"
    assert {"base", "sobre", "activo", "enfocado", "deshabilitado"} <= set(datos["colores"]["primario"])
    assert set(datos["tipografia"]) == {"cuerpo", "titulos", "monoespaciada"}


def TestMarcaConLogoRemotoDevuelveSuUrl():
    """Con logo https, la marca describe el logo con su URL."""
    configuracion, cliente = _Cliente(logo="https://www.ejemplo.com/logo.svg")

    datos = cliente.get(_Ruta(configuracion, "ruta_marca"), headers=_Encabezados(configuracion)).json()

    assert datos["logo"] == {
        "disponible": True,
        "origen": "remoto",
        "url": "https://www.ejemplo.com/logo.svg",
        "texto_alternativo": "Logo",
    }


def TestLogoLocalServidoSinRevelarLaRuta():
    """Un logo de Volumes se sirve por el API y su ruta no aparece en la marca."""
    configuracion, cliente = _Cliente(logo=RUTA_VOLUMEN, contenido=CONTENIDO_PNG)
    encabezados = _Encabezados(configuracion)

    marca = cliente.get(_Ruta(configuracion, "ruta_marca"), headers=encabezados)
    logo = cliente.get(_Ruta(configuracion, "ruta_logo"), headers=encabezados)

    assert marca.json()["logo"]["origen"] == "aplicacion"
    assert RUTA_VOLUMEN not in marca.text and "/Volumes" not in marca.text
    assert logo.status_code == 200
    assert logo.content == CONTENIDO_PNG
    assert logo.headers["content-type"] == "image/png"
    assert RUTA_VOLUMEN not in str(dict(logo.headers))


def TestLogoLocalConCabecerasRestrictivas():
    """El logo se sirve con política de contenido restrictiva y sin adivinar el tipo."""
    configuracion, cliente = _Cliente(logo=RUTA_VOLUMEN, contenido=CONTENIDO_SVG)

    logo = cliente.get(_Ruta(configuracion, "ruta_logo"), headers=_Encabezados(configuracion))

    assert logo.headers["content-type"] == "image/svg+xml"
    assert logo.headers["x-content-type-options"] == "nosniff"
    politica = logo.headers["content-security-policy"]
    assert "default-src 'none'" in politica and "sandbox" in politica
    assert "script-src" not in politica
    assert "max-age=" in logo.headers["cache-control"]


def TestSinLogoLaMarcaNoFallaYElLogoNoEstaDisponible():
    """Sin logo configurado la marca responde y el logo indica no disponible."""
    configuracion, cliente = _Cliente()
    encabezados = _Encabezados(configuracion)

    marca = cliente.get(_Ruta(configuracion, "ruta_marca"), headers=encabezados)
    logo = cliente.get(_Ruta(configuracion, "ruta_logo"), headers=encabezados)

    assert marca.status_code == 200
    assert marca.json()["logo"]["disponible"] is False
    assert marca.json()["logo"]["texto_alternativo"] == "SecurityManager"
    assert logo.status_code == 404
    assert logo.json()["codigo"] == "logo_no_disponible"
    assert logo.json()["mensaje"]


def TestLogoRemotoNoSeSirvePorLaAplicacion():
    """Con logo https, la operación de logo no lo sirve: lo carga el navegador."""
    configuracion, cliente = _Cliente(logo="https://www.ejemplo.com/logo.svg")

    logo = cliente.get(_Ruta(configuracion, "ruta_logo"), headers=_Encabezados(configuracion))

    assert logo.status_code == 404
    assert logo.json()["codigo"] == "logo_no_disponible"


def TestMarcaDelArchivoDistribuido():
    """Sin servicio inyectado, la App usa la marca del archivo de propiedades."""
    configuracion = _Configuracion()
    cliente = TestClient(
        CrearAplicacion(
            configuracion, fabrica_servicio_identidad=FabricaIdentidadSimulada(configuracion=configuracion)
        )
    )

    datos = cliente.get(_Ruta(configuracion, "ruta_marca"), headers=_Encabezados(configuracion)).json()

    marca = configuracion.ObtenerAtributo("marca_visual")
    primario = next(e["color"] for e in marca["paleta_colores"] if e["rol"] == "primario")
    assert datos["colores"]["primario"]["base"] == primario
    assert datos["logo"]["texto_alternativo"] == marca["logo"]["texto_alternativo"]
    if marca["logo"]["referencia"].startswith("https://"):
        assert datos["logo"]["origen"] == "remoto"
    else:
        # Logo local sin cliente de la App en la prueba: degrada sin fallar la marca.
        assert datos["logo"]["disponible"] is False
