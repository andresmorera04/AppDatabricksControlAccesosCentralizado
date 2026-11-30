"""Pantalla de selección con `streamlit.testing` (change `ui-uso-real`, 5.2).

Reproduce las observaciones 1 (selectores en cascada, sin texto libre) y 4
(principal filtrado por tipo y realmente usado) sobre `app.py`.
"""

from _soporte_vertical_app import (
    AbrirPantalla,
    Claves,
    Descubrimiento,
    Elegir,
    Identidad,
    PrepararExtremos,
)


def _Pantalla(monkeypatch):
    PrepararExtremos(monkeypatch, Identidad(), descubrimiento=Descubrimiento())
    return AbrirPantalla()


def _ElegirTabla(pantalla, catalogo="ventas", esquema="oro"):
    Elegir(pantalla, "selectbox", "tipo_objeto", "tabla_delta")
    Elegir(pantalla, "selectbox", "catalogo", catalogo)
    Elegir(pantalla, "selectbox", f"esquema::{catalogo}", esquema)
    return f"objetos::tabla_delta::{catalogo}::{esquema}"


def TestNoHayCamposDeTextoLibre(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    _ElegirTabla(pantalla)

    assert len(pantalla.text_input) == 0


def TestLaCascadaApareceSegunSeElige(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "tabla_delta")
    assert "catalogo" in Claves(pantalla, "selectbox")
    assert not [c for c in Claves(pantalla, "selectbox") if c.startswith("esquema")]

    Elegir(pantalla, "selectbox", "catalogo", "ventas")
    assert pantalla.selectbox(key="esquema::ventas").options == ["oro", "plata"]
    assert not [c for c in Claves(pantalla, "multiselect") if c.startswith("objetos")]

    Elegir(pantalla, "selectbox", "esquema::ventas", "oro")
    objetos = pantalla.multiselect(key="objetos::tabla_delta::ventas::oro")
    assert objetos.options == ["ventas.oro.t1", "ventas.oro.t2"]


def TestElTipoEsquemaOfreceEsquemasComoSeleccionMultiple(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "esquema")
    Elegir(pantalla, "selectbox", "catalogo", "ventas")

    clave = "objetos::esquema::ventas::None"
    assert pantalla.multiselect(key=clave).options == ["ventas.oro", "ventas.plata"]


def TestUnTipoSinContenedorListaDirectamente(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")

    assert "catalogo" not in Claves(pantalla, "selectbox")
    assert "objetos::sql_warehouse::None::None" in Claves(pantalla, "multiselect")


def TestCambiarElCatalogoDescartaEsquemaYObjetos(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    clave = _ElegirTabla(pantalla)
    Elegir(pantalla, "multiselect", clave, ["ventas.oro.t1"])

    Elegir(pantalla, "selectbox", "catalogo", "finanzas")

    assert pantalla.selectbox(key="esquema::finanzas").value is None
    assert not [c for c in Claves(pantalla, "multiselect") if c.startswith("objetos")]


def TestUnContenedorVacioAvisaSinOpcionFicticia(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "tabla_delta")
    Elegir(pantalla, "selectbox", "catalogo", "vacio")

    assert any("No hay esquemas" in aviso.value for aviso in pantalla.info)
    assert not [c for c in Claves(pantalla, "selectbox") if c.startswith("esquema")]


def TestLosPrincipalesSeFiltranPorTipo(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    assert pantalla.multiselect(key="principales::usuario").options == list(
        Descubrimiento.USUARIOS
    )

    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    Elegir(pantalla, "selectbox", "tipo_principal", "grupo")

    grupos = pantalla.multiselect(key="principales::grupo")
    assert grupos.options == ["equipo"] and grupos.value == []


def TestUnTipoDePrincipalSinOpcionesAvisa(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_principal", "service_principal")

    assert any("No hay principals" in aviso.value for aviso in pantalla.info)
    assert not [
        c for c in Claves(pantalla, "multiselect") if c.startswith("principales")
    ]


def TestElPrincipalElegidoSeUsaEnTodosLosItems(monkeypatch):
    pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    clave = _ElegirTabla(pantalla)
    Elegir(pantalla, "multiselect", clave, ["ventas.oro.t1", "ventas.oro.t2"])
    Elegir(pantalla, "multiselect", "privilegios::tabla_delta", ["SELECT"])

    pantalla.button(key="previsualizar").click().run()

    filas = pantalla.dataframe[0].value
    assert list(filas["principal_identificador"]) == ["segundo@example.com"] * 2
