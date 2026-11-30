"""Flujos de H5 sobre la pantalla con dobles (change `ui-uso-real`, tarea 5.3).

Observaciones 2 (sin falsos bloqueos en datos), 3 (ni en control), 5 (volúmenes
y external locations) y 6 (ambos cómputos serverless). El descubrimiento usa los
adaptadores de producción sobre clientes SDK falsos.
"""

import pytest

from _soporte_vertical_app import (
    AbrirPantalla,
    ClientePermisos,
    DescubrimientoReal,
    Elegir,
    EntradaSdk,
    Identidad,
    PrepararExtremos,
    SesionSqlFalsa,
)
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos

DESTINO = "destino@example.com"


def _Pantalla(monkeypatch, identidad, sesion=None):
    app = PrepararExtremos(
        monkeypatch,
        identidad,
        cliente=ClientePermisos([EntradaSdk("admins")]),
        canal_datos=CanalSqlDatos(sesion or SesionSqlFalsa()),
        descubrimiento=DescubrimientoReal(),
    )
    pantalla = AbrirPantalla()
    Elegir(pantalla, "multiselect", "principales::usuario", [DESTINO])
    return app, pantalla


def _Previsualizar(pantalla, clave_objetos, objetos, tipo, privilegio):
    Elegir(pantalla, "multiselect", clave_objetos, objetos)
    Elegir(pantalla, "multiselect", f"privilegios::{tipo}", [privilegio])
    pantalla.button(key="previsualizar").click().run()
    return pantalla.dataframe[0].value


def TestPropietarioSinGrantVisibleNoQuedaBloqueado(monkeypatch):
    sesion = SesionSqlFalsa()
    _, pantalla = _Pantalla(monkeypatch, Identidad(), sesion)
    Elegir(pantalla, "selectbox", "tipo_objeto", "tabla_delta")
    Elegir(pantalla, "selectbox", "catalogo", "ventas")
    Elegir(pantalla, "selectbox", "esquema::ventas", "oro")

    filas = _Previsualizar(
        pantalla, "objetos::tabla_delta::ventas::oro", ["ventas.oro.t1"],
        "tabla_delta", "SELECT",
    )

    assert list(filas["estado"]) == ["ejecutable"]
    assert list(filas["indicacion"]) == ["no determinada; decide Unity Catalog"]
    pantalla.button(key="confirmar").click().run()
    assert list(pantalla.dataframe[-1].value["estado"]) == ["otorgado"]
    assert any(s.startswith("GRANT") for s in sesion.sentencias)


@pytest.mark.parametrize(
    "tipo, identificador",
    [
        ("computo_serverless", "id-int"),
        ("computo_serverless", "id-aut"),
        ("databricks_app", "mi-app"),
        ("uso_token", "workspace"),
    ],
)
def TestAdministradorNoQuedaBloqueadoEnControl(monkeypatch, tipo, identificador):
    app, pantalla = _Pantalla(monkeypatch, Identidad("admins"))
    Elegir(pantalla, "selectbox", "tipo_objeto", tipo)

    filas = _Previsualizar(
        pantalla, f"objetos::{tipo}::None::None", [identificador], tipo, "CAN_USE"
    )

    assert list(filas["estado"]) == ["ejecutable"]
    pantalla.button(key="confirmar").click().run()
    assert list(pantalla.dataframe[-1].value["estado"]) == ["otorgado"]
    assert len(app.cliente.escrituras) == 1


def TestSeOfrecenAmbosComputosServerlessConSuNombre(monkeypatch):
    _, pantalla = _Pantalla(monkeypatch, Identidad("admins"))
    Elegir(pantalla, "selectbox", "tipo_objeto", "computo_serverless")

    opciones = pantalla.multiselect(
        key="objetos::computo_serverless::None::None"
    ).options

    assert opciones == ["Interactivo (id-int)", "Automatizado (id-aut)"]


def TestSeListanLosVolumenesDelEsquema(monkeypatch):
    _, pantalla = _Pantalla(monkeypatch, Identidad())
    Elegir(pantalla, "selectbox", "tipo_objeto", "volumen")
    Elegir(pantalla, "selectbox", "catalogo", "ventas")
    Elegir(pantalla, "selectbox", "esquema::ventas", "oro")

    assert pantalla.multiselect(
        key="objetos::volumen::ventas::oro"
    ).options == ["ventas.oro.archivos"]


def TestSeListanLasExternalLocations(monkeypatch):
    _, pantalla = _Pantalla(monkeypatch, Identidad())
    Elegir(pantalla, "selectbox", "tipo_objeto", "external_location")

    assert pantalla.multiselect(
        key="objetos::external_location::None::None"
    ).options == ["zona_externa"]
