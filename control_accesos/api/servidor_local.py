"""Servidor local con servicios simulados (change `fronted-mejorado-base`).

Entrada SOLO de desarrollo y de las pruebas de navegador (design.md D13,
tareas 3.3, 5.4 y 6.8). Nunca se despliega: `app.yaml` arranca
`CrearAplicacionDesdeConfiguracion` con el archivo distribuido, cuyo
`modo_canales_simulados` es `false` (tarea 9.1 lo verifica).

`CrearAplicacionLocalSimulada` copia el archivo de propiedades a un archivo
temporal con el modo simulado activado y construye la App con esa copia, de
modo que el modo se sigue seleccionando por configuración sin tocar el
archivo distribuido. El archivo temporal se borra al terminar el proceso.

Uso (lo hace Playwright)::

    python -m uvicorn --factory \
        control_accesos.api.servidor_local:CrearAplicacionLocalSimulada --workers 1
"""

import atexit
import json
import os
import tempfile

from control_accesos.api.aplicacion import CrearAplicacionDesdeConfiguracion
from control_accesos.configuracion.configuracion_app import (
    RUTA_ARCHIVO_PROPIEDADES_POR_DEFECTO,
)

# Atributo que activa los servicios simulados.
ATRIBUTO_MODO_CANALES_SIMULADOS = "modo_canales_simulados"
PREFIJO_ARCHIVO_TEMPORAL = "app_properties_simulado_"


def _BorrarSiExiste(ruta):
    """Elimina el archivo temporal al terminar el proceso."""
    try:
        os.remove(ruta)
    except FileNotFoundError:
        pass


def CrearAplicacionLocalSimulada():
    """App con servicios simulados sobre una copia temporal de la configuración.

    Returns:
        FastAPI: aplicación en modo de canales simulados.
    """
    propiedades = json.loads(RUTA_ARCHIVO_PROPIEDADES_POR_DEFECTO.read_text(encoding="utf-8"))
    propiedades[ATRIBUTO_MODO_CANALES_SIMULADOS] = True

    descriptor, ruta_temporal = tempfile.mkstemp(prefix=PREFIJO_ARCHIVO_TEMPORAL, suffix=".json")
    with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
        json.dump(propiedades, archivo, ensure_ascii=False)
    atexit.register(_BorrarSiExiste, ruta_temporal)

    return CrearAplicacionDesdeConfiguracion(ruta_temporal)
