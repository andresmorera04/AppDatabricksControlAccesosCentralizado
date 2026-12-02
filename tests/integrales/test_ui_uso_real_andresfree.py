"""Casos reales de las observaciones de H5 contra `andresFree`.

Change `ui-uso-real`, tarea 6.2. Ejecuta `app.py` corregida con la composición
de producción (ver `soporte_ui_integral`).

Residuos: los objetos de Unity Catalog son efímeros (se eliminan en `finally`)
y la ACL del SQL warehouse se restaura y se compara con su instantánea.

El caso del llamante sin autoridad necesita el secret del service principal
restringido en `CONTROL_ACCESOS_SP_CLIENT_SECRET`; sin él se salta.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte

pytestmark = pytest.mark.free

ENTORNO = soporte.ENTORNO_FREE


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


@pytest.fixture(scope="module")
def objetos_uc():
    """Objetos efímeros de Unity Catalog; se eliminan siempre."""
    with soporte.ObjetosUcTemporales(ENTORNO, con_volumen=True) as objetos:
        yield objetos


def TestPropietarioOtorgaSobreTablaElegidaEnCascada(monkeypatch, objetos_uc):
    soporte.CasoDatosEnCascada(monkeypatch, ENTORNO, objetos_uc)


@pytest.mark.parametrize(
    "tipo", ["computo_serverless", "uso_token", "databricks_app"]
)
def TestAdministradorNoQuedaBloqueadoEnControl(monkeypatch, tipo):
    soporte.CasoControlSinFalsoBloqueo(monkeypatch, ENTORNO, tipo)


def TestSeListanLosVolumenesDelEsquema(monkeypatch, objetos_uc):
    soporte.CasoVolumenes(monkeypatch, ENTORNO, objetos_uc)


def TestSeListanLasExternalLocations(monkeypatch):
    soporte.CasoExternalLocations(monkeypatch, ENTORNO)


def TestSeOfrecenAmbosComputosServerless(monkeypatch):
    soporte.CasoServerless(monkeypatch, ENTORNO)


def TestOtorgarCanUseSobreElWarehouseTieneEfecto(monkeypatch):
    soporte.CasoOtorgarSobreControl(
        monkeypatch, ENTORNO, "sql_warehouse", soporte.RECURSO_WAREHOUSE,
        fixtures_computo.DescubrirWarehouseId(ENTORNO.perfil), "CAN_USE",
    )


def TestLlamanteSinAutoridad(monkeypatch, objetos_uc):
    soporte.CasoSinAutoridad(monkeypatch, ENTORNO, objetos_uc)
