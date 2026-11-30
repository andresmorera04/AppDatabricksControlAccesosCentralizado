"""Despliegue de la App corregida en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.3/H.5 (ejecución). Requiere la
App `securitymanager` desplegada y arrancada por el humano. Solo lectura.
"""

import shutil
import urllib.request

import pytest

import fixtures_computo
from adaptador_sql_databricks import EjecutarComandoCli
from test_ui_despliegue_andresfree import (
    NOMBRE_APP,
    SCOPES_ELEVADOS_PROHIBIDOS,
    SCOPES_ESPERADOS,
)

pytestmark = pytest.mark.azure_approval


@pytest.fixture(scope="module")
def app():
    """Descripción de la App desplegada en Azure."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")
    return EjecutarComandoCli(
        ["get", f"/api/2.0/apps/{NOMBRE_APP}"], fixtures_computo.PERFIL_AZURE
    )


def TestAppEnEjecucionConLosScopesEsperados(app):
    assert (app.get("app_status") or {}).get("state") in ("RUNNING", "ACTIVE")
    scopes = set(app.get("effective_user_api_scopes") or [])
    assert SCOPES_ESPERADOS <= scopes, SCOPES_ESPERADOS - scopes
    assert not scopes & set(SCOPES_ELEVADOS_PROHIBIDOS)


def TestHealthCheckDeLaApp(app):
    # La URL de la App exige sesión: se usa la credencial del perfil.
    from databricks.sdk import WorkspaceClient

    cabeceras = WorkspaceClient(
        profile=fixtures_computo.PERFIL_AZURE
    ).config.authenticate()
    peticion = urllib.request.Request(
        f"{app['url']}/_stcore/health", headers=cabeceras
    )
    with urllib.request.urlopen(peticion, timeout=30) as respuesta:
        assert respuesta.status == 200
        # Una redirección al inicio de sesión también responde 200: el cuerpo
        # distingue a la App de la página de acceso.
        assert respuesta.read().decode("utf-8", "replace").strip() == "ok"
