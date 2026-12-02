"""Identidad on-behalf-of por petición (change `fronted-mejorado-base`, tarea 5.4).

Spec `app-web-api`, «Autenticación on-behalf-of en cada petición»; design.md
D4. Cada petición del API se resuelve con el contexto on-behalf-of de esa
misma petición:

- la fábrica del servicio de identidad recibe el acceso a los encabezados de
  la petición en curso y devuelve un `ServicioIdentidadLlamante` nuevo; no se
  reutiliza la identidad ni la credencial de una petición anterior ni de otro
  llamante, y no se conserva el token;
- sin identidad resuelta, la operación no se ejecuta y se responde «no
  autenticado»; el servicio de identidad ya registra el fallo en la bitácora
  de errores sin el token.
"""

from control_accesos.autenticacion.servicio import ServicioIdentidadLlamante
from control_accesos.ui.proveedor_identidad_app import ProveedorIdentidadDatabricksApp

# Respuesta uniforme de no autenticado (spec `app-web-api`).
CODIGO_NO_AUTENTICADO = "no_autenticado"
MENSAJE_NO_AUTENTICADO = (
    "No se pudo verificar tu identidad. Abre la aplicación desde Databricks "
    "para que tu sesión se envíe con cada petición."
)


class ErrorNoAutenticado(Exception):
    """La petición no trae un contexto on-behalf-of válido."""


class FabricaServicioIdentidadDatabricks:
    """Servicio de identidad real por petición: encabezado OBO + SCIM."""

    def __init__(self, configuracion, registrador_errores=None):
        """Inicializa la fábrica.

        Args:
            configuracion (ConfiguracionApp): configuración cargada.
            registrador_errores: bitácora de errores; None registra en la
                salida local.
        """
        self._configuracion = configuracion
        self._registrador_errores = registrador_errores

    def __call__(self, acceso_encabezados):
        """Crea el servicio de identidad de una petición.

        Args:
            acceso_encabezados (callable): acceso a los encabezados de la
                petición en curso.

        Returns:
            ServicioIdentidadLlamante: servicio de esa petición.
        """
        proveedor = ProveedorIdentidadDatabricksApp(
            acceso_encabezados=acceso_encabezados, configuracion=self._configuracion
        )
        return ServicioIdentidadLlamante(proveedor, registrador_errores=self._registrador_errores)


def IdentidadVisible(identidad):
    """Datos de la identidad que la interfaz puede mostrar (sin grupos ni token).

    Args:
        identidad (IdentidadLlamante): identidad resuelta del llamante.

    Returns:
        dict: identificador, nombre para mostrar y tipo de principal.
    """
    return {
        "identificador": identidad.principal.identificador,
        "nombre_mostrable": identidad.nombre_mostrable or identidad.principal.identificador,
        "tipo": identidad.principal.tipo.value,
    }
