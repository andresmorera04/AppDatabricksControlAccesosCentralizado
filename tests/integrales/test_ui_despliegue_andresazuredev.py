"""Despliegue de la App en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.3/H.5 (ejecución); migrada a la
entrada FastAPI por `fronted-mejorado-base` (tarea 11.4). Requiere la App
`securitymanager` desplegada y arrancada por el humano (tarea 11.1). Solo
lectura.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte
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
    return EjecutarComandoCli(["get", f"/api/2.0/apps/{NOMBRE_APP}"], fixtures_computo.PERFIL_AZURE)


def TestAppEnEjecucionConLosScopesEsperados(app):
    assert (app.get("app_status") or {}).get("state") in ("RUNNING", "ACTIVE")
    scopes = set(app.get("effective_user_api_scopes") or [])
    assert SCOPES_ESPERADOS <= scopes, SCOPES_ESPERADOS - scopes
    assert not scopes & set(SCOPES_ELEVADOS_PROHIBIDOS)


def TestHealthCheckYFrontendServidosPorLaApp(app):
    """A través del proxy, /api/salud responde 200 y la raíz sirve el frontend."""
    api = soporte.ApiDesplegada(soporte.ENTORNO_AZURE)

    salud = api.Obtener(api.Ruta("ruta_salud"))
    raiz = api.Obtener("/")

    assert salud.status_code == 200 and salud.json() == {"estado": "operativo"}, salud.text
    assert raiz.status_code == 200
    assert raiz.headers["content-type"].startswith("text/html")
    assert "<title>SecurityManager</title>" in raiz.text
