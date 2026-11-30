"""Descubrimiento y previsualización sin mutación en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4/H.5 (ejecución). Recorre la
App corregida y comprueba que previsualizar no cambia grants ni ACLs.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE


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


def TestPrevisualizarDatosNoMutaLosGrants(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    consulta = f"SHOW GRANTS ON TABLE {nombres['tabla']}"
    antes = sesion.sql(consulta)
    pantalla, _ = soporte.Abrir(monkeypatch, ENTORNO)
    soporte.ElegirGrupo(pantalla, ENTORNO)
    clave = soporte.ElegirEnEsquema(pantalla, nombres, "tabla_delta")

    filas = soporte.Previsualizar(
        pantalla, clave, [nombres["tabla"], nombres["otra_tabla"]],
        "tabla_delta", "SELECT",
    )

    assert list(filas["estado"]) == ["ejecutable"] * 2
    assert sesion.sql(consulta) == antes


def TestPrevisualizarControlNoMutaLaAcl(monkeypatch):
    canal = fixtures_computo.CanalParaPerfil(ENTORNO.perfil)
    warehouse = fixtures_computo.DescubrirWarehouseId(ENTORNO.perfil)
    antes = soporte.InstantaneaAcl(canal, soporte.RECURSO_WAREHOUSE, warehouse)

    _, filas = soporte.PrevisualizarWarehouse(monkeypatch, ENTORNO)

    assert list(filas["estado"]) == ["ejecutable"]
    assert antes == soporte.InstantaneaAcl(
        canal, soporte.RECURSO_WAREHOUSE, warehouse
    )
