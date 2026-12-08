"""Lecturas concurrentes acotadas del inventario (change `fronted-mejorado-revocar`, design.md D4).

Las lecturas del inventario son independientes entre sí (una por vista de
`system.information_schema`, por objeto o por lista de permisos) y cada una
espera al warehouse o al API: hacerlas en serie suma sus latencias. Este
módulo ofrece dos piezas pequeñas:

- `MapearEnParalelo`: aplica una función a cada elemento en hilos, con un
  máximo de hilos, y devuelve los resultados **en el orden de entrada**.
- `LimitadorLecturas`: cupo compartido de lecturas simultáneas (semáforo)
  más la ejecución en paralelo de tareas ya preparadas. El cupo se toma solo
  alrededor de cada lectura remota (nunca alrededor de una tarea que a su vez
  reparte trabajo), de modo que anidar repartos no puede bloquearse y el
  número de sentencias en curso nunca supera el máximo configurado
  (`maximo_lecturas_concurrentes_inventario`).

Cada tarea corre con una copia del contexto (`contextvars`) del hilo que la
lanza. Con un máximo de 1, o una sola tarea, todo se ejecuta en serie en el
hilo que llama. Una excepción no controlada por una tarea se propaga al
terminar todas, la primera en el orden de las tareas.
"""

import contextvars
import threading
from concurrent.futures import ThreadPoolExecutor

ATRIBUTO_MAXIMO = "maximo_lecturas_concurrentes_inventario"


def _ValidarMaximo(maximo):
    if isinstance(maximo, bool) or not isinstance(maximo, int) or maximo < 1:
        raise ValueError(f"'{ATRIBUTO_MAXIMO}' debe ser un entero positivo.")


def MapearEnParalelo(funcion, elementos, maximo):
    """Aplica la función a cada elemento en paralelo, conservando el orden.

    Args:
        funcion (Callable[[Any], Any]): función a aplicar.
        elementos (Iterable): elementos de entrada.
        maximo (int): hilos simultáneos máximos.

    Returns:
        list: resultado de cada elemento, en el orden de entrada.

    Raises:
        ValueError: si el máximo no es un entero positivo.
    """
    _ValidarMaximo(maximo)
    elementos = list(elementos)
    if maximo == 1 or len(elementos) <= 1:
        return [funcion(elemento) for elemento in elementos]

    def EnContexto(elemento, contexto):
        return contexto.run(funcion, elemento)

    contextos = [contextvars.copy_context() for _ in elementos]
    with ThreadPoolExecutor(max_workers=min(maximo, len(elementos))) as ejecutor:
        return list(ejecutor.map(EnContexto, elementos, contextos))


class LimitadorLecturas:
    """Cupo compartido de lecturas simultáneas y reparto de tareas en hilos.

    Es seguro entre hilos y no guarda resultados ni datos de un llamante.

    Attributes:
        maximo (int): lecturas simultáneas máximas.
    """

    def __init__(self, maximo):
        """Inicializa el limitador.

        Args:
            maximo (int): lecturas simultáneas máximas (`maximo_lecturas_concurrentes_inventario`).

        Raises:
            ValueError: si el máximo no es un entero positivo.
        """
        _ValidarMaximo(maximo)
        self.maximo = maximo
        self._cupo = threading.BoundedSemaphore(maximo)

    def Ejecutar(self, funcion, *argumentos, **opciones):
        """Ejecuta una lectura remota ocupando un lugar del cupo.

        Args:
            funcion (Callable): lectura a ejecutar (no debe repartir trabajo).
            *argumentos: argumentos posicionales de la lectura.
            **opciones: argumentos con nombre de la lectura.

        Returns:
            Any: lo que devuelva la lectura.
        """
        with self._cupo:
            return funcion(*argumentos, **opciones)

    def EnParalelo(self, tareas):
        """Ejecuta tareas sin argumentos en paralelo, conservando el orden.

        No ocupa el cupo: lo hacen las lecturas de cada tarea con `Ejecutar`.

        Args:
            tareas (Iterable[Callable[[], Any]]): tareas independientes.

        Returns:
            list: resultado de cada tarea, en el orden recibido.
        """
        return MapearEnParalelo(lambda tarea: tarea(), tareas, self.maximo)


class SesionAcotada:
    """Sesión SQL cuyas sentencias ocupan el cupo de un `LimitadorLecturas`.

    Envuelve la sesión del llamante para las piezas que no reparten trabajo
    (por ejemplo, el detector del administrador del metastore), de modo que
    sus sentencias cuentan en el mismo máximo que las del lector.
    """

    def __init__(self, sesion, limitador):
        """Inicializa la sesión acotada.

        Args:
            sesion: sesión SQL (`EjecutarParametrizado` y, si la tiene, `sql`).
            limitador (LimitadorLecturas): cupo compartido.
        """
        self._sesion = sesion
        self._limitador = limitador

    def EjecutarParametrizado(self, sentencia, parametros):
        """Ejecuta una sentencia parametrizada dentro del cupo."""
        return self._limitador.Ejecutar(self._sesion.EjecutarParametrizado, sentencia, parametros)

    def sql(self, sentencia):
        """Ejecuta una sentencia dentro del cupo."""
        return self._limitador.Ejecutar(self._sesion.sql, sentencia)
