"""El broker conectado en la composición de la App (change `ui-uso-real`, 2.7).

Cada escritura del plano de control pasa por `AutorizadorBroker`, además del
pre-flight; la ruta CLI/lote no lo usa.
"""

import pytest

from _soporte_vertical_api import (
    ClientePermisos,
    ComponerVertical,
    EntradaSdk,
    Identidad,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal

DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)


def _Ejecutar(app, identidad, tipo=TipoObjeto.SQL_WAREHOUSE):
    controlador = app.vertical.controlador
    controlador.SeleccionarTipo(tipo)
    controlador.SeleccionarObjetos([ObjetoSecurable("obj-1", tipo)])
    controlador.SeleccionarPrivilegios(["CAN_USE"])
    controlador.SeleccionarPrincipales([DESTINO])
    controlador.Previsualizar(identidad)
    return controlador.ConfirmarYEejecutar(identidad)


@pytest.mark.parametrize(
    "tipo", [TipoObjeto.SQL_WAREHOUSE, TipoObjeto.DATABRICK_APP]
)
def TestConAutoridadVigenteSeEscribe(monkeypatch, tipo):
    identidad = Identidad("equipo")
    app = ComponerVertical(
        monkeypatch, identidad, ClientePermisos([EntradaSdk("equipo")])
    )

    (fila,) = _Ejecutar(app, identidad, tipo)

    assert fila.estado == "otorgado", fila.detalle
    assert len(app.cliente.escrituras) == 1


@pytest.mark.parametrize(
    "tipo", [TipoObjeto.SQL_WAREHOUSE, TipoObjeto.DATABRICK_APP]
)
def TestAutoridadRetiradaTrasElPreFlightBloqueaSinEscribir(monkeypatch, tipo):
    """Lecturas: previsualización y pre-flight con autoridad; escritura sin ella."""
    identidad = Identidad("equipo")
    con_autoridad = [EntradaSdk("equipo")]
    app = ComponerVertical(
        monkeypatch,
        identidad,
        ClientePermisos(con_autoridad, con_autoridad, []),
    )

    (fila,) = _Ejecutar(app, identidad, tipo)

    assert fila.estado == "privilegios_insuficientes"
    assert "modo broker" in fila.detalle
    assert app.cliente.escrituras == []


def TestLaRutaCliNoUsaElBroker():
    """El pipeline sin composición de la App no importa el autorizador."""
    import inspect

    from control_accesos.pipeline import pipeline_grants
    from control_accesos.ui import fabrica_contexto

    for modulo in (pipeline_grants, fabrica_contexto):
        assert "AutorizadorBroker" not in inspect.getsource(modulo)
