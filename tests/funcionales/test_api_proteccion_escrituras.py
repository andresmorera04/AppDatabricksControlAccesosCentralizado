"""Pruebas funcionales de la protección de las escrituras (tarea 5.6).

Change `fronted-mejorado-base`, capability `app-web-api`, requisito
«Protección de las operaciones que modifican permisos»; design.md D4.

La App se sirve detrás del proxy de Databricks, que autentica por la sesión
del navegador: una página ajena podría intentar una escritura con esa sesión.
Las operaciones que modifican permisos solo se aceptan si la petición:

- usa un método de escritura (POST);
- envía un cuerpo JSON;
- lleva la marca propia de la interfaz (encabezado y valor configurados);
- no declara venir de otro origen (`Origin`, `Sec-Fetch-Site`).

No se habilita CORS. Las lecturas no modifican permisos.
"""

from fastapi import Depends
from fastapi.testclient import TestClient

from pathlib import Path

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.configuracion import ConfiguracionApp

ANFITRION = "securitymanager.example.databricksapps.com"
RUTA_ESCRITURA = "/api/prueba/escritura"
RUTA_LECTURA = "/api/prueba/lectura"


# La prueba añade rutas a la App ya construida: sin frontend compilado, el
# montaje de estáticos en la raíz no las ocultaría (no depende de si se compiló).
SIN_ESTATICOS = Path(__file__).parent / "no-existe-frontend-compilado"


def _Montar():
    configuracion = ConfiguracionApp.Cargar()
    aplicacion = CrearAplicacion(
        configuracion,
        directorio_estaticos=SIN_ESTATICOS, fabrica_servicio_identidad=FabricaIdentidadSimulada(configuracion=configuracion)
    )
    permisos_modificados = []

    def Escribir(cuerpo: dict, _i=Depends(aplicacion.state.dependencia_identidad),
                 _p=Depends(aplicacion.state.dependencia_proteccion_escritura)):
        permisos_modificados.append(cuerpo)
        return {"ok": True}

    def Leer(_i=Depends(aplicacion.state.dependencia_identidad)):
        return {"permisos_modificados": len(permisos_modificados)}

    aplicacion.add_api_route(RUTA_ESCRITURA, Escribir, methods=["POST"])
    aplicacion.add_api_route(RUTA_LECTURA, Leer, methods=["GET"])

    marca = configuracion.ObtenerAtributo("marca_peticion_interfaz")
    encabezados_interfaz = {
        configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): "token",
        marca["encabezado"]: marca["valor"],
        "Origin": f"https://{ANFITRION}",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
    }
    cliente = TestClient(aplicacion, base_url=f"https://{ANFITRION}")
    return cliente, encabezados_interfaz, permisos_modificados, marca


def _Sin(encabezados, nombre):
    return {clave: valor for clave, valor in encabezados.items() if clave != nombre}


def TestEscrituraDesdeLaInterfazSeAcepta():
    """Una escritura con todas las condiciones de la interfaz se ejecuta."""
    cliente, encabezados, modificados, _ = _Montar()

    respuesta = cliente.post(RUTA_ESCRITURA, content='{"x": 1}', headers=encabezados)

    assert respuesta.status_code == 200
    assert modificados == [{"x": 1}]


def TestEscrituraDetrasDelProxyConAnfitrionReenviado():
    """Detrás del proxy, el anfitrión público llega en X-Forwarded-Host."""
    cliente, encabezados, modificados, _ = _Montar()
    encabezados = {**encabezados, "Host": "10.0.0.5:8000", "X-Forwarded-Host": ANFITRION}

    respuesta = cliente.post(RUTA_ESCRITURA, content='{"x": 1}', headers=encabezados)

    assert respuesta.status_code == 200
    assert len(modificados) == 1


def TestEscrituraDesdeOtroOrigenSeRechaza():
    """Un Origin de otro sitio se rechaza sin ejecutar nada."""
    cliente, encabezados, modificados, _ = _Montar()

    respuesta = cliente.post(
        RUTA_ESCRITURA, content='{"x": 1}', headers={**encabezados, "Origin": "https://malicioso.com"}
    )

    assert respuesta.status_code == 403
    assert respuesta.json()["codigo"] == "escritura_no_permitida"
    assert modificados == []


def TestEscrituraDeclaradaComoDeOtroSitioSeRechaza():
    """Sec-Fetch-Site distinto de same-origin se rechaza."""
    cliente, encabezados, modificados, _ = _Montar()

    respuesta = cliente.post(
        RUTA_ESCRITURA, content='{"x": 1}', headers={**encabezados, "Sec-Fetch-Site": "cross-site"}
    )

    assert respuesta.status_code == 403
    assert modificados == []


def TestEscrituraSinLaMarcaDeLaInterfazSeRechaza():
    """Sin el encabezado propio de la interfaz, la escritura se rechaza."""
    cliente, encabezados, modificados, marca = _Montar()

    respuesta = cliente.post(RUTA_ESCRITURA, content='{"x": 1}', headers=_Sin(encabezados, marca["encabezado"]))

    assert respuesta.status_code == 403
    assert modificados == []


def TestEscrituraConMarcaDeValorIncorrectoSeRechaza():
    """La marca debe tener exactamente el valor configurado."""
    cliente, encabezados, modificados, marca = _Montar()

    respuesta = cliente.post(
        RUTA_ESCRITURA, content='{"x": 1}', headers={**encabezados, marca["encabezado"]: "otro"}
    )

    assert respuesta.status_code == 403
    assert modificados == []


def TestEscrituraConCuerpoNoJsonSeRechaza():
    """Un cuerpo de formulario o de texto se rechaza (no es una petición de la interfaz)."""
    cliente, encabezados, modificados, _ = _Montar()

    for tipo in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data"):
        respuesta = cliente.post(
            RUTA_ESCRITURA, content='{"x": 1}', headers={**encabezados, "Content-Type": tipo}
        )
        assert respuesta.status_code == 403, tipo

    assert modificados == []


def TestEscrituraConMetodoDeLecturaNoSeAdmite():
    """Una escritura no se puede invocar con GET."""
    cliente, encabezados, modificados, _ = _Montar()

    respuesta = cliente.get(RUTA_ESCRITURA, headers=encabezados)

    assert respuesta.status_code == 405
    assert modificados == []


def TestLecturasNoModificanPermisos():
    """Las lecturas no requieren la protección y no modifican nada."""
    cliente, encabezados, modificados, marca = _Montar()

    respuesta = cliente.get(RUTA_LECTURA, headers=_Sin(encabezados, marca["encabezado"]))

    assert respuesta.status_code == 200
    assert respuesta.json() == {"permisos_modificados": 0}


def TestSinCors():
    """La App no responde con cabeceras CORS que habiliten otros orígenes."""
    cliente, encabezados, _, _ = _Montar()

    respuesta = cliente.options(
        RUTA_ESCRITURA,
        headers={"Origin": "https://malicioso.com", "Access-Control-Request-Method": "POST"},
    )

    assert "access-control-allow-origin" not in {clave.lower() for clave in respuesta.headers}
