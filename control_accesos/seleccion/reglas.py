"""Reglas de la selección por nombres (change `fronted-mejorado-seleccion`, design.md D2).

Las reglas viven en el atributo `seleccion_por_nombres` del archivo de
propiedades (ningún separador ni máximo se escribe en el código) y se validan
al leerlas: un separador de elementos nunca puede ser el punto ni un espacio,
porque el punto forma parte del nombre calificado y de los correos, y los
nombres de grupo pueden llevar espacios (decisión del humano del 2026-11-30).
"""

from dataclasses import dataclass

from control_accesos.seleccion.errores import ErrorSeleccionNombres

# Atributo del archivo de propiedades con las reglas de selección.
ATRIBUTO_SELECCION_POR_NOMBRES = "seleccion_por_nombres"

# Caracteres que la decisión del humano excluye como separadores de elementos.
SEPARADORES_DE_ELEMENTOS_PROHIBIDOS = frozenset({".", " "})


@dataclass(frozen=True)
class ReglasSeleccion:
    """Reglas validadas de separación, normalización y máximos.

    Attributes:
        separadores_de_elementos (tuple[str, ...]): caracteres que separan un
            nombre del siguiente en un texto pegado.
        separadores_de_partes (tuple[str, ...]): caracteres que separan las
            partes de un nombre calificado; el primero es el canónico (punto).
        maximo_nombres_por_pegado (int): nombres distintos admitidos en un
            pegado o en una operación de resolución.
        tamano_lote_resolucion (int): nombres por consulta al workspace.
    """

    separadores_de_elementos: tuple
    separadores_de_partes: tuple
    maximo_nombres_por_pegado: int
    tamano_lote_resolucion: int

    @classmethod
    def DesdeConfiguracion(cls, configuracion):
        """Lee y valida las reglas desde la configuración del proyecto.

        Args:
            configuracion: objeto con `ObtenerAtributo(nombre)` (`ConfiguracionApp`).

        Returns:
            ReglasSeleccion: reglas validadas.

        Raises:
            ErrorSeleccionNombres: si el atributo está mal declarado.
        """
        datos = configuracion.ObtenerAtributo(ATRIBUTO_SELECCION_POR_NOMBRES)
        if not isinstance(datos, dict):
            raise ErrorSeleccionNombres(
                f"El atributo '{ATRIBUTO_SELECCION_POR_NOMBRES}' debe ser un objeto."
            )
        separadores_de_elementos = _ListaDeCaracteres(datos, "separadores_de_elementos")
        prohibidos = SEPARADORES_DE_ELEMENTOS_PROHIBIDOS.intersection(separadores_de_elementos)
        if prohibidos:
            raise ErrorSeleccionNombres(
                "Los separadores de elementos no pueden incluir el punto ni el "
                f"espacio; se recibieron: {sorted(prohibidos)!r}."
            )
        separadores_de_partes = _ListaDeCaracteres(datos, "separadores_de_partes")
        if set(separadores_de_partes) & set(separadores_de_elementos):
            raise ErrorSeleccionNombres(
                "Un mismo carácter no puede separar elementos y partes de un nombre."
            )
        return cls(
            separadores_de_elementos=separadores_de_elementos,
            separadores_de_partes=separadores_de_partes,
            maximo_nombres_por_pegado=_EnteroPositivo(datos, "maximo_nombres_por_pegado"),
            tamano_lote_resolucion=_EnteroPositivo(datos, "tamano_lote_resolucion"),
        )

    @property
    def separador_canonico_de_partes(self):
        """Separador de partes de la forma canónica (el primero declarado)."""
        return self.separadores_de_partes[0]


def _ListaDeCaracteres(datos, nombre):
    """Valida una lista no vacía de caracteres individuales y la devuelve como tupla."""
    valor = datos.get(nombre)
    if (
        not isinstance(valor, list)
        or not valor
        or not all(isinstance(caracter, str) and len(caracter) == 1 for caracter in valor)
    ):
        raise ErrorSeleccionNombres(
            f"'{ATRIBUTO_SELECCION_POR_NOMBRES}.{nombre}' debe ser una lista no "
            "vacía de caracteres individuales."
        )
    return tuple(valor)


def _EnteroPositivo(datos, nombre):
    """Valida un entero positivo (sin aceptar booleanos) y lo devuelve."""
    valor = datos.get(nombre)
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ErrorSeleccionNombres(
            f"'{ATRIBUTO_SELECCION_POR_NOMBRES}.{nombre}' debe ser un entero "
            f"positivo; se recibió {valor!r}."
        )
    return valor
