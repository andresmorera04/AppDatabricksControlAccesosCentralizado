"""Catálogo propio de cada entorno (tarea 7.5, design.md D17)."""

import json

import pytest

from control_accesos.bitacora.escritores_remotos import BitacoraEventosRemota
from control_accesos.configuracion.configuracion_app import (
    RUTA_ARCHIVO_PROPIEDADES_POR_DEFECTO,
    ConfiguracionApp,
)
from control_accesos.configuracion.errores import ErrorArchivoPropiedadesInvalido

VARIABLE_HOST = "DATABRICKS_HOST"
HOST_AZURE = "adb-1234567890.12.azuredatabricks.net"
HOST_FREE = "dbc-abc123.cloud.databricks.com"


def _Archivo(tmp_path, **cambios):
    atributos = json.loads(
        RUTA_ARCHIVO_PROPIEDADES_POR_DEFECTO.read_text(encoding="utf-8")
    )
    atributos.update(cambios)
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps(atributos), encoding="utf-8")
    return ruta


@pytest.mark.parametrize(
    "host",
    [
        HOST_AZURE,
        f"https://{HOST_AZURE}",
        f"https://{HOST_AZURE.upper()}/",
        f"  https://{HOST_AZURE}/?o=123  ",
    ],
)
def TestElHostDeAzureUsaSuCatalogo(host):
    configuracion = ConfiguracionApp.Cargar(entorno={VARIABLE_HOST: host})

    assert configuracion.catalogo == "control_dev"


@pytest.mark.parametrize(
    "entorno",
    [
        {},
        {VARIABLE_HOST: ""},
        {VARIABLE_HOST: f"https://{HOST_FREE}"},
        # El sufijo debe cerrar el nombre del host, no aparecer en medio.
        {VARIABLE_HOST: "https://azuredatabricks.net.ejemplo.com"},
        {VARIABLE_HOST: f"https://{HOST_FREE}/.azuredatabricks.net"},
    ],
)
def TestCualquierOtroHostUsaElCatalogoPorDefecto(entorno):
    assert ConfiguracionApp.Cargar(entorno=entorno).catalogo == "control"


def TestSinEntornoInyectadoSeLeeElDelProceso(monkeypatch):
    monkeypatch.setenv(VARIABLE_HOST, f"https://{HOST_AZURE}")

    assert ConfiguracionApp.Cargar().catalogo == "control_dev"


def TestElCatalogoNoCambiaDespuesDeCargar(monkeypatch):
    entorno = {VARIABLE_HOST: HOST_FREE}
    configuracion = ConfiguracionApp.Cargar(entorno=entorno)

    entorno[VARIABLE_HOST] = HOST_AZURE

    assert configuracion.catalogo == "control"


def TestLasBitacorasUsanElCatalogoDelEntorno():
    class Sesion:
        sentencias = []

        def sql(self, sentencia):
            self.sentencias.append(sentencia)
            return []

    configuracion = ConfiguracionApp.Cargar(entorno={VARIABLE_HOST: HOST_AZURE})

    BitacoraEventosRemota(sesion=Sesion(), configuracion=configuracion).Registrar(
        "accion"
    )

    assert "control_dev.control_acceso_app" in Sesion.sentencias[0]


@pytest.mark.parametrize(
    "valor",
    [
        [".azuredatabricks.net"],
        {".azuredatabricks.net": ""},
        {".azuredatabricks.net": 5},
        {"": "control_dev"},
    ],
)
def TestUnaCorrespondenciaMalFormadaEsErrorExplicito(tmp_path, valor):
    ruta = _Archivo(tmp_path, catalogo_por_sufijo_host=valor)

    with pytest.raises(ErrorArchivoPropiedadesInvalido) as error:
        ConfiguracionApp.Cargar(ruta, entorno={})

    assert "catalogo_por_sufijo_host" in str(error.value)


def TestElModuloNoEmbebeCatalogosNiDominios():
    from control_accesos.configuracion import configuracion_app

    fuente = open(configuracion_app.__file__, encoding="utf-8").read()

    assert "control_dev" not in fuente and "azuredatabricks" not in fuente
