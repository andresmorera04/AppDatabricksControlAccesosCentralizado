"""Marca de tiempo de las bitácoras en UTC (change `fronted-mejorado-revocar`, tarea 7.16).

La App desplegada corre en UTC y las ejecuciones locales en la zona del equipo.
Para que los eventos de ambas se ordenen bien en la misma tabla, toda marca por
defecto es la hora UTC, sin zona (el warehouse interpreta el literal en UTC).
Las pruebas fijan una zona distinta de UTC para que la diferencia sea visible.
"""

import time
from datetime import datetime, timedelta, timezone

import pytest

from control_accesos.bitacora.constructores import ConstruirRegistroError
from control_accesos.bitacora.escritores_remotos import BitacoraErroresRemota, BitacoraEventosRemota
from control_accesos.bitacora.modelos import AhoraUtc, DetalleError, EventoBitacora, RegistroError
from control_accesos.configuracion.configuracion_app import ConfiguracionApp

TOLERANCIA = timedelta(seconds=5)


@pytest.fixture(autouse=True)
def ZonaCostaRica(monkeypatch):
    """Reloj local en UTC−6, como el equipo de desarrollo."""
    monkeypatch.setenv("TZ", "America/Costa_Rica")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


class SesionRegistro:
    def __init__(self):
        self.sentencias = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        return []


def _Configuracion(tmp_path):
    ruta = tmp_path / "app_properties.json"
    ruta.write_text('{"catalogo": "control"}', encoding="utf-8")
    return ConfiguracionApp.Cargar(ruta_archivo=ruta)


def _EsAhoraUtc(marca):
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    return marca.tzinfo is None and abs(marca - ahora) < TOLERANCIA


def TestLaZonaDePruebaNoEsUtc():
    assert datetime.now() - datetime.now(timezone.utc).replace(tzinfo=None) < -timedelta(hours=5)


def TestAhoraUtcEsLaHoraUtcSinZona():
    assert _EsAhoraUtc(AhoraUtc())


def TestEventoPorDefectoEnUtc():
    assert _EsAhoraUtc(EventoBitacora(accion="x").marca_tiempo)


def TestErrorPorDefectoEnUtc():
    detalle = DetalleError(tipo_excepcion="ValueError", mensaje="m", traza="t", contexto="")
    assert _EsAhoraUtc(RegistroError(modulo="m", detalle=detalle).marca_tiempo)


def TestConstructorDeErroresEnUtc():
    assert _EsAhoraUtc(ConstruirRegistroError(ValueError("m"), "modulo").marca_tiempo)


def TestEscritorRemotoDeEventosEnUtc(tmp_path):
    evento = BitacoraEventosRemota(sesion=SesionRegistro(), configuracion=_Configuracion(tmp_path)).Registrar(accion="x")
    assert _EsAhoraUtc(evento.marca_tiempo)


def TestEscritorRemotoDeErroresEnUtc(tmp_path):
    registro = BitacoraErroresRemota(sesion=SesionRegistro(), configuracion=_Configuracion(tmp_path)).Registrar(
        ValueError("m"), "modulo"
    )
    assert _EsAhoraUtc(registro.marca_tiempo)


def TestLaInsercionRemotaLlevaLaHoraUtc(tmp_path):
    sesion = SesionRegistro()
    evento = BitacoraEventosRemota(sesion=sesion, configuracion=_Configuracion(tmp_path)).Registrar(accion="x")
    assert f"CAST('{evento.marca_tiempo.isoformat()}' AS TIMESTAMP)" in sesion.sentencias[0]


def TestUnaMarcaExplicitaSeRespeta(tmp_path):
    marca = datetime(2026, 1, 2, 3, 4, 5)
    evento = BitacoraEventosRemota(sesion=SesionRegistro(), configuracion=_Configuracion(tmp_path)).Registrar(
        accion="x", marca_tiempo=marca
    )
    assert evento.marca_tiempo == marca
