"""Resultado por nombre de la resolución (change `fronted-mejorado-seleccion`).

Spec `name-resolution` - «Resolución en lote con resultado por nombre»: cada
nombre recibido produce exactamente un resultado, en el orden recibido, con
uno de cinco estados. Un mismo modelo sirve a principals y a objetos.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class EstadoResolucion(Enum):
    """Estados del resultado de resolver un nombre (valores en español)."""

    VALIDO = "valido"
    INEXISTENTE = "inexistente"
    FORMATO_INVALIDO = "formato_invalido"
    AMBIGUO = "ambiguo"
    NO_VERIFICABLE = "no_verificable"


@dataclass(frozen=True)
class Candidato:
    """Elemento al que puede corresponder un nombre.

    Attributes:
        elemento (Principal | ObjetoSecurable): elemento del dominio.
        etiqueta (str): texto con el que la interfaz lo presenta.
    """

    elemento: object
    etiqueta: str


@dataclass(frozen=True)
class ResultadoResolucion:
    """Resultado de resolver un nombre.

    Attributes:
        nombre (str): nombre exactamente como se recibió.
        estado (EstadoResolucion): estado del resultado.
        elemento (Principal | ObjetoSecurable | None): elemento resuelto, solo
            cuando el estado es válido.
        etiqueta (str | None): texto con el que se presenta el elemento.
        candidatos (tuple[Candidato, ...]): candidatos de un nombre ambiguo.
        motivo (str | None): explicación en español de los estados no válidos.
    """

    nombre: str
    estado: EstadoResolucion
    elemento: Optional[object] = None
    etiqueta: Optional[str] = None
    candidatos: tuple = field(default_factory=tuple)
    motivo: Optional[str] = None

    @classmethod
    def Valido(cls, nombre, elemento, etiqueta):
        return cls(nombre=nombre, estado=EstadoResolucion.VALIDO, elemento=elemento, etiqueta=etiqueta)

    @classmethod
    def Inexistente(cls, nombre, motivo):
        return cls(nombre=nombre, estado=EstadoResolucion.INEXISTENTE, motivo=motivo)

    @classmethod
    def FormatoInvalido(cls, nombre, motivo):
        return cls(nombre=nombre, estado=EstadoResolucion.FORMATO_INVALIDO, motivo=motivo)

    @classmethod
    def Ambiguo(cls, nombre, candidatos, motivo):
        return cls(
            nombre=nombre,
            estado=EstadoResolucion.AMBIGUO,
            candidatos=tuple(candidatos),
            motivo=motivo,
        )

    @classmethod
    def NoVerificable(cls, nombre, motivo):
        return cls(nombre=nombre, estado=EstadoResolucion.NO_VERIFICABLE, motivo=motivo)

    def ConNombre(self, nombre):
        """Copia el resultado para otra escritura del mismo nombre."""
        return ResultadoResolucion(
            nombre=nombre,
            estado=self.estado,
            elemento=self.elemento,
            etiqueta=self.etiqueta,
            candidatos=self.candidatos,
            motivo=self.motivo,
        )
