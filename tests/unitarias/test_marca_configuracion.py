"""Pruebas unitarias de la validación de la marca visual (tareas 4.1 y 4.6).

Change `fronted-mejorado-base`, capability `ui-branding`, requisito
«Validación de la configuración de marca» y «Logo único con referencia remota
o local».

La marca visual se declara en el atributo `marca_visual` de
`config/app_properties.json`. Su validación es estricta y sin valores
parciales: ante cualquier dato inválido se reporta un error explícito que
identifica el atributo y el motivo, y no se construye configuración alguna.
"""

import copy

import pytest

from control_accesos.configuracion import ConfiguracionApp
from control_accesos.configuracion.errores import ErrorConfiguracion
from control_accesos.marca import ConfiguracionMarca, ErrorConfiguracionMarca


# Marca mínima válida: solo los roles obligatorios (primario y cuerpo).
MARCA_MINIMA = {
    "nombre_aplicacion": "SecurityManager",
    "paleta_colores": [{"rol": "primario", "color": "#1F5F8B"}],
    "tipografia": [{"rol": "cuerpo", "familia": "Inter"}],
}

# Marca completa válida: varios roles y un logo remoto.
MARCA_COMPLETA = {
    "nombre_aplicacion": "SecurityManager",
    "paleta_colores": [
        {"rol": "primario", "color": "#1F5F8B"},
        {"rol": "texto", "color": "#1F1F1F"},
        {"rol": "fondo", "color": "#FFFFFF"},
        {"rol": "superficie", "color": "#F5F5F5"},
    ],
    "tipografia": [
        {"rol": "cuerpo", "familia": "Inter", "origen": "empaquetada"},
        {"rol": "titulos", "familia": "Inter", "origen": "empaquetada"},
    ],
    "logo": {
        "referencia": "https://www.ejemplo.com/logo.svg",
        "texto_alternativo": "Logo",
        "tamano_maximo_bytes": 1048576,
    },
}


def _Marca(base=MARCA_COMPLETA, **cambios):
    """Copia profunda de una marca de base con los atributos indicados cambiados."""
    marca = copy.deepcopy(base)
    marca.update(copy.deepcopy(cambios))
    return marca


def _MensajeDeError(datos):
    """Valida datos inválidos y devuelve el error de marca producido."""
    with pytest.raises(ErrorConfiguracionMarca) as informacion:
        ConfiguracionMarca.DesdeDiccionario(datos)
    return informacion.value


# --------------------------------------------------------------------------
# Casos válidos
# --------------------------------------------------------------------------


def TestMarcaMinimaValida():
    """Una paleta de un solo elemento y una tipografía de un solo elemento son válidas."""
    marca = ConfiguracionMarca.DesdeDiccionario(MARCA_MINIMA)

    assert marca.nombre_aplicacion == "SecurityManager"
    assert marca.ColorDeclarado("primario") == "#1F5F8B"
    assert marca.FamiliaDeclarada("cuerpo") == "Inter"
    assert marca.logo is None


def TestMarcaCompletaValida():
    """Una marca con varios roles y un logo remoto se lee completa."""
    marca = ConfiguracionMarca.DesdeDiccionario(MARCA_COMPLETA)

    assert marca.ColorDeclarado("fondo") == "#FFFFFF"
    assert marca.ColorDeclarado("secundario") is None
    assert marca.FamiliaDeclarada("titulos") == "Inter"
    assert marca.logo.referencia == "https://www.ejemplo.com/logo.svg"
    assert marca.logo.tipo == "remoto"
    assert marca.logo.texto_alternativo == "Logo"
    assert marca.logo.tamano_maximo_bytes == 1048576


def TestColorHexadecimalCortoSeNormaliza():
    """Un color #RGB se normaliza a #RRGGBB en mayúsculas."""
    marca = ConfiguracionMarca.DesdeDiccionario(
        _Marca(MARCA_MINIMA, paleta_colores=[{"rol": "primario", "color": "#e02"}])
    )

    assert marca.ColorDeclarado("primario") == "#EE0022"


def TestOrdenDeLaPaletaNoAlteraLaLectura():
    """La misma paleta en otro orden produce la misma configuración."""
    invertida = _Marca(paleta_colores=list(reversed(MARCA_COMPLETA["paleta_colores"])))

    assert ConfiguracionMarca.DesdeDiccionario(invertida) == ConfiguracionMarca.DesdeDiccionario(
        MARCA_COMPLETA
    )


def TestConfiguracionMarcaEsDeSoloLectura():
    """La configuración de marca no admite cambios después de construirse."""
    marca = ConfiguracionMarca.DesdeDiccionario(MARCA_MINIMA)

    with pytest.raises(Exception):
        marca.nombre_aplicacion = "Otro"


@pytest.mark.parametrize(
    ("referencia", "tipo"),
    [
        ("https://www.ejemplo.com/logo.svg", "remoto"),
        ("/Volumes/control/marca/archivos/logo.svg", "volumen"),
        ("abfss://marca@cuenta.dfs.core.windows.net/logo.svg", "abfss"),
    ],
)
def TestTiposDeReferenciaDelLogo(referencia, tipo):
    """El logo admite URL https, ruta de Volumes y ubicación abfss."""
    marca = ConfiguracionMarca.DesdeDiccionario(
        _Marca(logo={**MARCA_COMPLETA["logo"], "referencia": referencia})
    )

    assert marca.logo.tipo == tipo


def TestTextoAlternativoPorDefectoEsElNombre():
    """Sin texto alternativo, el logo usa el nombre de la aplicación."""
    logo = {"referencia": "https://www.ejemplo.com/logo.svg", "tamano_maximo_bytes": 1024}
    marca = ConfiguracionMarca.DesdeDiccionario(_Marca(logo=logo))

    assert marca.logo.texto_alternativo == "SecurityManager"


# --------------------------------------------------------------------------
# Casos inválidos: error explícito con atributo y motivo
# --------------------------------------------------------------------------


def TestErrorDeMarcaEsUnErrorDeConfiguracion():
    """El error de marca pertenece a la jerarquía de errores de configuración."""
    assert issubclass(ErrorConfiguracionMarca, ErrorConfiguracion)


def TestFaltaElRolPrimario():
    """Sin rol primario se reporta el rol obligatorio faltante."""
    error = _MensajeDeError(_Marca(paleta_colores=[{"rol": "fondo", "color": "#FFFFFF"}]))

    assert error.atributo == "marca_visual.paleta_colores"
    assert "primario" in error.motivo


def TestFaltaElRolCuerpo():
    """Sin rol cuerpo se reporta el rol obligatorio faltante."""
    error = _MensajeDeError(_Marca(tipografia=[{"rol": "titulos", "familia": "Inter"}]))

    assert error.atributo == "marca_visual.tipografia"
    assert "cuerpo" in error.motivo


@pytest.mark.parametrize("color", ["1F5F8B", "#1F5F8", "#GGGGGG", "rojo", "", 123, None])
def TestColorNoHexadecimal(color):
    """Un color no hexadecimal identifica el rol y el valor recibido."""
    error = _MensajeDeError(_Marca(paleta_colores=[{"rol": "primario", "color": color}]))

    assert error.atributo == "marca_visual.paleta_colores"
    assert "primario" in error.motivo
    assert str(color) in error.motivo


def TestRolRepetidoEnLaPaleta():
    """Dos elementos con el mismo rol de color son un error explícito."""
    error = _MensajeDeError(
        _Marca(
            paleta_colores=[
                {"rol": "primario", "color": "#1F5F8B"},
                {"rol": "primario", "color": "#000000"},
            ]
        )
    )

    assert error.atributo == "marca_visual.paleta_colores"
    assert "repetido" in error.motivo and "primario" in error.motivo


def TestRolRepetidoEnLaTipografia():
    """Dos elementos con el mismo rol tipográfico son un error explícito."""
    error = _MensajeDeError(
        _Marca(
            tipografia=[
                {"rol": "cuerpo", "familia": "Inter"},
                {"rol": "cuerpo", "familia": "Roboto"},
            ]
        )
    )

    assert error.atributo == "marca_visual.tipografia"
    assert "repetido" in error.motivo and "cuerpo" in error.motivo


def TestRolDeColorNoAdmitido():
    """Un rol fuera de los admitidos indica el recibido y los admitidos."""
    error = _MensajeDeError(
        _Marca(
            paleta_colores=[
                {"rol": "primario", "color": "#1F5F8B"},
                {"rol": "brillo", "color": "#FFFFFF"},
            ]
        )
    )

    assert "brillo" in error.motivo
    for rol in ("primario", "secundario", "acento", "fondo", "superficie", "texto", "exito",
                "advertencia", "error"):
        assert rol in error.motivo


def TestRolTipograficoNoAdmitido():
    """Un rol tipográfico fuera de los admitidos indica el recibido y los admitidos."""
    error = _MensajeDeError(
        _Marca(tipografia=[{"rol": "cuerpo", "familia": "Inter"}, {"rol": "cita", "familia": "X"}])
    )

    assert "cita" in error.motivo
    for rol in ("cuerpo", "titulos", "monoespaciada"):
        assert rol in error.motivo


@pytest.mark.parametrize("atributo", ["paleta_colores", "tipografia"])
def TestListaVacia(atributo):
    """Una lista vacía de paleta o de tipografía es un error explícito."""
    error = _MensajeDeError(_Marca(**{atributo: []}))

    assert error.atributo == f"marca_visual.{atributo}"
    assert "vacía" in error.motivo


@pytest.mark.parametrize("atributo", ["paleta_colores", "tipografia"])
def TestListaNoEsLista(atributo):
    """Paleta y tipografía deben declararse como listas."""
    error = _MensajeDeError(_Marca(**{atributo: {"rol": "primario"}}))

    assert error.atributo == f"marca_visual.{atributo}"
    assert "lista" in error.motivo


def TestLogoDeclaradoComoLista():
    """El logo es único: declararlo como lista es un error explícito."""
    error = _MensajeDeError(
        _Marca(logo=[MARCA_COMPLETA["logo"], MARCA_COMPLETA["logo"]])
    )

    assert error.atributo == "marca_visual.logo"
    assert "único" in error.motivo


@pytest.mark.parametrize(
    "referencia",
    ["http://www.ejemplo.com/logo.svg", "ftp://servidor/logo.svg", "logo.svg", "", None],
)
def TestReferenciaDeLogoNoAdmitida(referencia):
    """Solo se admiten URL https, rutas de Volumes y ubicaciones abfss."""
    error = _MensajeDeError(_Marca(logo={**MARCA_COMPLETA["logo"], "referencia": referencia}))

    assert error.atributo == "marca_visual.logo"


@pytest.mark.parametrize("tamano", [0, -1, "grande", None, 1.5, True])
def TestTamanoMaximoDelLogoInvalido(tamano):
    """El tamaño máximo del logo debe ser un entero positivo."""
    error = _MensajeDeError(
        _Marca(logo={**MARCA_COMPLETA["logo"], "tamano_maximo_bytes": tamano})
    )

    assert error.atributo == "marca_visual.logo"
    assert "tamano_maximo_bytes" in error.motivo


@pytest.mark.parametrize("familia", ["", "   ", "Inter; color: red", "Inter}", 'Inter"', None, 7])
def TestFamiliaTipograficaInvalida(familia):
    """Una familia vacía o con caracteres que romperían el estilo es inválida."""
    error = _MensajeDeError(_Marca(tipografia=[{"rol": "cuerpo", "familia": familia}]))

    assert error.atributo == "marca_visual.tipografia"


def TestOrigenTipograficoNoAdmitido():
    """El origen de una familia solo puede ser `empaquetada` o `sistema`."""
    error = _MensajeDeError(
        _Marca(tipografia=[{"rol": "cuerpo", "familia": "Inter", "origen": "remota"}])
    )

    assert "remota" in error.motivo


@pytest.mark.parametrize("nombre", ["", "   ", None, 5])
def TestNombreDeAplicacionInvalido(nombre):
    """El nombre de la aplicación es obligatorio: es el respaldo del logo."""
    error = _MensajeDeError(_Marca(nombre_aplicacion=nombre))

    assert error.atributo == "marca_visual.nombre_aplicacion"


def TestMarcaQueNoEsObjeto():
    """`marca_visual` debe ser un objeto."""
    error = _MensajeDeError(["no", "es", "objeto"])

    assert error.atributo == "marca_visual"


def TestSinValoresParciales():
    """Con un solo dato inválido no se construye ninguna configuración parcial."""
    datos = _Marca(
        paleta_colores=[
            {"rol": "primario", "color": "#1F5F8B"},
            {"rol": "fondo", "color": "blanco"},
        ]
    )

    with pytest.raises(ErrorConfiguracionMarca):
        ConfiguracionMarca.DesdeDiccionario(datos)


# --------------------------------------------------------------------------
# Archivo distribuido (tarea 4.6)
# --------------------------------------------------------------------------


def TestArchivoDistribuidoTieneMarcaValida():
    """`config/app_properties.json` declara una marca visual válida."""
    marca = ConfiguracionMarca.DesdeConfiguracion(ConfiguracionApp.Cargar())

    assert marca.ColorDeclarado("primario") == "#1F5F8B"
    assert marca.FamiliaDeclarada("cuerpo")
    assert marca.logo is not None


# --------------------------------------------------------------------------
# Descripción de la aplicación (tarea 7.1, menú principal)
# --------------------------------------------------------------------------


def TestDescripcionDeLaAplicacionOpcional():
    """La descripción es opcional y, si se declara, se conserva."""
    sin = ConfiguracionMarca.DesdeDiccionario(MARCA_MINIMA)
    con = ConfiguracionMarca.DesdeDiccionario(
        _Marca(MARCA_MINIMA, descripcion_aplicacion="Centraliza los accesos.")
    )

    assert sin.descripcion_aplicacion is None
    assert con.descripcion_aplicacion == "Centraliza los accesos."


@pytest.mark.parametrize("descripcion", ["", "   ", 7, ["texto"]])
def TestDescripcionDeLaAplicacionInvalida(descripcion):
    """Si se declara, la descripción debe ser un texto no vacío."""
    error = _MensajeDeError(_Marca(MARCA_MINIMA, descripcion_aplicacion=descripcion))

    assert error.atributo == "marca_visual.descripcion_aplicacion"
