"""Marca visual de la interfaz (capability `ui-branding`).

Change `fronted-mejorado-base`, design.md D7 y D8: lectura y validación de la
marca declarada en `config/app_properties.json`, resolución del tema con
contraste garantizado y obtención del logo.
"""

from control_accesos.marca.configuracion_marca import (
    ConfiguracionMarca,
    ReferenciaLogo,
)
from control_accesos.marca.errores import (
    AvisoContrasteAjustado,
    ErrorConfiguracionMarca,
    ErrorLogoNoDisponible,
)

__all__ = [
    "AvisoContrasteAjustado",
    "ConfiguracionMarca",
    "ErrorConfiguracionMarca",
    "ErrorLogoNoDisponible",
    "ReferenciaLogo",
]
