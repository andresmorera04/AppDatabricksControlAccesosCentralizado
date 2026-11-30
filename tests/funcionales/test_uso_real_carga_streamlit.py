"""Privilegios coherentes mientras se listan las opciones (tarea 5.5, D13).

`AppTest` solo observa el final de cada reejecución, así que la espera se simula
deteniendo el script dentro del listado: lo pintado hasta ese momento es lo que
el usuario ve mientras carga.
"""

from contextlib import contextmanager

import pytest
import streamlit as st

from _soporte_vertical_app import (
    AbrirPantalla,
    Claves,
    Descubrimiento,
    Elegir,
    Identidad,
    PrepararExtremos,
)
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.dominio.enumeraciones import TipoObjeto


class ListadoEnCurso(Descubrimiento):
    """Detiene la reejecución al listar catálogos cuando `bloquear` es True.

    Attributes:
        indicadores (list[str]): textos de carga activos al empezar a listar.
    """

    def __init__(self):
        self.bloquear = False
        self.activos = []
        self.indicadores = []

    def DescubrirCatalogos(self):
        if self.bloquear:
            self.indicadores = list(self.activos)
            st.stop()
        return super().DescubrirCatalogos()


def _Pantalla(monkeypatch):
    descubrimiento = ListadoEnCurso()
    spinner_original = st.spinner

    @contextmanager
    def Spinner(texto, *args, **kwargs):
        descubrimiento.activos.append(texto)
        try:
            with spinner_original(texto, *args, **kwargs):
                yield
        finally:
            descubrimiento.activos.pop()

    monkeypatch.setattr(st, "spinner", Spinner)
    PrepararExtremos(
        monkeypatch, Identidad("admins"), descubrimiento=descubrimiento
    )
    return descubrimiento, AbrirPantalla()


@pytest.mark.parametrize("tipo", ["volumen", "tabla_delta", "esquema"])
def TestLosPrivilegiosDelTipoElegidoNoEsperanAlListado(monkeypatch, tipo):
    descubrimiento, pantalla = _Pantalla(monkeypatch)
    descubrimiento.bloquear = True

    Elegir(pantalla, "selectbox", "tipo_objeto", tipo)

    clave = f"privilegios::{tipo}"
    assert clave in Claves(pantalla, "multiselect")
    assert pantalla.multiselect(key=clave).options == (
        ConsultoraMatrizPrivilegios().ListarOpcionesParaUi(TipoObjeto(tipo))
    )
    assert "privilegios::catalogo" not in Claves(pantalla, "multiselect")


def TestSeIndicaQueSeEstaListando(monkeypatch):
    descubrimiento, pantalla = _Pantalla(monkeypatch)
    descubrimiento.bloquear = True

    Elegir(pantalla, "selectbox", "tipo_objeto", "volumen")

    assert descubrimiento.indicadores == ["Listando opciones…"]


def TestLosObjetosSiguenEncimaDeLosPrivilegios(monkeypatch):
    _, pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")

    claves = Claves(pantalla, "multiselect")

    assert claves.index("objetos::sql_warehouse::None::None") < claves.index(
        "privilegios::sql_warehouse"
    )
