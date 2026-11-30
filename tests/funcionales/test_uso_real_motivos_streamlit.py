"""Confirmación persistente y motivos comprensibles (change `ui-uso-real`, 5.4).

Observación 7 de H5 (la confirmación nunca ejecutaba) y sustitución de nombres
de excepción por motivos en español (design.md D6 y D12).
"""

import control_accesos.ui.composicion as composicion
from _soporte_vertical_app import (
    AbrirPantalla,
    Claves,
    ClientePermisos,
    Descubrimiento,
    Elegir,
    EntradaSdk,
    Identidad,
    PrepararExtremos,
)

CLAVE_ESTADO = "estado_confirmacion"
OBJETOS_WAREHOUSE = "objetos::sql_warehouse::None::None"


def _Pantalla(monkeypatch, identidad=None, cliente=None, descubrimiento=None):
    app = PrepararExtremos(
        monkeypatch,
        identidad or Identidad("admins"),
        cliente=cliente,
        descubrimiento=descubrimiento or Descubrimiento(),
    )
    return app, AbrirPantalla()


def _PrevisualizarWarehouse(pantalla):
    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")
    Elegir(pantalla, "multiselect", OBJETOS_WAREHOUSE, ["wh-1"])
    Elegir(pantalla, "multiselect", "privilegios::sql_warehouse", ["CAN_USE"])
    pantalla.button(key="previsualizar").click().run()


def _Textos(pantalla, tipo):
    return [elemento.value for elemento in getattr(pantalla, tipo)]


def TestConfirmarEnLaInteraccionSiguienteEjecutaUnaVez(monkeypatch):
    app, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)

    pantalla.button(key="confirmar").click().run()

    assert len(app.cliente.escrituras) == 1, _Textos(pantalla, "warning")
    assert list(pantalla.dataframe[-1].value["estado"]) == ["otorgado"]
    assert app.bitacora.eventos, "La ejecución deja evento en la bitácora."

    pantalla.run()
    assert "confirmar" not in Claves(pantalla, "button")
    assert len(app.cliente.escrituras) == 1


def TestCambiarLaSeleccionInvalidaLaPrevisualizacion(monkeypatch):
    app, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)

    Elegir(pantalla, "multiselect", "principales::usuario", ["primero@example.com"])
    assert "confirmar" not in Claves(pantalla, "button")

    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    assert "confirmar" not in Claves(pantalla, "button")
    assert app.cliente.escrituras == []


def TestLaSesionNoGuardaCredenciales(monkeypatch):
    _, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)

    estado = pantalla.session_state[CLAVE_ESTADO]

    assert set(vars(estado)) == {
        "_huella", "_identidad", "_clasificacion", "_consumida",
    }
    volcado = repr(vars(estado)).lower()
    assert not any(m in volcado for m in ("token", "bearer", "secret", "client"))


def TestSeleccionIncompletaSeExplicaEnEspanol(monkeypatch):
    _, pantalla = _Pantalla(monkeypatch)

    pantalla.button(key="previsualizar").click().run()

    (aviso,) = _Textos(pantalla, "warning")
    assert "al menos un principal" in aviso
    assert "Error" not in aviso


def TestElFalloDeComposicionMuestraElMotivo(monkeypatch):
    PrepararExtremos(monkeypatch, Identidad())

    def Fallar(**_):
        raise RuntimeError("No llegó la credencial del usuario. Bearer abc123")

    monkeypatch.setattr(composicion, "FabricaContextoLlamante", Fallar)
    pantalla = AbrirPantalla()

    (error,) = _Textos(pantalla, "error")
    assert "No llegó la credencial del usuario" in error
    assert "RuntimeError" not in error and "abc123" not in error


def TestElFalloTecnicoIdentificaObjetoOperacionYCausa(monkeypatch):
    cliente = ClientePermisos([EntradaSdk("admins")])

    def Rechazar(*args, **kwargs):
        raise RuntimeError("[INVALID_PARAMETER_VALUE] exactly one owner required")

    cliente.api_client.do = Rechazar
    _, pantalla = _Pantalla(monkeypatch, cliente=cliente)
    _PrevisualizarWarehouse(pantalla)

    pantalla.button(key="confirmar").click().run()

    (motivo,) = pantalla.dataframe[-1].value["motivo"]
    for fragmento in (
        "Fallo técnico", "CAN_USE", "wh-1", "segundo@example.com",
        "exactly one owner required",
    ):
        assert fragmento in motivo


def TestElRechazoPorAutoridadSeDistingue(monkeypatch):
    _, pantalla = _Pantalla(
        monkeypatch,
        identidad=Identidad("equipo"),
        cliente=ClientePermisos([EntradaSdk("admins")]),
    )
    _PrevisualizarWarehouse(pantalla)

    (motivo,) = pantalla.dataframe[0].value["motivo"]
    assert motivo.startswith("Rechazo por autoridad")
    assert "ni directo ni heredado" in motivo
    assert pantalla.button(key="confirmar").disabled


def TestUnFalloDeListadoNoQuedaOcultoPorElSiguiente(monkeypatch):
    class SinPrincipales(Descubrimiento):
        def DescubrirUsuarios(self):
            raise RuntimeError("listado denegado")

    _, pantalla = _Pantalla(monkeypatch, descubrimiento=SinPrincipales())
    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")

    assert any("listado denegado" in e for e in _Textos(pantalla, "error"))
    assert pantalla.button(key="previsualizar").disabled
