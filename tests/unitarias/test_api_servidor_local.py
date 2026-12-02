"""Pruebas unitarias del servidor local simulado (tareas 5.4 y 6.8).

Change `fronted-mejorado-base`, design.md D13. El servidor local de las
pruebas de navegador arranca la App con `modo_canales_simulados` activo
sobre una copia temporal del archivo de propiedades: el archivo distribuido
no se modifica y conserva el modo desactivado.
"""

import json

from fastapi.testclient import TestClient

from control_accesos.api.servidor_local import CrearAplicacionLocalSimulada
from control_accesos.configuracion import ConfiguracionApp


def TestArchivoDistribuidoConservaElModoDesactivado():
    """El archivo de propiedades distribuido tiene el modo simulado desactivado."""
    assert ConfiguracionApp.Cargar().ObtenerAtributo("modo_canales_simulados") is False


def TestServidorLocalResuelveLaIdentidadSimulada():
    """En el servidor local, cualquier token resuelve el usuario de demostración."""
    configuracion = ConfiguracionApp.Cargar()
    rutas = configuracion.ObtenerAtributo("api")
    encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    cliente = TestClient(CrearAplicacionLocalSimulada())

    respuesta = cliente.get(f"{rutas['prefijo']}{rutas['ruta_sesion']}", headers={encabezado: "x"})

    assert respuesta.status_code == 200
    assert respuesta.json()["identificador"]


def TestServidorLocalSinTokenSigueRechazando():
    """Incluso simulado, una petición sin encabezado OBO no se autentica."""
    configuracion = ConfiguracionApp.Cargar()
    rutas = configuracion.ObtenerAtributo("api")
    cliente = TestClient(CrearAplicacionLocalSimulada())

    assert cliente.get(f"{rutas['prefijo']}{rutas['ruta_sesion']}").status_code == 401


def TestServidorLocalNoModificaElArchivoDistribuido():
    """Arrancar el servidor local no cambia el archivo distribuido."""
    configuracion = ConfiguracionApp.Cargar()
    antes = configuracion.ruta_archivo.read_text(encoding="utf-8")

    CrearAplicacionLocalSimulada()

    assert configuracion.ruta_archivo.read_text(encoding="utf-8") == antes
    assert json.loads(antes)["modo_canales_simulados"] is False
