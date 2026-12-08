"""Servicio de resolución de nombres de una petición (change `fronted-mejorado-seleccion`).

Reúne los resolutores de principals y de objetos de la petición en curso (con
la credencial OBO del llamante y la identidad de la App) y traduce cada
`ResultadoResolucion` al contrato del API. Es de solo lectura.
"""

from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.resolucion_sin_tipo import ResolutorObjetosSinTipo


class ErrorResolucionNoDisponible(ErrorSeleccionNombres):
    """La vertical de la petición no dispone de resolución de nombres."""


def ElementoComoDiccionario(elemento):
    """Traduce un `Principal` u `ObjetoSecurable` a `{tipo, identificador}`."""
    if elemento is None:
        return None
    return {"tipo": elemento.tipo.value, "identificador": elemento.identificador}


def ResultadoComoDiccionario(resultado):
    """Traduce un `ResultadoResolucion` al contrato del API."""
    return {
        "nombre": resultado.nombre,
        "estado": resultado.estado.value,
        "elemento": ElementoComoDiccionario(resultado.elemento),
        "etiqueta": resultado.etiqueta,
        "candidatos": [
            {**ElementoComoDiccionario(candidato.elemento), "etiqueta": candidato.etiqueta}
            for candidato in resultado.candidatos
        ],
        "motivo": resultado.motivo,
    }


class ServicioResolucionNombres:
    """Resolución de nombres de principals y de objetos de una petición.

    Attributes:
        resolutor_principales (ResolutorPrincipales): identidad de la App.
        resolutor_objetos (ResolutorObjetos): credencial OBO del llamante.
    """

    def __init__(self, resolutor_principales, resolutor_objetos, reglas=None):
        self._resolutor_principales = resolutor_principales
        self._resolutor_objetos = resolutor_objetos
        # Resolución sin tipo (change `fronted-mejorado-revocar`): requiere las
        # reglas de separación para contar las partes de cada nombre.
        self._resolutor_sin_tipo = (
            ResolutorObjetosSinTipo(resolutor_objetos=resolutor_objetos, reglas=reglas) if reglas is not None else None
        )

    def ResolverPrincipales(self, nombres):
        """Devuelve un diccionario por nombre, en el orden recibido."""
        return [ResultadoComoDiccionario(r) for r in self._resolutor_principales.Resolver(nombres)]

    def ResolverObjetos(self, nombres, grupo):
        """Devuelve un diccionario por nombre del grupo, en el orden recibido."""
        return [ResultadoComoDiccionario(r) for r in self._resolutor_objetos.Resolver(nombres, grupo)]

    def ResolverObjetosSinTipo(self, nombres):
        """Resuelve nombres de objetos contra todos los tipos de su formato.

        Raises:
            ErrorResolucionNoDisponible: si la vertical no tiene las reglas.
        """
        if self._resolutor_sin_tipo is None:
            raise ErrorResolucionNoDisponible("La resolución sin tipo no está disponible en esta sesión.")
        return [ResultadoComoDiccionario(r) for r in self._resolutor_sin_tipo.Resolver(nombres)]
