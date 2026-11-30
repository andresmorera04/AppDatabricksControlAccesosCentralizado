"""Verificación que no aborta la operación (change `ui-uso-real`, tarea 6.1).

Con la decisión delegada, un ítem puede ejecutarse sobre un objeto cuyos
otorgamientos no se pueden leer; ese fallo es del ítem, nunca del lote.
"""

from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import (
    EstadoItem,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.modelos import (
    ItemGrant,
    ObjetoSecurable,
    Principal,
    ResultadoItem,
)
from control_accesos.pipeline.verificador import Verificador

DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
ILEGIBLE = ItemGrant(DESTINO, "SELECT", ObjetoSecurable("c.e.a", TipoObjeto.TABLA_DELTA))
LEGIBLE = ItemGrant(DESTINO, "SELECT", ObjetoSecurable("c.e.b", TipoObjeto.TABLA_DELTA))


class CanalConUnaLecturaRota(CanalDatosSimulado):
    def ListarGrantsVigentes(self, objeto):
        if objeto == ILEGIBLE.objeto:
            raise RuntimeError("TABLE_OR_VIEW_NOT_FOUND")
        return [LEGIBLE]


class RegistroErrores:
    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, **datos):
        self.registros.append((str(excepcion), datos))


def TestElFalloDeLecturaEsDelItemYNoDelLote():
    errores = RegistroErrores()
    verificador = Verificador(
        canal_datos=CanalConUnaLecturaRota(),
        canal_control=CanalControlSimulado(),
        registrador_errores=errores,
    )

    fallido, otorgado = verificador.Verificar(
        [ResultadoItem.Otorgado(ILEGIBLE), ResultadoItem.Otorgado(LEGIBLE)]
    )

    assert fallido.estado is EstadoItem.FALLIDO
    for fragmento in ("no se pudo verificar", "c.e.a", "TABLE_OR_VIEW_NOT_FOUND"):
        assert fragmento in fallido.detalle
    assert otorgado.estado is EstadoItem.OTORGADO
    assert errores.registros[0][1]["modulo"] == "pipeline"


def TestSinBitacoraElItemFallaIgualDeFormaControlada():
    verificador = Verificador(
        canal_datos=CanalConUnaLecturaRota(),
        canal_control=CanalControlSimulado(),
    )

    (fallido,) = verificador.Verificar([ResultadoItem.Otorgado(ILEGIBLE)])

    assert fallido.estado is EstadoItem.FALLIDO
