"""Prueba funcional de la verificación de salud del API (tarea 3.1).

Change `fronted-mejorado-base`, spec `app-web-api`, requisito «Entrega de la
interfaz y verificación de salud»: la plataforma consulta la salud sin
autenticación de usuario y la respuesta no revela configuración, identidades
ni datos del workspace.

Se recorre por HTTP con el cliente de pruebas de FastAPI, sin servidor real.
"""

import json

from fastapi.testclient import TestClient

from control_accesos.api import CrearAplicacion
from control_accesos.configuracion import ConfiguracionApp

# Estado que la operación de salud debe informar cuando el servicio responde.
ESTADO_OPERATIVO = "operativo"


def _ClienteYConfiguracion():
    """Aplicación construida con la configuración del proyecto y su cliente HTTP."""
    configuracion = ConfiguracionApp.Cargar()
    return TestClient(CrearAplicacion(configuracion)), configuracion


def _RutaSalud(configuracion):
    """Ruta de la salud tomada de la configuración (regla No HardCoded)."""
    api = configuracion.ObtenerAtributo("api")
    return f"{api['prefijo']}{api['ruta_salud']}"


def TestSaludRespondeOperativoSinAutenticacion():
    """La salud responde 200 y «operativo» sin encabezados de usuario."""
    cliente, configuracion = _ClienteYConfiguracion()

    respuesta = cliente.get(_RutaSalud(configuracion))

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": ESTADO_OPERATIVO}


def TestSaludNoRevelaConfiguracionNiIdentidades():
    """La respuesta de salud no contiene valores de la configuración ni del usuario."""
    cliente, configuracion = _ClienteYConfiguracion()

    texto = json.dumps(cliente.get(_RutaSalud(configuracion)).json())

    valores_sensibles = [
        configuracion.catalogo,
        configuracion.ObtenerAtributo("nombre_encabezado_token_obo"),
        configuracion.ObtenerAtributo("grupo_administradores_workspace"),
    ]
    for valor in valores_sensibles:
        assert valor not in texto, f"La salud revela un valor de configuración: {valor!r}"


def TestSaludIgnoraCredencialesRecibidas():
    """Un encabezado de token en la petición no altera la respuesta ni aparece en ella."""
    cliente, configuracion = _ClienteYConfiguracion()
    nombre_encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    token_ficticio = "token-de-prueba-que-no-debe-aparecer"

    respuesta = cliente.get(_RutaSalud(configuracion), headers={nombre_encabezado: token_ficticio})

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": ESTADO_OPERATIVO}
    assert token_ficticio not in respuesta.text
