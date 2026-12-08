"""Bitácora de la revocación (change `fronted-mejorado-revocar`, tarea 4.5).

Delta de `audit-logging` y design.md D5: un evento estructurado por ítem
intentado (revocado o no completado) con su origen, su identidad de ejecución
y el usuario llamante, y un evento consolidado por confirmación con la acción
`procesar_lote_revocacion`. Los ítems que ya no estaban vigentes no se
registran, y un fallo de la bitácora no oculta el resultado.
"""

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
    RegistradorErrores,
    RegistradorEventos,
)

from control_accesos.canales.simulados.canales_simulados import EscenarioSimulacion
from control_accesos.dominio.enumeraciones import EstadoItem
from control_accesos.pipeline.pipeline_revocacion import (
    ACCION_PROCESAR_LOTE_REVOCACION,
    PipelineRevocacion,
)

ANA_ADMIN = Identidad(grupos=["admins"])


def _Pipeline(datos, control, bitacora, **opciones):
    return PipelineRevocacion(
        canal_datos=datos,
        canal_control=control,
        pre_flight=CrearPreFlight(datos, control),
        registrador_eventos=bitacora,
        identidad_ejecucion="app",
        **opciones,
    )


def _PorItem(bitacora):
    return [evento for evento in bitacora.eventos if evento["principal"] is not None]


def _Consolidados(bitacora):
    return [evento for evento in bitacora.eventos if evento["principal"] is None]


def TestItemRevocadoQuedaRegistradoConTodosSusCampos():
    item = Item(DESARROLLADOR, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora, origen_de=lambda i: "externo").ProcesarLote([item], ANA_ADMIN)
    (evento,) = _PorItem(bitacora)
    assert evento == {
        "accion": ACCION_PROCESAR_LOTE_REVOCACION,
        "usuario": "ana@empresa.com",
        "detalle": evento["detalle"],
        "resultado": "revocado",
        "operacion": "revocar",
        "principal": "Desarrollador",
        "tipo_principal": "grupo",
        "objeto": "wh-1",
        "tipo_objeto": "sql_warehouse",
        "privilegio": "CAN_USE",
        "identidad_ejecucion": "app",
        "origen_privilegio": "externo",
    }
    assert "Desarrollador - CAN_USE - wh-1 - revocado" in evento["detalle"]


def TestUsuarioEsElLlamanteNuncaElServicePrincipal():
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([item], ANA_ADMIN)
    assert {evento["usuario"] for evento in bitacora.eventos} == {"ana@empresa.com"}


def TestEventoConsolidadoDeLaConfirmacionAunConUnSoloItem():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([item], ANA_ADMIN)
    (consolidado,) = _Consolidados(bitacora)
    assert consolidado["accion"] == ACCION_PROCESAR_LOTE_REVOCACION
    assert consolidado["operacion"] == "revocar"
    assert consolidado["resultado"] == "revocado"
    assert "1 ítem(s) procesado(s)" in consolidado["detalle"]
    assert bitacora.eventos[-1] is consolidado, "El consolidado va después de los eventos por ítem."


def TestIntentoNoCompletadoQuedaRegistradoConSuResultado():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    datos.ConfigurarEscenario(item, EscenarioSimulacion.PERMISO_DENEGADO)
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([item], ANA_ADMIN)
    (evento,) = _PorItem(bitacora)
    assert evento["resultado"] == "privilegios_insuficientes"
    assert evento["identidad_ejecucion"] == "llamante"
    assert _Consolidados(bitacora)[0]["resultado"] == "sin_revocados"


def TestSinAutoridadAlConfirmarSeRegistraComoIntentoSinIdentidadDeEjecucion():
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([item], Identidad(grupos=["Desarrollador"]))
    (evento,) = _PorItem(bitacora)
    assert evento["resultado"] == "privilegios_insuficientes"
    assert evento["identidad_ejecucion"] is None


def TestItemQueYaNoEstabaVigenteNoSeRegistra():
    vigente, retirado = Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)
    datos, control = Canales(datos={TABLA: [vigente]})
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([vigente, retirado], ANA_ADMIN)
    assert [evento["privilegio"] for evento in _PorItem(bitacora)] == ["SELECT"]
    assert "1 ítem(s) procesado(s)" in _Consolidados(bitacora)[0]["detalle"]


def TestSinNingunIntentoNoHayEventos():
    # El llamante tiene MANAGE (ve todas las filas): la ausencia es «ya no vigente».
    datos, control = Canales(datos={TABLA: [Item(ANA, "MANAGE", TABLA)]})
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([Item(LUIS, "SELECT", TABLA)], ANA_ADMIN)
    assert bitacora.eventos == []


def TestResultadoParcialEnElConsolidado():
    ok, mal = Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)
    datos, control = Canales(datos={TABLA: [ok, mal]})
    datos.ConfigurarEscenario(mal, EscenarioSimulacion.OBJETO_INEXISTENTE)
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([ok, mal], ANA_ADMIN)
    consolidado = _Consolidados(bitacora)[0]
    assert consolidado["resultado"] == "parcial"
    assert "revocado=1" in consolidado["detalle"] and "fallido=1" in consolidado["detalle"]


def TestFalloDeLaBitacoraNoOcultaElResultado():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    errores = RegistradorErrores()
    reporte = _Pipeline(datos, control, RegistradorEventos(fallar=True), registrador_errores=errores).ProcesarLote(
        [item], ANA_ADMIN
    )
    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    assert len(errores.errores) == 2, "Se registran el fallo del evento por ítem y el del consolidado."


def TestSinIdentidadElUsuarioQuedaNulo():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    bitacora = RegistradorEventos()
    _Pipeline(datos, control, bitacora).ProcesarLote([item], None)
    assert {evento["usuario"] for evento in bitacora.eventos} == {None}
