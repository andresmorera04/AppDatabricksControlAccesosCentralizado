"""Manejo uniforme de errores del API (change `fronted-mejorado-base`, tarea 5.5).

Spec `app-web-api`, «Respuestas de error controladas y sin secretos»;
design.md D4. Todo error se responde con la estructura `{codigo, mensaje}`
(las validaciones añaden `errores`, con `campo` y `motivo` por entrada), con
un mensaje comprensible en español:

| Situación | Estado | Código |
|---|---|---|
| Sin identidad on-behalf-of válida | 401 | `no_autenticado` |
| Entrada que no cumple el contrato | 422 | `entrada_no_valida` |
| Operación inexistente | 404 | `operacion_inexistente` |
| Método no admitido | 405 | `metodo_no_permitido` |
| Error inesperado | 500 | `error_interno` |

Los errores inesperados se registran en la bitácora de errores con el
usuario llamante, si la petición ya lo resolvió. Se registra una copia
saneada de la excepción: el mensaje pasa por `RedactorSecretos` y se
conservan los marcos de la traza (líneas de código, sin valores), de modo que
ni la respuesta ni el registro contienen tokens, encabezados de autorización
ni secretos. Las validaciones nunca repiten el valor recibido.
"""

import sys

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as ExcepcionHttpStarlette

from control_accesos.api.identidad import (
    CODIGO_NO_AUTENTICADO,
    MENSAJE_NO_AUTENTICADO,
    ErrorNoAutenticado,
)
from control_accesos.ui.redaccion import RedactorSecretos

# Identificador del módulo para la bitácora de errores.
MODULO_ERRORES_API = "api.errores"

CODIGO_ENTRADA_NO_VALIDA = "entrada_no_valida"
CODIGO_OPERACION_INEXISTENTE = "operacion_inexistente"
CODIGO_METODO_NO_PERMITIDO = "metodo_no_permitido"
CODIGO_ERROR_INTERNO = "error_interno"
CODIGO_ERROR_HTTP = "error_peticion"
CODIGO_DESCUBRIMIENTO_FALLIDO = "descubrimiento_fallido"
CODIGO_SOLICITUD_NO_VALIDA = "solicitud_no_valida"
CODIGO_SERVICIO_NO_DISPONIBLE = "servicio_no_disponible"

MENSAJE_ENTRADA_NO_VALIDA = "La petición no tiene el formato esperado. Revisa los campos indicados."
MENSAJE_OPERACION_INEXISTENTE = "La operación solicitada no existe."
MENSAJE_METODO_NO_PERMITIDO = "La operación no admite ese tipo de petición."
MENSAJE_ERROR_INTERNO = (
    "Ocurrió un error inesperado. Ya quedó registrado; inténtalo de nuevo y, si "
    "persiste, contacta al equipo de la plataforma."
)
MENSAJE_ERROR_HTTP = "La petición no pudo atenderse."

# Partes de la ubicación de un error de validación que no son nombres de campo.
UBICACIONES_NO_CAMPO = {"body", "query", "path", "header", "cookie"}

# Motivos en español de los tipos de error de validación más comunes; los
# valores entre llaves salen del contexto del error (nunca del valor recibido).
MOTIVOS_VALIDACION = {
    "missing": "es obligatorio",
    "greater_than": "debe ser mayor que {gt}",
    "greater_than_equal": "debe ser mayor o igual que {ge}",
    "less_than": "debe ser menor que {lt}",
    "less_than_equal": "debe ser menor o igual que {le}",
    "int_parsing": "debe ser un número entero",
    "int_type": "debe ser un número entero",
    "bool_parsing": "debe ser verdadero o falso",
    "bool_type": "debe ser verdadero o falso",
    "string_type": "debe ser un texto",
    "string_too_short": "debe tener al menos {min_length} caracteres",
    "string_too_long": "debe tener como máximo {max_length} caracteres",
    "list_type": "debe ser una lista",
    "too_short": "debe tener al menos {min_length} elementos",
    "too_long": "debe tener como máximo {max_length} elementos",
    "dict_type": "debe ser un objeto",
    "extra_forbidden": "no está admitido",
    "literal_error": "no es un valor admitido",
    "enum": "no es un valor admitido",
    "json_invalid": "el cuerpo no es JSON válido",
    "model_attributes_type": "debe ser un objeto",
}
MOTIVO_POR_DEFECTO = "no es válido"


class ErrorInesperadoApi(Exception):
    """Copia saneada de un error inesperado, apta para la bitácora."""


class ErrorEntradaNoValida(Exception):
    """Entrada rechazada por una regla del servidor que no expresa el esquema.

    Attributes:
        errores (list[dict]): errores `{campo, motivo}`.
    """

    def __init__(self, errores):
        super().__init__("entrada no válida")
        self.errores = errores


class ErrorSolicitudNoValida(Exception):
    """El dominio rechazó la selección (forma, matriz o cardinalidad)."""


class ErrorConflicto(Exception):
    """La operación no puede completarse con el estado actual (409).

    Attributes:
        codigo (str): código estable del conflicto.
        mensaje (str): explicación en español.
    """

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


class ErrorComposicion(Exception):
    """No se pudo preparar la operación (componer la vertical de la petición).

    Attributes:
        mensaje (str): motivo de la causa, aún sin redactar.
    """

    def __init__(self, mensaje):
        super().__init__(mensaje)
        self.mensaje = mensaje


class ErrorDescubrimientoFallido(Exception):
    """El listado de opciones falló (distinto de una lista vacía).

    Attributes:
        mensaje (str): motivo ya redactado, apto para la interfaz.
    """

    def __init__(self, mensaje):
        super().__init__(mensaje)
        self.mensaje = mensaje


def RespuestaError(estado, codigo, mensaje, **extra):
    """Respuesta JSON con la estructura uniforme."""
    return JSONResponse(status_code=estado, content={"codigo": codigo, "mensaje": mensaje, **extra})


def _MotivoValidacion(error):
    """Motivo en español de un error de validación, sin el valor recibido."""
    plantilla = MOTIVOS_VALIDACION.get(error.get("type"), MOTIVO_POR_DEFECTO)
    try:
        return plantilla.format(**(error.get("ctx") or {}))
    except (KeyError, IndexError):
        return MOTIVO_POR_DEFECTO


def _CampoValidacion(error):
    """Nombre del campo afectado (por ejemplo `seleccion.objetos.0`)."""
    partes = [str(parte) for parte in error.get("loc", ()) if parte not in UBICACIONES_NO_CAMPO]
    return ".".join(partes) or "cuerpo"


def RegistrarManejadoresDeErrores(aplicacion, registrador_errores=None):
    """Registra en la App los manejadores de errores uniformes.

    Args:
        aplicacion (FastAPI): aplicación a la que se añaden.
        registrador_errores: bitácora de errores; None usa la salida local.
    """
    redactor = RedactorSecretos()

    @aplicacion.exception_handler(ErrorNoAutenticado)
    async def ResponderNoAutenticado(peticion, excepcion):
        return RespuestaError(401, CODIGO_NO_AUTENTICADO, MENSAJE_NO_AUTENTICADO)

    @aplicacion.exception_handler(RequestValidationError)
    async def ResponderValidacion(peticion, excepcion):
        errores = [
            {"campo": _CampoValidacion(error), "motivo": _MotivoValidacion(error)}
            for error in excepcion.errors()
        ]
        return RespuestaError(422, CODIGO_ENTRADA_NO_VALIDA, MENSAJE_ENTRADA_NO_VALIDA, errores=errores)

    @aplicacion.exception_handler(ErrorEntradaNoValida)
    async def ResponderEntradaNoValida(peticion, excepcion):
        return RespuestaError(
            422, CODIGO_ENTRADA_NO_VALIDA, MENSAJE_ENTRADA_NO_VALIDA, errores=excepcion.errores
        )

    @aplicacion.exception_handler(ErrorSolicitudNoValida)
    async def ResponderSolicitudNoValida(peticion, excepcion):
        return RespuestaError(
            422, CODIGO_SOLICITUD_NO_VALIDA, redactor.MensajeDeErrorControlado(excepcion)
        )

    @aplicacion.exception_handler(ErrorConflicto)
    async def ResponderConflicto(peticion, excepcion):
        return RespuestaError(409, excepcion.codigo, redactor.Redactar(excepcion.mensaje))

    @aplicacion.exception_handler(ErrorComposicion)
    async def ResponderComposicion(peticion, excepcion):
        identidad = getattr(peticion.state, "identidad", None)
        motivo = redactor.Redactar(excepcion.mensaje)
        if registrador_errores is not None:
            try:
                registrador_errores.Registrar(
                    ErrorComposicion(motivo),
                    MODULO_ERRORES_API,
                    usuario=identidad.usuario_bitacora if identidad is not None else None,
                    contexto="composición de la operación de la petición",
                )
            except Exception:  # noqa: BLE001 - la bitácora no detiene la respuesta
                pass
        return RespuestaError(
            503, CODIGO_SERVICIO_NO_DISPONIBLE, f"No se pudo preparar la operación: {motivo}"
        )

    @aplicacion.exception_handler(ErrorDescubrimientoFallido)
    async def ResponderDescubrimientoFallido(peticion, excepcion):
        return RespuestaError(
            503,
            CODIGO_DESCUBRIMIENTO_FALLIDO,
            f"No se pudieron listar las opciones: {redactor.Redactar(excepcion.mensaje)}",
        )

    @aplicacion.exception_handler(ExcepcionHttpStarlette)
    async def ResponderHttp(peticion, excepcion):
        if excepcion.status_code == 404:
            return RespuestaError(404, CODIGO_OPERACION_INEXISTENTE, MENSAJE_OPERACION_INEXISTENTE)
        if excepcion.status_code == 405:
            return RespuestaError(405, CODIGO_METODO_NO_PERMITIDO, MENSAJE_METODO_NO_PERMITIDO)
        return RespuestaError(excepcion.status_code, CODIGO_ERROR_HTTP, MENSAJE_ERROR_HTTP)

    @aplicacion.exception_handler(Exception)
    async def ResponderErrorInesperado(peticion, excepcion):
        identidad = getattr(peticion.state, "identidad", None)
        usuario = identidad.usuario_bitacora if identidad is not None else None
        saneada = ErrorInesperadoApi(
            f"{type(excepcion).__name__}: {redactor.MensajeDeErrorControlado(excepcion)}"
        ).with_traceback(excepcion.__traceback__)
        contexto = redactor.Redactar(f"{peticion.method} {peticion.url.path}")
        if registrador_errores is None:
            print(f"[{MODULO_ERRORES_API}] {saneada} ({contexto})", file=sys.stderr)
        else:
            try:
                registrador_errores.Registrar(
                    saneada, MODULO_ERRORES_API, usuario=usuario, contexto=contexto
                )
            except Exception as error_registro:  # noqa: BLE001 - la bitácora no detiene la respuesta
                print(
                    f"[{MODULO_ERRORES_API}] No se pudo registrar el error: "
                    f"{type(error_registro).__name__}.",
                    file=sys.stderr,
                )
        return RespuestaError(500, CODIGO_ERROR_INTERNO, MENSAJE_ERROR_INTERNO)
