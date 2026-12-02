"""Pruebas funcionales del manejo uniforme de errores del API (tarea 5.5).

Change `fronted-mejorado-base`, capability `app-web-api`, requisito
«Respuestas de error controladas y sin secretos»; design.md D4.

Todo error se devuelve con la estructura `{codigo, mensaje}` (más `errores`
en las validaciones), con un mensaje comprensible en español, y se registra
en la bitácora de errores con el usuario llamante cuando está disponible.
Ninguna respuesta ni registro contiene tokens, encabezados de autorización ni
trazas internas.

Las operaciones que provocan cada error se añaden en la propia prueba sobre
la App construida, de modo que se ejercitan los manejadores reales.
"""

from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from pathlib import Path

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.autenticacion.modelos import ContextoLlamante
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoPrincipal

TOKEN_LLAMANTE = "token-ana-0123456789"
# Token ficticio con la forma de uno de Databricks. Se arma al ejecutar para que el
# archivo no contenga ninguna cadena con forma de secreto (escáneres de secretos).
SECRETO_EN_MENSAJE = "dapi" + "0123456789abcdef" * 2


class RegistradorErroresFalso:
    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, modulo=None, usuario=None, contexto="", marca_tiempo=None):
        self.registros.append({"excepcion": excepcion, "modulo": modulo, "usuario": usuario,
                               "contexto": contexto})


class CuerpoDePrueba(BaseModel):
    cantidad: int = Field(gt=0)
    nombre: str


# La prueba añade rutas a la App ya construida: sin frontend compilado, el
# montaje de estáticos en la raíz no las ocultaría (no depende de si se compiló).
SIN_ESTATICOS = Path(__file__).parent / "no-existe-frontend-compilado"


def _Montar():
    configuracion = ConfiguracionApp.Cargar()
    registrador = RegistradorErroresFalso()
    aplicacion = CrearAplicacion(
        configuracion,
        directorio_estaticos=SIN_ESTATICOS,
        fabrica_servicio_identidad=FabricaIdentidadSimulada(
            contextos={
                TOKEN_LLAMANTE: ContextoLlamante(
                    tipo=TipoPrincipal.USUARIO, identificador="ana@empresa.com", grupos=()
                )
            },
            configuracion=configuracion,
        ),
        registrador_errores=registrador,
    )
    identidad = aplicacion.state.dependencia_identidad

    def Validar(cuerpo: CuerpoDePrueba, _identidad=Depends(identidad)):
        return {"ok": True}

    def Fallar(_identidad=Depends(identidad)):
        raise RuntimeError(f"Fallo del transporte con Authorization: Bearer {SECRETO_EN_MENSAJE}")

    aplicacion.add_api_route("/api/prueba/validacion", Validar, methods=["POST"])
    aplicacion.add_api_route("/api/prueba/fallo", Fallar, methods=["GET"])
    encabezados = {configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): TOKEN_LLAMANTE}
    return TestClient(aplicacion, raise_server_exceptions=False), encabezados, registrador


def TestValidacionDevuelveEstructuraUniformeSinEcoDeLaEntrada():
    """Una entrada inválida se rechaza con los campos y motivos, sin repetir valores."""
    cliente, encabezados, _ = _Montar()

    respuesta = cliente.post(
        "/api/prueba/validacion",
        json={"cantidad": -1, "nombre": SECRETO_EN_MENSAJE, "sobrante": SECRETO_EN_MENSAJE},
        headers=encabezados,
    )

    assert respuesta.status_code == 422
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "entrada_no_valida"
    assert cuerpo["mensaje"]
    assert any(error["campo"] == "cantidad" for error in cuerpo["errores"])
    assert all(set(error) == {"campo", "motivo"} for error in cuerpo["errores"])
    assert SECRETO_EN_MENSAJE not in respuesta.text


def TestErrorInesperadoSinTrazaNiSecretos():
    """Un error inesperado responde 500 uniforme, sin traza ni el secreto."""
    cliente, encabezados, _ = _Montar()

    respuesta = cliente.get("/api/prueba/fallo", headers=encabezados)

    assert respuesta.status_code == 500
    assert set(respuesta.json()) == {"codigo", "mensaje"}
    assert respuesta.json()["codigo"] == "error_interno"
    assert "Traceback" not in respuesta.text
    assert "RuntimeError" not in respuesta.text
    assert SECRETO_EN_MENSAJE not in respuesta.text


def TestErrorInesperadoSeRegistraConElUsuarioYSinSecretos():
    """El error se registra con el usuario llamante y el mensaje redactado."""
    cliente, encabezados, registrador = _Montar()

    cliente.get("/api/prueba/fallo", headers=encabezados)

    assert len(registrador.registros) == 1
    registro = registrador.registros[0]
    assert registro["usuario"] == "ana@empresa.com"
    assert SECRETO_EN_MENSAJE not in str(registro["excepcion"])
    assert SECRETO_EN_MENSAJE not in registro["contexto"]
    assert "RuntimeError" in str(registro["excepcion"])
    # La traza se conserva para diagnóstico, pero sin el secreto.
    import traceback

    traza = "".join(traceback.format_exception(registro["excepcion"]))
    assert "Fallar" in traza
    assert SECRETO_EN_MENSAJE not in traza


def TestOperacionInexistente():
    """Una ruta del API que no existe responde 404 uniforme."""
    cliente, encabezados, _ = _Montar()

    respuesta = cliente.get("/api/no-existe", headers=encabezados)

    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "operacion_inexistente"
    assert respuesta.json()["mensaje"]


def TestMetodoNoPermitido():
    """Un método no admitido sobre una operación existente responde 405 uniforme."""
    cliente, encabezados, _ = _Montar()

    respuesta = cliente.post("/api/salud", headers=encabezados)

    assert respuesta.status_code == 405
    assert respuesta.json()["codigo"] == "metodo_no_permitido"


def TestNoAutenticadoConservaLaEstructuraUniforme():
    """El rechazo por identidad usa la misma estructura uniforme."""
    cliente, _, _ = _Montar()

    respuesta = cliente.get("/api/prueba/fallo")

    assert respuesta.status_code == 401
    assert set(respuesta.json()) == {"codigo", "mensaje"}
