"""Almacén en memoria de las previsualizaciones vigentes (tarea 5.3).

Change `fronted-mejorado-base`, design.md D5 (decisión del humano del
2026-11-30: opción A, memoria del servidor). Requisito modificado de
`grant-management-ui`, «Confirmación explícita y revalidación al ejecutar».

Entre la petición que previsualiza y la que confirma, la previsualización se
conserva aquí, indexada por `(identificador del llamante, identificador de
la previsualización)`:

- el identificador es opaco y aleatorio; lo genera el servidor y la interfaz
  lo reenvía al confirmar;
- solo la confirma el llamante que la obtuvo y solo con la misma huella;
- caduca a `minutos_vigencia_previsualizacion`;
- es de un solo uso: el consumo ocurre bajo un candado, de modo que
  confirmaciones simultáneas ejecutan una sola vez;
- cada llamante conserva como máximo `maximo_previsualizaciones_por_llamante`;
  al superarlo se descarta la más antigua;
- las vencidas se purgan al guardar y cuando se pide.

Cada entrada reutiliza `EstadoSesionGrantsUi`, que ya implementa huella,
identidad y consumo único. No es persistencia: es estado efímero equivalente
al de la sesión de la interfaz anterior; se pierde al reiniciar la App y el
usuario previsualiza de nuevo. No guarda tokens ni credenciales. Exige que la
App se sirva con un único proceso de trabajo (design.md D5, tarea 9.1).
"""

import secrets
import threading
import time
from dataclasses import dataclass

from control_accesos.ui.estado_sesion import EstadoSesionGrantsUi

# Atributos del archivo de propiedades.
ATRIBUTO_MINUTOS_VIGENCIA = "minutos_vigencia_previsualizacion"
ATRIBUTO_MAXIMO_POR_LLAMANTE = "maximo_previsualizaciones_por_llamante"

# Bytes aleatorios del identificador (32 bytes: 43 caracteres en base64 URL).
BYTES_IDENTIFICADOR = 32
SEGUNDOS_POR_MINUTO = 60


@dataclass
class _Entrada:
    """Previsualización guardada con su instante de creación."""

    estado: EstadoSesionGrantsUi
    creada: float


def _EnteroPositivo(valor, nombre):
    """Valida que un parámetro sea un entero positivo (no booleano)."""
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise ValueError(f"'{nombre}' debe ser un entero positivo; se recibió {valor!r}.")
    return valor


class AlmacenPrevisualizaciones:
    """Previsualizaciones vigentes por llamante, con caducidad y uso único."""

    def __init__(self, minutos_vigencia, maximo_por_llamante, reloj=time.monotonic):
        """Inicializa el almacén vacío.

        Args:
            minutos_vigencia (int): minutos que una previsualización sigue vigente.
            maximo_por_llamante (int): previsualizaciones simultáneas por llamante.
            reloj (callable): reloj monotónico en segundos (inyectable en pruebas).

        Raises:
            ValueError: si vigencia o tope no son enteros positivos.
        """
        self.minutos_vigencia = _EnteroPositivo(minutos_vigencia, ATRIBUTO_MINUTOS_VIGENCIA)
        self.maximo_por_llamante = _EnteroPositivo(maximo_por_llamante, ATRIBUTO_MAXIMO_POR_LLAMANTE)
        self._reloj = reloj
        self._candado = threading.Lock()
        # llamante -> {identificador -> _Entrada}
        self._entradas = {}

    @classmethod
    def DesdeConfiguracion(cls, configuracion):
        """Construye el almacén con la vigencia y el tope de la configuración."""
        return cls(
            minutos_vigencia=configuracion.ObtenerAtributo(ATRIBUTO_MINUTOS_VIGENCIA),
            maximo_por_llamante=configuracion.ObtenerAtributo(ATRIBUTO_MAXIMO_POR_LLAMANTE),
        )

    def Guardar(self, identificador_llamante, huella, clasificacion):
        """Guarda una previsualización y devuelve su identificador opaco.

        Args:
            identificador_llamante (str): identidad estable del llamante.
            huella (str): huella canónica de la selección previsualizada.
            clasificacion (ClasificacionPreFlight): resultado del pre-flight.

        Returns:
            str: identificador aleatorio de la previsualización.
        """
        estado = EstadoSesionGrantsUi()
        estado.GuardarPrevisualizacion(huella, identificador_llamante, clasificacion)
        identificador = secrets.token_urlsafe(BYTES_IDENTIFICADOR)
        with self._candado:
            self._PurgarSinCandado()
            del_llamante = self._entradas.setdefault(identificador_llamante, {})
            del_llamante[identificador] = _Entrada(estado=estado, creada=self._reloj())
            while len(del_llamante) > self.maximo_por_llamante:
                mas_antigua = min(del_llamante, key=lambda clave: del_llamante[clave].creada)
                del del_llamante[mas_antigua]
        return identificador

    def Confirmar(self, identificador_llamante, identificador, huella):
        """Consume la previsualización si es vigente, del llamante y con la huella.

        Args:
            identificador_llamante (str): identidad del llamante que confirma.
            identificador (str): identificador devuelto por `Guardar`.
            huella (str): huella de la selección que se quiere ejecutar.

        Returns:
            ClasificacionPreFlight | None: la clasificación previsualizada, una
                sola vez; None si no existe, es de otro llamante, caducó, cambió
                la selección, ya se consumió o no tiene ítems ejecutables.
        """
        with self._candado:
            entrada = self._entradas.get(identificador_llamante, {}).get(identificador)
            if entrada is None or self._Vencida(entrada):
                return None
            clasificacion = entrada.estado.PrevisualizacionVigente(huella, identificador_llamante)
            if clasificacion is None or not entrada.estado.Confirmar(huella, identificador_llamante):
                return None
            del self._entradas[identificador_llamante][identificador]
            return clasificacion

    def Purgar(self):
        """Elimina las previsualizaciones vencidas."""
        with self._candado:
            self._PurgarSinCandado()

    def Cantidad(self):
        """Número total de previsualizaciones guardadas (para pruebas y métricas)."""
        with self._candado:
            return sum(len(del_llamante) for del_llamante in self._entradas.values())

    def _Vencida(self, entrada):
        """Indica si una entrada superó su vigencia."""
        return self._reloj() - entrada.creada > self.minutos_vigencia * SEGUNDOS_POR_MINUTO

    def _PurgarSinCandado(self):
        """Purga vencidas y llamantes sin entradas; requiere el candado tomado."""
        for llamante in list(self._entradas):
            del_llamante = self._entradas[llamante]
            for identificador in [clave for clave, entrada in del_llamante.items() if self._Vencida(entrada)]:
                del del_llamante[identificador]
            if not del_llamante:
                del self._entradas[llamante]
