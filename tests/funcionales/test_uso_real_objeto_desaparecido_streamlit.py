"""Aviso de un objeto previsualizado que deja de existir (tarea 7.4, D16)."""

from _soporte_vertical_app import (
    AbrirPantalla,
    Claves,
    Descubrimiento,
    Elegir,
    Identidad,
    PrepararExtremos,
    SesionSqlFalsa,
)
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.dominio.modelos import ObjetoSecurable

AVISO = "ya no está disponible"
T1 = "ventas.oro.t1"
T2 = "ventas.oro.t2"
CLAVE = "objetos::tabla_delta::ventas::oro"


class Cambiante(Descubrimiento):
    """Descubrimiento cuyas opciones cambian entre interacciones."""

    def __init__(self):
        self.tablas = ["t1", "t2"]
        self.esquemas = ["oro", "plata"]
        self.falla = False

    def DescubrirEsquemas(self, catalogo):
        return tuple(
            ObjetoSecurable(f"{catalogo}.{n}", TipoObjeto.ESQUEMA)
            for n in self.esquemas
        )

    def DescubrirTablas(self, catalogo, esquema):
        if self.falla:
            raise PermissionError("listado denegado")
        return tuple(
            ObjetoSecurable(f"{catalogo}.{esquema}.{n}", TipoObjeto.TABLA_DELTA)
            for n in self.tablas
        )


def _Previsualizado(monkeypatch):
    descubrimiento, sesion = Cambiante(), SesionSqlFalsa()
    PrepararExtremos(
        monkeypatch, Identidad(), descubrimiento=descubrimiento,
        canal_datos=CanalSqlDatos(sesion),
    )
    pantalla = AbrirPantalla()
    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    Elegir(pantalla, "selectbox", "tipo_objeto", "tabla_delta")
    Elegir(pantalla, "selectbox", "catalogo", "ventas")
    Elegir(pantalla, "selectbox", "esquema::ventas", "oro")
    Elegir(pantalla, "multiselect", CLAVE, [T1, T2])
    Elegir(pantalla, "multiselect", "privilegios::tabla_delta", ["SELECT"])
    pantalla.button(key="previsualizar").click().run()
    assert "confirmar" in Claves(pantalla, "button")
    return descubrimiento, sesion, pantalla


def _Avisos(pantalla):
    return [w.value for w in pantalla.warning if AVISO in w.value]


def _SinGrants(sesion):
    return not [s for s in sesion.sentencias if s.startswith("GRANT")]


def TestElObjetoEliminadoSeNombraYNoSeEjecutaNada(monkeypatch):
    descubrimiento, sesion, pantalla = _Previsualizado(monkeypatch)
    descubrimiento.tablas = ["t1"]

    pantalla.button(key="confirmar").click().run()

    (aviso,) = _Avisos(pantalla)
    assert T2 in aviso and T1 not in aviso
    assert "No se ejecutó nada" in aviso
    assert "confirmar" not in Claves(pantalla, "button")
    assert _SinGrants(sesion)


def TestSiDesaparecenTodosTambienSeAvisa(monkeypatch):
    descubrimiento, sesion, pantalla = _Previsualizado(monkeypatch)
    descubrimiento.tablas = []

    pantalla.button(key="confirmar").click().run()

    (aviso,) = _Avisos(pantalla)
    assert T1 in aviso and T2 in aviso
    assert _SinGrants(sesion)


def TestElEsquemaEliminadoNombraSusObjetos(monkeypatch):
    descubrimiento, sesion, pantalla = _Previsualizado(monkeypatch)
    descubrimiento.esquemas = ["plata"]

    pantalla.button(key="confirmar").click().run()

    (aviso,) = _Avisos(pantalla)
    assert T1 in aviso and T2 in aviso
    assert _SinGrants(sesion)


def TestElAvisoNoSeRepiteEnLaSiguienteInteraccion(monkeypatch):
    descubrimiento, _, pantalla = _Previsualizado(monkeypatch)
    descubrimiento.tablas = ["t1"]
    pantalla.button(key="confirmar").click().run()

    pantalla.run()

    assert _Avisos(pantalla) == []


def TestQuitarUnObjetoNoAvisa(monkeypatch):
    _, _, pantalla = _Previsualizado(monkeypatch)

    Elegir(pantalla, "multiselect", CLAVE, [T1])

    assert _Avisos(pantalla) == []
    assert "confirmar" not in Claves(pantalla, "button")


def TestCambiarDeEsquemaNoAvisa(monkeypatch):
    _, _, pantalla = _Previsualizado(monkeypatch)

    Elegir(pantalla, "selectbox", "esquema::ventas", "plata")

    assert _Avisos(pantalla) == []


def TestUnFalloDeListadoNoSeConfundeConUnaDesaparicion(monkeypatch):
    descubrimiento, sesion, pantalla = _Previsualizado(monkeypatch)
    descubrimiento.falla = True

    pantalla.button(key="confirmar").click().run()

    assert _Avisos(pantalla) == []
    assert any("denegado" in e.value for e in pantalla.error)
    assert _SinGrants(sesion)
