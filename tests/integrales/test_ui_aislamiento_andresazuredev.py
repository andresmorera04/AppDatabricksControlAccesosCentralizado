"""Aislamiento entre dos llamantes reales en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4 (ejecución). Dos sesiones de
la App alternadas: el administrador y el service principal de aislamiento. La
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
        _, filas = soporte.PrevisualizarWarehouse(parche, ENTORNO, cliente)
        return list(filas["estado"])


def TestLaAutoridadNoSeComparteEntreLlamantes(monkeypatch):
    restringido, _ = soporte.ClienteRestringido(ENTORNO)

    secuencia = [
        _Estados(monkeypatch),
        _Estados(monkeypatch, restringido),
        _Estados(monkeypatch),
    ]

    assert secuencia == [
        ["ejecutable"], ["privilegios_insuficientes"], ["ejecutable"],
    ]
