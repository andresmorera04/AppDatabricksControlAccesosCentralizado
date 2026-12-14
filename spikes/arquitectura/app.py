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
7. **Retención** (change `spikes-extension-capacidades`, tarea 2.3): un
   endpoint que tarda lo indicado en responder, para medir el corte de
   petición de la plataforma.

El spike es autocontenido (no importa `control_accesos`) para desplegarse
solo. Ningún token, encabezado de autorización ni secreto se devuelve, se
registra ni se escribe en la evidencia.
"""

import asyncio
import json
import os
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Query, Request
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


@aplicacion.get(f"{PREFIJO_API}{CONFIGURACION['ruta_sonda_retencion']}")
async def SondaRetencion(
    segundos: float = Query(ge=0, le=CONFIGURACION["maximo_segundos_retencion"]),
):
    """Retiene la respuesta `segundos` y luego responde (change `spikes-extension-capacidades`, D4).

    Sirve para medir, con la App desplegada, a partir de qué duración la
    plataforma corta una petición. No usa el token on-behalf-of ni toca el
    workspace: solo mide el transporte. La espera es asíncrona para no
    bloquear el único proceso de trabajo mientras dura.
    """
    inicio = time.monotonic()
    await asyncio.sleep(segundos)
    return _Sonda(
        ESTADO_OK,
        segundos_solicitados=segundos,
        segundos_transcurridos=round(time.monotonic() - inicio, 3),
    )


def _OperacionObo(funcion, *argumentos, **opciones):
    """Ejecuta una operación con la credencial OBO y devuelve `ok` o `fallo` con el error (sin token)."""
    try:
        resultado = funcion(*argumentos, **opciones)
        if hasattr(resultado, "__iter__") and not hasattr(resultado, "as_dict"):
            return _Sonda(ESTADO_OK, cantidad=len(list(resultado)))
        return _Sonda(ESTADO_OK)
    except Exception as excepcion:  # noqa: BLE001 - el error es el dato de la sonda
        return _Sonda(
            ESTADO_FALLO,
            motivo=_MensajeDeError(excepcion),
            codigo=getattr(excepcion, "error_code", None),
        )


def _SqlObo(cliente, id_warehouse, sentencia):
    """Ejecuta una sentencia con la credencial OBO por la Statement Execution API."""
    resultado = cliente.statement_execution.execute_statement(
        warehouse_id=id_warehouse, statement=sentencia, wait_timeout=CONFIGURACION["segundos_espera_sentencia"]
    )
    estado = resultado.status.state.value if resultado.status and resultado.status.state else None
    if estado != "SUCCEEDED":
        error = resultado.status.error.message if resultado.status and resultado.status.error else estado
        raise RuntimeError(f"Sentencia {estado}: {error}")
    return resultado


def _DescribirPoliticaObo(cliente, id_warehouse, nombre, tabla):
    """`DESCRIBE POLICY` con la credencial OBO; devuelve las propiedades leídas (nombre y valor)."""
    try:
        resultado = _SqlObo(cliente, id_warehouse, f"DESCRIBE POLICY {nombre} ON TABLE {tabla}")
        filas = (resultado.result.data_array if resultado.result else None) or []
        return _Sonda(ESTADO_OK, propiedades=[list(fila) for fila in filas])
    except Exception as excepcion:  # noqa: BLE001 - el error es el dato de la sonda
        return _Sonda(ESTADO_FALLO, motivo=_MensajeDeError(excepcion))


@aplicacion.get(f"{PREFIJO_API}{CONFIGURACION['ruta_sondas_abac']}")
def SondasAbacObo(peticion: Request, tabla: str, funcion: str, principal: str, prefijo: str):
    """Sondas de políticas ABAC con el token OBO del llamante (change `spikes-extension-capacidades`, D7).

    Sobre una tabla y una función de filtro que la prueba integral creó en un
    esquema desechable: listar, crear, leer y eliminar una política con el SDK,
    y crear y eliminar otra con `CREATE POLICY` por SQL (scope `sql`). Cada
    operación informa `ok` o el error literal de la plataforma, para saber qué
    scope falta si alguna se rechaza. Las políticas creadas se eliminan aquí
    mismo; la prueba integral comprueba además que no quede ninguna.
    """
    token = _TokenLlamante(peticion)
    id_warehouse = os.environ.get(CONFIGURACION["variable_entorno_id_warehouse"], "").strip()
    if token is None:
        return _Sonda(ESTADO_FALLO, motivo="La petición no trae el encabezado on-behalf-of.")
    from databricks.sdk.service.catalog import PolicyInfo, PolicyType, RowFilterOptions, SecurableType

    cliente = _ClienteLlamante(token)
    nombre_sdk = f"{prefijo}sdk"
    nombre_sql = f"{prefijo}sql"
    politica = PolicyInfo(
        name=nombre_sdk,
        on_securable_type=SecurableType.TABLE,
        on_securable_fullname=tabla,
        policy_type=PolicyType.POLICY_TYPE_ROW_FILTER,
        for_securable_type=SecurableType.TABLE,
        to_principals=[principal],
        row_filter=RowFilterOptions(function_name=funcion),
        comment="spike obo sdk",
    )
    operaciones = {
        "sdk_listar": _OperacionObo(cliente.policies.list_policies, "TABLE", tabla),
        "sdk_crear": _OperacionObo(cliente.policies.create_policy, politica),
        "sdk_leer": _OperacionObo(cliente.policies.get_policy, "TABLE", tabla, nombre_sdk),
        "sdk_eliminar": _OperacionObo(cliente.policies.delete_policy, "TABLE", tabla, nombre_sdk),
    }
    if not id_warehouse:
        operaciones["sql_crear"] = _Sonda(ESTADO_NO_DISPONIBLE, motivo="La App no tiene asignado el recurso SQL warehouse.")
    else:
        operaciones["sql_crear"] = _OperacionObo(
            _SqlObo,
            cliente,
            id_warehouse,
            f"CREATE POLICY {nombre_sql} ON TABLE {tabla} COMMENT 'spike obo sql' "
            f"ROW FILTER {funcion} TO `{principal}` FOR TABLES",
        )
        operaciones["sql_describir"] = _DescribirPoliticaObo(cliente, id_warehouse, nombre_sql, tabla)
        operaciones["sql_eliminar"] = _OperacionObo(
            _SqlObo, cliente, id_warehouse, f"DROP POLICY {nombre_sql} ON TABLE {tabla}"
        )
    return _Sonda(ESTADO_OK, operaciones=operaciones, longitud_token=len(token))


def _CicloSqlAbac():
    """Carga `ciclo_sql_abac.py` por ruta (el spike se ejecuta desde su carpeta y también se carga por ruta en las pruebas)."""
    import importlib.util

    ruta = Path(__file__).resolve().parent / "ciclo_sql_abac.py"
    especificacion = importlib.util.spec_from_file_location("ciclo_sql_abac", ruta)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


@aplicacion.get(f"{PREFIJO_API}{CONFIGURACION['ruta_ciclo_sql_abac']}")
def CicloSqlAbacObo(
    peticion: Request,
    esquema: str,
    tabla: str,
    funcion_filtro: str,
    funcion_mascara: str,
    principal: str,
    excepto: str,
    clave_etiqueta: str,
    valor_etiqueta: str,
    prefijo: str,
):
    """Ciclo ABAC completo solo con SQL y el token OBO del llamante (decisión del humano del 2026-12-14)."""
    token = _TokenLlamante(peticion)
    if token is None:
        return _Sonda(ESTADO_FALLO, motivo="La petición no trae el encabezado on-behalf-of.")
    id_warehouse = os.environ.get(CONFIGURACION["variable_entorno_id_warehouse"], "").strip()
    if not id_warehouse:
        return _Sonda(ESTADO_NO_DISPONIBLE, motivo="La App no tiene asignado el recurso SQL warehouse.")
    cliente = _ClienteLlamante(token)

    def Ejecutar(sentencia):
        resultado = _SqlObo(cliente, id_warehouse, sentencia)
        columnas = [c.name for c in (resultado.manifest.schema.columns or [])] if resultado.manifest and resultado.manifest.schema else []
        filas = (resultado.result.data_array if resultado.result else None) or []
        return columnas, [list(fila) for fila in filas]

    ciclo = _CicloSqlAbac()
    pasos = ciclo.EjecutarCiclo(
        Ejecutar,
        {
            "esquema": esquema,
            "tabla": tabla,
            "funcion_filtro": funcion_filtro,
            "funcion_mascara": funcion_mascara,
            "principal": principal,
            "excepto": excepto,
            "clave_etiqueta": clave_etiqueta,
            "valor_etiqueta": valor_etiqueta,
            "prefijo": prefijo,
        },
    )
    return _Sonda(ESTADO_OK, pasos=pasos, inesperados=sorted(ciclo.Evaluar(pasos)), longitud_token=len(token))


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
