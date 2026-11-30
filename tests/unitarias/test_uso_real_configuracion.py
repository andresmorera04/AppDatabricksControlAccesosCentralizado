"""Configuración de la política de autoridad (change `ui-uso-real`, tarea 2.2).

Las políticas por plano, los niveles de administración y el grupo de
administradores salen de `config/app_properties.json`; un valor ausente o no
reconocido produce un error controlado y el código no embebe esos literales.
"""

import ast
import json
from pathlib import Path

import pytest

from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import Plano
from control_accesos.resolucion.errores import ErrorConfiguracionPoliticaAutoridad
from control_accesos.resolucion.politicas import (
    CrearPoliticasAutoridad,
    PoliticaAdministracion,
)

RAIZ = Path(__file__).resolve().parents[2]
RUTA_PROPIEDADES = RAIZ / "config" / "app_properties.json"
RUTA_MODULO = RAIZ / "control_accesos" / "resolucion" / "politicas.py"

ATRIBUTO_POLITICAS = "politica_autoridad_por_plano"
ATRIBUTO_NIVELES = "niveles_administracion_control"
ATRIBUTO_GRUPO = "grupo_administradores_workspace"


def _Configuracion(tmp_path, quitar=None, **cambios):
    atributos = json.loads(RUTA_PROPIEDADES.read_text(encoding="utf-8"))
    atributos.update(cambios)
    if quitar:
        del atributos[quitar]
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps(atributos), encoding="utf-8")
    return ConfiguracionApp.Cargar(ruta)


def TestLaConfiguracionDelProyectoDeclaraLaAutoridad():
    configuracion = ConfiguracionApp.Cargar()

    assert configuracion.ObtenerAtributo(ATRIBUTO_NIVELES) == [
        "CAN_MANAGE", "IS_OWNER",
    ]
    assert configuracion.ObtenerAtributo(ATRIBUTO_GRUPO) == "admins"
    assert set(configuracion.ObtenerAtributo(ATRIBUTO_POLITICAS)) == {
        "datos", "control",
    }
    politicas = CrearPoliticasAutoridad(configuracion)
    assert isinstance(politicas.ParaPlano(Plano.CONTROL), PoliticaAdministracion)


@pytest.mark.parametrize(
    "atributo", [ATRIBUTO_POLITICAS, ATRIBUTO_NIVELES, ATRIBUTO_GRUPO]
)
def TestAtributoAusenteProduceErrorControlado(tmp_path, atributo):
    with pytest.raises(ErrorConfiguracionPoliticaAutoridad, match=atributo):
        CrearPoliticasAutoridad(_Configuracion(tmp_path, quitar=atributo))


@pytest.mark.parametrize(
    "cambios",
    [
        {ATRIBUTO_POLITICAS: {"datos": "coincidencia_exacta", "control": "otra"}},
        {ATRIBUTO_POLITICAS: {"datos": "administracion", "control": "administracion"}},
        {ATRIBUTO_POLITICAS: {"control": "administracion"}},
        {ATRIBUTO_POLITICAS: "administracion"},
        {ATRIBUTO_NIVELES: []},
        {ATRIBUTO_NIVELES: "CAN_MANAGE"},
        {ATRIBUTO_GRUPO: "  "},
    ],
)
def TestValorNoReconocidoProduceErrorControlado(tmp_path, cambios):
    with pytest.raises(ErrorConfiguracionPoliticaAutoridad):
        CrearPoliticasAutoridad(_Configuracion(tmp_path, **cambios))


def TestElModuloNoEmbebeNivelesNiGrupo():
    arbol = ast.parse(RUTA_MODULO.read_text(encoding="utf-8"))
    literales = {
        nodo.value
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str)
    }

    assert not literales & {"admins", "CAN_MANAGE", "IS_OWNER"}
