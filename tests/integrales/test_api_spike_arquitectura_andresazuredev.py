"""Gemelo de Azure del spike de arquitectura (change `fronted-mejorado-base`, tarea 11.2).

Capa integral (marker `azure_approval`) contra `andresAzureDev`, solo dentro
de la ventana de pruebas que abre el humano (tarea 11.1; aprobación expresa
registrada el 2026-12-01 en tasks.md).

Repite las sondas del gate de ``test_api_spike_arquitectura_andresfree.py``.
La App de spike se retiró tras el GO de Free (tarea 2.9), así que las sondas se
ejecutan contra ``securitymanager`` desplegada en Azure, a través del proxy de
Databricks Apps, el mismo que atiende al navegador e inyecta el encabezado
on-behalf-of:

- salud: ``/api/salud`` responde operativo;
- encabezado OBO e identidad: ``/api/sesion`` resuelve, con el encabezado que
  inyectó el proxy, la identidad del usuario del perfil CLI;
- estáticos: la raíz sirve el frontend compilado;
- logo por la vía elegida: el tema publica el logo configurado y, si es local,
  la App lo sirve sin revelar su ruta.

La prueba escribe la evidencia en
``results/fronted-mejorado-base/spike_arquitectura_azure.json`` y conserva la
sección ``sonda_access_management`` que registra el humano (tarea 11.3).
"""

import json
import re
from pathlib import Path

import pytest

import soporte_ui_integral as soporte
from adaptador_sql_databricks import EjecutarComandoCli

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_EVIDENCIA = RAIZ_PROYECTO / "results" / "fronted-mejorado-base" / "spike_arquitectura_azure.json"
CLAVE_SONDA_HUMANA = "sonda_access_management"
SCOPES_ESPERADOS = frozenset(
    {"sql", "apps", "catalog.catalogs", "catalog.schemas", "catalog.tables", "catalog.connections",
     "workspace.workspace"}
)
PATRONES_SECRETO = (re.compile(r"eyJ[\w-]{10,}\.[\w-]{10,}"), re.compile(r"dapi[0-9a-f]{16,}"))

_SONDAS = {}


@pytest.fixture(scope="module")
def api():
    return soporte.ApiDesplegada(ENTORNO)


@pytest.fixture(scope="module", autouse=True)
def _EscribirEvidencia():
    """Escribe la evidencia al terminar el módulo, conservando la sonda del humano."""
    yield
    if not _SONDAS:
        return
    anterior = json.loads(RUTA_EVIDENCIA.read_text(encoding="utf-8")) if RUTA_EVIDENCIA.is_file() else {}
    evidencia = {
        "change": "fronted-mejorado-base",
        "tarea": "11.2",
        "entorno": ENTORNO.perfil,
        "app": soporte.NOMBRE_APP,
        "metodo": "Sondas del gate por el proxy de Databricks Apps con el token del perfil CLI",
        "sondas": dict(sorted(_SONDAS.items())),
    }
    if CLAVE_SONDA_HUMANA in anterior:
        evidencia[CLAVE_SONDA_HUMANA] = anterior[CLAVE_SONDA_HUMANA]
    texto = json.dumps(evidencia, indent=2, ensure_ascii=False)
    assert not any(patron.search(texto) for patron in PATRONES_SECRETO), "La evidencia tendría un token."
    RUTA_EVIDENCIA.write_text(texto + "\n", encoding="utf-8")


def TestAppDesplegadaConLosScopesDelGate(api):
    """La App está en ejecución con los scopes OBO acordados y sin elevados."""
    app = EjecutarComandoCli(["get", f"/api/2.0/apps/{soporte.NOMBRE_APP}"], ENTORNO.perfil)
    scopes = set(app.get("effective_user_api_scopes") or app.get("user_api_scopes") or [])

    _SONDAS["app"] = {"estado": (app.get("app_status") or {}).get("state"), "scopes": sorted(scopes)}

    assert SCOPES_ESPERADOS <= scopes, SCOPES_ESPERADOS - scopes
    assert "access-management" not in scopes and "all-apis" not in scopes


def TestSalud(api):
    """Sonda del gate: la salud responde operativo."""
    respuesta = api.Obtener(api.Ruta("ruta_salud"))

    _SONDAS["salud"] = {"estado": "ok" if respuesta.status_code == 200 else "fallo", "codigo": respuesta.status_code}

    assert respuesta.status_code == 200 and respuesta.json() == {"estado": "operativo"}


def TestEncabezadoOboLlegaYResuelveLaIdentidadDelUsuario(api):
    """Sondas del gate: el encabezado on-behalf-of llega y la identidad es la del usuario."""
    respuesta = api.Obtener(api.Ruta("ruta_sesion"))
    identidad = respuesta.json() if respuesta.status_code == 200 else {}

    correcto = identidad.get("identificador") == api.usuario
    _SONDAS["encabezado_obo"] = {"estado": "ok" if respuesta.status_code == 200 else "fallo",
                                 "codigo": respuesta.status_code}
    _SONDAS["identidad_llamante"] = {"estado": "ok" if correcto else "fallo",
                                     "user_name": identidad.get("identificador"), "tipo": identidad.get("tipo")}

    assert respuesta.status_code == 200, respuesta.text
    assert correcto, (identidad, api.usuario)


def TestEstaticos(api):
    """Sonda del gate: la raíz sirve el frontend compilado."""
    respuesta = api.Obtener("/")

    correcto = respuesta.status_code == 200 and "<title>SecurityManager</title>" in respuesta.text
    _SONDAS["estaticos"] = {"estado": "ok" if correcto else "fallo", "codigo": respuesta.status_code,
                            "tipo": respuesta.headers.get("content-type")}

    assert correcto, respuesta.status_code


def TestLogoPorLaViaElegida(api):
    """El logo configurado se publica por su vía: remoto con su URL o local servido por la App."""
    tema = api.Obtener(api.Ruta("ruta_marca")).json()
    logo = tema["logo"]

    if logo["origen"] == "aplicacion":
        servido = api.Obtener(api.Ruta("ruta_logo"))
        _SONDAS["logo"] = {"estado": "ok" if servido.status_code == 200 else "fallo", "via": "aplicacion",
                           "tipo": servido.headers.get("content-type")}
        assert servido.status_code == 200 and servido.headers["content-type"].startswith("image/")
        assert "/Volumes" not in json.dumps(tema) and "abfss" not in json.dumps(tema)
    else:
        _SONDAS["logo"] = {"estado": "ok" if logo["disponible"] else "fallo", "via": logo["origen"],
                           "url": logo["url"]}
        assert logo["disponible"] is True and logo["url"].startswith("https://")
