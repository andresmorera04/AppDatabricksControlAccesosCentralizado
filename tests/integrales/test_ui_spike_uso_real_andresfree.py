"""Spike de los hallazgos de uso real (H5) contra `andresFree`.

Change `ui-uso-real`, tareas 1.2 a 1.4 (design.md D2, D5 y D9).

Sondas que aportan la evidencia previa a la implementación:

- `-k serverless`: con qué listados se descubren «Default Interactive Compute» y
  «Default Automated Compute» y bajo qué recurso se gestiona su ACL;
- `-k acl`: ACL completa (directa y heredada) de cada superficie del plano de
  control, pertenencia del llamante a `admins` y niveles que declara cada
  recurso (incluido `IS_OWNER`);
- `-k datos`: otorgamiento como propietario sin grant explícito (con
  restauración) y texto del rechazo de Unity Catalog para un llamante sin
  autoridad (requiere el secret del service principal restringido).

Salvo `-k datos`, todas las sondas son de solo lectura. La evidencia se escribe
en `results/ui-uso-real/spike_uso_real.json` sin secretos y con el usuario
llamante sustituido por un marcador.
"""

import json
import os
import shutil
import uuid
from pathlib import Path

import pytest

from adaptador_sql_databricks import (
    DescubrirWarehouseServerless,
    EjecutarComandoCli,
    SesionSqlDatabricks,
)
import fixtures_computo as fixtures_computo

pytestmark = pytest.mark.free

PERFIL = fixtures_computo.PERFIL_FREE
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_EVIDENCIA = RAIZ_PROYECTO / "results" / "ui-uso-real" / "spike_uso_real.json"

# Marcador con el que se anonimiza al llamante en la evidencia versionada.
MARCADOR_LLAMANTE = "<llamante>"

# Rutas de las APIs sondeadas.
RUTA_API_SERVERLESS = "/api/2.0/serverless-compute"
RUTA_API_POLITICAS_COMPUTO = "/api/2.0/policies/compute"
RUTA_API_PERMISOS = "/api/2.0/permissions"
RUTA_API_APPS = "/api/2.0/apps"
RUTA_API_YO = "/api/2.0/preview/scim/v2/Me"

# Nombres de los dos serverless compute objects que reporta el hallazgo 6.
NOMBRE_INTERACTIVO = "Default Interactive Compute"
NOMBRE_AUTOMATIZADO = "Default Automated Compute"

RECURSO_SERVERLESS = "serverless-compute"
GRUPO_ADMINISTRADORES = "admins"
NIVEL_ADMINISTRAR = "CAN_MANAGE"
NIVEL_PROPIETARIO = "IS_OWNER"

# Privilegio y otorgatario (grupo aprobado) de la sonda del plano de datos.
PRIVILEGIO_SONDA_DATOS = "SELECT"
OTORGATARIO_SONDA_DATOS = fixtures_computo.NOMBRE_GRUPO_FREE


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


@pytest.fixture(scope="module")
def yo():
    """Identidad del llamante del perfil, con sus grupos."""
    return EjecutarComandoCli(["get", RUTA_API_YO], PERFIL)


def _Anonimizar(dato, usuario):
    """Sustituye el usuario llamante y su nombre mostrable en la evidencia."""
    if isinstance(dato, dict):
        return {
            clave: _Anonimizar(valor, usuario)
            for clave, valor in dato.items()
            if clave != "display_name" or "compute_policy_id" in dato
        }
    if isinstance(dato, (list, tuple)):
        return [_Anonimizar(valor, usuario) for valor in dato]
    if isinstance(dato, str) and usuario:
        return dato.replace(usuario, MARCADOR_LLAMANTE)
    return dato


def _Registrar(seccion, contenido, usuario):
    """Escribe una sección de la evidencia conservando las demás."""
    RUTA_EVIDENCIA.parent.mkdir(parents=True, exist_ok=True)
    evidencia = {}
    if RUTA_EVIDENCIA.is_file():
        evidencia = json.loads(RUTA_EVIDENCIA.read_text(encoding="utf-8"))
    evidencia.setdefault(seccion, {}).update(_Anonimizar(contenido, usuario))
    RUTA_EVIDENCIA.write_text(
        json.dumps(evidencia, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _LeerAcl(recurso, identificador=""):
    """Lee la ACL completa (directa y heredada) de un objeto."""
    ruta = f"{RUTA_API_PERMISOS}/{recurso}"
    if identificador:
        ruta = f"{ruta}/{identificador}"
    return EjecutarComandoCli(["get", ruta], PERFIL)


def _Niveles(recurso, identificador=""):
    """Niveles de permiso que declara el recurso."""
    ruta = f"{RUTA_API_PERMISOS}/{recurso}"
    if identificador:
        ruta = f"{ruta}/{identificador}"
    respuesta = EjecutarComandoCli(["get", f"{ruta}/permissionLevels"], PERFIL)
    return [nivel["permission_level"] for nivel in respuesta["permission_levels"]]


def _EntradasDeGrupo(acl, grupo):
    """Permisos que la ACL atribuye a un grupo."""
    return [
        permiso
        for entrada in acl.get("access_control_list", [])
        if entrada.get("group_name") == grupo
        for permiso in entrada.get("all_permissions", [])
    ]


# ---------------------------------------------------------------------------
# Tarea 1.2: serverless compute.
# ---------------------------------------------------------------------------


def TestSondaServerlessDescubreAmbosComputos(yo):
    """El interactivo y el automatizado salen de listados distintos."""
    interactivos = EjecutarComandoCli(["get", RUTA_API_SERVERLESS], PERFIL).get(
        "serverless_computes", []
    )
    politicas = EjecutarComandoCli(
        ["get", RUTA_API_POLITICAS_COMPUTO], PERFIL
    ).get("compute_policies", [])

    nombres_interactivos = [objeto["name"] for objeto in interactivos]
    nombres_politicas = [politica["display_name"] for politica in politicas]

    assert NOMBRE_INTERACTIVO in nombres_interactivos
    assert NOMBRE_AUTOMATIZADO not in nombres_interactivos
    assert NOMBRE_AUTOMATIZADO in nombres_politicas

    automatizado = next(
        politica
        for politica in politicas
        if politica["display_name"] == NOMBRE_AUTOMATIZADO
    )
    identificador = automatizado["compute_policy_id"]
    acl = _LeerAcl(RECURSO_SERVERLESS, identificador)
    niveles = _Niveles(RECURSO_SERVERLESS, identificador)

    assert NIVEL_ADMINISTRAR in niveles
    assert acl["object_id"] == f"/{RECURSO_SERVERLESS}/{identificador}"

    _Registrar(
        "serverless",
        {
            "listado_interactivo": {
                "ruta": RUTA_API_SERVERLESS,
                "objetos": interactivos,
            },
            "listado_automatizado": {
                "ruta": RUTA_API_POLITICAS_COMPUTO,
                "objetos": politicas,
            },
            "recurso_acl_automatizado": RECURSO_SERVERLESS,
            "niveles_automatizado": niveles,
            "decision_d9": (
                "Existe listado: «Default Automated Compute» se descubre con el "
                "listado de políticas de cómputo "
                "(serverless_compute_service.list_compute_policies del SDK) y su "
                "ACL usa el recurso serverless-compute con compute_policy_id. No "
                "se necesita un identificador configurado."
            ),
        },
        yo.get("userName"),
    )


# ---------------------------------------------------------------------------
# Tarea 1.3: ACL completa del plano de control.
# ---------------------------------------------------------------------------


def _SuperficiesControl():
    """Un objeto representativo por superficie del plano de control."""
    warehouse_id = DescubrirWarehouseServerless(PERFIL)
    serverless_id = EjecutarComandoCli(["get", RUTA_API_SERVERLESS], PERFIL)[
        "serverless_computes"
    ][0]["serverless_compute_id"]
    apps = EjecutarComandoCli(["get", RUTA_API_APPS], PERFIL).get("apps", [])
    superficies = {
        "sql_warehouse": ("sql/warehouses", warehouse_id),
        "serverless_compute": (RECURSO_SERVERLESS, serverless_id),
        "uso_token": ("authorization/tokens", ""),
    }
    if apps:
        superficies["databricks_app"] = ("apps", apps[0]["name"])
    return superficies


def TestSondaAclAdministradoresYPropietario(yo):
    """Cada superficie atribuye CAN_MANAGE a `admins`, casi siempre heredado."""
    grupos = [grupo.get("display") for grupo in yo.get("groups", [])]
    assert GRUPO_ADMINISTRADORES in grupos

    evidencia = {}
    for superficie, (recurso, identificador) in _SuperficiesControl().items():
        acl = _LeerAcl(recurso, identificador)
        permisos_admins = _EntradasDeGrupo(acl, GRUPO_ADMINISTRADORES)
        assert any(
            permiso["permission_level"] == NIVEL_ADMINISTRAR
            for permiso in permisos_admins
        ), f"'{superficie}' no atribuye {NIVEL_ADMINISTRAR} a admins."
        evidencia[superficie] = {
            "recurso": recurso,
            "acl": acl["access_control_list"],
            "niveles": _Niveles(recurso, identificador),
            "admins_heredado": [p["inherited"] for p in permisos_admins],
        }

    assert any(
        evidencia[superficie]["admins_heredado"] == [True]
        for superficie in evidencia
    )
    assert NIVEL_PROPIETARIO in evidencia["sql_warehouse"]["niveles"]
    niveles_propietario = [
        superficie
        for superficie, datos in evidencia.items()
        if NIVEL_PROPIETARIO in datos["niveles"]
    ]

    _Registrar(
        "acl",
        {
            "llamante_es_admins": True,
            "superficies": evidencia,
            "superficies_con_is_owner": niveles_propietario,
            "is_owner_administra_permisos": {
                "valor": True,
                "fuente": (
                    "https://learn.microsoft.com/en-us/azure/databricks/"
                    "security/auth/access-control/ (tabla de ACL de SQL "
                    "warehouses, fila «Modify permissions»: IS OWNER y CAN "
                    "MANAGE; consultada el 2026-11-27). No verificado "
                    "empíricamente: requiere un propietario que no sea admin."
                ),
            },
            "rol_cuenta_o_metastore_sin_admins": (
                "No verificado: no hay disponible un principal administrador de "
                "cuenta o de metastore fuera de admins (D2b, informativo)."
            ),
        },
        yo.get("userName"),
    )


# ---------------------------------------------------------------------------
# Tarea 1.4: plano de datos.
# ---------------------------------------------------------------------------


@pytest.fixture
def tabla_temporal():
    """Tabla propia en un catálogo efímero, eliminado siempre al terminar."""
    sesion = SesionSqlDatabricks(
        warehouse_id=DescubrirWarehouseServerless(PERFIL), perfil=PERFIL
    )
    catalogo = f"uso_real_spike_{uuid.uuid4().hex[:8]}"
    tabla = f"{catalogo}.esq_spike.tabla_spike"
    try:
        sesion.sql(f"CREATE CATALOG `{catalogo}`")
        sesion.sql(f"CREATE SCHEMA `{catalogo}`.`esq_spike`")
        sesion.sql(f"CREATE TABLE {tabla} (id INT)")
        yield sesion, tabla
    finally:
        sesion.sql(f"DROP CATALOG IF EXISTS `{catalogo}` CASCADE")


def _GrantsDe(sesion, tabla, principal):
    """Filas de SHOW GRANTS que nombran al principal."""
    return [
        fila
        for fila in sesion.sql(f"SHOW GRANTS ON TABLE {tabla}")
        if fila and fila[0] == principal
    ]


def TestSondaDatosPropietarioSinGrantExplicito(tabla_temporal, yo):
    """El propietario otorga aunque SHOW GRANTS no lo muestre con el privilegio."""
    sesion, tabla = tabla_temporal
    usuario = yo.get("userName")

    grants_propietario = _GrantsDe(sesion, tabla, usuario)
    assert not any(
        PRIVILEGIO_SONDA_DATOS in fila for fila in grants_propietario
    ), "El propietario figura con el privilegio: la sonda no es representativa."

    otorgado = False
    try:
        sesion.sql(
            f"GRANT {PRIVILEGIO_SONDA_DATOS} ON TABLE {tabla} "
            f"TO `{OTORGATARIO_SONDA_DATOS}`"
        )
        otorgado = True
        grants_otorgatario = _GrantsDe(sesion, tabla, OTORGATARIO_SONDA_DATOS)
        assert any(PRIVILEGIO_SONDA_DATOS in fila for fila in grants_otorgatario)
    finally:
        if otorgado:
            sesion.sql(
                f"REVOKE {PRIVILEGIO_SONDA_DATOS} ON TABLE {tabla} "
                f"FROM `{OTORGATARIO_SONDA_DATOS}`"
            )
    assert not _GrantsDe(sesion, tabla, OTORGATARIO_SONDA_DATOS)

    _Registrar(
        "datos",
        {
            "propietario_sin_grant_explicito": {
                "filas_show_grants_del_propietario": grants_propietario,
                "grant_aceptado": True,
                "otorgatario": OTORGATARIO_SONDA_DATOS,
                "restaurado": True,
            }
        },
        usuario,
    )


def TestSondaDatosRechazoSinAutoridad(tabla_temporal, yo):
    """Captura el texto del rechazo de Unity Catalog a un llamante sin autoridad."""
    secret = os.environ.get(fixtures_computo.VARIABLE_SECRET_EJECUTOR)
    if not secret:
        pytest.skip(
            f"Sin la variable de entorno {fixtures_computo.VARIABLE_SECRET_EJECUTOR} "
            "(secret del service principal restringido)."
        )
    from databricks.sdk import WorkspaceClient

    from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos
    from control_accesos.canales.reales.sesion_sql_remota import SesionSqlRemota
    from control_accesos.dominio.enumeraciones import (
        EstadoItem,
        TipoObjeto,
        TipoPrincipal,
    )
    from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal

    sesion, tabla = tabla_temporal
    cliente_restringido = WorkspaceClient(
        host=fixtures_computo.HostDePerfil(PERFIL),
        client_id=fixtures_computo.APP_ID_SP_EJECUTOR_RESTRINGIDO,
        client_secret=secret,
        auth_type="oauth-m2m",
    )
    canal = CanalSqlDatos(
        sesion_sql=SesionSqlRemota(
            api_ejecucion=cliente_restringido.statement_execution,
            warehouse_id=sesion.warehouse_id,
            token=None,
        )
    )
    item = ItemGrant(
        principal=Principal(OTORGATARIO_SONDA_DATOS, TipoPrincipal.GRUPO),
        privilegio=PRIVILEGIO_SONDA_DATOS,
        objeto=ObjetoSecurable(tabla, TipoObjeto.TABLA_DELTA),
    )

    resultado = canal.Otorgar(item)

    assert resultado.estado is not EstadoItem.OTORGADO
    assert not _GrantsDe(sesion, tabla, OTORGATARIO_SONDA_DATOS)
    _Registrar(
        "datos",
        {
            "rechazo_sin_autoridad": {
                "estado_del_canal": resultado.estado.value,
                "texto": str(resultado.detalle).replace(secret, "<secreto>"),
                "sin_cambios": True,
            }
        },
        yo.get("userName"),
    )
