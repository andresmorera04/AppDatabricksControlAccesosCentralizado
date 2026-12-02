"""Spike de arquitectura del change `fronted-mejorado-base` (design.md D2).

FastAPI mínimo que sirve un frontend compilado con Vite y expone sondas para
el gate GO/NO-GO de la nueva arquitectura:

1. **Encabezado on-behalf-of en una petición del navegador** (`fetch`): se
   informa si llega, nunca su valor.
2. **Identidad del llamante** resuelta por SCIM con ese token (solo lectura).
3. **Salud operativa** en la ruta del manifiesto.
4. **Estáticos** servidos desde `dist/`, sincronizado por el bundle.
5. **Logo con la identidad de la App** (D8): por la Files API desde una ruta
   de Volumes y por SQL (`read_files` binario) desde una ubicación `abfss`.
6. **Informativo** (tareas 2.6 y 2.7): lectura de la lista de permisos de un
   SQL warehouse con el token del llamante, para saber si el scope
   `access-management` fue aceptado. Solo lectura: nunca se escribe un
   permiso.

El spike es autocontenido (no importa `control_accesos`) para desplegarse
solo. Ningún token, encabezado de autorización ni secreto se devuelve, se
registra ni se escribe en la evidencia.
"""

import json
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Directorio del spike y su configuración (regla No HardCoded).
DIRECTORIO_SPIKE = Path(__file__).resolve().parent
CONFIGURACION = json.loads(
    (DIRECTORIO_SPIKE / "configuracion_spike.json").read_text(encoding="utf-8")
)

PREFIJO_API = CONFIGURACION["prefijo_api"]
NOMBRE_ENCABEZADO_OBO = CONFIGURACION["nombre_encabezado_token_obo"]
TIPO_AUTENTICACION_OBO = "pat"

# Estados de sonda compartidos con el frontend y con la prueba integral.
ESTADO_OK = "ok"
ESTADO_FALLO = "fallo"
ESTADO_NO_DISPONIBLE = "no_disponible"

# Prefijos de encabezado que la plataforma reenvía y cuyo NOMBRE (no valor) se
# registra para documentar lo que llega a la App.
PREFIJOS_ENCABEZADOS_REENVIADOS = ("x-forwarded-", "x-real-ip", "x-request-id")

aplicacion = FastAPI(title=CONFIGURACION["identificador_spike"])


def _Sonda(estado, **detalle):
    """Construye el resultado uniforme de una sonda.

    Args:
        estado (str): ESTADO_OK, ESTADO_FALLO o ESTADO_NO_DISPONIBLE.
        **detalle: datos no sensibles que explican el resultado.

    Returns:
        dict: resultado serializable de la sonda.
    """
    return {"estado": estado, **detalle}


def _MensajeDeError(excepcion):
    """Texto controlado de un error, sin trazas ni datos de autenticación."""
    return f"{type(excepcion).__name__}: {str(excepcion)[:500]}"


def _HostWorkspace():
    """Host del workspace inyectado por la plataforma, con esquema https."""
    host = os.environ.get(CONFIGURACION["variable_entorno_host_workspace"], "").strip()
    if host and not host.startswith("http"):
        host = f"https://{host}"
    return host or None


def _ClienteLlamante(token):
    """Cliente del workspace con el token OBO del llamante, sin heredar el SP."""
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(
        host=_HostWorkspace(), token=token, auth_type=TIPO_AUTENTICACION_OBO
    )


def _ClienteApp():
    """Cliente del workspace con la identidad propia de la App (su SP)."""
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def _TokenLlamante(peticion):
    """Token OBO del encabezado de la petición, o None si no llega."""
    valor = peticion.headers.get(NOMBRE_ENCABEZADO_OBO, "").strip()
    return valor or None


@aplicacion.get(f"{PREFIJO_API}/salud")
def Salud():
    """Salud operativa: no requiere autenticación ni lee configuración sensible."""
    return {"estado": ESTADO_OK, "spike": CONFIGURACION["identificador_spike"]}


@aplicacion.get(f"{PREFIJO_API}/sondas/encabezado")
def SondaEncabezado(peticion: Request):
    """Informa si el encabezado OBO llega a una petición del navegador."""
    nombres_reenviados = sorted(
        nombre
        for nombre in peticion.headers.keys()
        if nombre.lower().startswith(PREFIJOS_ENCABEZADOS_REENVIADOS)
    )
    token = _TokenLlamante(peticion)
    if token is None:
        return _Sonda(
            ESTADO_FALLO,
            encabezado=NOMBRE_ENCABEZADO_OBO,
            presente=False,
            encabezados_reenviados=nombres_reenviados,
        )
    return _Sonda(
        ESTADO_OK,
        encabezado=NOMBRE_ENCABEZADO_OBO,
        presente=True,
        longitud=len(token),
        encabezados_reenviados=nombres_reenviados,
    )


@aplicacion.get(f"{PREFIJO_API}/sondas/identidad")
def SondaIdentidad(peticion: Request):
    """Resuelve la identidad SCIM del llamante con su token OBO (solo lectura)."""
    token = _TokenLlamante(peticion)
    if token is None:
        return _Sonda(ESTADO_FALLO, motivo="La petición no trae el encabezado on-behalf-of.")
    try:
        yo = _ClienteLlamante(token).current_user.me()
        return _Sonda(
            ESTADO_OK,
            user_name=yo.user_name,
            display_name=yo.display_name,
            grupos=sorted(g.display for g in (yo.groups or []) if g.display),
        )
    except Exception as excepcion:  # noqa: BLE001 - la sonda informa, no propaga
        return _Sonda(ESTADO_FALLO, motivo=_MensajeDeError(excepcion))


@aplicacion.get(f"{PREFIJO_API}/sondas/logo-volumen")
def SondaLogoVolumen():
    """Lee el logo desde una ruta de Volumes con la identidad de la App."""
    ruta = os.environ.get(CONFIGURACION["variable_entorno_ruta_logo_volumen"], "").strip()
    if not ruta:
        return _Sonda(ESTADO_NO_DISPONIBLE, motivo="No se configuró una ruta de Volumes para la prueba.")
    try:
        respuesta = _ClienteApp().files.download(ruta)
        contenido = respuesta.contents.read()
        return _Sonda(
            ESTADO_OK,
            bytes=len(contenido),
            dentro_del_maximo=len(contenido) <= CONFIGURACION["tamano_maximo_logo_bytes"],
            tipo_contenido=getattr(respuesta, "content_type", None),
        )
    except Exception as excepcion:  # noqa: BLE001
        return _Sonda(ESTADO_FALLO, motivo=_MensajeDeError(excepcion))


@aplicacion.get(f"{PREFIJO_API}/sondas/logo-abfss")
def SondaLogoAbfss():
    """Lee el logo desde `abfss` por SQL (read_files binario) con la identidad de la App."""
    ruta = os.environ.get(CONFIGURACION["variable_entorno_ruta_logo_abfss"], "").strip()
    id_warehouse = os.environ.get(CONFIGURACION["variable_entorno_id_warehouse"], "").strip()
    if not ruta:
        return _Sonda(ESTADO_NO_DISPONIBLE, motivo="No se configuró una ubicación abfss para la prueba.")
    if not id_warehouse:
        return _Sonda(ESTADO_FALLO, motivo="La App no tiene asignado el recurso SQL warehouse.")
    try:
        from databricks.sdk.service.sql import StatementParameterListItem

        resultado = _ClienteApp().statement_execution.execute_statement(
            warehouse_id=id_warehouse,
            statement="SELECT LENGTH(content) AS bytes FROM read_files(:ruta, format => 'binaryFile') LIMIT 1",
            parameters=[StatementParameterListItem(name="ruta", value=ruta)],
            wait_timeout=CONFIGURACION["segundos_espera_sentencia"],
        )
        estado = resultado.status.state.value if resultado.status and resultado.status.state else None
        if estado != "SUCCEEDED":
            error = resultado.status.error.message if resultado.status and resultado.status.error else None
            return _Sonda(ESTADO_FALLO, estado_sentencia=estado, motivo=error)
        filas = resultado.result.data_array if resultado.result else None
        tamano = int(filas[0][0]) if filas else None
        return _Sonda(
            ESTADO_OK,
            bytes=tamano,
            dentro_del_maximo=tamano is not None and tamano <= CONFIGURACION["tamano_maximo_logo_bytes"],
        )
    except Exception as excepcion:  # noqa: BLE001
        return _Sonda(ESTADO_FALLO, motivo=_MensajeDeError(excepcion))


@aplicacion.get(f"{PREFIJO_API}/sondas/permisos-warehouse-llamante")
def SondaPermisosWarehouseLlamante(peticion: Request):
    """Informativo: ¿puede el token del llamante LEER la ACL de un warehouse?

    Solo lectura. Su resultado no forma parte del gate (design.md D2, punto 5).
    """
    token = _TokenLlamante(peticion)
    id_warehouse = os.environ.get(CONFIGURACION["variable_entorno_id_warehouse"], "").strip()
    if token is None:
        return _Sonda(ESTADO_FALLO, motivo="La petición no trae el encabezado on-behalf-of.")
    if not id_warehouse:
        return _Sonda(ESTADO_NO_DISPONIBLE, motivo="La App no tiene asignado el recurso SQL warehouse.")
    try:
        permisos = _ClienteLlamante(token).permissions.get(
            request_object_type="warehouses", request_object_id=id_warehouse
        )
        return _Sonda(ESTADO_OK, entradas=len(permisos.access_control_list or []))
    except Exception as excepcion:  # noqa: BLE001
        return _Sonda(ESTADO_FALLO, motivo=_MensajeDeError(excepcion))


@aplicacion.exception_handler(Exception)
def ManejarErrorNoPrevisto(peticion: Request, excepcion: Exception):
    """Respuesta controlada ante cualquier error: sin traza ni secretos."""
    return JSONResponse(status_code=500, content=_Sonda(ESTADO_FALLO, motivo=type(excepcion).__name__))


# Estáticos del frontend compilado. Se montan al final para que las rutas del
# API tengan prioridad. Si `dist/` no existe, el spike arranca igual y la
# salud responde: la ausencia se ve en el navegador como página no encontrada.
_DIRECTORIO_ESTATICOS = DIRECTORIO_SPIKE / CONFIGURACION["directorio_estaticos"]
if _DIRECTORIO_ESTATICOS.is_dir():
    aplicacion.mount("/", StaticFiles(directory=_DIRECTORIO_ESTATICOS, html=True), name="estaticos")


if __name__ == "__main__":
    # Un único proceso de trabajo: es el modo que usará la App (design.md D5).
    puerto = int(os.environ.get(CONFIGURACION["variable_entorno_puerto_app"], CONFIGURACION["puerto_por_defecto"]))
    uvicorn.run(aplicacion, host="0.0.0.0", port=puerto, workers=1)
