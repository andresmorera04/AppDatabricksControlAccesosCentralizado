"""Resultados de las pruebas del frontend para las aceptaciones (change `fronted-mejorado-base`, tarea 10.1).

Los escenarios de presentación (navegación, menú, tema aplicado, anchos de
pantalla) solo pueden observarse en un navegador o en un DOM. La aceptación
de esos escenarios ejecuta **una vez por sesión** las suites del frontend con
su reportero JSON y comprueba, escenario por escenario, que las pruebas que lo
cubren existen y pasaron:

- Vitest + Testing Library (`npx vitest run`), componentes en un DOM simulado;
- Playwright (`npx playwright test`), Chromium contra el servidor local en
  modo de canales simulados (sin red).

Si el frontend no tiene sus dependencias instaladas, las pruebas que lo
necesitan se SALTAN con el motivo (la instalación es `npm ci` en `frontend/`).
"""

import functools
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "frontend"
SEGUNDOS_MAXIMOS_SUITE = 600


def _ExigirFrontend():
    if shutil.which("npx") is None:
        pytest.skip("Node.js (npx) no está instalado: no se pueden ejecutar las pruebas del frontend.")
    if not (FRONTEND / "node_modules").is_dir():
        pytest.skip("El frontend no tiene sus dependencias instaladas (ejecuta `npm ci` en frontend/).")


def _Ejecutar(argumentos, entorno_extra, salida):
    entorno = {**os.environ, **entorno_extra}
    proceso = subprocess.run(
        ["npx", *argumentos], cwd=FRONTEND, env=entorno, capture_output=True, text=True,
        timeout=SEGUNDOS_MAXIMOS_SUITE,
    )
    if not salida.exists():
        raise AssertionError(
            f"La suite del frontend no produjo resultados ({' '.join(argumentos)}):\n"
            f"{proceso.stdout[-2000:]}\n{proceso.stderr[-2000:]}"
        )
    return json.loads(salida.read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=1)
def _ResultadosVitest():
    with tempfile.TemporaryDirectory() as directorio:
        salida = Path(directorio) / "vitest.json"
        datos = _Ejecutar(["vitest", "run", "--reporter=json", f"--outputFile={salida}"], {}, salida)
    resultados = {}
    for archivo in datos["testResults"]:
        for prueba in archivo["assertionResults"]:
            resultados.setdefault(prueba["title"], []).append(prueba["status"])
    return resultados


def _RecorrerSuitesPlaywright(suite, resultados):
    for especificacion in suite.get("specs", []):
        estados = [
            resultado["status"]
            for prueba in especificacion.get("tests", [])
            for resultado in prueba.get("results", [])
        ]
        resultados.setdefault(especificacion["title"], []).extend(estados or ["sin_ejecutar"])
    for anidada in suite.get("suites", []):
        _RecorrerSuitesPlaywright(anidada, resultados)


@functools.lru_cache(maxsize=1)
def _ResultadosPlaywright():
    with tempfile.TemporaryDirectory() as directorio:
        salida = Path(directorio) / "playwright.json"
        datos = _Ejecutar(
            ["playwright", "test", "--reporter=json"], {"PLAYWRIGHT_JSON_OUTPUT_NAME": str(salida)}, salida
        )
    resultados = {}
    for suite in datos.get("suites", []):
        _RecorrerSuitesPlaywright(suite, resultados)
    return resultados


def _Exigir(resultados, titulos, aprobado, herramienta):
    for titulo in titulos:
        estados = resultados.get(titulo)
        assert estados, f"No existe la prueba de {herramienta} «{titulo}» que cubre el escenario."
        assert all(estado == aprobado for estado in estados), (
            f"La prueba de {herramienta} «{titulo}» no pasó: {estados}."
        )


def ExigirVitest(*titulos):
    """Las pruebas de Vitest con esos títulos existen y pasaron."""
    _ExigirFrontend()
    _Exigir(_ResultadosVitest(), titulos, "passed", "Vitest")


def ExigirNavegador(*titulos):
    """Las pruebas de Playwright con esos títulos existen y pasaron (todas sus variantes)."""
    _ExigirFrontend()
    _Exigir(_ResultadosPlaywright(), titulos, "passed", "Playwright")


def ExigirVitestTerminadasEn(sufijo):
    """Todas las pruebas de Vitest cuyo título termina en `sufijo` pasaron (al menos una)."""
    _ExigirFrontend()
    resultados = _ResultadosVitest()
    titulos = [titulo for titulo in resultados if titulo.endswith(sufijo)]
    assert titulos, f"No hay pruebas de Vitest que terminen en «{sufijo}»."
    _Exigir(resultados, titulos, "passed", "Vitest")
