"""Prueba de aceptación de `app-web-api` (change `fronted-mejorado-base`, tarea 10.1).

Cada test está trazable 1:1 a un `Scenario` del delta
`openspec/changes/fronted-mejorado-base/specs/app-web-api/spec.md` (el nombre
del escenario va en el docstring). Recorre las operaciones reales del API
(previsualizar, confirmar, listados, sesión, salud y estáticos) sobre una
vertical con servicios simulados y la identidad simulada por token, sin red.
Cambiar el delta exige actualizar esta suite en el mismo paso.
"""

import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "tests" / "funcionales") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "funcionales"))

from _soporte_api import (  # noqa: E402
    SECRETO,
    TOKEN_ANA,
    TOKEN_BETO,
    ContextoDe,
    DescubrimientoFalso,
    DisponibilidadPassthrough,
    EjecucionEspia,
    ErrorDeDescubrimiento,
    PrevisualizacionTodoEjecutable,
)
from control_accesos.api import CrearAplicacion  # noqa: E402
from control_accesos.api.simulados import FabricaIdentidadSimulada  # noqa: E402
from control_accesos.autenticacion.errores import ErrorAutenticacionLlamante  # noqa: E402
from control_accesos.configuracion import ConfiguracionApp  # noqa: E402
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios  # noqa: E402
from control_accesos.ui.composicion import VerticalUi  # noqa: E402
from control_accesos.ui.controlador import ControladorGrantsUi  # noqa: E402
from control_accesos.ui.presentador import PresentadorGrantsUi  # noqa: E402
from control_accesos.ui.servicio_solicitud import ServicioSolicitudGrantsUi  # noqa: E402

TOKEN_EXPIRADO = "token-expirado-0123456789"
ANFITRION = "securitymanager.example.databricksapps.com"
SIN_ESTATICOS = Path(__file__).parent / "no-existe-frontend-compilado"
SELECCION = {
    "principales": [{"tipo": "grupo", "identificador": "analistas"}],
    "objetos": [{"tipo": "tabla_delta", "identificador": "ventas.core.clientes"}],
    "privilegios": ["SELECT"],
}


class RegistradorErrores:
    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, modulo=None, usuario=None, contexto="", marca_tiempo=None):
        self.registros.append({"excepcion": excepcion, "usuario": usuario, "contexto": contexto})

    def TextoCompleto(self):
        """Todo lo registrado, trazas incluidas, como texto."""
        return "\n".join(
            "".join(traceback.format_exception(r["excepcion"])) + repr(r) for r in self.registros
        )


class PrevisualizacionQueFalla:
    """Fallo no previsto del sistema externo con una credencial en el mensaje."""

    def Previsualizar(self, solicitud, identidad):
        raise RuntimeError(f"Fallo del transporte con Authorization: Bearer {SECRETO}")


class Entorno:
    """App de aceptación con sus dobles para inspeccionar."""

    def __init__(self, descubrimiento=None, previsualizacion=None, directorio_estaticos=SIN_ESTATICOS):
        self.configuracion = ConfiguracionApp.Cargar()
        self.registrador = RegistradorErrores()
        self.descubrimiento = descubrimiento or DescubrimientoFalso()
        self.previsualizacion = previsualizacion or PrevisualizacionTodoEjecutable()
        self.ejecucion = EjecucionEspia()

        def FabricaVertical(acceso_encabezados):
            controlador = ControladorGrantsUi(
                servicio_descubrimiento=self.descubrimiento,
                servicio_solicitud=ServicioSolicitudGrantsUi(),
                servicio_disponibilidad=DisponibilidadPassthrough(),
                servicio_previsualizacion=self.previsualizacion,
                servicio_ejecucion=self.ejecucion,
                presentador=PresentadorGrantsUi(),
                consultora=ConsultoraMatrizPrivilegios(),
            )
            return VerticalUi(controlador=controlador, identidad=None)

        aplicacion = CrearAplicacion(
            self.configuracion,
            fabrica_servicio_identidad=FabricaIdentidadSimulada(
                contextos={
                    TOKEN_ANA: ContextoDe("ana@empresa.com"),
                    TOKEN_BETO: ContextoDe("beto@empresa.com"),
                    TOKEN_EXPIRADO: ErrorAutenticacionLlamante(
                        f"Token expirado al validar Authorization: Bearer {SECRETO}"
                    ),
                },
                registrador_errores=self.registrador,
                configuracion=self.configuracion,
            ),
            fabrica_vertical=FabricaVertical,
            registrador_errores=self.registrador,
            directorio_estaticos=directorio_estaticos,
        )
        self.cliente = TestClient(aplicacion, base_url=f"https://{ANFITRION}", raise_server_exceptions=False)

    def Ruta(self, nombre):
        rutas = self.configuracion.ObtenerAtributo("api")
        return f"{rutas['prefijo']}{rutas[nombre]}"

    def Encabezados(self, token=TOKEN_ANA, escritura=False):
        encabezados = {self.configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): token}
        if escritura:
            marca = self.configuracion.ObtenerAtributo("marca_peticion_interfaz")
            encabezados.update(
                {
                    marca["encabezado"]: marca["valor"],
                    "Content-Type": "application/json",
                    "Origin": f"https://{ANFITRION}",
                    "Sec-Fetch-Site": "same-origin",
                }
            )
        return encabezados

    def Previsualizar(self, seleccion=SELECCION, token=TOKEN_ANA):
        return self.cliente.post(
            self.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=self.Encabezados(token)
        )

    def Confirmar(self, id_previsualizacion, seleccion=SELECCION, **cambios):
        encabezados = {**self.Encabezados(escritura=True), **cambios}
        return self.cliente.post(
            self.Ruta("ruta_confirmacion"),
            json={"id_previsualizacion": id_previsualizacion, "seleccion": seleccion},
            headers=encabezados,
        )


# ===================================================================== #
# Autenticación on-behalf-of en cada petición
# ===================================================================== #


def TestEscenarioPeticionConContextoValido():
    """Scenario: Petición con contexto válido."""
    entorno = Entorno()

    sesion = entorno.cliente.get(entorno.Ruta("ruta_sesion"), headers=entorno.Encabezados())
    previa = entorno.Previsualizar()

    assert sesion.status_code == 200
    assert sesion.json()["identificador"] == "ana@empresa.com"
    assert previa.status_code == 200
    assert len(entorno.previsualizacion.solicitudes) == 1


def TestEscenarioPeticionSinContextoOnBehalfOf():
    """Scenario: Petición sin contexto on-behalf-of."""
    entorno = Entorno()

    sin_contexto = entorno.cliente.post(entorno.Ruta("ruta_previsualizacion"), json={"seleccion": SELECCION})
    expirado = entorno.Previsualizar(token=TOKEN_EXPIRADO)

    for respuesta in (sin_contexto, expirado):
        assert respuesta.status_code == 401
        assert respuesta.json()["codigo"] == "no_autenticado"
        assert SECRETO not in respuesta.text
    assert entorno.previsualizacion.solicitudes == []
    assert entorno.registrador.registros, "El rechazo se registra en la bitácora de errores."
    assert SECRETO not in entorno.registrador.TextoCompleto()


def TestEscenarioDosLlamantesSimultaneos():
    """Scenario: Dos llamantes simultáneos."""
    entorno = Entorno()
    ruta = entorno.Ruta("ruta_sesion")
    tokens = [TOKEN_ANA, TOKEN_BETO] * 20

    with ThreadPoolExecutor(max_workers=8) as ejecutor:
        respuestas = list(
            ejecutor.map(lambda t: entorno.cliente.get(ruta, headers=entorno.Encabezados(t)).json(), tokens)
        )

    for token, respuesta in zip(tokens, respuestas):
        esperado = "ana@empresa.com" if token == TOKEN_ANA else "beto@empresa.com"
        assert respuesta["identificador"] == esperado


# ===================================================================== #
# Protección de las operaciones que modifican permisos
# ===================================================================== #


def TestEscenarioConfirmacionDesdeLaPropiaInterfaz():
    """Scenario: Confirmación desde la propia interfaz."""
    entorno = Entorno()
    previa = entorno.Previsualizar().json()

    respuesta = entorno.Confirmar(previa["id_previsualizacion"])

    assert respuesta.status_code == 200, respuesta.text
    assert [f["estado"] for f in respuesta.json()["filas"]] == ["otorgado"]
    assert len(entorno.ejecucion.solicitudes) == 1


def TestEscenarioInvocacionDesdeOtroOrigen():
    """Scenario: Invocación desde otro origen."""
    entorno = Entorno()
    previa = entorno.Previsualizar().json()

    por_origen = entorno.Confirmar(previa["id_previsualizacion"], Origin="https://malicioso.example.com")
    por_sitio = entorno.Confirmar(previa["id_previsualizacion"], **{"Sec-Fetch-Site": "cross-site"})

    for respuesta in (por_origen, por_sitio):
        assert respuesta.status_code == 403
        assert respuesta.json()["codigo"] == "escritura_no_permitida"
    assert entorno.ejecucion.solicitudes == []


def TestEscenarioOperacionDeEscrituraSinLaMarcaDeLaInterfaz():
    """Scenario: Operación de escritura sin la marca de la interfaz."""
    entorno = Entorno()
    previa = entorno.Previsualizar().json()
    marca = entorno.configuracion.ObtenerAtributo("marca_peticion_interfaz")["encabezado"]
    encabezados = {k: v for k, v in entorno.Encabezados(escritura=True).items() if k != marca}
    cuerpo = {"id_previsualizacion": previa["id_previsualizacion"], "seleccion": SELECCION}

    sin_marca = entorno.cliente.post(entorno.Ruta("ruta_confirmacion"), json=cuerpo, headers=encabezados)
    no_json = entorno.Confirmar(previa["id_previsualizacion"], **{"Content-Type": "text/plain"})

    assert sin_marca.status_code == 403
    assert no_json.status_code == 403
    assert entorno.ejecucion.solicitudes == []


def TestEscenarioLecturaSinEfectos():
    """Scenario: Lectura sin efectos."""
    entorno = Entorno()
    lecturas = [
        ("ruta_sesion", {}),
        ("ruta_tipos_principal", {}),
        ("ruta_tipos_objeto", {}),
        ("ruta_privilegios", {"tipo_objeto": "tabla_delta"}),
        ("ruta_principales", {"tipo_principal": "grupo"}),
        ("ruta_catalogos", {}),
        ("ruta_esquemas", {"catalogo": "ventas"}),
        ("ruta_objetos", {"tipo_objeto": "tabla_delta", "catalogo": "ventas", "esquema": "core"}),
        ("ruta_objetos", {"tipo_objeto": "sql_warehouse"}),
    ]

    for nombre, parametros in lecturas:
        respuesta = entorno.cliente.get(entorno.Ruta(nombre), params=parametros, headers=entorno.Encabezados())
        assert respuesta.status_code == 200, (nombre, respuesta.text)
    assert entorno.Previsualizar().status_code == 200

    assert entorno.ejecucion.solicitudes == [], "Ninguna lectura ni previsualización ejecuta grants."


# ===================================================================== #
# Respuestas de error controladas y sin secretos
# ===================================================================== #


def TestEscenarioErrorDeValidacionDeLaSolicitud():
    """Scenario: Error de validación de la solicitud."""
    entorno = Entorno()
    incompleta = {"principales": SELECCION["principales"], "objetos": SELECCION["objetos"]}

    respuesta = entorno.Previsualizar(incompleta)

    assert respuesta.status_code == 422
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "entrada_no_valida"
    assert cuerpo["mensaje"]
    (falta,) = [e for e in cuerpo["errores"] if e["campo"].endswith("privilegios")]
    assert falta["motivo"], "El motivo explica qué falta."


def TestEscenarioErrorInesperado():
    """Scenario: Error inesperado."""
    entorno = Entorno(previsualizacion=PrevisualizacionQueFalla())

    respuesta = entorno.Previsualizar()

    assert respuesta.status_code == 500
    assert set(respuesta.json()) == {"codigo", "mensaje"}
    assert respuesta.json()["codigo"] == "error_interno"
    assert "Traceback" not in respuesta.text and "RuntimeError" not in respuesta.text
    (registro,) = entorno.registrador.registros
    assert registro["usuario"] == "ana@empresa.com"
    assert Path(__file__).name in entorno.registrador.TextoCompleto(), "Se conserva el detalle (traza)."


def TestEscenarioErrorQueContieneUnToken():
    """Scenario: Error que contiene un token."""
    inesperado = Entorno(previsualizacion=PrevisualizacionQueFalla())
    controlado = Entorno(descubrimiento=DescubrimientoFalso(fallo=ErrorDeDescubrimiento()))

    respuestas = [
        inesperado.Previsualizar(),
        controlado.cliente.get(controlado.Ruta("ruta_catalogos"), headers=controlado.Encabezados()),
    ]

    for respuesta in respuestas:
        assert respuesta.status_code >= 400
        assert SECRETO not in respuesta.text
        assert "Bearer" not in respuesta.text
    assert inesperado.registrador.registros
    assert SECRETO not in inesperado.registrador.TextoCompleto()
    assert SECRETO not in controlado.registrador.TextoCompleto()


# ===================================================================== #
# Validación de las entradas en el servidor
# ===================================================================== #


def TestEscenarioEntradaManipulada():
    """Scenario: Entrada manipulada."""
    entorno = Entorno()
    tipo_inventado = {**SELECCION, "objetos": [{"tipo": "base_de_datos", "identificador": "x"}]}
    privilegio_no_admitido = {**SELECCION, "privilegios": ["BORRAR_TODO"]}

    por_tipo = entorno.Previsualizar(tipo_inventado)
    por_privilegio = entorno.Previsualizar(privilegio_no_admitido)

    assert por_tipo.status_code == 422 and por_tipo.json()["codigo"] == "entrada_no_valida"
    assert por_privilegio.status_code == 422 and por_privilegio.json()["codigo"] == "solicitud_no_valida"
    assert entorno.previsualizacion.solicitudes == []
    assert entorno.ejecucion.solicitudes == []


def TestEscenarioSolicitudPorEncimaDelLimite():
    """Scenario: Solicitud por encima del límite."""
    entorno = Entorno()
    limite = entorno.configuracion.ObtenerAtributo("limites_entrada")["maximo_elementos_por_lista"]
    recibidos = limite + 1
    excesiva = {
        **SELECCION,
        "objetos": [{"tipo": "tabla_delta", "identificador": f"ventas.core.t{i}"} for i in range(recibidos)],
    }

    respuesta = entorno.Previsualizar(excesiva)

    assert respuesta.status_code == 422
    (error,) = [e for e in respuesta.json()["errores"] if e["campo"] == "objetos"]
    assert str(limite) in error["motivo"], error
    assert str(recibidos) in error["motivo"], "El mensaje indica la cantidad recibida."
    assert entorno.previsualizacion.solicitudes == []


# ===================================================================== #
# Entrega de la interfaz y verificación de salud
# ===================================================================== #


def _Estaticos(tmp_path):
    (tmp_path / "index.html").write_text(
        "<!doctype html><title>SecurityManager</title><div id=raiz></div>", encoding="utf-8"
    )
    return tmp_path


def TestEscenarioAperturaDeLaAplicacion(tmp_path):
    """Scenario: Apertura de la aplicación."""
    entorno = Entorno(directorio_estaticos=_Estaticos(tmp_path))

    respuesta = entorno.cliente.get("/")

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "SecurityManager" in respuesta.text


def TestEscenarioConsultaDeSaludPorLaPlataforma():
    """Scenario: Consulta de salud por la plataforma."""
    entorno = Entorno()

    respuesta = entorno.cliente.get(entorno.Ruta("ruta_salud"))

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "operativo"}
    assert entorno.descubrimiento.llamadas == []


def TestEscenarioDireccionInexistenteDelServicio(tmp_path):
    """Scenario: Dirección inexistente del servicio."""
    entorno = Entorno(directorio_estaticos=_Estaticos(tmp_path))

    respuesta = entorno.cliente.get("/api/no-existe", headers=entorno.Encabezados())

    assert respuesta.status_code == 404
    assert respuesta.headers["content-type"].startswith("application/json")
    assert respuesta.json()["codigo"] == "operacion_inexistente"
    assert "SecurityManager" not in respuesta.text


# ===================================================================== #
# Estabilidad del contrato para la interfaz
# ===================================================================== #


def TestEscenarioInterfazYServicioDelMismoDespliegue():
    """Scenario: Interfaz y servicio del mismo despliegue."""
    configuracion = ConfiguracionApp.Cargar()
    rutas = {k: v for k, v in configuracion.ObtenerAtributo("api").items() if k.startswith("ruta_")}
    rutas_frontend = (RAIZ / "frontend" / "src" / "configuracion" / "rutasApi.ts").read_text(encoding="utf-8")
    cliente_frontend = (RAIZ / "frontend" / "src" / "datos" / "clienteApi.ts").read_text(encoding="utf-8")
    bundle = yaml.safe_load((RAIZ / "databricks.yml").read_text(encoding="utf-8"))

    # La interfaz toma las rutas y la marca de escritura del mismo archivo que el servicio.
    assert "config/app_properties.json" in rutas_frontend
    for clave in rutas:
        assert f"api.{clave}" in rutas_frontend, f"La interfaz no usa la ruta configurada {clave}."
    assert "marca_peticion_interfaz" in cliente_frontend
    # La interfaz compilada viaja en el mismo despliegue que el servicio.
    assert "frontend/dist/**" in bundle["sync"]["include"]
    distribuido = RAIZ / "frontend" / "dist" / "assets"
    if distribuido.exists():
        compilado = "".join(p.read_text(encoding="utf-8") for p in distribuido.glob("*.js"))
        for clave in ("ruta_previsualizacion", "ruta_confirmacion"):
            assert rutas[clave] in compilado, clave
