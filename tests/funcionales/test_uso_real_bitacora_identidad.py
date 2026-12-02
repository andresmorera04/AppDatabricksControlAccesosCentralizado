"""Identidad de ejecución declarada en la bitácora (tarea 7.3, D15).

Se ejercita la composición de la App: Unity Catalog y Databricks Apps escriben
con la credencial del llamante; el resto del plano de control, con el service
principal.
"""

import pytest

from _soporte_vertical_api import (
    ClientePermisos,
    ComponerVertical,
    EntradaSdk,
    Identidad,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.pipeline.pipeline_grants import (
    IDENTIDAD_EJECUCION_APP,
    PipelineGrants,
)
from control_accesos.pipeline.reporte_lote import AgregadorReporteLotePython

APP = "ejecución: identidad de la App"
LLAMANTE = "ejecución: credencial del llamante"
DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)


def _Evento(monkeypatch, objeto, privilegio, cliente=None):
    identidad = Identidad("equipo")
    app = ComponerVertical(
        monkeypatch, identidad,
        cliente=cliente or ClientePermisos([EntradaSdk("equipo")]),
    )
    controlador = app.vertical.controlador
    controlador.SeleccionarTipo(objeto.tipo)
    controlador.SeleccionarObjetos([objeto])
    controlador.SeleccionarPrivilegios([privilegio])
    controlador.SeleccionarPrincipales([DESTINO])
    controlador.Previsualizar(identidad)
    controlador.ConfirmarYEejecutar(identidad)
    return app.bitacora.eventos


@pytest.mark.parametrize(
    "tipo",
    [
        TipoObjeto.COMPUTO_CLASICO,
        TipoObjeto.COMPUTO_SERVERLESS,
        TipoObjeto.SQL_WAREHOUSE,
        TipoObjeto.USO_TOKEN,
    ],
)
def TestElPlanoDeControlDelServicePrincipalDeclaraLaApp(monkeypatch, tipo):
    privilegio = (
        "CAN_ATTACH_TO" if tipo is TipoObjeto.COMPUTO_CLASICO else "CAN_USE"
    )

    _evento_item, evento = _Evento(
        monkeypatch, ObjetoSecurable("obj-1", tipo), privilegio
    )

    assert APP in evento["detalle"] and LLAMANTE not in evento["detalle"]


@pytest.mark.parametrize(
    "objeto, privilegio",
    [
        (ObjetoSecurable("c.e.t", TipoObjeto.TABLA_DELTA), "SELECT"),
        (ObjetoSecurable("c", TipoObjeto.CATALOGO), "USE CATALOG"),
        (ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP), "CAN_USE"),
    ],
    ids=["tabla", "catalogo", "databricks_app"],
)
def TestUnityCatalogYAppsDeclaranLaCredencialDelLlamante(
    monkeypatch, objeto, privilegio
):
    _evento_item, evento = _Evento(monkeypatch, objeto, privilegio)

    assert LLAMANTE in evento["detalle"]
    assert "identidad de la App" not in evento["detalle"]


def TestLaBaseDeAutoridadSeConservaEnDatabricksApps(monkeypatch):
    _evento_item, evento = _Evento(
        monkeypatch,
        ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP),
        "CAN_USE",
    )

    assert "autoridad: nivel de administración" in evento["detalle"]


def TestElBloqueoDelBrokerNoDeclaraIdentidad(monkeypatch):
    # Autorizado al previsualizar; la autoridad desaparece antes de escribir.
    cliente = ClientePermisos(
        [EntradaSdk("equipo")], [EntradaSdk("equipo")], []
    )

    _evento_item, evento = _Evento(
        monkeypatch,
        ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE),
        "CAN_USE",
        cliente=cliente,
    )

    assert evento["resultado"] == "sin_otorgados"
    assert cliente.escrituras == []
    assert "ejecución:" not in evento["detalle"]
    assert "autoridad:" not in evento["detalle"]


class Bitacora:
    def __init__(self):
        self.eventos = []

    def Registrar(self, **evento):
        self.eventos.append(evento)


def TestUnEventoMixtoDeclaraAmbasIdentidades():
    bitacora = Bitacora()
    pipeline = PipelineGrants(
        canal_datos=CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
        agregador_lote=AgregadorReporteLotePython(),
        identidad_ejecucion=IDENTIDAD_EJECUCION_APP,
        registrador_eventos=bitacora,
    )

    # Cada privilegio es válido en un solo plano: el resto queda bloqueado.
    pipeline.ProcesarLoteDesdeEntradas(
        [DESTINO],
        ["MANAGE", "CAN_MANAGE"],
        [
            ObjetoSecurable("c.e.t", TipoObjeto.TABLA_DELTA),
            ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE),
        ],
    )

    consolidado = bitacora.eventos[-1]["detalle"]
    assert (
        "ejecución: credencial del llamante; identidad de la App" in consolidado
    )
