"""Prueba local del endpoint de retención de la App de spike.

Change `spikes-extension-capacidades`, tarea 2.3 (design.md D4): la App de
spike (`spikes/arquitectura`) expone un endpoint que retiene la respuesta el
tiempo indicado, para medir después, desplegada, en qué momento la plataforma
corta la petición. Aquí se verifica en local, sin red, que:

- responde tras la duración pedida, ni antes ni mucho después;
- rechaza duraciones negativas o por encima del máximo de su configuración;
- no necesita el token on-behalf-of (mide solo el transporte).
"""

import importlib.util
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
DIRECTORIO_APP_SPIKE = RAIZ_PROYECTO / "spikes" / "arquitectura"
CONFIGURACION_APP_SPIKE = json.loads((DIRECTORIO_APP_SPIKE / "configuracion_spike.json").read_text(encoding="utf-8"))
CONFIGURACION_EXTENSION = json.loads(
    (RAIZ_PROYECTO / "spikes" / "extension_capacidades" / "configuracion_spike.json").read_text(encoding="utf-8")
)

# Duración corta de la prueba local y tolerancia de planificación del bucle.
SEGUNDOS_PRUEBA = 2
SEGUNDOS_TOLERANCIA = 1.5


def _CargarAppSpike():
    """Importa `spikes/arquitectura/app.py` por ruta (la carpeta no es paquete)."""
    especificacion = importlib.util.spec_from_file_location("app_spike_arquitectura", DIRECTORIO_APP_SPIKE / "app.py")
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def Cliente():
    return TestClient(_CargarAppSpike().aplicacion)


@pytest.fixture(scope="module")
def Ruta():
    """Ruta pública del endpoint, la misma que usará la sonda del corte (2.5)."""
    ruta = CONFIGURACION_EXTENSION["app_spike"]["ruta_sonda_retencion"]
    assert ruta == CONFIGURACION_APP_SPIKE["prefijo_api"] + CONFIGURACION_APP_SPIKE["ruta_sonda_retencion"]
    return ruta


class TestSondaRetencion:
    def TestRespondeTrasLaDuracionPedida(self, Cliente, Ruta):
        inicio = time.monotonic()
        respuesta = Cliente.get(Ruta, params={"segundos": SEGUNDOS_PRUEBA})
        transcurrido = time.monotonic() - inicio

        assert respuesta.status_code == 200
        cuerpo = respuesta.json()
        assert cuerpo["estado"] == "ok"
        assert cuerpo["segundos_solicitados"] == SEGUNDOS_PRUEBA
        assert SEGUNDOS_PRUEBA <= transcurrido < SEGUNDOS_PRUEBA + SEGUNDOS_TOLERANCIA
        assert cuerpo["segundos_transcurridos"] >= SEGUNDOS_PRUEBA

    @pytest.mark.parametrize("segundos", [-1, CONFIGURACION_APP_SPIKE["maximo_segundos_retencion"] + 1])
    def TestRechazaDuracionesFueraDeRango(self, Cliente, Ruta, segundos):
        respuesta = Cliente.get(Ruta, params={"segundos": segundos})

        assert respuesta.status_code == 422

    def TestSondaAbacSinTokenInformaElFallo(self, Cliente):
        """La sonda OBO de ABAC (tarea 5.2) exige el token reenviado y no toca el workspace sin él."""
        ruta = CONFIGURACION_EXTENSION["s4"]["ruta_sondas_obo"]
        assert ruta == CONFIGURACION_APP_SPIKE["prefijo_api"] + CONFIGURACION_APP_SPIKE["ruta_sondas_abac"]

        respuesta = Cliente.get(ruta, params={"tabla": "c.e.t", "funcion": "c.e.f", "principal": "p", "prefijo": "x_"})

        assert respuesta.status_code == 200
        assert respuesta.json()["estado"] == "fallo"
        assert "on-behalf-of" in respuesta.json()["motivo"]

    def TestCicloSqlSinTokenInformaElFallo(self, Cliente):
        """El ciclo ABAC solo con SQL (decisión del 2026-12-14) exige el token reenviado."""
        ruta = CONFIGURACION_EXTENSION["s4"]["ruta_ciclo_sql_obo"]
        assert ruta == CONFIGURACION_APP_SPIKE["prefijo_api"] + CONFIGURACION_APP_SPIKE["ruta_ciclo_sql_abac"]
        parametros = {
            clave: "x"
            for clave in (
                "esquema", "tabla", "funcion_filtro", "funcion_mascara", "principal",
                "excepto", "clave_etiqueta", "valor_etiqueta", "prefijo",
            )
        }

        respuesta = Cliente.get(ruta, params=parametros)

        assert respuesta.status_code == 200
        assert respuesta.json()["estado"] == "fallo"
        assert "on-behalf-of" in respuesta.json()["motivo"]

    def TestNoNecesitaElTokenOnBehalfOf(self, Cliente, Ruta):
        respuesta = Cliente.get(Ruta, params={"segundos": 0})

        assert respuesta.status_code == 200
        assert respuesta.json()["estado"] == "ok"
