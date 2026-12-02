"""Integral `free` de empaquetado, despliegue e identidad de la vertical (tarea 7.1).

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`; migrada por
`fronted-mejorado-base` (tarea 10.2) a la entrada FastAPI.

Antes de ejecutar estas pruebas, el humano debe haber creado y desplegado la
Databricks App **`securitymanager`** en `andresFree` con `scripts/crear_app.sh`
(o `scripts/desplegar_app.sh` si ya existe) y consentido los scopes.

Verifica, con la App ya desplegada:

- **empaquetado**: `app.yaml` arranca `python app.py` con health check en
  `/api/salud`; `requirements.txt` declara FastAPI, uvicorn y el SDK, sin
  dependencias de desarrollo ni de Spark;
- **despliegue**: `databricks apps get securitymanager` reporta la App en
  ejecución con los 7 `user_api_scopes` OBO y SIN scopes elevados
  (`scim`, `clusters`, `access-management`, `all-apis`);
- **health check y estáticos**: a través del proxy de Databricks Apps,
  `GET {url}/api/salud` responde 200 y `GET {url}/` sirve el frontend compilado.

Sin CLI instalado o sin app desplegada, el módulo se SALTA con motivo (la
suite nunca falla por ajenos al despliegue).
"""

import shutil
from pathlib import Path

import pytest
import yaml

import soporte_ui_integral as soporte

from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from adaptador_sql_databricks import (
    PERFIL_CLI_INTEGRAL,
    EjecutarComandoCli,
)

pytestmark = pytest.mark.free

# App final y scopes OBO esperados (design.md D13 / spike 2.4).
NOMBRE_APP = "securitymanager"
SCOPES_ESPERADOS = frozenset(
    {
        "sql",
        "apps",
        "catalog.catalogs",
        "catalog.schemas",
        "catalog.tables",
        "catalog.connections",
        "workspace.workspace",
    }
)
SCOPES_ELEVADOS_PROHIBIDOS = ("scim", "clusters", "access-management", "all-apis")


def _Raiz():
    return Path(__file__).resolve().parents[2]


def TestBundleEmpaquetadoCoherente():
    """app.yaml arranca la entrada FastAPI con health check real; runtime mínimo."""
    raiz = _Raiz()
    manifiesto = yaml.safe_load((raiz / "app.yaml").read_text(encoding="utf-8"))
    assert manifiesto["command"] == ["python", "app.py"]
    assert manifiesto["health_check"]["path"] == "/api/salud"

    runtime = (raiz / "requirements.txt").read_text(encoding="utf-8")
    # Solo las líneas de dependencia reales (pins), ignorando comentarios.
    lineas = [
        linea.strip()
        for linea in runtime.splitlines()
        if linea.strip() and not linea.strip().startswith("#")
    ]
    for requerida in ("fastapi==", "uvicorn==", "databricks-sdk=="):
        assert any(linea.startswith(requerida) for linea in lineas), requerida
    assert any(linea.startswith("databricks-sdk==") for linea in lineas)
    for prohibido in ("databricks-connect", "pyspark", "pytest", "delta-spark"):
        assert not any(linea.startswith(prohibido + "==") for linea in lineas), (
            f"El runtime no debe declarar '{prohibido}' (reglas D5)."
        )


def TestConfiguracionIdWarehouseDisponible():
    """La configuración expone IdWarehouse dinámico por entorno (D13)."""
    configuracion = ConfiguracionApp.Cargar()
    assert isinstance(configuracion.ObtenerAtributo("id_warehouse"), str)


def _ObtenerApp():
    """Devuelve la respuesta de `apps get SecurityManager` o None si no existe."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado; se requiere para el despliegue.")
    try:
        return EjecutarComandoCli(["get", f"/api/2.0/apps/{NOMBRE_APP}"], PERFIL_CLI_INTEGRAL)
    except Exception:  # noqa: BLE001 - app no desplegada aún
        pytest.skip("La App SecurityManager no está desplegada en andresFree.")
        return None


def TestAppSecurityManagerDesplegadaYFuncionando():
    """La App está desplegada/arrancada con los 7 scopes OBO y sin elevados."""
    app = _ObtenerApp()
    estado = app.get("app_status") or {}
    if isinstance(estado, dict):
        estado_texto = estado.get("state")
    else:
        estado_texto = estado
    assert estado_texto in ("RUNNING", "ACTIVE"), (
        f"La App {NOMBRE_APP} no está en ejecución: {estado_texto!r}."
    )

    scopes = set(app.get("effective_user_api_scopes") or [])
    assert SCOPES_ESPERADOS <= scopes, (
        f"Faltan scopes OBO: {SCOPES_ESPERADOS - scopes}."
    )
    for elevado in SCOPES_ELEVADOS_PROHIBIDOS:
        assert elevado not in scopes, (
            f"El scope elevado '{elevado}' no debe estar otorgado a la App."
        )


def TestHealthCheckYFrontendServidosPorLaApp():
    """A través del proxy, /api/salud responde 200 y la raíz sirve el frontend."""
    _ObtenerApp()
    api = soporte.ApiDesplegada(soporte.ENTORNO_FREE)

    salud = api.Obtener(api.Ruta("ruta_salud"))
    raiz = api.Obtener("/")

    assert salud.status_code == 200 and salud.json() == {"estado": "operativo"}, salud.text
    assert raiz.status_code == 200
    assert raiz.headers["content-type"].startswith("text/html")
    assert "<title>SecurityManager</title>" in raiz.text
