"""Lote de revocación (change `fronted-mejorado-revocar`, tarea 4.6).

Spec `grant-revocation` y design.md D6: clasificación previa de solo lectura,
uno o varios ítems procesados de forma independiente y en el orden recibido,
resultados parciales, totales por estado, reclasificación al confirmar y
límite de ítems por lote.
"""

import pytest
from _soporte_revocacion import (
    ANA,
    DESARROLLADOR,
    LUIS,
    TABLA,
    WAREHOUSE,
    Canales,
    CrearPreFlight,
    Identidad,
    Item,
    RegistradorEventos,
)

from control_accesos.canales.simulados.canales_simulados import EscenarioSimulacion
from control_accesos.dominio.enumeraciones import EstadoItem
from control_accesos.pipeline.pipeline_revocacion import ErrorLoteRevocacion, PipelineRevocacion
from control_accesos.pipeline.pre_flight_revocacion import MotivoBloqueoRevocacion

ADMIN = Identidad(grupos=["admins"])


def _Pipeline(datos, control, limite=10, bitacora=None):
    return PipelineRevocacion(
        canal_datos=datos,
        canal_control=control,
        pre_flight=CrearPreFlight(datos, control),
        registrador_eventos=bitacora,
        limite_items_por_lote=limite,
    )


class TestClasificacionPrevia:
    def TestEjecutablesBloqueadosYPropiosSinModificarNada(self):
        propio = Item(ANA, "SELECT", TABLA)
        ajeno = Item(LUIS, "SELECT", TABLA)
        sin_autoridad = Item(LUIS, "CAN_USE", WAREHOUSE)
        datos, control = Canales(datos={TABLA: [propio, ajeno]}, control={WAREHOUSE: [sin_autoridad]})
        bitacora = RegistradorEventos()
        clasificacion = _Pipeline(datos, control, bitacora=bitacora).ClasificarLote(
            [propio, ajeno, sin_autoridad], Identidad(grupos=["Desarrollador"])
        )
        assert clasificacion.ejecutables == (propio, ajeno)
        (bloqueado,) = clasificacion.bloqueados
        assert bloqueado.item == sin_autoridad
        assert bloqueado.motivo is MotivoBloqueoRevocacion.SIN_AUTORIDAD
        assert [c.es_propio for c in clasificacion.items] == [True, False, False]
        assert datos.operaciones_ejecutadas == control.operaciones_ejecutadas == []
        assert bitacora.eventos == []

    def TestTodosBloqueadosNoHayEjecutables(self):
        item = Item(LUIS, "CAN_USE", WAREHOUSE)
        datos, control = Canales(control={WAREHOUSE: [item]})
        clasificacion = _Pipeline(datos, control).ClasificarLote([item], Identidad())
        assert not clasificacion.HayEjecutables


def TestLoteDeUnSoloItem():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    reporte = _Pipeline(datos, control).ProcesarLote([item], ADMIN)
    assert reporte.total_items == 1
    assert reporte.lineas[0].estado is EstadoItem.REVOCADO


def TestFalloIntermedioNoDetieneLosDemas():
    items = [Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA), Item(ANA, "SELECT", TABLA)]
    datos, control = Canales(datos={TABLA: list(items)})
    datos.ConfigurarEscenario(items[1], EscenarioSimulacion.OBJETO_INEXISTENTE)
    reporte = _Pipeline(datos, control).ProcesarLote(items, ADMIN)
    assert [linea.estado for linea in reporte.lineas] == [
        EstadoItem.REVOCADO,
        EstadoItem.FALLIDO,
        EstadoItem.REVOCADO,
    ]
    assert reporte.lineas[1].detalle


def TestItemsDePlanosDistintosVanPorSuCanal():
    tabla, warehouse = Item(LUIS, "SELECT", TABLA), Item(DESARROLLADOR, "CAN_USE", WAREHOUSE)
    datos, control = Canales(datos={TABLA: [tabla]}, control={WAREHOUSE: [warehouse]})
    reporte = _Pipeline(datos, control).ProcesarLote([tabla, warehouse], ADMIN)
    assert [op.item for op in datos.operaciones_ejecutadas] == [tabla]
    assert [op.item for op in control.operaciones_ejecutadas] == [warehouse]
    assert reporte.totales_por_estado[EstadoItem.REVOCADO] == 2


def TestItemQueDejoDeEstarVigenteSeInformaYLosDemasSeProcesan():
    vigente, retirado = Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)
    datos, control = Canales(datos={TABLA: [vigente, retirado]})
    pipeline = _Pipeline(datos, control)
    assert pipeline.ClasificarLote([vigente, retirado], ADMIN).ejecutables == (vigente, retirado)
    datos.ConfigurarGrantsVigentes(TABLA, [vigente])  # Retirado por fuera antes de confirmar.
    reporte = pipeline.ProcesarLote([vigente, retirado], ADMIN)
    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    assert reporte.lineas[1].ya_no_vigente
    assert [op.item for op in datos.operaciones_ejecutadas] == [vigente]


def TestAutoridadPerdidaAntesDeConfirmarNoImpideLosDemas():
    warehouse, tabla = Item(LUIS, "CAN_USE", WAREHOUSE), Item(LUIS, "SELECT", TABLA)
    administra = Item(ANA, "CAN_MANAGE", WAREHOUSE)
    datos, control = Canales(datos={TABLA: [tabla]}, control={WAREHOUSE: [warehouse, administra]})
    pipeline = _Pipeline(datos, control)
    assert pipeline.ClasificarLote([warehouse, tabla], Identidad()).ejecutables == (warehouse, tabla)
    control.ConfigurarGrantsVigentes(WAREHOUSE, [warehouse])  # Ana pierde CAN_MANAGE.
    reporte = pipeline.ProcesarLote([warehouse, tabla], Identidad())
    assert [linea.estado for linea in reporte.lineas] == [
        EstadoItem.PRIVILEGIOS_INSUFICIENTES,
        EstadoItem.REVOCADO,
    ]
    assert control.operaciones_ejecutadas == []


def TestTotalesPorEstado():
    revocados = [Item(LUIS, "SELECT", TABLA), Item(ANA, "SELECT", TABLA)]
    fallido = Item(LUIS, "MODIFY", TABLA)
    insuficiente = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(datos={TABLA: [*revocados, fallido]}, control={WAREHOUSE: [insuficiente]})
    datos.ConfigurarEscenario(fallido, EscenarioSimulacion.OBJETO_INEXISTENTE)
    reporte = _Pipeline(datos, control).ProcesarLote([*revocados, fallido, insuficiente], Identidad())
    assert reporte.total_items == 4
    assert reporte.totales_por_estado == {
        EstadoItem.REVOCADO: 2,
        EstadoItem.FALLIDO: 1,
        EstadoItem.PRIVILEGIOS_INSUFICIENTES: 1,
    }


def TestSeProcesaEnElOrdenRecibido():
    orden = []

    def Espiar(canal):
        original = canal.EjecutarRevocacion

        def EjecutarRevocacion(item):
            orden.append(item)
            return original(item)

        canal.EjecutarRevocacion = EjecutarRevocacion

    items = [Item(DESARROLLADOR, "CAN_USE", WAREHOUSE), Item(LUIS, "SELECT", TABLA), Item(LUIS, "CAN_USE", WAREHOUSE)]
    datos, control = Canales(datos={TABLA: [items[1]]}, control={WAREHOUSE: [items[0], items[2]]})
    Espiar(datos)
    Espiar(control)
    reporte = _Pipeline(datos, control).ProcesarLote(items, ADMIN)
    assert orden == items
    assert [linea.item for linea in reporte.lineas] == items


class TestLimites:
    def TestLoteVacioSeRechazaSinClasificar(self):
        datos, control = Canales()
        for operacion in ("ClasificarLote", "ProcesarLote"):
            with pytest.raises(ErrorLoteRevocacion, match="al menos un ítem"):
                getattr(_Pipeline(datos, control), operacion)([], ADMIN)
        assert datos.lecturas == control.lecturas == []

    def TestLotePorEncimaDelMaximoIndicaMaximoYCantidad(self):
        items = [Item(LUIS, f"PRIV_{n}", TABLA) for n in range(3)]
        datos, control = Canales(datos={TABLA: items})
        for operacion in ("ClasificarLote", "ProcesarLote"):
            with pytest.raises(ErrorLoteRevocacion) as error:
                getattr(_Pipeline(datos, control, limite=2), operacion)(items, ADMIN)
            assert "2" in str(error.value) and "3" in str(error.value)
        assert datos.lecturas == [] and datos.operaciones_ejecutadas == []

    def TestEnElLimiteSeAcepta(self):
        items = [Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)]
        datos, control = Canales(datos={TABLA: items})
        assert _Pipeline(datos, control, limite=2).ProcesarLote(items, ADMIN).total_items == 2
