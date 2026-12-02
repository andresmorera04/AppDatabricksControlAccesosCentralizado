"""Servicio de marca de la aplicación (capability `ui-branding`, tarea 4.7).

Change `fronted-mejorado-base`, design.md D7 y D8. Reúne la marca validada,
el tema resuelto y el logo en el contrato que consume la interfaz. El tema se
resuelve una sola vez: la configuración es de solo lectura durante la
ejecución y solo cambia al reiniciar la App.
"""

import threading

from control_accesos.marca.configuracion_marca import ConfiguracionMarca
from control_accesos.marca.logo import ObtenedorLogo
from control_accesos.marca.resolucion import ResolutorMarcaVisual


class ServicioMarca:
    """Tema resuelto y logo de la marca, listos para el API."""

    def __init__(self, marca, resolutor, obtenedor_logo):
        """Inicializa el servicio.

        Args:
            marca (ConfiguracionMarca): marca validada.
            resolutor (ResolutorMarcaVisual): resolutor del tema.
            obtenedor_logo (ObtenedorLogo): obtenedor del logo.
        """
        self._marca = marca
        self._resolutor = resolutor
        self._obtenedor_logo = obtenedor_logo
        self._candado = threading.Lock()
        self._tema = None

    def Tema(self):
        """Tema resuelto con la descripción del logo (contrato con la interfaz).

        Returns:
            dict: nombre, colores, tipografía y logo (sin ruta ni bytes).
        """
        with self._candado:
            if self._tema is None:
                self._tema = self._resolutor.Resolver(self._marca).ComoDiccionario()
        return {**self._tema, "logo": self._obtenedor_logo.Obtener().ComoDiccionario()}

    def Logo(self):
        """Logo obtenido (o su degradación al nombre de la aplicación).

        Returns:
            InformacionLogo: resultado de la obtención.
        """
        return self._obtenedor_logo.Obtener()


def CrearServicioMarca(configuracion, cliente_app=None, sesion_sql_app=None, registrador_errores=None):
    """Compone el servicio de marca a partir de la configuración.

    Valida la marca de inmediato: una marca inválida impide arrancar la App
    (sin valores parciales).

    Args:
        configuracion (ConfiguracionApp): configuración cargada.
        cliente_app: cliente con la identidad de la App, para logos en Volumes.
        sesion_sql_app: sesión SQL con la identidad de la App, para `abfss`.
        registrador_errores: bitácora de errores; None no registra.

    Returns:
        ServicioMarca: servicio listo.

    Raises:
        ErrorConfiguracionMarca: si la marca no es válida.
    """
    marca = ConfiguracionMarca.DesdeConfiguracion(configuracion)
    return ServicioMarca(
        marca=marca,
        resolutor=ResolutorMarcaVisual(registrador_errores=registrador_errores),
        obtenedor_logo=ObtenedorLogo(
            marca,
            cliente_app=cliente_app,
            sesion_sql_app=sesion_sql_app,
            registrador_errores=registrador_errores,
        ),
    )
