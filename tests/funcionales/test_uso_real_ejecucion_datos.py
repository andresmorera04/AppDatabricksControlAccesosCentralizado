"""Ejecución del plano de datos con decisión delegada (change `ui-uso-real`, 3.2).

Observación 2 de H5: el propietario o el administrador del metastore no quedan
bloqueados; el rechazo de Unity Catalog se reporta por ítem con su motivo y la
sentencia usa solo la credencial del llamante.
"""

import pytest

from _soporte_vertical_api import ComponerVertical, Identidad, SesionSqlFalsa
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos
from control_accesos.canales.reales.sesion_sql_remota import ErrorEjecucionRemota
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal

DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
PROPIA = ObjetoSecurable("c.e.propia", TipoObjeto.TABLA_DELTA)
AJENA = ObjetoSecurable("c.e.ajena", TipoObjeto.TABLA_DELTA)
MOTIVO_UC = "PERMISSION_DENIED: User does not have MANAGE on Table 'c.e.ajena'."


def _Ejecutar(monkeypatch, sesion, objetos):
    identidad = Identidad("admins")
    app = ComponerVertical(
        monkeypatch, identidad, canal_datos=CanalSqlDatos(sesion_sql=sesion)
    )
    controlador = app.vertical.controlador
    controlador.SeleccionarTipo(TipoObjeto.TABLA_DELTA)
    controlador.SeleccionarObjetos(objetos)
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales([DESTINO])
    previsualizacion = controlador.Previsualizar(identidad)
    return app, previsualizacion, controlador.ConfirmarYEejecutar(identidad)


def TestPropietarioSinOtorgamientoVisibleEjecuta(monkeypatch):
    sesion = SesionSqlFalsa()

    _, previsualizacion, (fila,) = _Ejecutar(monkeypatch, sesion, [PROPIA])

    assert [f.estado for f in previsualizacion] == ["ejecutable"]
    assert fila.estado == "otorgado", fila.detalle


def TestRechazoDeUnityCatalogPorItemConSuMotivo(monkeypatch):
    sesion = SesionSqlFalsa(
        {
            "c.e.ajena": ErrorEjecucionRemota(
                f"La sentencia no terminó en éxito: {MOTIVO_UC} | SQL: GRANT",
                detalle_workspace=MOTIVO_UC,
            )
        }
    )

    _, _, filas = _Ejecutar(monkeypatch, sesion, [AJENA, PROPIA])

    por_objeto = {f.objeto_identificador: f for f in filas}
    rechazada = por_objeto["c.e.ajena"]
    assert rechazada.estado == "privilegios_insuficientes"
    assert MOTIVO_UC in rechazada.detalle
    assert "c.e.ajena" in rechazada.detalle and "SELECT" in rechazada.detalle
    assert "| SQL:" not in rechazada.detalle
    # El sistema no afirma una comprobación propia.
    assert rechazada.privilegio_faltante is None
    assert por_objeto["c.e.propia"].estado == "otorgado"


@pytest.mark.parametrize(
    "texto",
    [
        MOTIVO_UC,
        "[INSUFFICIENT_PERMISSIONS] Insufficient privileges. SQLSTATE: 42501",
    ],
)
def TestLosCodigosDeDenegacionSeClasificanComoPrivilegios(monkeypatch, texto):
    sesion = SesionSqlFalsa({"c.e.ajena": RuntimeError(texto)})

    _, _, (fila,) = _Ejecutar(monkeypatch, sesion, [AJENA])

    assert fila.estado == "privilegios_insuficientes"
    assert texto in fila.detalle


def TestOtroErrorSigueSiendoFalloTecnico(monkeypatch):
    sesion = SesionSqlFalsa({"c.e.ajena": RuntimeError("TIMEOUT del warehouse")})

    _, _, (fila,) = _Ejecutar(monkeypatch, sesion, [AJENA])

    assert fila.estado == "fallido"


def TestElPlanoDeDatosUsaSoloLaCredencialDelLlamante(monkeypatch):
    sesion = SesionSqlFalsa()
    llamadas_sp = []
    from _soporte_vertical_api import ClientePermisos

    cliente = ClientePermisos()
    cliente.statement_execution.execute_statement = (
        lambda **k: llamadas_sp.append(k)
    )
    identidad = Identidad()
    app = ComponerVertical(
        monkeypatch, identidad, cliente=cliente,
        canal_datos=CanalSqlDatos(sesion_sql=sesion),
    )
    controlador = app.vertical.controlador
    controlador.SeleccionarTipo(TipoObjeto.TABLA_DELTA)
    controlador.SeleccionarObjetos([PROPIA])
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales([DESTINO])
    controlador.Previsualizar(identidad)
    controlador.ConfirmarYEejecutar(identidad)

    assert any(s.startswith("GRANT") for s in sesion.sentencias)
    assert llamadas_sp == [] and cliente.escrituras == []


def TestLaPrevisualizacionMuestraLaIndicacionOrientativa(monkeypatch):
    """Tarea 3.3: ítem de datos ejecutable con su indicación, sin hablar de MANAGE."""
    _, (fila,), _ = _Ejecutar(monkeypatch, SesionSqlFalsa(), [PROPIA])

    assert fila.estado == "ejecutable"
    assert fila.indicacion == "no determinada; decide Unity Catalog"
    assert fila.privilegio_faltante is None


def TestElRechazoNoAfirmaQueFaltaManage(monkeypatch):
    sesion = SesionSqlFalsa(
        {"c.e.ajena": RuntimeError("PERMISSION_DENIED: not allowed")}
    )

    _, _, (fila,) = _Ejecutar(monkeypatch, sesion, [AJENA])

    assert "MANAGE" not in fila.detalle
    assert fila.privilegio_faltante is None


def TestLaDisponibilidadDeDatosEsOrientativa(monkeypatch):
    identidad = Identidad()
    app = ComponerVertical(
        monkeypatch, identidad, canal_datos=CanalSqlDatos(SesionSqlFalsa())
    )
    controlador = app.vertical.controlador
    controlador.SeleccionarObjetos([PROPIA])
    controlador.SeleccionarPrivilegios(["SELECT"])

    (disponibilidad,) = controlador.Disponibilidad(identidad)

    assert disponibilidad.estado.value == "disponible"
    assert disponibilidad.indicacion == "no determinada; decide Unity Catalog"
