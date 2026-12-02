"""Pruebas unitarias de la resolución del tema (tarea 4.3).

Change `fronted-mejorado-base`, capability `ui-branding`, requisitos
«Derivación de los roles de color ausentes», «Contraste legible garantizado»
y «Tipografía como lista con roles».

`ResolutorMarcaVisual` es lógica pura: a partir de la marca validada produce
el tema completo (los nueve roles de color con sus estados de interacción y
los tres roles tipográficos con sus respaldos) de forma determinista y con el
contraste mínimo de WCAG 2.x garantizado.
"""

import pytest

from control_accesos.marca import AvisoContrasteAjustado, ConfiguracionMarca
from control_accesos.marca.resolucion import (
    CONTRASTE_MINIMO_ELEMENTOS_GRANDES,
    CONTRASTE_MINIMO_TEXTO,
    LuminanciaRelativa,
    RelacionContraste,
    ResolutorMarcaVisual,
)

ROLES_COLOR = (
    "primario",
    "secundario",
    "acento",
    "fondo",
    "superficie",
    "texto",
    "exito",
    "advertencia",
    "error",
)
ROLES_TIPOGRAFIA = ("cuerpo", "titulos", "monoespaciada")
ESTADOS = ("base", "sobre", "activo", "sobre_activo", "enfocado", "deshabilitado",
           "sobre_deshabilitado")

# Primarios de prueba: oscuros, claros, saturados, grises y extremos.
PRIMARIOS_DE_PRUEBA = (
    "#1F5F8B",
    "#000000",
    "#FFFFFF",
    "#FFFF00",
    "#00FF00",
    "#0000FF",
    "#777777",
    "#767676",
    "#1A73E8",
    "#F4B400",
    "#5C2D91",
    "#00A4EF",
)


class RegistradorErroresFalso:
    """Registrador de la bitácora de errores que guarda lo que recibe."""

    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, modulo, usuario=None, contexto="", marca_tiempo=None):
        self.registros.append((excepcion, modulo, contexto))


def _Marca(paleta, tipografia=None):
    """Construye una marca validada con la paleta y tipografía indicadas."""
    return ConfiguracionMarca.DesdeDiccionario(
        {
            "nombre_aplicacion": "SecurityManager",
            "paleta_colores": [{"rol": rol, "color": color} for rol, color in paleta.items()],
            "tipografia": tipografia or [{"rol": "cuerpo", "familia": "Inter"}],
        }
    )


def _Resolver(paleta, tipografia=None, registrador=None):
    return ResolutorMarcaVisual(registrador_errores=registrador).Resolver(
        _Marca(paleta, tipografia)
    )


# --------------------------------------------------------------------------
# Fórmulas de WCAG
# --------------------------------------------------------------------------


def TestLuminanciaDeLosExtremos():
    """El blanco tiene luminancia 1 y el negro 0."""
    assert LuminanciaRelativa("#FFFFFF") == pytest.approx(1.0)
    assert LuminanciaRelativa("#000000") == pytest.approx(0.0)


def TestContrasteBlancoNegroEsVeintiunoAUno():
    """La relación de contraste máxima es 21:1 y es simétrica."""
    assert RelacionContraste("#FFFFFF", "#000000") == pytest.approx(21.0)
    assert RelacionContraste("#000000", "#FFFFFF") == pytest.approx(21.0)


def TestContrasteDeReferencia():
    """Valor de referencia conocido: #767676 sobre blanco es 4,54:1."""
    assert RelacionContraste("#767676", "#FFFFFF") == pytest.approx(4.54, abs=0.01)


def TestUmbralesDeWcag():
    """Los mínimos son 4,5:1 para texto y 3:1 para texto grande e iconos."""
    assert CONTRASTE_MINIMO_TEXTO == 4.5
    assert CONTRASTE_MINIMO_ELEMENTOS_GRANDES == 3.0


# --------------------------------------------------------------------------
# Completitud y determinismo
# --------------------------------------------------------------------------


def TestTemaContieneTodosLosRolesYEstados():
    """Con solo el primario, el tema trae los nueve roles con todos sus estados."""
    tema = _Resolver({"primario": "#1F5F8B"})

    assert set(tema.colores) == set(ROLES_COLOR)
    for rol in ROLES_COLOR:
        for estado in ESTADOS:
            valor = getattr(tema.colores[rol], estado)
            assert isinstance(valor, str) and valor.startswith("#") and len(valor) == 7


def TestRolesDeclaradosSeConservan():
    """Los colores declarados con contraste suficiente se usan tal cual."""
    tema = _Resolver({"primario": "#1F5F8B", "secundario": "#0B3C5D", "fondo": "#FFFFFF"})

    assert tema.colores["primario"].base == "#1F5F8B"
    assert tema.colores["secundario"].base == "#0B3C5D"
    assert tema.colores["fondo"].base == "#FFFFFF"
    assert tema.ajustes == ()


def TestDerivacionDeterminista():
    """La misma paleta produce exactamente el mismo tema en dos resoluciones."""
    paleta = {"primario": "#1F5F8B", "fondo": "#FAFAFA"}

    assert _Resolver(paleta) == _Resolver(paleta)
    assert _Resolver(paleta).ComoDiccionario() == _Resolver(paleta).ComoDiccionario()


def TestOrdenDeLaPaletaNoAlteraElTema():
    """La misma paleta declarada en otro orden produce el mismo tema."""
    paleta = {"primario": "#1F5F8B", "texto": "#1F1F1F", "fondo": "#FFFFFF"}
    invertida = dict(reversed(list(paleta.items())))

    assert _Resolver(paleta) == _Resolver(invertida)


def TestDerivadosDependenDelPrimario():
    """Cambiar el primario cambia los roles derivados de él."""
    acero = _Resolver({"primario": "#1F5F8B"})
    azul = _Resolver({"primario": "#1A73E8"})

    assert acero.colores["secundario"].base != azul.colores["secundario"].base
    assert acero.colores["acento"].base != azul.colores["acento"].base


# --------------------------------------------------------------------------
# Estados de interacción
# --------------------------------------------------------------------------


@pytest.mark.parametrize("primario", PRIMARIOS_DE_PRUEBA)
def TestEstadoActivoDistinguible(primario):
    """El estado activo de cada rol es una variante distinta de su base."""
    tema = _Resolver({"primario": primario})

    for rol in ROLES_COLOR:
        estados = tema.colores[rol]
        assert estados.activo != estados.base
        assert estados.deshabilitado != estados.base


# --------------------------------------------------------------------------
# Contraste garantizado
# --------------------------------------------------------------------------


@pytest.mark.parametrize("primario", PRIMARIOS_DE_PRUEBA)
def TestTextoSobreCadaColorAlcanzaElMinimo(primario):
    """El texto sobre cada color, en reposo y activo, alcanza 4,5:1."""
    tema = _Resolver({"primario": primario})

    for rol in ROLES_COLOR:
        estados = tema.colores[rol]
        assert RelacionContraste(estados.sobre, estados.base) >= CONTRASTE_MINIMO_TEXTO
        assert RelacionContraste(estados.sobre_activo, estados.activo) >= CONTRASTE_MINIMO_TEXTO


@pytest.mark.parametrize("primario", PRIMARIOS_DE_PRUEBA)
def TestTextoSobreFondoYSuperficie(primario):
    """El color de texto alcanza 4,5:1 sobre el fondo y sobre la superficie."""
    tema = _Resolver({"primario": primario})
    texto = tema.colores["texto"].base

    assert RelacionContraste(texto, tema.colores["fondo"].base) >= CONTRASTE_MINIMO_TEXTO
    assert RelacionContraste(texto, tema.colores["superficie"].base) >= CONTRASTE_MINIMO_TEXTO


@pytest.mark.parametrize("primario", PRIMARIOS_DE_PRUEBA)
def TestColoresSemanticosDerivadosLegiblesSobreElFondo(primario):
    """Éxito, advertencia y error derivados se leen como texto sobre el fondo."""
    tema = _Resolver({"primario": primario})
    fondo = tema.colores["fondo"].base

    for rol in ("exito", "advertencia", "error"):
        assert RelacionContraste(tema.colores[rol].base, fondo) >= CONTRASTE_MINIMO_TEXTO


@pytest.mark.parametrize("primario", PRIMARIOS_DE_PRUEBA)
def TestAnilloDeFocoVisibleSobreElFondo(primario):
    """El anillo de foco de cada rol se distingue del fondo al menos 3:1."""
    tema = _Resolver({"primario": primario})
    fondo = tema.colores["fondo"].base

    for rol in ROLES_COLOR:
        if rol == "fondo":
            continue
        assert RelacionContraste(tema.colores[rol].enfocado, fondo) >= (
            CONTRASTE_MINIMO_ELEMENTOS_GRANDES
        )


def TestPrimarioOscuroLlevaTextoClaro():
    """Sobre un primario oscuro el texto es claro."""
    tema = _Resolver({"primario": "#0B1F3A"})

    assert LuminanciaRelativa(tema.colores["primario"].sobre) > 0.5


def TestPrimarioClaroLlevaTextoOscuro():
    """Sobre un primario claro el texto es oscuro."""
    tema = _Resolver({"primario": "#FFE066"})

    assert LuminanciaRelativa(tema.colores["primario"].sobre) < 0.5


def TestTextoYFondoSinContrasteSeAjustanYSeRegistran():
    """Un texto declarado sin contraste suficiente se ajusta y deja constancia."""
    registrador = RegistradorErroresFalso()

    tema = _Resolver(
        {"primario": "#1F5F8B", "texto": "#BBBBBB", "fondo": "#FFFFFF"},
        registrador=registrador,
    )

    texto = tema.colores["texto"].base
    assert texto != "#BBBBBB"
    assert RelacionContraste(texto, "#FFFFFF") >= CONTRASTE_MINIMO_TEXTO
    assert len(tema.ajustes) == 1 and "texto" in tema.ajustes[0]
    assert len(registrador.registros) == 1
    excepcion, modulo, contexto = registrador.registros[0]
    assert isinstance(excepcion, AvisoContrasteAjustado)
    assert "#BBBBBB" in str(excepcion)


def TestTextoClaroSobreFondoOscuro():
    """Con un fondo oscuro declarado, el texto derivado es claro."""
    tema = _Resolver({"primario": "#1F5F8B", "fondo": "#121212"})

    assert LuminanciaRelativa(tema.colores["texto"].base) > 0.5
    assert RelacionContraste(tema.colores["texto"].base, "#121212") >= CONTRASTE_MINIMO_TEXTO


def TestSinRegistradorNoFalla():
    """Sin registrador de errores el ajuste igualmente queda en el tema."""
    tema = _Resolver({"primario": "#1F5F8B", "texto": "#EEEEEE", "fondo": "#FFFFFF"})

    assert len(tema.ajustes) == 1


# --------------------------------------------------------------------------
# Tipografía
# --------------------------------------------------------------------------


def TestRolesTipograficosAusentesHeredanElCuerpo():
    """Con solo `cuerpo`, títulos y monoespaciada usan esa familia."""
    tema = _Resolver({"primario": "#1F5F8B"})

    assert set(tema.tipografia) == set(ROLES_TIPOGRAFIA)
    for rol in ROLES_TIPOGRAFIA:
        assert tema.tipografia[rol].familia == "Inter"


def TestTitulosConFamiliaPropia():
    """Los títulos usan su familia declarada y el resto la del cuerpo."""
    tema = _Resolver(
        {"primario": "#1F5F8B"},
        tipografia=[
            {"rol": "cuerpo", "familia": "Inter"},
            {"rol": "titulos", "familia": "Merriweather"},
        ],
    )

    assert tema.tipografia["titulos"].familia == "Merriweather"
    assert tema.tipografia["cuerpo"].familia == "Inter"


def TestPilaTipograficaConRespaldoGenerico():
    """Cada familia se aplica con familias genéricas de respaldo."""
    tema = _Resolver({"primario": "#1F5F8B"})

    assert tema.tipografia["cuerpo"].pila.startswith('"Inter"')
    assert tema.tipografia["cuerpo"].pila.endswith("sans-serif")
    assert tema.tipografia["monoespaciada"].pila.endswith("monospace")


def TestComoDiccionarioEsSerializable():
    """El tema se expone como diccionario apto para JSON."""
    import json

    tema = _Resolver({"primario": "#1F5F8B"})
    datos = tema.ComoDiccionario()

    assert json.loads(json.dumps(datos)) == datos
    assert datos["nombre_aplicacion"] == "SecurityManager"
    assert datos["colores"]["primario"]["base"] == "#1F5F8B"
    assert datos["tipografia"]["cuerpo"]["familia"] == "Inter"


def TestTemaIncluyeLaDescripcionDeLaAplicacion():
    """El tema expone la descripción de la aplicación para el menú principal."""
    marca = ConfiguracionMarca.DesdeDiccionario(
        {
            "nombre_aplicacion": "SecurityManager",
            "descripcion_aplicacion": "Centraliza los accesos.",
            "paleta_colores": [{"rol": "primario", "color": "#1F5F8B"}],
            "tipografia": [{"rol": "cuerpo", "familia": "Inter"}],
        }
    )

    datos = ResolutorMarcaVisual().Resolver(marca).ComoDiccionario()

    assert datos["descripcion_aplicacion"] == "Centraliza los accesos."


def TestEstadoActivoDeUnPrimarioMedioOscureceYConservaElTexto():
    """En un primario de luminancia media, el estado activo oscurece y el texto no cambia."""
    tema = _Resolver({"primario": "#1F5F8B"})
    primario = tema.colores["primario"]

    assert LuminanciaRelativa(primario.activo) < LuminanciaRelativa(primario.base)
    assert primario.sobre_activo == primario.sobre


def TestEstadoActivoDeUnColorMuyOscuroAclara():
    """En un color muy oscuro, el estado activo aclara para distinguirse."""
    tema = _Resolver({"primario": "#000000"})

    assert LuminanciaRelativa(tema.colores["primario"].activo) > LuminanciaRelativa("#000000")
