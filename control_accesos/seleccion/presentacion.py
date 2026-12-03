"""Presentación del selector inteligente (change `fronted-mejorado-seleccion`, design.md D13).

El máximo de fichas que el área de fichas muestra completas antes de ofrecer
su propia barra de desplazamiento vive en el atributo `presentacion_selector`
del archivo de propiedades (decisión del humano del 2026-12-03: 10 fichas).
Se valida al leerlo y la operación de reglas de selección lo sirve al
frontend, que no tiene valor propio.
"""

from dataclasses import dataclass

from control_accesos.seleccion.errores import ErrorSeleccionNombres

# Atributo del archivo de propiedades con la presentación del selector.
ATRIBUTO_PRESENTACION_SELECTOR = "presentacion_selector"

# Clave del máximo de fichas visibles sin desplazamiento dentro del atributo.
CLAVE_FICHAS_VISIBLES = "fichas_visibles_sin_desplazamiento"


@dataclass(frozen=True)
class PresentacionSelector:
    """Valores validados de presentación del selector.

    Attributes:
        fichas_visibles_sin_desplazamiento (int): fichas que el área muestra
            completas; por encima, el área limita su altura y se desplaza.
    """

    fichas_visibles_sin_desplazamiento: int

    @classmethod
    def DesdeConfiguracion(cls, configuracion):
        """Lee y valida la presentación desde la configuración del proyecto.

        Args:
            configuracion: objeto con `ObtenerAtributo(nombre)` (`ConfiguracionApp`).

        Returns:
            PresentacionSelector: valores validados.

        Raises:
            ErrorSeleccionNombres: si el atributo no es un objeto o el máximo
                no es un entero positivo.
        """
        datos = configuracion.ObtenerAtributo(ATRIBUTO_PRESENTACION_SELECTOR)
        if not isinstance(datos, dict):
            raise ErrorSeleccionNombres(
                f"El atributo '{ATRIBUTO_PRESENTACION_SELECTOR}' debe ser un objeto."
            )
        valor = datos.get(CLAVE_FICHAS_VISIBLES)
        # Se excluyen los booleanos porque en Python son subclase de int.
        if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
            raise ErrorSeleccionNombres(
                f"'{ATRIBUTO_PRESENTACION_SELECTOR}.{CLAVE_FICHAS_VISIBLES}' debe ser "
                f"un entero positivo; se recibió {valor!r}."
            )
        return cls(fichas_visibles_sin_desplazamiento=valor)
