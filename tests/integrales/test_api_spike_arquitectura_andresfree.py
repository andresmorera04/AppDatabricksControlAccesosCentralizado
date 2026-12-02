"""Prueba integral del spike de arquitectura (change `fronted-mejorado-base`, D2).

Capa integral (marker `free`) contra `andresFree`. Es el gate GO/NO-GO de la
migración a FastAPI + SPA: con NO-GO en el encabezado on-behalf-of o en la
salud no se inicia el grupo 3 (tasks.md 2.8).

El spike vive aislado en ``spikes/arquitectura/`` y se despliega como una App
propia (nombre en ``configuracion_spike.json``), nunca como ``securitymanager``.

Pasos humanos (tasks.md 2.3). Todos los valores (usuario, warehouse, nombre
de la App, service principal y URL) los obtiene el script de forma dinámica:

1. opcional, para la sonda del logo por Volumes::

       export SPIKE_RUTA_LOGO_VOLUMEN="/Volumes/<catalogo>/<esquema>/<volumen>/logo.svg"

2. compilar, crear la App si no existe, conceder la lectura del logo al
   service principal de la App, subir con ``bundle sync`` (incluye ``dist/``)
   y desplegar::

       bash spikes/arquitectura/desplegar_spike.sh

3. el script imprime la URL de la App.

4. abrir la App en el navegador, consentir, esperar a que terminen las sondas,
   pulsar «Descargar evidencia» y guardar el archivo como
   ``results/fronted-mejorado-base/spike_arquitectura.json``.

5. ejecutar::

       python -m pytest tests/integrales/test_api_spike_arquitectura_andresfree.py \\
         -m free -q --junitxml=results/fronted-mejorado-base/spike-free.xml

Las sondas del logo (tarea 2.5) y la lectura de permisos con el token del
llamante (tareas 2.6 y 2.7) son informativas: deben estar en la evidencia con
un estado explicado, pero su resultado no decide el gate.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

from adaptador_sql_databricks import EjecutarComandoCli, ErrorTransporteDatabricks

pytestmark = pytest.mark.free

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
DIRECTORIO_SPIKE = RAIZ_PROYECTO / "spikes" / "arquitectura"
CONFIGURACION_SPIKE = json.loads(
    (DIRECTORIO_SPIKE / "configuracion_spike.json").read_text(encoding="utf-8")
)
NOMBRE_APP_SPIKE = CONFIGURACION_SPIKE["nombre_app_spike"]

RUTA_RELATIVA_EVIDENCIA = "results/fronted-mejorado-base/spike_arquitectura.json"
RUTA_EVIDENCIA = RAIZ_PROYECTO / RUTA_RELATIVA_EVIDENCIA

# Estados de la App que permiten ejecutar las sondas (observados en C9).
ESTADOS_APP_OPERATIVA = ("RUNNING", "ACTIVE")

# Sondas que deciden el gate y sondas informativas (design.md D2).
SONDAS_DEL_GATE = ("salud", "encabezado_obo", "identidad_llamante", "estaticos")
SONDAS_INFORMATIVAS = ("logo_volumen", "logo_abfss", "permisos_warehouse_llamante")
ESTADOS_VALIDOS = ("ok", "fallo", "no_disponible")

# Patrones que delatarían un secreto en la evidencia: un JWT o un token de
# acceso personal de Databricks.
PATRONES_SECRETO = (re.compile(r"eyJ[\w-]{10,}\.[\w-]{10,}"), re.compile(r"dapi[0-9a-f]{16,}"))

INSTRUCCIONES = (
    "Pasos humanos pendientes (docstring de este módulo y tasks.md 2.3): crear "
    f"la App '{NOMBRE_APP_SPIKE}', subir y desplegar el spike, ejecutar las "
    f"sondas en el navegador y guardar la evidencia en '{RUTA_RELATIVA_EVIDENCIA}'."
)


def _Evidencia():
    """Lee la evidencia descargada del spike desplegado o falla con las instrucciones."""
    if not RUTA_EVIDENCIA.is_file():
        pytest.fail(f"No existe la evidencia del spike. {INSTRUCCIONES}")
    return json.loads(RUTA_EVIDENCIA.read_text(encoding="utf-8"))


def _Sonda(nombre):
    """Resultado de una sonda de la evidencia, o falla si no figura."""
    sondas = _Evidencia().get("sondas", {})
    assert nombre in sondas, f"La evidencia no contiene la sonda '{nombre}'."
    return sondas[nombre]


# ---------------------------------------------------------------- locales


def TestBundleDelSpikeIncluyeElFrontendCompilado():
    """`bundle sync` sube `dist/` aunque git lo ignore, y no sube las fuentes."""
    bundle = yaml.safe_load((DIRECTORIO_SPIKE / "databricks.yml").read_text(encoding="utf-8"))
    assert "dist/**" in bundle["sync"]["include"]
    assert "web/**" in bundle["sync"]["exclude"]


def TestManifiestoArrancaElSpikeYApuntaALaSalud():
    """El manifiesto arranca app.py y su verificación de salud es la del spike."""
    manifiesto = yaml.safe_load((DIRECTORIO_SPIKE / "app.yaml").read_text(encoding="utf-8"))
    assert manifiesto["command"] == ["python", "app.py"]
    assert manifiesto["health_check"]["path"] == f"{CONFIGURACION_SPIKE['prefijo_api']}/salud"


def TestSpikeUsaLosMismosPinesQueLaApp():
    """El spike despliega exactamente las versiones del runtime de la App."""

    def Pines(ruta):
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        return dict(
            linea.split("==", 1) for linea in (l.split("#", 1)[0].strip() for l in lineas) if "==" in linea
        )

    pines_spike = Pines(DIRECTORIO_SPIKE / "requirements.txt")
    pines_app = Pines(RAIZ_PROYECTO / "requirements.txt")
    for nombre, version in pines_spike.items():
        assert pines_app.get(nombre) == version, f"{nombre}: spike {version}, App {pines_app.get(nombre)}"


# ------------------------------------------------------- App desplegada


@pytest.mark.skip(
    reason=(
        "La App de spike 'securitymanager-spike-api' se retiró tras el gate GO "
        "(tarea 2.9, 2026-12-01); la sustituye 'securitymanager'. La evidencia GO "
        "sigue verificada por las pruebas de este módulo sobre "
        "results/fronted-mejorado-base/spike_arquitectura*.json."
    )
)
def TestAppDelSpikeOperativa():
    """La App de spike existe en andresFree y está en ejecución."""
    try:
        app = EjecutarComandoCli(["get", f"/api/2.0/apps/{NOMBRE_APP_SPIKE}"])
    except ErrorTransporteDatabricks as error:
        pytest.fail(f"La App de spike no está disponible ({error}). {INSTRUCCIONES}")
    estado = (app.get("app_status") or {}).get("state")
    assert estado in ESTADOS_APP_OPERATIVA, f"Estado de la App: {estado!r}. {INSTRUCCIONES}"


def TestEvidenciaCorrespondeAlSpike():
    """La evidencia la generó este spike y no contiene secretos."""
    evidencia = _Evidencia()
    assert evidencia.get("identificador_spike") == CONFIGURACION_SPIKE["identificador_spike"]
    texto = json.dumps(evidencia)
    for patron in PATRONES_SECRETO:
        assert not patron.search(texto), "La evidencia contiene un valor con forma de token."


@pytest.mark.parametrize("nombre", SONDAS_DEL_GATE)
def TestSondaDelGateEnVerde(nombre):
    """Cada sonda del gate quedó en `ok` en la App desplegada."""
    resultado = _Sonda(nombre)
    assert resultado.get("estado") == "ok", f"Sonda '{nombre}' en NO-GO: {resultado}"


def TestEncabezadoOboLlegaALaPeticionDelNavegador():
    """El encabezado on-behalf-of llegó a una petición `fetch` del navegador."""
    resultado = _Sonda("encabezado_obo")
    assert resultado.get("presente") is True
    assert resultado.get("encabezado") == CONFIGURACION_SPIKE["nombre_encabezado_token_obo"]


def TestIdentidadResueltaEsLaDelUsuario():
    """La identidad resuelta con el token OBO es la del usuario que abrió la App."""
    resultado = _Sonda("identidad_llamante")
    usuario_cli = EjecutarComandoCli(["get", "/api/2.0/preview/scim/v2/Me"]).get("userName")
    assert resultado.get("user_name") == usuario_cli


@pytest.mark.parametrize("nombre", SONDAS_INFORMATIVAS)
def TestSondaInformativaExplicada(nombre):
    """Las sondas informativas figuran con un estado válido y, si no es `ok`, su motivo."""
    resultado = _Sonda(nombre)
    assert resultado.get("estado") in ESTADOS_VALIDOS
    if resultado.get("estado") != "ok":
        assert resultado.get("motivo"), f"La sonda '{nombre}' no explica su resultado: {resultado}"
