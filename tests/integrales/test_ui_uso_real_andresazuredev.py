"""Casos reales de las observaciones de H5 contra `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4 (ejecución). Equivalente de
`test_ui_uso_real_andresfree.py`; añade el cómputo clásico, que Free no tiene.
Solo se ejecuta con aprobación expresa (marker `azure_approval`).
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE
PRIVILEGIO_CLUSTER = "CAN_ATTACH_TO"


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
    "tipo",
    ["computo_clasico", "computo_serverless", "uso_token", "databricks_app"],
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


def TestOtorgarSobreElClusterClasicoTieneEfecto(monkeypatch):
    cluster = fixtures_computo.DescubrirClusterPorNombre(
        ENTORNO.perfil, fixtures_computo.NOMBRE_CLUSTER_AZURE
    )
    if cluster is None:
        pytest.skip("No existe el cluster clásico de pruebas.")
    soporte.CasoOtorgarSobreControl(
        monkeypatch, ENTORNO, "computo_clasico", "clusters", cluster,
        PRIVILEGIO_CLUSTER,
    )


def TestLlamanteSinAutoridad(monkeypatch, objetos_uc):
    soporte.CasoSinAutoridad(monkeypatch, ENTORNO, objetos_uc)
