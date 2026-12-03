"""Caché de descubrimiento del servidor (change `fronted-mejorado-base`, tarea 6.5).

Design.md D6; spec `grant-management-ui`, «Respuesta ágil de la interfaz» y
«Listados reutilizados sin mezclar llamantes».

Guarda en memoria las opciones de cada listado durante
`segundos_vigencia_cache_descubrimiento`:

- la clave incluye el ámbito: los listados obtenidos con la identidad de la
  App (principals SCIM, cómputo) se comparten; los que dependen de la
  visibilidad del llamante se indexan por su identificador y nunca se
  comparten;
- `forzar` vuelve a consultar y reemplaza la entrada (acción «Actualizar»);
- un fallo no se guarda (la excepción se propaga y no se escribe nada);
- solo guarda opciones de selección: la autorización se evalúa siempre en la
  previsualización y en la confirmación, nunca desde aquí.
"""

import threading
import time

# Atributo del archivo de propiedades con la vigencia.
ATRIBUTO_SEGUNDOS_VIGENCIA = "segundos_vigencia_cache_descubrimiento"

# Ámbito de las entradas compartidas entre llamantes.
AMBITO_COMPARTIDO = "__identidad_de_la_app__"


class CacheDescubrimiento:
    """Opciones de listados con vigencia, por ámbito y parámetros."""

    def __init__(self, segundos_vigencia, reloj=time.monotonic):
        """Inicializa la caché vacía.

        Args:
            segundos_vigencia (int): segundos de vigencia de cada entrada.
            reloj (callable): reloj monotónico en segundos.

        Raises:
            ValueError: si la vigencia no es un entero positivo.
        """
        if isinstance(segundos_vigencia, bool) or not isinstance(segundos_vigencia, int) or segundos_vigencia <= 0:
            raise ValueError(f"La vigencia de la caché debe ser un entero positivo; se recibió {segundos_vigencia!r}.")
        self.segundos_vigencia = segundos_vigencia
        self._reloj = reloj
        self._candado = threading.Lock()
        self._entradas = {}

    @classmethod
    def DesdeConfiguracion(cls, configuracion):
        """Caché con la vigencia del archivo de propiedades."""
        return cls(configuracion.ObtenerAtributo(ATRIBUTO_SEGUNDOS_VIGENCIA))

    def Obtener(self, clave, calcular, forzar=False, guardar_si=None):
        """Devuelve el valor vigente de la clave o lo calcula y lo guarda.

        Args:
            clave (tuple): ámbito, operación y parámetros.
            calcular (callable): obtiene el valor cuando no está vigente.
            forzar (bool): vuelve a calcular aunque haya un valor vigente.
            guardar_si (callable | None): valor -> bool; si devuelve False el
                valor se entrega sin guardarlo (por ejemplo, un listado con
                fallos parciales; change `fronted-mejorado-seleccion`).

        Returns:
            Any: valor vigente o recién calculado.
        """
        ahora = self._reloj()
        if not forzar:
            with self._candado:
                entrada = self._entradas.get(clave)
                if entrada is not None and ahora - entrada[0] <= self.segundos_vigencia:
                    return entrada[1]
        valor = calcular()
        if guardar_si is not None and not guardar_si(valor):
            return valor
        with self._candado:
            self._Purgar(ahora)
            self._entradas[clave] = (ahora, valor)
        return valor

    def _Purgar(self, ahora):
        """Elimina las entradas vencidas; requiere el candado tomado."""
        vencidas = [c for c, (creada, _) in self._entradas.items() if ahora - creada > self.segundos_vigencia]
        for clave in vencidas:
            del self._entradas[clave]
