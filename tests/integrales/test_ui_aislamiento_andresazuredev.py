"""Aislamiento entre dos llamantes reales en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4 (ejecución); migrada al API
por `fronted-mejorado-base` (tarea 11.4). Alterna el administrador, por la App
desplegada, y el service principal de aislamiento, por el API construido en
local con sus credenciales (no puede pasar por el proxy de la App). La
autoridad de uno nunca se aplica al otro. Solo lectura. Requiere el secret del
service principal en la variable de entorno declarada; sin él se salta.
"""

import shutil

import pytest

import soporte_ui_integral as soporte

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


def _Estados(monkeypatch, cliente=None):
    with monkeypatch.context() as parche:
        _, previa = soporte.PrevisualizarWarehouse(parche, ENTORNO, cliente)
        return soporte.Estados(previa["filas"])


def TestLaAutoridadNoSeComparteEntreLlamantes(monkeypatch):
    restringido, _ = soporte.ClienteRestringido(ENTORNO)

    secuencia = [
        _Estados(monkeypatch),
        _Estados(monkeypatch, restringido),
        _Estados(monkeypatch),
    ]

    assert secuencia == [["ejecutable"], ["privilegios_insuficientes"], ["ejecutable"]]
