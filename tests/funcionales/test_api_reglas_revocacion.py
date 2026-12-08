"""Reglas de revocación desde la configuración (change `fronted-mejorado-revocar`, tarea 6.5).

Design.md D7 y D8: el umbral de confirmación reforzada y el máximo de ítems
por lote salen de `config/app_properties.json`; el frontend no embebe valores.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from _soporte_api import MontarApi

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.configuracion import ConfiguracionApp


def TestReglasDesdeLaConfiguracion():
    entorno = MontarApi()
    respuesta = entorno.cliente.get(entorno.Ruta("ruta_reglas_revocacion"), headers=entorno.Encabezados())
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "umbral_confirmacion_reforzada": entorno.configuracion.ObtenerAtributo("umbral_confirmacion_reforzada_revocacion"),
        "maximo_items_por_lote": entorno.configuracion.ObtenerAtributo("limite_items_por_lote"),
    }


def TestValorInicialDelUmbral():
    assert ConfiguracionApp.Cargar().ObtenerAtributo("umbral_confirmacion_reforzada_revocacion") == 10


def TestExigeIdentidad():
    entorno = MontarApi()
    assert entorno.cliente.get(entorno.Ruta("ruta_reglas_revocacion")).status_code == 401


@pytest.mark.parametrize("valor", [0, -1, "10", True, None])
def TestUmbralInvalidoImpideArrancar(tmp_path, valor):
    original = ConfiguracionApp.Cargar()
    propiedades = json.loads(Path(original.ruta_archivo).read_text(encoding="utf-8"))
    propiedades["umbral_confirmacion_reforzada_revocacion"] = valor
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps(propiedades), encoding="utf-8")
    configuracion = ConfiguracionApp.Cargar(ruta)
    with pytest.raises(ValueError, match="umbral_confirmacion_reforzada_revocacion"):
        TestClient(CrearAplicacion(configuracion, fabrica_servicio_identidad=FabricaIdentidadSimulada(configuracion=configuracion)))
