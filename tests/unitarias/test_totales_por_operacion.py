"""Totales por estado según la operación (change `fronted-mejorado-revocar`, tarea 2.3).

El estado `revocado` es exclusivo de las revocaciones (design.md D2): los
agregados de un otorgamiento conservan exactamente sus tres estados y los de
una revocación presentan `revocado`, `fallido` y `privilegios_insuficientes`.
"""

from control_accesos.dominio.enumeraciones import (
    ESTADOS_OTORGAMIENTO,
    ESTADOS_REVOCACION,
    EstadoItem,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.pipeline.reportador import LineaReporte, ReporteGrant
from control_accesos.pipeline.reporte_lote import AgregadorReporteLotePython
from control_accesos.ui.presentador import PresentadorGrantsUi


def _Linea(estado, detalle=None):
    item = ItemGrant(
        principal=Principal(identificador="grupo_ventas", tipo=TipoPrincipal.GRUPO),
        privilegio="SELECT",
        objeto=ObjetoSecurable(identificador="ventas.core.clientes", tipo=TipoObjeto.TABLA_DELTA),
    )
    return LineaReporte(item=item, estado=estado, detalle=detalle, trazabilidad=())


def TestConjuntosDeEstadosPorOperacion():
    assert ESTADOS_OTORGAMIENTO == (
        EstadoItem.OTORGADO,
        EstadoItem.FALLIDO,
        EstadoItem.PRIVILEGIOS_INSUFICIENTES,
    )
    assert ESTADOS_REVOCACION == (
        EstadoItem.REVOCADO,
        EstadoItem.FALLIDO,
        EstadoItem.PRIVILEGIOS_INSUFICIENTES,
    )


def TestTotalesDeOtorgamientoSinCambios():
    """Un lote de otorgamiento no gana la clave `revocado`."""
    reporte = AgregadorReporteLotePython().Agregar(
        ReporteGrant(lineas=(_Linea(EstadoItem.OTORGADO), _Linea(EstadoItem.FALLIDO, "x")))
    )
    assert set(reporte.totales_por_estado) == set(ESTADOS_OTORGAMIENTO)
    totales = PresentadorGrantsUi().PresentarTotales(reporte)
    assert totales == {
        "total_items": 2,
        "totales_por_estado": {"otorgado": 1, "fallido": 1, "privilegios_insuficientes": 0},
    }


def TestTotalesDeRevocacion():
    """Un lote de revocación cuenta `revocado` y presenta sus tres estados."""
    reporte = AgregadorReporteLotePython(estados=ESTADOS_REVOCACION).Agregar(
        ReporteGrant(
            lineas=(
                _Linea(EstadoItem.REVOCADO),
                _Linea(EstadoItem.REVOCADO),
                _Linea(EstadoItem.FALLIDO, "sigue vigente"),
                _Linea(EstadoItem.PRIVILEGIOS_INSUFICIENTES, "sin autoridad"),
            )
        )
    )
    assert reporte.total_items == 4
    assert reporte.totales_por_estado == {
        EstadoItem.REVOCADO: 2,
        EstadoItem.FALLIDO: 1,
        EstadoItem.PRIVILEGIOS_INSUFICIENTES: 1,
    }
    totales = PresentadorGrantsUi().PresentarTotales(reporte)
    assert totales["totales_por_estado"] == {"revocado": 2, "fallido": 1, "privilegios_insuficientes": 1}


def TestRevocacionVaciaConCeros():
    reporte = AgregadorReporteLotePython(estados=ESTADOS_REVOCACION).Agregar(ReporteGrant(lineas=()))
    assert PresentadorGrantsUi().PresentarTotales(reporte)["totales_por_estado"] == {
        "revocado": 0,
        "fallido": 0,
        "privilegios_insuficientes": 0,
    }
