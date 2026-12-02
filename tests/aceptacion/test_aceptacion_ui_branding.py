"""Prueba de aceptación de `ui-branding` (change `fronted-mejorado-base`, tarea 10.1).

Cada test está trazable 1:1 a un `Scenario` del delta
`openspec/changes/fronted-mejorado-base/specs/ui-branding/spec.md` (el nombre
del escenario va en el docstring).

«Cambiar el archivo de propiedades y reiniciar» se reproduce escribiendo una
copia temporal de `config/app_properties.json` con la marca del escenario y
construyendo la App a partir de ella; el tema se observa por la operación de
marca del API, que es lo que la interfaz aplica como variables de estilo. Lo
que solo se ve en la pantalla (variables aplicadas, logo en el encabezado,
respaldo tipográfico, hojas de estilo sin literales) se acepta con las pruebas
del frontend que lo cubren (ver `_soporte_frontend`). Sin red.
"""

import base64
import copy
import io
import json
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "tests" / "aceptacion") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "aceptacion"))

from _soporte_frontend import ExigirNavegador, ExigirVitest, ExigirVitestTerminadasEn  # noqa: E402
from control_accesos.api import CrearAplicacion  # noqa: E402
from control_accesos.api.simulados import FabricaIdentidadSimulada  # noqa: E402
from control_accesos.configuracion import ConfiguracionApp  # noqa: E402
from control_accesos.marca import ErrorConfiguracionMarca  # noqa: E402
from control_accesos.marca.resolucion import (  # noqa: E402
    CONTRASTE_MINIMO_TEXTO,
    LuminanciaRelativa,
    RelacionContraste,
)
from control_accesos.marca.servicio import CrearServicioMarca  # noqa: E402

PROPIEDADES = RAIZ / "config" / "app_properties.json"
ROLES_COLOR = ("primario", "secundario", "acento", "fondo", "superficie", "texto", "exito", "advertencia", "error")
CONTENIDO_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
CONTENIDO_GIF = b"GIF89a" + b"\x00" * 32
RUTA_VOLUMEN = "/Volumes/control/marca/archivos/logo.png"
UBICACION_ABFSS = "abfss://marca@cuenta.dfs.core.windows.net/logo.png"
# Token ficticio con la forma de uno de Databricks. Se arma al ejecutar para que el
# archivo no contenga ninguna cadena con forma de secreto (escáneres de secretos).
SECRETO = "dapi" + "0123456789abcdef" * 2
TOKEN = "token-de-prueba"


class RegistradorErrores:
    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, modulo=None, usuario=None, contexto="", marca_tiempo=None):
        self.registros.append((excepcion, modulo, contexto))

    def Texto(self):
        return repr(self.registros)


class _Archivos:
    def __init__(self, contenido=None, error=None):
        self._contenido, self._error = contenido, error

    def download(self, ruta):
        if self._error is not None:
            raise self._error
        respuesta = type("Respuesta", (), {})()
        respuesta.contents = io.BytesIO(self._contenido)
        return respuesta


class ClienteApp:
    """Cliente con la identidad de la App: solo el servicio de archivos."""

    def __init__(self, contenido=None, error=None):
        self.files = _Archivos(contenido, error)


class SesionSqlApp:
    """Sesión SQL con la identidad de la App que devuelve el binario en base64."""

    def __init__(self, contenido):
        self._contenido = contenido

    def sql(self, sentencia):
        return [[base64.b64encode(self._contenido).decode("ascii")]]


def _MarcaDistribuida():
    return json.loads(PROPIEDADES.read_text(encoding="utf-8"))["marca_visual"]


def _Marca(paleta=None, tipografia=None, logo="sin_cambio"):
    """Marca del archivo distribuido con las listas o el logo sustituidos."""
    marca = copy.deepcopy(_MarcaDistribuida())
    if paleta is not None:
        marca["paleta_colores"] = paleta
    if tipografia is not None:
        marca["tipografia"] = tipografia
    if logo is None:
        marca.pop("logo", None)
    elif logo != "sin_cambio":
        marca["logo"] = logo
    return marca


class AppReiniciada:
    """App construida desde un archivo de propiedades con la marca dada."""

    def __init__(self, directorio, marca, cliente_app=None, sesion_sql_app=None):
        propiedades = json.loads(PROPIEDADES.read_text(encoding="utf-8"))
        propiedades["marca_visual"] = marca
        ruta = Path(directorio) / f"app_properties_{id(marca)}.json"
        ruta.write_text(json.dumps(propiedades, ensure_ascii=False), encoding="utf-8")
        self.configuracion = ConfiguracionApp.Cargar(ruta)
        self.registrador = RegistradorErrores()
        servicio = CrearServicioMarca(
            self.configuracion, cliente_app=cliente_app, sesion_sql_app=sesion_sql_app,
            registrador_errores=self.registrador,
        )
        aplicacion = CrearAplicacion(
            self.configuracion,
            servicio_marca=servicio,
            fabrica_servicio_identidad=FabricaIdentidadSimulada(configuracion=self.configuracion),
        )
        self._cliente = TestClient(aplicacion)
        self._encabezados = {self.configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): TOKEN}

    def _Ruta(self, nombre):
        rutas = self.configuracion.ObtenerAtributo("api")
        return f"{rutas['prefijo']}{rutas[nombre]}"

    def Tema(self):
        respuesta = self._cliente.get(self._Ruta("ruta_marca"), headers=self._encabezados)
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()

    def Logo(self):
        return self._cliente.get(self._Ruta("ruta_logo"), headers=self._encabezados)


def _Legible(color):
    """El texto sobre el color y sobre cada estado alcanza el mínimo."""
    assert RelacionContraste(color["base"], color["sobre"]) >= CONTRASTE_MINIMO_TEXTO, color
    assert RelacionContraste(color["activo"], color["sobre_activo"]) >= CONTRASTE_MINIMO_TEXTO, color


def _ErrorDeMarca(tmp_path, marca):
    with pytest.raises(ErrorConfiguracionMarca) as error:
        AppReiniciada(tmp_path, marca)
    return str(error.value)


# ===================================================================== #
# Marca visual resuelta desde el archivo de propiedades
# ===================================================================== #


def TestEscenarioCambioDelColorPrimario(tmp_path):
    """Scenario: Cambio del color primario."""
    antes = AppReiniciada(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#1F5F8B"}])).Tema()
    despues = AppReiniciada(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#0057B8"}])).Tema()

    assert antes["colores"]["primario"]["base"] == "#1F5F8B"
    assert despues["colores"]["primario"]["base"] == "#0057B8"
    assert despues["colores"]["primario"]["activo"] != antes["colores"]["primario"]["activo"]
    # La interfaz aplica el tema como variables; las hojas de estilo no tienen colores propios.
    ExigirVitest("define una variable por cada rol de color y estado")
    ExigirVitestTerminadasEn("no contiene colores literales")
    ExigirNavegador("aplica el color primario del archivo de propiedades")


def TestEscenarioCambioDeLaTipografiaDeCuerpo(tmp_path):
    """Scenario: Cambio de la tipografía de cuerpo."""
    tema = AppReiniciada(tmp_path, _Marca(tipografia=[{"rol": "cuerpo", "familia": "Roboto"}])).Tema()

    assert tema["tipografia"]["cuerpo"]["familia"] == "Roboto"
    assert tema["tipografia"]["cuerpo"]["pila"].startswith('"Roboto"') or tema["tipografia"]["cuerpo"][
        "pila"
    ].startswith("Roboto")
    ExigirVitest("define la pila tipográfica de cada rol, con su respaldo genérico")
    ExigirVitestTerminadasEn("solo declara familias tipográficas con variables del tema")
    ExigirNavegador("las variables tipográficas incluyen el respaldo genérico")


def TestEscenarioCambioDelLogo(tmp_path):
    """Scenario: Cambio del logo."""
    nuevo = {"referencia": "https://www.ejemplo.com/otro-logo.svg", "texto_alternativo": "Otro logo",
             "tamano_maximo_bytes": 1048576}

    tema = AppReiniciada(tmp_path, _Marca(logo=nuevo)).Tema()

    assert tema["logo"]["disponible"] is True
    assert tema["logo"]["url"] == nuevo["referencia"]
    assert tema["logo"]["texto_alternativo"] == "Otro logo"
    # El mismo logo del tema se presenta en el encabezado y en el menú principal.
    app = (RAIZ / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
    assert app.count("logo={tema.data?.logo}") == 2
    ExigirVitest("muestra el logo remoto con su texto alternativo")
    ExigirNavegador("el encabezado muestra el logo o, en su defecto, el nombre de la aplicación")


# ===================================================================== #
# Paleta de colores como lista con roles
# ===================================================================== #


def TestEscenarioPaletaDeUnSoloElemento(tmp_path):
    """Scenario: Paleta de un solo elemento."""
    tema = AppReiniciada(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#1F5F8B"}])).Tema()

    assert set(tema["colores"]) == set(ROLES_COLOR)
    for rol in ROLES_COLOR:
        _Legible(tema["colores"][rol])


def TestEscenarioPaletaDeVariosElementos(tmp_path):
    """Scenario: Paleta de varios elementos."""
    paleta = [
        {"rol": "primario", "color": "#1F5F8B"},
        {"rol": "secundario", "color": "#5A2D82"},
        {"rol": "fondo", "color": "#FAFAFA"},
    ]

    tema = AppReiniciada(tmp_path, _Marca(paleta=paleta)).Tema()

    for elemento in paleta:
        assert tema["colores"][elemento["rol"]]["base"] == elemento["color"]
    assert set(tema["colores"]) == set(ROLES_COLOR)


def TestEscenarioOrdenDistintoDeLosElementos(tmp_path):
    """Scenario: Orden distinto de los elementos."""
    paleta = [
        {"rol": "primario", "color": "#1F5F8B"},
        {"rol": "texto", "color": "#1F1F1F"},
        {"rol": "fondo", "color": "#FFFFFF"},
    ]

    directo = AppReiniciada(tmp_path, _Marca(paleta=paleta)).Tema()
    invertido = AppReiniciada(tmp_path, _Marca(paleta=list(reversed(paleta)))).Tema()

    assert directo == invertido


# ===================================================================== #
# Derivación de los roles de color ausentes
# ===================================================================== #


def TestEscenarioDerivacionDeterminista(tmp_path):
    """Scenario: Derivación determinista."""
    marca = _Marca(paleta=[{"rol": "primario", "color": "#0057B8"}])

    primera = AppReiniciada(tmp_path, marca).Tema()
    segunda = AppReiniciada(tmp_path, copy.deepcopy(marca)).Tema()

    assert primera == segunda


def TestEscenarioEstadoActivoDeUnaAccionPrincipal(tmp_path):
    """Scenario: Estado activo de una acción principal."""
    primario = AppReiniciada(tmp_path, _Marca()).Tema()["colores"]["primario"]

    assert primario["activo"] != primario["base"]
    assert RelacionContraste(primario["activo"], primario["sobre_activo"]) >= CONTRASTE_MINIMO_TEXTO
    estilos = (RAIZ / "frontend" / "src" / "estilos" / "base.css").read_text(encoding="utf-8")
    assert "var(--color-primario-activo)" in estilos, "El cursor encima usa la variante activa."
    ExigirVitest("define una variable por cada rol de color y estado")


# ===================================================================== #
# Contraste legible garantizado
# ===================================================================== #


def TestEscenarioPrimarioOscuro(tmp_path):
    """Scenario: Primario oscuro."""
    primario = AppReiniciada(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#1A237E"}])).Tema()[
        "colores"
    ]["primario"]

    assert LuminanciaRelativa(primario["sobre"]) > 0.5, "El texto sobre un primario oscuro es claro."
    _Legible(primario)


def TestEscenarioPrimarioClaro(tmp_path):
    """Scenario: Primario claro."""
    primario = AppReiniciada(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#FFEB3B"}])).Tema()[
        "colores"
    ]["primario"]

    assert LuminanciaRelativa(primario["sobre"]) < 0.2, "El texto sobre un primario claro es oscuro."
    _Legible(primario)


def TestEscenarioTextoYFondoDeclaradosSinContrasteSuficiente(tmp_path):
    """Scenario: Texto y fondo declarados sin contraste suficiente."""
    paleta = [
        {"rol": "primario", "color": "#1F5F8B"},
        {"rol": "texto", "color": "#8A8A8A"},
        {"rol": "fondo", "color": "#9A9A9A"},
    ]
    assert RelacionContraste("#8A8A8A", "#9A9A9A") < CONTRASTE_MINIMO_TEXTO
    app = AppReiniciada(tmp_path, _Marca(paleta=paleta))

    colores = app.Tema()["colores"]

    assert RelacionContraste(colores["texto"]["base"], colores["fondo"]["base"]) >= CONTRASTE_MINIMO_TEXTO
    assert app.registrador.registros, "El ajuste queda registrado en la bitácora de errores."
    assert "texto" in app.registrador.Texto()


# ===================================================================== #
# Tipografía como lista con roles
# ===================================================================== #


def TestEscenarioTipografiaDeUnSoloElemento(tmp_path):
    """Scenario: Tipografía de un solo elemento."""
    tipografia = AppReiniciada(tmp_path, _Marca(tipografia=[{"rol": "cuerpo", "familia": "Lato"}])).Tema()[
        "tipografia"
    ]

    assert tipografia["titulos"]["familia"] == tipografia["cuerpo"]["familia"] == "Lato"


def TestEscenarioTitulosConFamiliaPropia(tmp_path):
    """Scenario: Títulos con familia propia."""
    tipografia = AppReiniciada(
        tmp_path,
        _Marca(tipografia=[{"rol": "cuerpo", "familia": "Lato"}, {"rol": "titulos", "familia": "Merriweather"}]),
    ).Tema()["tipografia"]

    assert tipografia["cuerpo"]["familia"] == "Lato"
    assert tipografia["titulos"]["familia"] == "Merriweather"
    ExigirVitest("define la pila tipográfica de cada rol, con su respaldo genérico")


def TestEscenarioFamiliaDeclaradaNoDisponible(tmp_path):
    """Scenario: Familia declarada no disponible."""
    tipografia = AppReiniciada(
        tmp_path, _Marca(tipografia=[{"rol": "cuerpo", "familia": "FamiliaQueNoExiste", "origen": "sistema"}])
    ).Tema()["tipografia"]

    for rol in ("cuerpo", "titulos"):
        assert tipografia[rol]["pila"].rstrip().endswith("sans-serif"), tipografia[rol]
    assert tipografia["monoespaciada"]["pila"].rstrip().endswith("monospace")
    ExigirNavegador("las variables tipográficas incluyen el respaldo genérico")


# ===================================================================== #
# Logo único con referencia remota o local
# ===================================================================== #


def _LogoLocal(referencia):
    return {"referencia": referencia, "texto_alternativo": "Logo", "tamano_maximo_bytes": 4096}


def TestEscenarioLogoPorUrl(tmp_path):
    """Scenario: Logo por URL."""
    remoto = {**_LogoLocal("https://www.ejemplo.com/logo.svg"), "tamano_maximo_bytes": 1048576}

    tema = AppReiniciada(tmp_path, _Marca(logo=remoto)).Tema()

    assert tema["logo"]["disponible"] is True
    assert tema["logo"]["origen"] == "remoto"
    assert tema["logo"]["url"] == "https://www.ejemplo.com/logo.svg"
    ExigirVitest("muestra el logo remoto con su texto alternativo")


def TestEscenarioLogoEnUnVolumen(tmp_path):
    """Scenario: Logo en un volumen."""
    app = AppReiniciada(tmp_path, _Marca(logo=_LogoLocal(RUTA_VOLUMEN)), cliente_app=ClienteApp(CONTENIDO_PNG))

    tema, logo = app.Tema(), app.Logo()

    assert tema["logo"]["disponible"] is True and tema["logo"]["origen"] == "aplicacion"
    assert logo.status_code == 200 and logo.content == CONTENIDO_PNG
    assert logo.headers["content-type"] == "image/png"
    assert "/Volumes" not in json.dumps(tema) and "/Volumes" not in str(logo.headers)
    ExigirVitest("pide el logo local a la operación del API")


def TestEscenarioLogoEnUnaUbicacionAbfss(tmp_path):
    """Scenario: Logo en una ubicación abfss."""
    app = AppReiniciada(
        tmp_path, _Marca(logo=_LogoLocal(UBICACION_ABFSS)), cliente_app=ClienteApp(),
        sesion_sql_app=SesionSqlApp(CONTENIDO_PNG),
    )

    tema, logo = app.Tema(), app.Logo()

    assert tema["logo"]["disponible"] is True and tema["logo"]["origen"] == "aplicacion"
    assert logo.status_code == 200 and logo.content == CONTENIDO_PNG
    assert "abfss" not in json.dumps(tema) and "abfss" not in str(logo.headers)


def TestEscenarioMasDeUnLogoDeclarado(tmp_path):
    """Scenario: Más de un logo declarado."""
    dos_logos = [_LogoLocal("https://www.ejemplo.com/a.svg"), _LogoLocal("https://www.ejemplo.com/b.svg")]

    mensaje = _ErrorDeMarca(tmp_path, _Marca(logo=dos_logos))

    assert "logo" in mensaje and "único" in mensaje, mensaje


# ===================================================================== #
# Degradación controlada ante un logo no disponible
# ===================================================================== #


def TestEscenarioLogoRemotoInaccesible(tmp_path):
    """Scenario: Logo remoto inaccesible."""
    # El servidor no descarga el logo remoto: el navegador lo carga y, si falla, presenta el nombre.
    tema = AppReiniciada(tmp_path, _Marca(logo=_LogoLocal("https://no-responde.invalid/logo.svg"))).Tema()

    assert tema["logo"]["url"] == "https://no-responde.invalid/logo.svg"
    ExigirVitest("presenta el nombre si la imagen no carga, sin imagen rota")


def TestEscenarioLogoLocalSinPermisoDeLectura(tmp_path):
    """Scenario: Logo local sin permiso de lectura."""
    denegado = PermissionError(f"PERMISSION_DENIED con Authorization: Bearer {SECRETO}")
    app = AppReiniciada(tmp_path, _Marca(logo=_LogoLocal(RUTA_VOLUMEN)), cliente_app=ClienteApp(error=denegado))

    tema, logo = app.Tema(), app.Logo()

    assert tema["logo"]["disponible"] is False
    assert tema["nombre_aplicacion"], "La interfaz presenta el nombre en lugar del logo."
    assert logo.status_code == 404 and logo.json()["codigo"] == "logo_no_disponible"
    assert app.registrador.registros, "El fallo queda registrado."
    assert SECRETO not in app.registrador.Texto() and SECRETO not in logo.text
    ExigirVitest("presenta el nombre de la aplicación cuando no hay logo")


@pytest.mark.parametrize(
    "contenido, tamano_maximo",
    [(CONTENIDO_GIF, 4096), (CONTENIDO_PNG, 16)],
    ids=["formato_no_admitido", "supera_el_tamano_maximo"],
)
def TestEscenarioRecursoQueNoEsUnaImagenAdmitida(tmp_path, contenido, tamano_maximo):
    """Scenario: Recurso que no es una imagen admitida."""
    logo = {**_LogoLocal(RUTA_VOLUMEN), "tamano_maximo_bytes": tamano_maximo}
    app = AppReiniciada(tmp_path, _Marca(logo=logo), cliente_app=ClienteApp(contenido))

    tema = app.Tema()

    assert tema["logo"]["disponible"] is False
    assert app.Logo().status_code == 404
    (registro,) = app.registrador.registros
    assert str(registro[0]), "Se registra el motivo."
    ExigirVitest("presenta el nombre de la aplicación cuando no hay logo")


# ===================================================================== #
# Validación de la configuración de marca
# ===================================================================== #


def TestEscenarioFaltaElRolPrimario(tmp_path):
    """Scenario: Falta el rol primario."""
    mensaje = _ErrorDeMarca(tmp_path, _Marca(paleta=[{"rol": "fondo", "color": "#FFFFFF"}]))

    assert "primario" in mensaje and "paleta_colores" in mensaje, mensaje


def TestEscenarioColorConFormatoInvalido(tmp_path):
    """Scenario: Color con formato inválido."""
    mensaje = _ErrorDeMarca(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "rojo"}]))

    assert "primario" in mensaje and "rojo" in mensaje, mensaje


@pytest.mark.parametrize("atributo", ["paleta_colores", "tipografia"])
def TestEscenarioRolRepetido(tmp_path, atributo):
    """Scenario: Rol repetido."""
    if atributo == "paleta_colores":
        marca = _Marca(paleta=[{"rol": "primario", "color": "#1F5F8B"}, {"rol": "primario", "color": "#000000"}])
        rol = "primario"
    else:
        marca = _Marca(tipografia=[{"rol": "cuerpo", "familia": "Inter"}, {"rol": "cuerpo", "familia": "Lato"}])
        rol = "cuerpo"

    mensaje = _ErrorDeMarca(tmp_path, marca)

    assert rol in mensaje and atributo in mensaje, mensaje


def TestEscenarioRolNoAdmitido(tmp_path):
    """Scenario: Rol no admitido."""
    mensaje = _ErrorDeMarca(
        tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#1F5F8B"}, {"rol": "dorado", "color": "#D4AF37"}])
    )

    assert "dorado" in mensaje, mensaje
    assert all(rol in mensaje for rol in ROLES_COLOR), "El mensaje indica los roles admitidos."


def TestEscenarioFaltaElRolCuerpo(tmp_path):
    """Scenario: Falta el rol cuerpo."""
    mensaje = _ErrorDeMarca(tmp_path, _Marca(tipografia=[{"rol": "titulos", "familia": "Inter"}]))

    assert "cuerpo" in mensaje and "tipografia" in mensaje, mensaje


# ===================================================================== #
# Presentación cuidada y coherente
# ===================================================================== #


def TestEscenarioCoherenciaEntrePantallas():
    """Scenario: Coherencia entre pantallas."""
    # Todas las pantallas comparten el encabezado y las variables de la hoja base.
    ExigirVitest("hay al menos una hoja de estilo que revisar")
    ExigirVitestTerminadasEn("no contiene colores literales")
    ExigirVitestTerminadasEn("solo declara familias tipográficas con variables del tema")
    ExigirNavegador(
        "el menú de hamburguesa lleva a la función y vuelve al inicio",
        "el contenido queda centrado con márgenes simétricos en escritorio",
    )


def TestEscenarioElementosDecorativosConOtraPaleta(tmp_path):
    """Scenario: Elementos decorativos con otra paleta."""
    acero = AppReiniciada(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#1F5F8B"}])).Tema()["colores"]
    verde = AppReiniciada(tmp_path, _Marca(paleta=[{"rol": "primario", "color": "#00703C"}])).Tema()["colores"]

    # Los roles derivados del primario (decoración, acentos, foco) adoptan la nueva paleta.
    for rol in ("secundario", "acento"):
        assert acero[rol]["base"] != verde[rol]["base"], rol
    assert acero["primario"]["enfocado"] != verde["primario"]["enfocado"]
    for rol in ROLES_COLOR:
        _Legible(verde[rol])
    ExigirVitestTerminadasEn("no contiene colores literales")


def TestEscenarioEncabezadoLegibleAlDesplazar():
    """Scenario: Encabezado legible al desplazar."""
    estilos = (RAIZ / "frontend" / "src" / "componentes" / "Encabezado.module.css").read_text(encoding="utf-8")

    sin_comentarios = re.sub(r"/\*.*?\*/", "", estilos, flags=re.S)
    assert not re.search(r"backdrop-filter\s*:|\btransparent\b", sin_comentarios)
    ExigirNavegador("el encabezado es opaco y no transparenta el contenido al desplazar")
