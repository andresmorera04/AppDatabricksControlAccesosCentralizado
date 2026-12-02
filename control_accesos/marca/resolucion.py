"""Resolución del tema de la interfaz (capability `ui-branding`, tarea 4.4).

Change `fronted-mejorado-base`, design.md D7. `ResolutorMarcaVisual` es lógica
pura y determinista: recibe la marca validada (`ConfiguracionMarca`) y produce
el tema completo que la interfaz aplica como variables de estilo:

- los nueve roles de color, cada uno con sus estados de interacción (base,
  activo, enfocado, deshabilitado) y el color de texto que va encima de cada
  estado;
- los tres roles tipográficos con su pila de familias de respaldo.

Reglas:

- **Roles ausentes:** se derivan del primario y de los extremos neutros
  (blanco y negro) con mezclas fijas, de modo que la misma paleta produce
  siempre el mismo tema y el orden de la lista no influye.
- **Contraste:** se usan la luminancia relativa y la relación de contraste de
  WCAG 2.x. El texto sobre cada color alcanza al menos 4,5:1; los anillos de
  foco, al menos 3:1 sobre el fondo. Elegir entre blanco y negro garantiza
  siempre más de 4,58:1, porque el peor caso de ese máximo es √21.
- **Ajustes:** si el `texto` declarado no alcanza 4,5:1 sobre el fondo o la
  superficie, se oscurece o aclara hasta alcanzarlo, el ajuste queda en el
  tema y se registra en la bitácora de errores.

Los colores literales de este módulo son solo los extremos neutros y los
tonos de referencia de los colores semánticos, documentados como constantes:
no son valores de marca, que salen siempre de la configuración.
"""

import colorsys
from dataclasses import dataclass

from control_accesos.marca.configuracion_marca import (
    ROLES_COLOR_ADMITIDOS,
    ROLES_TIPOGRAFIA_ADMITIDOS,
)
from control_accesos.marca.errores import AvisoContrasteAjustado

# Identificador del módulo para la bitácora de errores.
MODULO_RESOLUCION = "marca.resolucion"

# Mínimos de contraste de WCAG 2.x (criterios 1.4.3 y 1.4.11).
CONTRASTE_MINIMO_TEXTO = 4.5
CONTRASTE_MINIMO_ELEMENTOS_GRANDES = 3.0

# Extremos neutros usados en las derivaciones y como texto de respaldo.
BLANCO = "#FFFFFF"
NEGRO = "#000000"

# Luminancia en la que el contraste con el blanco y con el negro es el mismo
# (≈ 0,179): por encima, el negro contrasta más; por debajo, el blanco.
LUMINANCIA_EQUILIBRIO = 0.179

# Por debajo de esta luminancia un color se considera muy oscuro: su estado
# activo se aclara en lugar de oscurecerse, para que se distinga.
LUMINANCIA_MUY_OSCURA = 0.05

# Proporciones de mezcla de las derivaciones (fracción del segundo color).
PROPORCION_TINTE_TEXTO = 0.10
PROPORCION_TINTE_SUPERFICIE = 0.05
PROPORCION_SECUNDARIO = 0.35
PROPORCION_ACENTO = 0.85
PROPORCION_ACTIVO_OSCURECER = 0.14
PROPORCION_ACTIVO_ACLARAR = 0.18
PROPORCION_DESHABILITADO = 0.55
PROPORCION_SOBRE_DESHABILITADO = 0.35
PASO_AJUSTE = 0.05

# Tonos (en grados) de los colores semánticos derivados, con su saturación y
# luminosidad iniciales; después se ajustan para leerse sobre el fondo.
TONOS_SEMANTICOS = {"exito": 140.0, "advertencia": 32.0, "error": 2.0}
SATURACION_SEMANTICA = 0.70
LUMINOSIDAD_SEMANTICA = 0.40

# Familias genéricas de respaldo por rol tipográfico: el texto sigue siendo
# legible aunque la familia declarada no pueda cargarse.
RESPALDO_SIN_SERIFA = (
    'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'
)
RESPALDO_MONOESPACIADO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
RESPALDOS_TIPOGRAFICOS = {
    "cuerpo": RESPALDO_SIN_SERIFA,
    "titulos": RESPALDO_SIN_SERIFA,
    "monoespaciada": RESPALDO_MONOESPACIADO,
}


# ---------------------------------------------------------------------------
# Fórmulas de color
# ---------------------------------------------------------------------------


def _ComponentesRgb(color):
    """Componentes (r, g, b) enteros de 0 a 255 de un color #RRGGBB."""
    return tuple(int(color[indice:indice + 2], 16) for indice in (1, 3, 5))


def _ColorDesdeRgb(rojo, verde, azul):
    """Color #RRGGBB en mayúsculas a partir de componentes de 0 a 255."""
    return "#" + "".join(f"{max(0, min(255, round(valor))):02X}" for valor in (rojo, verde, azul))


def Mezclar(color_a, color_b, proporcion_b):
    """Mezcla dos colores en el espacio sRGB.

    Args:
        color_a (str): color de partida (#RRGGBB).
        color_b (str): color hacia el que se mezcla.
        proporcion_b (float): fracción del segundo color, de 0 a 1.

    Returns:
        str: color mezclado (#RRGGBB).
    """
    a, b = _ComponentesRgb(color_a), _ComponentesRgb(color_b)
    return _ColorDesdeRgb(*(x + (y - x) * proporcion_b for x, y in zip(a, b)))


def LuminanciaRelativa(color):
    """Luminancia relativa de WCAG 2.x de un color #RRGGBB (de 0 a 1)."""

    def Lineal(componente):
        valor = componente / 255
        return valor / 12.92 if valor <= 0.04045 else ((valor + 0.055) / 1.055) ** 2.4

    rojo, verde, azul = (Lineal(c) for c in _ComponentesRgb(color))
    return 0.2126 * rojo + 0.7152 * verde + 0.0722 * azul


def RelacionContraste(color_a, color_b):
    """Relación de contraste de WCAG 2.x entre dos colores (de 1 a 21)."""
    claro, oscuro = sorted((LuminanciaRelativa(color_a), LuminanciaRelativa(color_b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def _ExtremoMasContrastante(color):
    """Blanco o negro, el que más contrasta con el color."""
    return NEGRO if LuminanciaRelativa(color) >= LUMINANCIA_EQUILIBRIO else BLANCO


def _AjustarHastaContraste(color, referencias, minimo):
    """Lleva un color hacia el extremo que más contrasta hasta alcanzar el mínimo.

    Args:
        color (str): color de partida.
        referencias (Iterable[str]): colores contra los que debe contrastar.
        minimo (float): relación de contraste mínima con cada referencia.

    Returns:
        str: el color original si ya cumple, o el primer color mezclado que
            cumple; como último recurso, el extremo.
    """
    referencias = tuple(referencias)
    if all(RelacionContraste(color, r) >= minimo for r in referencias):
        return color
    extremo = _ExtremoMasContrastante(referencias[0])
    pasos = round(1 / PASO_AJUSTE)
    for paso in range(1, pasos + 1):
        candidato = Mezclar(color, extremo, paso * PASO_AJUSTE)
        if all(RelacionContraste(candidato, r) >= minimo for r in referencias):
            return candidato
    return extremo


# ---------------------------------------------------------------------------
# Modelos del tema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EstadosColor:
    """Color de un rol con sus estados de interacción.

    Cada `sobre*` es el color del texto y de los iconos que se presentan
    sobre el estado correspondiente.
    """

    base: str
    sobre: str
    activo: str
    sobre_activo: str
    enfocado: str
    deshabilitado: str
    sobre_deshabilitado: str


@dataclass(frozen=True)
class FamiliaResuelta:
    """Familia tipográfica de un rol con su pila de respaldo."""

    familia: str
    pila: str
    origen: str | None


@dataclass(frozen=True)
class TemaResuelto:
    """Tema completo listo para aplicarse como variables de estilo.

    Attributes:
        nombre_aplicacion (str): nombre visible de la aplicación.
        descripcion_aplicacion (str | None): descripción del menú principal.
        colores (dict[str, EstadosColor]): los nueve roles de color.
        tipografia (dict[str, FamiliaResuelta]): los tres roles tipográficos.
        ajustes (tuple[str, ...]): descripción de cada color declarado que se
            ajustó por contraste.
    """

    nombre_aplicacion: str
    descripcion_aplicacion: str | None
    colores: dict
    tipografia: dict
    ajustes: tuple

    __hash__ = None

    def ComoDiccionario(self):
        """Representación apta para JSON del tema (contrato con la interfaz).

        Returns:
            dict: nombre, colores por rol y estado, y tipografía por rol.
        """
        return {
            "nombre_aplicacion": self.nombre_aplicacion,
            "descripcion_aplicacion": self.descripcion_aplicacion,
            "colores": {
                rol: dict(vars(estados)) for rol, estados in sorted(self.colores.items())
            },
            "tipografia": {
                rol: dict(vars(familia)) for rol, familia in sorted(self.tipografia.items())
            },
        }


# ---------------------------------------------------------------------------
# Resolutor
# ---------------------------------------------------------------------------


class ResolutorMarcaVisual:
    """Resuelve la marca validada en un tema completo con contraste garantizado."""

    def __init__(self, registrador_errores=None):
        """Inicializa el resolutor.

        Args:
            registrador_errores: escritor de la bitácora de errores (con
                `Registrar(excepcion, modulo, contexto=...)`); None no registra.
        """
        self._registrador_errores = registrador_errores

    def Resolver(self, marca):
        """Resuelve el tema de una marca validada.

        Args:
            marca (ConfiguracionMarca): marca leída del archivo de propiedades.

        Returns:
            TemaResuelto: tema completo, determinista e independiente del
                orden de la paleta.
        """
        ajustes = []
        bases = self._ResolverBases(marca, ajustes)
        colores = {
            rol: self._Estados(bases[rol], bases) for rol in ROLES_COLOR_ADMITIDOS
        }
        tipografia = self._ResolverTipografia(marca)
        return TemaResuelto(
            nombre_aplicacion=marca.nombre_aplicacion,
            descripcion_aplicacion=marca.descripcion_aplicacion,
            colores=colores,
            tipografia=tipografia,
            ajustes=tuple(ajustes),
        )

    # -- colores base ------------------------------------------------------

    def _ResolverBases(self, marca, ajustes):
        """Color base de cada rol: el declarado o el derivado."""
        declarado = marca.ColorDeclarado
        primario = declarado("primario")
        fondo = declarado("fondo") or BLANCO
        fondo_oscuro = LuminanciaRelativa(fondo) < LUMINANCIA_EQUILIBRIO
        extremo_texto = _ExtremoMasContrastante(fondo)

        superficie = declarado("superficie") or Mezclar(fondo, primario, PROPORCION_TINTE_SUPERFICIE)
        if superficie == fondo and declarado("superficie") is None:
            superficie = Mezclar(fondo, extremo_texto, PROPORCION_TINTE_SUPERFICIE)

        texto_declarado = declarado("texto")
        texto_inicial = texto_declarado or Mezclar(extremo_texto, primario, PROPORCION_TINTE_TEXTO)
        texto = _AjustarHastaContraste(texto_inicial, (fondo, superficie), CONTRASTE_MINIMO_TEXTO)
        if RelacionContraste(texto, superficie) < CONTRASTE_MINIMO_TEXTO:
            # Caso límite: fondo de tono medio y superficie demasiado cercana
            # al texto. Se separa la superficie en lugar de forzar el texto.
            superficie = _AjustarHastaContraste(
                superficie, (texto,), CONTRASTE_MINIMO_TEXTO
            )
        if texto_declarado is not None and texto != texto_declarado:
            self._RegistrarAjuste(ajustes, texto_declarado, texto, fondo)

        luminancia_primario = LuminanciaRelativa(primario)
        hacia_secundario = BLANCO if luminancia_primario < 0.05 else (
            NEGRO if not fondo_oscuro else BLANCO
        )
        bases = {
            "primario": primario,
            "fondo": fondo,
            "superficie": superficie,
            "texto": texto,
            "secundario": declarado("secundario")
            or Mezclar(primario, hacia_secundario, PROPORCION_SECUNDARIO),
            "acento": declarado("acento") or Mezclar(primario, fondo, PROPORCION_ACENTO),
        }
        for rol, tono in TONOS_SEMANTICOS.items():
            bases[rol] = declarado(rol) or self._ColorSemantico(tono, fondo)
        return bases

    @staticmethod
    def _ColorSemantico(tono, fondo):
        """Color semántico derivado de su tono, legible como texto sobre el fondo."""
        rojo, verde, azul = colorsys.hls_to_rgb(
            tono / 360.0, LUMINOSIDAD_SEMANTICA, SATURACION_SEMANTICA
        )
        inicial = _ColorDesdeRgb(rojo * 255, verde * 255, azul * 255)
        return _AjustarHastaContraste(inicial, (fondo,), CONTRASTE_MINIMO_TEXTO)

    def _RegistrarAjuste(self, ajustes, declarado, ajustado, fondo):
        """Deja constancia del ajuste en el tema y en la bitácora de errores."""
        descripcion = (
            f"El color de texto declarado {declarado} no alcanzaba "
            f"{CONTRASTE_MINIMO_TEXTO}:1 sobre el fondo {fondo}; se ajustó a "
            f"{ajustado} ({RelacionContraste(ajustado, fondo):.2f}:1)."
        )
        ajustes.append(descripcion)
        if self._registrador_errores is None:
            return
        try:
            self._registrador_errores.Registrar(
                AvisoContrasteAjustado(descripcion),
                MODULO_RESOLUCION,
                contexto="Resolución de la marca visual: rol texto.",
            )
        except Exception:  # noqa: BLE001 - la bitácora nunca detiene la carga
            pass

    # -- estados de interacción --------------------------------------------

    @staticmethod
    def _Sobre(color, bases):
        """Color del texto sobre un color: el texto o el fondo del tema si
        alcanzan 4,5:1; si no, el extremo que más contrasta."""
        for candidato in (bases["texto"], bases["fondo"]):
            if RelacionContraste(candidato, color) >= CONTRASTE_MINIMO_TEXTO:
                return candidato
        return _ExtremoMasContrastante(color)

    def _Estados(self, base, bases):
        """Estados de interacción de un color base."""
        fondo = bases["fondo"]
        if LuminanciaRelativa(base) > LUMINANCIA_MUY_OSCURA:
            activo = Mezclar(base, NEGRO, PROPORCION_ACTIVO_OSCURECER)
        else:
            activo = Mezclar(base, BLANCO, PROPORCION_ACTIVO_ACLARAR)

        enfocado = _AjustarHastaContraste(base, (fondo,), CONTRASTE_MINIMO_ELEMENTOS_GRANDES)

        deshabilitado = Mezclar(base, fondo, PROPORCION_DESHABILITADO)
        if deshabilitado == base:
            deshabilitado = Mezclar(base, _ExtremoMasContrastante(base), PROPORCION_ACTIVO_OSCURECER)
        sobre_deshabilitado = Mezclar(
            _ExtremoMasContrastante(deshabilitado), deshabilitado, PROPORCION_SOBRE_DESHABILITADO
        )

        sobre = self._Sobre(base, bases)
        # El texto no cambia de color al pasar el cursor si sigue siendo legible.
        sobre_activo = (
            sobre if RelacionContraste(sobre, activo) >= CONTRASTE_MINIMO_TEXTO else self._Sobre(activo, bases)
        )
        return EstadosColor(
            base=base,
            sobre=sobre,
            activo=activo,
            sobre_activo=sobre_activo,
            enfocado=enfocado,
            deshabilitado=deshabilitado,
            sobre_deshabilitado=sobre_deshabilitado,
        )

    # -- tipografía --------------------------------------------------------

    @staticmethod
    def _ResolverTipografia(marca):
        """Familia de cada rol; los ausentes heredan la de `cuerpo`."""
        familia_cuerpo = marca.FamiliaDeclarada("cuerpo")
        origen_cuerpo = marca.origenes.get("cuerpo")
        tipografia = {}
        for rol in ROLES_TIPOGRAFIA_ADMITIDOS:
            familia = marca.FamiliaDeclarada(rol) or familia_cuerpo
            origen = marca.origenes.get(rol) if marca.FamiliaDeclarada(rol) else origen_cuerpo
            tipografia[rol] = FamiliaResuelta(
                familia=familia,
                pila=f'"{familia}", {RESPALDOS_TIPOGRAFICOS[rol]}',
                origen=origen,
            )
        return tipografia
