"""Modelos del inventario de privilegios directos (change `fronted-mejorado-revocar`).

Contrato de lo que el inventario entrega a la API y a la pantalla Revocar
accesos: entradas granulares (un privilegio de un principal sobre un objeto)
con su origen y su revocabilidad, el alcance aplicado al llamante y los
avisos (fuentes fallidas, rol no determinado y posible incompleto).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from control_accesos.dominio.modelos import ItemGrant


class OrigenEntrada(Enum):
    """Origen de un privilegio según la bitácora de la App."""

    APP = "app"
    EXTERNO = "externo"
    NO_DETERMINADO = "no_determinado"


class AlcanceDatos(Enum):
    """Alcance aplicado al llamante en el plano de datos."""

    TODO = "todo"
    POSEE_O_ADMINISTRA = "posee_o_administra"


# Niveles del plano de control que son propiedad y no se revocan (design.md D9).
NIVELES_PROPIEDAD = ("IS_OWNER",)

MOTIVO_PROPIEDAD = "Es la propiedad del objeto: no se retira por esta vía; debe transferirse desde el propio objeto."


@dataclass(frozen=True)
class EntradaInventario:
    """Un privilegio directo de un principal sobre un objeto.

    Attributes:
        grant (ItemGrant): principal, privilegio y objeto.
        origen (OrigenEntrada): «App», «Externo» o no determinado.
        revocable (bool): False para la propiedad.
        motivo_no_revocable (str | None): por qué no puede revocarse.
    """

    grant: ItemGrant
    origen: OrigenEntrada = OrigenEntrada.NO_DETERMINADO
    revocable: bool = True
    motivo_no_revocable: Optional[str] = None

    @classmethod
    def Desde(cls, grant, origen):
        """Construye la entrada marcando la propiedad como no revocable."""
        if grant.privilegio in NIVELES_PROPIEDAD:
            return cls(grant=grant, origen=origen, revocable=False, motivo_no_revocable=MOTIVO_PROPIEDAD)
        return cls(grant=grant, origen=origen)


@dataclass(frozen=True)
class ResultadoInventario:
    """Resultado de una consulta del inventario.

    Attributes:
        entradas (tuple[EntradaInventario, ...]): entradas visibles.
        alcance_datos (AlcanceDatos): alcance aplicado en el plano de datos.
        fuentes_fallidas (tuple[FuenteFallida, ...]): fuentes que fallaron.
        tipos_no_consultados (tuple[TipoObjeto, ...]): tipos sin consultar.
        rol_no_determinado (bool): no pudo determinarse si es administrador
            del metastore; se trató como no administrador.
        avisos_incompleto (tuple[str, ...]): por qué puede estar incompleto.
        origen_no_determinado (bool): la bitácora no pudo consultarse.
        nombres_objetos (dict[ObjetoSecurable, str]): nombre legible de los
            objetos del plano de control de las entradas, cuando se conoce
            (tarea 7.11); los del plano de datos ya se identifican por nombre.
    """

    entradas: tuple = ()
    alcance_datos: AlcanceDatos = AlcanceDatos.POSEE_O_ADMINISTRA
    fuentes_fallidas: tuple = ()
    tipos_no_consultados: tuple = ()
    rol_no_determinado: bool = False
    avisos_incompleto: tuple = ()
    origen_no_determinado: bool = False
    nombres_objetos: dict = field(default_factory=dict, hash=False)

    @property
    def vacio(self):
        """Sin entradas y sin fallos: ausencia real de privilegios."""
        return not self.entradas and not self.fuentes_fallidas

    @property
    def posiblemente_incompleto(self):
        return bool(self.avisos_incompleto or self.fuentes_fallidas or self.tipos_no_consultados)
