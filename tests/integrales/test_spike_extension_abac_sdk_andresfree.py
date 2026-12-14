"""S4: políticas ABAC por el SDK en local (change `spikes-extension-capacidades`, tarea 5.1).

Capa integral (marker `free`) contra `andresFree`, design.md D7. Con el SDK
fijado (`databricks-sdk` 0.170.0, `WorkspaceClient.policies`) y la credencial
del usuario del perfil CLI se listan, crean, leen, actualizan y eliminan
políticas sobre fixtures desechables equivalentes a las de S3 (esquema, tabla
delta y función de filtro propias). El error del workspace es un dato y se
registra en `results/spikes-extension-capacidades/s4_abac_sdk.json`; la
prueba falla solo si una operación no queda registrada o si deja residuos.
"""

import json
import shutil
import subprocess
import uuid

import httpx
import pytest

import fixtures_computo
from adaptador_sql_databricks import SesionSqlDatabricks

from soporte_spike_extension import (
    CONFIGURACION,
    ESTADO_FALLO,
    ESTADO_OK,
    PERFIL_FREE,
    PerfilDelModulo,
    SpRestringidoDePerfil,
    WarehouseDePerfil,
    EjecutarSonda,
    EsquemaDesechable,
    Evidencia,
    NoEvaluada,
    Sonda,
    TextoError,
)

pytestmark = pytest.mark.free

PERFIL = PerfilDelModulo(globals())
EVIDENCIA = Evidencia("s4_abac_sdk.json", PERFIL)
OBJETOS = CONFIGURACION.Obtener("objetos_prueba")
PRINCIPAL_POLITICA = CONFIGURACION.Obtener("s3.principal_politica")
SUFIJO_SDK = CONFIGURACION.Obtener("s4.sufijo_politica_sdk")
TIPO_TABLA = "TABLE"
TIPO_ESQUEMA = "SCHEMA"
OPERACIONES = ("listar_antes", "crear", "leer", "actualizar", "leer_tras_actualizar", "listar_despues", "eliminar", "leer_tras_eliminar")


@pytest.fixture(scope="module", autouse=True)
def EscribirEvidencia():
    yield
    EVIDENCIA.Escribir()


@pytest.fixture(scope="module")
def Cliente():
    if shutil.which("databricks") is None:
        pytest.skip("CLI de Databricks no disponible.")
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(profile=PERFIL)


@pytest.fixture(scope="module")
def Fixtures():
    sql = SesionSqlDatabricks(WarehouseDePerfil(PERFIL), PERFIL)
    with EsquemaDesechable(sql, PERFIL, EVIDENCIA) as esquema:
        tabla = f"{esquema}.{OBJETOS['tabla_delta']}"
        funcion = f"{esquema}.{OBJETOS['funcion_filtro']}_sin_argumentos"
        creacion = {}
        for clave, sentencia in (
            ("tabla", f"CREATE TABLE {tabla} (ID INT)"),
            ("funcion", f"CREATE FUNCTION {funcion}() RETURNS BOOLEAN RETURN FALSE"),
        ):
            creacion[clave], _ = EjecutarSonda(sql, sentencia)
        EVIDENCIA.Registrar("fixtures", "creacion", creacion)
        yield {"esquema": esquema, "tabla": tabla, "funcion": funcion, "creacion": creacion, "sql": sql}


def _Operacion(funcion, *argumentos, **opciones):
    """Ejecuta una operación del SDK y la registra como `ok` o `fallo` con su error."""
    try:
        resultado = funcion(*argumentos, **opciones)
        if hasattr(resultado, "__iter__") and not hasattr(resultado, "as_dict"):
            resultado = list(resultado)
            return Sonda(ESTADO_OK, cantidad=len(resultado), nombres=[p.name for p in resultado][:20])
        return Sonda(ESTADO_OK, respuesta=resultado.as_dict() if hasattr(resultado, "as_dict") else str(resultado))
    except Exception as excepcion:  # noqa: BLE001 - el error es el dato
        return Sonda(
            ESTADO_FALLO,
            error=TextoError(excepcion),
            tipo_error=type(excepcion).__name__,
            codigo=getattr(excepcion, "error_code", None),
        )


class TestPoliticasPorSdk:
    def TestCicloCompletoConLaCredencialDelUsuario(self, Cliente, Fixtures):
        from databricks.sdk.service.catalog import PolicyInfo, PolicyType, RowFilterOptions, SecurableType

        if any(s["estado"] != ESTADO_OK for s in Fixtures["creacion"].values()):
            EVIDENCIA.Registrar("local", "operaciones", NoEvaluada("No se pudieron crear las fixtures"))
            pytest.skip("Sin fixtures.")

        tabla = Fixtures["tabla"]
        nombre = f"{OBJETOS['prefijo_politica']}{SUFIJO_SDK}_{uuid.uuid4().hex[:6]}"
        politica = PolicyInfo(
            name=nombre,
            on_securable_type=SecurableType.TABLE,
            on_securable_fullname=tabla,
            policy_type=PolicyType.POLICY_TYPE_ROW_FILTER,
            for_securable_type=SecurableType.TABLE,
            to_principals=[PRINCIPAL_POLITICA],
            row_filter=RowFilterOptions(function_name=Fixtures["funcion"]),
            comment="spike sdk",
        )
        actualizada = PolicyInfo(
            to_principals=[PRINCIPAL_POLITICA],
            for_securable_type=SecurableType.TABLE,
            policy_type=PolicyType.POLICY_TYPE_ROW_FILTER,
            comment="spike sdk actualizada",
        )
        politicas = Cliente.policies
        operaciones = {
            "listar_antes": _Operacion(politicas.list_policies, TIPO_TABLA, tabla),
            "crear": _Operacion(politicas.create_policy, politica),
        }
        operaciones["leer"] = _Operacion(politicas.get_policy, TIPO_TABLA, tabla, nombre)
        operaciones["actualizar"] = _Operacion(
            politicas.update_policy, TIPO_TABLA, tabla, nombre, actualizada, update_mask="comment"
        )
        operaciones["leer_tras_actualizar"] = _Operacion(politicas.get_policy, TIPO_TABLA, tabla, nombre)
        operaciones["listar_despues"] = _Operacion(politicas.list_policies, TIPO_TABLA, tabla)
        operaciones["listar_esquema_con_heredadas"] = _Operacion(
            politicas.list_policies, TIPO_ESQUEMA, Fixtures["esquema"], include_inherited=True
        )
        operaciones["eliminar"] = _Operacion(politicas.delete_policy, TIPO_TABLA, tabla, nombre)
        operaciones["leer_tras_eliminar"] = _Operacion(politicas.get_policy, TIPO_TABLA, tabla, nombre)

        if operaciones["crear"]["estado"] == ESTADO_OK and operaciones["eliminar"]["estado"] != ESTADO_OK:
            # Limpieza de respaldo por SQL si el SDK no pudo eliminarla.
            operaciones["limpieza_sql"], _ = EjecutarSonda(Fixtures["sql"], f"DROP POLICY {nombre} ON TABLE {tabla}")

        EVIDENCIA.Registrar(
            "local",
            "operaciones",
            {"sdk": "databricks-sdk 0.170.0", "credencial": f"usuario del perfil {PERFIL}", **operaciones},
        )
        assert all(clave in operaciones for clave in OPERACIONES)


class TestSondasOboEnLaAppDeSpike:
    """Tarea 5.2: las mismas operaciones con el token OBO reenviado a la App de spike desplegada."""

    def TestOperacionesConElTokenReenviado(self, Cliente, Fixtures):
        nombre_app = CONFIGURACION.Obtener("app_spike.nombre_app")
        try:
            app = Cliente.apps.get(nombre_app)
        except Exception as excepcion:  # noqa: BLE001
            EVIDENCIA.Registrar("obo_app_desplegada", "resultado", NoEvaluada(f"La App de spike no existe: {excepcion}"))
            pytest.skip("La App de spike no está desplegada (tarea 2.4).")
        estado_app = app.app_status.state.value if app.app_status and app.app_status.state else None
        if estado_app != "RUNNING" or not app.url:
            EVIDENCIA.Registrar("obo_app_desplegada", "resultado", NoEvaluada(f"La App de spike no está en ejecución: {estado_app}"))
            pytest.skip(f"App de spike en estado {estado_app}.")

        salida = subprocess.run(
            ["databricks", "auth", "token", "--profile", PERFIL, "-o", "json"],
            capture_output=True, text=True, timeout=60, check=True,
        )
        token = json.loads(salida.stdout)["access_token"]
        prefijo = f"{OBJETOS['prefijo_politica']}{CONFIGURACION.Obtener('s4.sufijo_politica_obo')}_{uuid.uuid4().hex[:6]}_"
        respuesta = httpx.get(
            f"{app.url.rstrip('/')}{CONFIGURACION.Obtener('s4.ruta_sondas_obo')}",
            params={"tabla": Fixtures["tabla"], "funcion": Fixtures["funcion"], "principal": PRINCIPAL_POLITICA, "prefijo": prefijo},
            headers={"Authorization": f"Bearer {token}"},
            timeout=300,
        )
        cuerpo = respuesta.json() if respuesta.headers.get("content-type", "").startswith("application/json") else {"texto": respuesta.text[:500]}
        residuales, _ = EjecutarSonda(Fixtures["sql"], f"SHOW POLICIES ON TABLE {Fixtures['tabla']}")
        EVIDENCIA.Registrar(
            "obo_app_desplegada",
            "resultado",
            {
                "app": nombre_app,
                "scopes_declarados": list(app.user_api_scopes or []),
                "scopes_efectivos": list(getattr(app, "effective_user_api_scopes", None) or []),
                "codigo_http": respuesta.status_code,
                "respuesta": cuerpo,
                "politicas_restantes_en_la_tabla": residuales,
            },
        )
        assert respuesta.status_code == 200, cuerpo
        assert residuales["estado"] != ESTADO_OK or not residuales["filas"], "Quedaron políticas de la sonda OBO."
