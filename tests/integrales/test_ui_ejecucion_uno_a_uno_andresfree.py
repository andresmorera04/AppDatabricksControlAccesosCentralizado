"""Integral `free` de ejecución 1 a 1 con restauración (C9 7.3).

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`; migrada por
`ui-uso-real` (tarea H.2) a la composición de la App corregida: antes usaba la
coincidencia exacta del privilegio y aceptaba tanto el éxito como el rechazo.

Verifica contra `andresFree`:

- un GRANT real 1 a 1 se reporta `otorgado`, es verificable con `SHOW GRANTS` y
  usa la credencial del llamante;
- un ítem incompatible con la matriz no llega a la ejecución;
- los objetos son efímeros y el grant se revoca en `finally`.

Sin CLI o sin warehouse, el módulo se SALTA con motivo.
"""

import shutil

import pytest

import soporte_ui_integral as soporte
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal

pytestmark = pytest.mark.free

ENTORNO = soporte.ENTORNO_FREE
PRIVILEGIO_VALIDO = "SELECT"
PRIVILEGIO_INVALIDO = "CAN_USE"


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


@pytest.fixture(scope="module")
def objetos_uc():
    """Objetos efímeros de Unity Catalog; se eliminan siempre."""
    with soporte.ObjetosUcTemporales(ENTORNO) as objetos:
        yield objetos


def _Previsualizar(monkeypatch, tabla, privilegio):
    bitacora = soporte.Componer(monkeypatch, ENTORNO)
    vertical = soporte.composicion.CrearVerticalUi(
        soporte.ConfiguracionApp.Cargar()
    )
    controlador = vertical.controlador
    controlador.SeleccionarObjetos(
        [ObjetoSecurable(tabla, TipoObjeto.TABLA_DELTA)]
    )
    controlador.SeleccionarPrivilegios([privilegio])
    controlador.SeleccionarPrincipales(
        [Principal(ENTORNO.grupo, TipoPrincipal.GRUPO)]
    )
    return vertical, bitacora


def TestEjecucion1A1OtorgaVerificaYRevoca(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    vertical, bitacora = _Previsualizar(monkeypatch, tabla, PRIVILEGIO_VALIDO)
    controlador = vertical.controlador
    try:
        controlador.Previsualizar(vertical.identidad)

        (fila,) = controlador.ConfirmarYEejecutar(vertical.identidad)

        assert fila.estado == "otorgado", fila.detalle
        assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
        assert "ejecución: credencial del llamante" in (
            bitacora.eventos[0]["detalle"]
        )
    finally:
        soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


def TestItemIncompatibleConLaMatrizSeBloqueaSinGrant(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    consulta = f"SHOW GRANTS ON TABLE {nombres['tabla']}"
    antes = sesion.sql(consulta)
    vertical, bitacora = _Previsualizar(
        monkeypatch, nombres["tabla"], PRIVILEGIO_INVALIDO
    )

    with pytest.raises(Exception) as error:
        vertical.controlador.Previsualizar(vertical.identidad)

    assert PRIVILEGIO_INVALIDO in str(error.value)
    assert bitacora.eventos == []
    assert sesion.sql(consulta) == antes
