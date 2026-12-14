"""ABAC solo con Databricks SQL (change `spikes-extension-capacidades`, decisión del humano del 2026-12-14).

El humano confirmó retirar el SDK de los changes ABAC con una condición: probar
antes, solo con SQL, que de verdad basta. Esta prueba recorre el ciclo de
`spikes/arquitectura/ciclo_sql_abac.py` (todo lo que necesitan
`abac-politicas-consulta` y `abac-politicas-gestion`) por dos vías:

- **local**: la credencial del usuario del perfil `andresFree`;
- **OBO**: el token del usuario reenviado a la App de spike desplegada, que
  solo tiene el scope `sql` para esto.

Fixtures desechables: esquema, tabla con etiqueta gobernada en la tabla y en la
columna `CORREO`, función de filtro de un argumento y función de máscara. El
governed tag de prueba se crea para la prueba y se borra al terminar, como
autorizó el humano (2026-12-14). Las políticas las crea y las elimina el propio
ciclo; la prueba comprueba además que no quede ninguna.
"""

import importlib.util
import json
import shutil
import subprocess
import uuid
from pathlib import Path

import httpx
import pytest

import fixtures_computo
from adaptador_sql_databricks import SesionSqlDatabricks
from soporte_spike_extension import (
    CONFIGURACION,
    ESTADO_OK,
    PERFIL_FREE,
    PerfilDelModulo,
    SpRestringidoDePerfil,
    WarehouseDePerfil,
    ConsultarConColumnas,
    EjecutarSonda,
    EsquemaDesechable,
    Evidencia,
    NoEvaluada,
)

pytestmark = pytest.mark.free

PERFIL = PerfilDelModulo(globals())
EVIDENCIA = Evidencia("s4_abac_solo_sql.json", PERFIL)
OBJETOS = CONFIGURACION.Obtener("objetos_prueba")
S3 = CONFIGURACION.Obtener("s3")
CLAVE_ETIQUETA = S3["etiqueta_gobernada"]["clave"]
VALOR_ETIQUETA = S3["etiqueta_gobernada"]["valor"]
COLUMNA_MASCARA = S3["columna_enmascarada"].upper()
PRINCIPAL_POLITICA = S3["principal_politica"]
EXCEPTUADO = SpRestringidoDePerfil(PERFIL)[0]
DESCRIPCION_ETIQUETA = "Governed tag de prueba del spike spikes-extension-capacidades; se elimina al terminar."
ESTADO_APP_EN_EJECUCION = "RUNNING"
SEGUNDOS_LIMITE_OBO = 280

_RUTA_CICLO = Path(__file__).resolve().parents[2] / "spikes" / "arquitectura" / "ciclo_sql_abac.py"
_ESPECIFICACION = importlib.util.spec_from_file_location("ciclo_sql_abac", _RUTA_CICLO)
ciclo = importlib.util.module_from_spec(_ESPECIFICACION)
_ESPECIFICACION.loader.exec_module(ciclo)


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
def Sql():
    return SesionSqlDatabricks(WarehouseDePerfil(PERFIL), PERFIL)


@pytest.fixture(scope="module")
def EtiquetaDePrueba(Cliente):
    """Crea el governed tag de prueba si no existe y lo borra al terminar (solo si lo creó)."""
    from databricks.sdk.service.tags import TagPolicy, Value

    existia = CLAVE_ETIQUETA in {t.tag_key for t in Cliente.tag_policies.list_tag_policies()}
    if not existia:
        Cliente.tag_policies.create_tag_policy(
            tag_policy=TagPolicy(tag_key=CLAVE_ETIQUETA, values=[Value(name=VALOR_ETIQUETA)], description=DESCRIPCION_ETIQUETA)
        )
    yield
    if not existia:
        Cliente.tag_policies.delete_tag_policy(tag_key=CLAVE_ETIQUETA)
    restantes = {t.tag_key for t in Cliente.tag_policies.list_tag_policies()}
    EVIDENCIA.Registrar("estado_residual", "governed_tag", {"existia_antes": existia, "existe_despues": CLAVE_ETIQUETA in restantes})
    assert (CLAVE_ETIQUETA in restantes) == existia, "El governed tag de prueba no volvió a su estado previo."


@pytest.fixture(scope="module")
def Fixtures(Sql, EtiquetaDePrueba):
    with EsquemaDesechable(Sql, PERFIL, EVIDENCIA) as esquema:
        tabla = f"{esquema}.{OBJETOS['tabla_delta']}"
        parametros = {
            "esquema": esquema,
            "tabla": tabla,
            "funcion_filtro": f"{esquema}.{OBJETOS['funcion_filtro']}",
            "funcion_mascara": f"{esquema}.{OBJETOS['funcion_mascara']}",
            "principal": PRINCIPAL_POLITICA,
            "excepto": EXCEPTUADO,
            "clave_etiqueta": CLAVE_ETIQUETA,
            "valor_etiqueta": VALOR_ETIQUETA,
        }
        creacion = {}
        for clave, sentencia in {
            "tabla": f"CREATE TABLE {tabla} (ID INT, {COLUMNA_MASCARA} STRING)",
            "datos": f"INSERT INTO {tabla} VALUES (1, 'uno@example.com'), (2, 'dos@example.com')",
            "funcion_filtro": f"CREATE FUNCTION {parametros['funcion_filtro']}(VALOR STRING) RETURNS BOOLEAN RETURN VALOR <> 'dos@example.com'",
            "funcion_mascara": f"CREATE FUNCTION {parametros['funcion_mascara']}(VALOR STRING) RETURNS STRING RETURN '***'",
            "etiqueta_tabla": f"ALTER TABLE {tabla} SET TAGS ('{CLAVE_ETIQUETA}' = '{VALOR_ETIQUETA}')",
            "etiqueta_columna": f"ALTER TABLE {tabla} ALTER COLUMN {COLUMNA_MASCARA} SET TAGS ('{CLAVE_ETIQUETA}' = '{VALOR_ETIQUETA}')",
        }.items():
            creacion[clave], _ = EjecutarSonda(Sql, sentencia)
        EVIDENCIA.Registrar("fixtures", "creacion", creacion)
        assert all(s["estado"] == ESTADO_OK for s in creacion.values()), creacion
        yield {"sql": Sql, **parametros}


def _Registrar(seccion, pasos, extra=None):
    inesperados = ciclo.Evaluar(pasos)
    EVIDENCIA.Registrar(seccion, "resultado", {**(extra or {}), "inesperados": sorted(inesperados), "pasos": pasos})
    return inesperados


class TestCicloSoloSqlLocal:
    def TestCicloCompletoConLaCredencialDelUsuario(self, Fixtures):
        prefijo = f"{OBJETOS['prefijo_politica']}sololocal_{uuid.uuid4().hex[:6]}"
        pasos = ciclo.EjecutarCiclo(
            lambda sentencia: _Columnas(*ConsultarConColumnas(Fixtures["sql"], sentencia)),
            {**{k: v for k, v in Fixtures.items() if k != "sql"}, "prefijo": prefijo},
        )
        inesperados = _Registrar("local", pasos, {"credencial": f"usuario del perfil {PERFIL}"})
        assert not inesperados, {k: pasos[k] for k in inesperados}


def _Columnas(columnas, filas):
    return [c["nombre"] for c in columnas], filas


class TestCicloSoloSqlPorObo:
    def TestCicloCompletoConElTokenReenviado(self, Cliente, Fixtures):
        nombre_app = CONFIGURACION.Obtener("app_spike.nombre_app")
        try:
            app = Cliente.apps.get(nombre_app)
        except Exception as excepcion:  # noqa: BLE001
            EVIDENCIA.Registrar("obo", "resultado", NoEvaluada(f"La App de spike no existe: {excepcion}"))
            pytest.skip("La App de spike no está desplegada.")
        estado = app.app_status.state.value if app.app_status and app.app_status.state else None
        if estado != ESTADO_APP_EN_EJECUCION or not app.url:
            EVIDENCIA.Registrar("obo", "resultado", NoEvaluada(f"La App de spike no está en ejecución: {estado}"))
            pytest.skip(f"App de spike en estado {estado}.")

        salida = subprocess.run(
            ["databricks", "auth", "token", "--profile", PERFIL, "-o", "json"],
            capture_output=True, text=True, timeout=60, check=True,
        )
        token = json.loads(salida.stdout)["access_token"]
        prefijo = f"{OBJETOS['prefijo_politica']}soloobo_{uuid.uuid4().hex[:6]}"
        respuesta = httpx.get(
            f"{app.url.rstrip('/')}{CONFIGURACION.Obtener('s4.ruta_ciclo_sql_obo')}",
            params={**{k: v for k, v in Fixtures.items() if k != "sql"}, "prefijo": prefijo},
            headers={"Authorization": f"Bearer {token}"},
            timeout=SEGUNDOS_LIMITE_OBO,
        )
        cuerpo = respuesta.json() if respuesta.headers.get("content-type", "").startswith("application/json") else {"texto": respuesta.text[:500]}
        residuales, _ = EjecutarSonda(Fixtures["sql"], f"SHOW EFFECTIVE POLICIES ON TABLE {Fixtures['tabla']}")
        pasos = cuerpo.get("pasos", {})
        inesperados = _Registrar(
            "obo",
            pasos,
            {
                "app": nombre_app,
                "scopes_declarados": list(app.user_api_scopes or []),
                "codigo_http": respuesta.status_code,
                "politicas_restantes": residuales.get("filas"),
                "respuesta_sin_pasos": {k: v for k, v in cuerpo.items() if k != "pasos"},
            },
        )
        assert respuesta.status_code == 200, cuerpo
        assert pasos, cuerpo
        assert not inesperados, {k: pasos[k] for k in inesperados}
        assert not residuales.get("filas"), "Quedaron políticas del ciclo OBO."
