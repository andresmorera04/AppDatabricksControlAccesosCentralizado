"""Descubrimiento y previsualización sin mutación en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4/H.5 (ejecución); migrada al
API por `fronted-mejorado-base` (tarea 11.4). Recorre la App desplegada y
comprueba que listar y previsualizar no cambia grants ni ACLs.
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


def TestPrevisualizarDatosNoMutaLosGrants(objetos_uc):
    sesion, nombres = objetos_uc
    consulta = f"SHOW GRANTS ON TABLE {nombres['tabla']}"
    antes = sesion.sql(consulta)
    api = soporte.ApiDesplegada(ENTORNO)
    tablas = [nombres["tabla"], nombres["otra_tabla"]]
    listadas = api.Opciones(
        "ruta_objetos", tipo_objeto="tabla_delta", catalogo=nombres["catalogo"],
        esquema=nombres["esquema"], actualizar="true",
    )
    assert set(tablas) <= {o["identificador"] for o in listadas}

    previa = api.Previsualizar(soporte.Seleccion("tabla_delta", tablas, ["SELECT"], [ENTORNO.grupo]))

    assert soporte.Estados(previa["filas"]) == ["ejecutable"] * 2
    assert sesion.sql(consulta) == antes


def TestPrevisualizarControlNoMutaLaAcl(monkeypatch):
    canal = fixtures_computo.CanalParaPerfil(ENTORNO.perfil)
    warehouse = fixtures_computo.DescubrirWarehouseId(ENTORNO.perfil)
    antes = soporte.InstantaneaAcl(canal, soporte.RECURSO_WAREHOUSE, warehouse)

    _, previa = soporte.PrevisualizarWarehouse(monkeypatch, ENTORNO)

    assert soporte.Estados(previa["filas"]) == ["ejecutable"]
    assert antes == soporte.InstantaneaAcl(canal, soporte.RECURSO_WAREHOUSE, warehouse)
