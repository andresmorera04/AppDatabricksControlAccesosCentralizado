"""Pruebas funcionales de la identidad por petición (tarea 5.4).

Change `fronted-mejorado-base`, capability `app-web-api`, requisito
«Autenticación on-behalf-of en cada petición»; design.md D4.

Cada petición se resuelve con el contexto on-behalf-of de esa misma petición:

- con un contexto válido, la operación se evalúa con esa identidad;
- sin contexto o con un token expirado, se responde «no autenticado», la
  operación no se ejecuta y el error se registra sin el token;
- dos llamantes simultáneos reciben cada uno su propia identidad;
- la verificación de salud no exige identidad.

La identidad se simula por token (`FabricaIdentidadSimulada`): sin red.
"""

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.autenticacion.errores import ErrorAutenticacionLlamante
from control_accesos.autenticacion.modelos import ContextoLlamante, Grupo
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoPrincipal

TOKEN_ANA = "token-ana-0123456789"
TOKEN_BETO = "token-beto-0123456789"
TOKEN_EXPIRADO = "token-expirado-0123456789"


def _Contexto(identificador, nombre):
    return ContextoLlamante(
        tipo=TipoPrincipal.USUARIO,
        identificador=identificador,
        nombre_mostrable=nombre,
        grupos=(Grupo(identificador="1", nombre="users"),),
    )


class RegistradorErroresFalso:
    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, modulo=None, usuario=None, contexto="", marca_tiempo=None):
        self.registros.append((excepcion, modulo, usuario, contexto))


class ServicioMarcaEspia:
    """Servicio de marca que cuenta si la operación llegó a ejecutarse."""

    def __init__(self):
        self.llamadas = 0

    def Tema(self):
        self.llamadas += 1
        return {"nombre_aplicacion": "SecurityManager"}

    def Logo(self):
        raise AssertionError("no debe pedirse el logo")


def _Montar():
    configuracion = ConfiguracionApp.Cargar()
    registrador = RegistradorErroresFalso()
    marca = ServicioMarcaEspia()
    fabrica_identidad = FabricaIdentidadSimulada(
        contextos={
            TOKEN_ANA: _Contexto("ana@empresa.com", "Ana"),
            TOKEN_BETO: _Contexto("beto@empresa.com", "Beto"),
            TOKEN_EXPIRADO: ErrorAutenticacionLlamante("El token del llamante expiró."),
        },
        registrador_errores=registrador,
    )
    aplicacion = CrearAplicacion(
        configuracion, servicio_marca=marca, fabrica_servicio_identidad=fabrica_identidad
    )
    rutas = configuracion.ObtenerAtributo("api")
    encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    return TestClient(aplicacion), rutas, encabezado, registrador, marca


def _Ruta(rutas, nombre):
    return f"{rutas['prefijo']}{rutas[nombre]}"


def TestContextoValidoDevuelveLaIdentidadDelLlamante():
    """Con un contexto válido, la sesión informa la identidad de ese llamante."""
    cliente, rutas, encabezado, _, _ = _Montar()

    respuesta = cliente.get(_Ruta(rutas, "ruta_sesion"), headers={encabezado: TOKEN_ANA})

    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "identificador": "ana@empresa.com",
        "nombre_mostrable": "Ana",
        "tipo": "usuario",
    }


def TestSinContextoSeRechazaSinEjecutar():
    """Sin encabezado on-behalf-of: no autenticado y la operación no se ejecuta."""
    cliente, rutas, _, registrador, marca = _Montar()

    respuesta = cliente.get(_Ruta(rutas, "ruta_marca"))

    assert respuesta.status_code == 401
    assert respuesta.json()["codigo"] == "no_autenticado"
    assert respuesta.json()["mensaje"]
    assert marca.llamadas == 0
    assert len(registrador.registros) == 1


def TestTokenExpiradoSeRechazaYSeRegistraSinElToken():
    """Un token expirado se rechaza y el error se registra sin el token."""
    cliente, rutas, encabezado, registrador, marca = _Montar()

    respuesta = cliente.get(_Ruta(rutas, "ruta_marca"), headers={encabezado: TOKEN_EXPIRADO})

    assert respuesta.status_code == 401
    assert respuesta.json()["codigo"] == "no_autenticado"
    assert marca.llamadas == 0
    assert len(registrador.registros) == 1
    assert TOKEN_EXPIRADO not in repr(registrador.registros)
    assert TOKEN_EXPIRADO not in respuesta.text


def TestTokenDesconocidoSeRechaza():
    """Un token que no corresponde a ningún llamante se rechaza."""
    cliente, rutas, encabezado, _, _ = _Montar()

    respuesta = cliente.get(_Ruta(rutas, "ruta_sesion"), headers={encabezado: "token-desconocido"})

    assert respuesta.status_code == 401


def TestDosLlamantesSimultaneosConRespuestasAisladas():
    """Peticiones simultáneas de dos llamantes: cada una con su propia identidad."""
    cliente, rutas, encabezado, _, _ = _Montar()
    ruta = _Ruta(rutas, "ruta_sesion")
    tokens = [TOKEN_ANA, TOKEN_BETO] * 20

    with ThreadPoolExecutor(max_workers=8) as ejecutor:
        identidades = list(
            ejecutor.map(lambda token: cliente.get(ruta, headers={encabezado: token}).json(), tokens)
        )

    for token, identidad in zip(tokens, identidades):
        esperado = "ana@empresa.com" if token == TOKEN_ANA else "beto@empresa.com"
        assert identidad["identificador"] == esperado


def TestNoSeReutilizaLaIdentidadDeUnaPeticionAnterior():
    """Tras una petición válida, otra sin contexto sigue siendo rechazada."""
    cliente, rutas, encabezado, _, _ = _Montar()
    ruta = _Ruta(rutas, "ruta_sesion")

    assert cliente.get(ruta, headers={encabezado: TOKEN_ANA}).status_code == 200
    assert cliente.get(ruta).status_code == 401


def TestSaludNoExigeIdentidad():
    """La verificación de salud responde sin contexto on-behalf-of."""
    cliente, rutas, _, registrador, _ = _Montar()

    respuesta = cliente.get(_Ruta(rutas, "ruta_salud"))

    assert respuesta.status_code == 200
    assert registrador.registros == []


def TestLogoTambienExigeIdentidad():
    """La operación de logo exige identidad como el resto."""
    cliente, rutas, _, _, _ = _Montar()

    assert cliente.get(_Ruta(rutas, "ruta_logo")).status_code == 401
