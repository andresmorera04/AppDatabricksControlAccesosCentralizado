"""Spike de fuentes, alcance y roles para la revocación (change `fronted-mejorado-revocar`, grupo 1).

Capa integral (marker `azure_approval`) contra `andresAzureDev`. Mide lo que el diseño
(design.md D3 y D4) dejó abierto antes de implementar el inventario:

- 1.1 qué vistas de privilegios de `system.information_schema` existen por
  tipo de objeto, sus columnas y si son consultables por un llamante que no es
  administrador;
- 1.2 el formato del beneficiario por tipo de principal y cómo se distingue en
  `SHOW GRANTS` un privilegio heredado de un contenedor;
- 1.3 la marca de herencia de la Permissions API en el plano de control y el
  tiempo de lectura por objeto;
- 1.4 las vías para leer el propietario del metastore;
- 1.5 qué filas recibe un segundo llamante (el service principal restringido)
  como otorgante, propietario, propietario del contenedor o titular de MANAGE;
- 1.6 si el API devuelve el rol de administrador de la cuenta (informativo);
- 1.7 el costo de `SHOW GRANTS` objeto por objeto.

Seguridad: las sondas son de solo lectura sobre lo preexistente. Solo crean,
otorgan y revocan sobre objetos propios (un esquema `revocar_spike_<sufijo>`
del catálogo de la configuración) y los eliminan al terminar. Las sondas del
segundo llamante necesitan el secret del service principal restringido en la
variable `CONTROL_ACCESOS_SP_AZURE_CLIENT_SECRET`; sin ella quedan registradas como
no evaluadas en la evidencia, nunca como superadas.

La evidencia se escribe en `results/fronted-mejorado-revocar/spike_fuentes_azure.json`
sin secretos.

Gemelo de `test_revocar_spike_fuentes_andresfree.py` (regla de paridad del proyecto): los mismos
casos contra `andresAzureDev`, con el grupo `desarrollo_regional`, el service principal
de aislamiento como segundo llamante y el catálogo `control_dev`.
"""

import json
import os
import re
import time
import uuid
from pathlib import Path

import pytest

import fixtures_computo
from soporte_ui_integral import ENTORNO_AZURE, _CatalogoDelEntorno
from adaptador_sql_databricks import (
    DescubrirWarehouseServerless,
    EjecutarComandoCli,
    ErrorTransporteDatabricks,
    SesionSqlDatabricks,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp

pytestmark = pytest.mark.azure_approval

PERFIL = fixtures_computo.PERFIL_AZURE
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_EVIDENCIA = RAIZ_PROYECTO / "results" / "fronted-mejorado-revocar" / "spike_fuentes_azure.json"
PREFIJO_ESQUEMA = "revocar_spike_"
CANTIDAD_OBJETOS_COSTO = 30
SIN_SECRET = "no_evaluado: falta el secret del service principal restringido"
PATRONES_SECRETO = (re.compile(r"eyJ[\w-]{10,}\.[\w-]{10,}"), re.compile(r"dapi[0-9a-f]{16,}"))

# Vista de privilegios esperada por tipo de objeto gestionado por la App.
# `None` marca un tipo sin vista conocida, que el spike confirma.
VISTA_POR_TIPO = {
    "catalogo": "catalog_privileges",
    "esquema": "schema_privileges",
    "tablas_vistas": "table_privileges",
    "volumen": "volume_privileges",
    "external_location": "external_location_privileges",
    "connection": "connection_privileges",
    "modelo_ml": None,
}

# Recursos de la Permissions API que se leen en el plano de control.
RECURSOS_CONTROL = ("sql/warehouses", "serverless-compute", "apps", "authorization/tokens")

EVIDENCIA = {"perfil": PERFIL, "notas": []}


# --------------------------------------------------------------------- #
# Fixtures y utilidades.
# --------------------------------------------------------------------- #


@pytest.fixture(scope="module", autouse=True)
def EscribirEvidencia():
    """Escribe la evidencia al terminar el módulo, sin secretos."""
    yield
    texto = json.dumps(EVIDENCIA, ensure_ascii=False, indent=2, default=str)
    for patron in PATRONES_SECRETO:
        assert not patron.search(texto), "La evidencia contendría un token."
    secreto = os.environ.get(fixtures_computo.VARIABLE_SECRET_AISLAMIENTO_AZURE)
    assert not secreto or secreto not in texto, "La evidencia contendría el secret."
    RUTA_EVIDENCIA.parent.mkdir(parents=True, exist_ok=True)
    RUTA_EVIDENCIA.write_text(texto + "\n", encoding="utf-8")


@pytest.fixture(scope="module")
def Sql():
    """Sesión SQL con la identidad del perfil (usuario administrador del workspace)."""
    return SesionSqlDatabricks(DescubrirWarehouseServerless(PERFIL), PERFIL)


@pytest.fixture(scope="module")
def Catalogo():
    return _CatalogoDelEntorno(ENTORNO_AZURE)


@pytest.fixture(scope="module")
def UsuarioActual(Sql):
    return Sql.EjecutarYLeer("SELECT current_user()")[0][0]


@pytest.fixture(scope="module")
def Esquemas(Sql, Catalogo):
    """Esquemas propios del spike; se eliminan al terminar (sin estado residual)."""
    sufijo = uuid.uuid4().hex[:8]
    creados = []

    def Crear(nombre_corto):
        nombre = f"{Catalogo}.{PREFIJO_ESQUEMA}{sufijo}_{nombre_corto}"
        Sql.EjecutarYLeer(f"CREATE SCHEMA {nombre}")
        creados.append(nombre)
        return nombre

    yield Crear
    usuario = Sql.EjecutarYLeer("SELECT current_user()")[0][0]
    for nombre in creados:
        # Se recupera la propiedad antes de borrar por si una sonda la cedió.
        _Intentar(Sql, f"ALTER SCHEMA {nombre} OWNER TO `{usuario}`")
        Sql.EjecutarYLeer(f"DROP SCHEMA IF EXISTS {nombre} CASCADE")
    restantes = Sql.EjecutarYLeer(
        "SELECT schema_name FROM system.information_schema.schemata "
        f"WHERE catalog_name = '{Catalogo}' AND schema_name LIKE '{PREFIJO_ESQUEMA}{sufijo}%'"
    )
    EVIDENCIA["estado_residual"] = {"esquemas_restantes": restantes}
    assert restantes == [], f"Quedaron esquemas del spike: {restantes}"


@pytest.fixture(scope="module")
def ClienteRestringido():
    """Cliente del service principal restringido, o None sin su secret."""
    secreto = os.environ.get(fixtures_computo.VARIABLE_SECRET_AISLAMIENTO_AZURE)
    if not secreto:
        return None
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(
        host=fixtures_computo.HostDePerfil(PERFIL),
        client_id=fixtures_computo.APP_ID_SP_AISLAMIENTO_AZURE,
        client_secret=secreto,
        auth_type="oauth-m2m",
    )


def _Intentar(sql, sentencia):
    """Ejecuta y devuelve filas, o el texto del error (acotado) si falla."""
    try:
        return sql.EjecutarYLeer(sentencia)
    except ErrorTransporteDatabricks as error:
        return {"error": _Recortar(str(error))}


def _Recortar(texto, limite=400):
    texto = re.sub(r"\s+", " ", texto)
    return texto[:limite]


def _SqlComo(cliente, warehouse_id, sentencia):
    """Ejecuta SQL con la identidad del cliente dado; devuelve filas o error."""
    try:
        respuesta = cliente.statement_execution.execute_statement(
            warehouse_id=warehouse_id, statement=sentencia, wait_timeout="50s"
        )
        estado = respuesta.status.state.value if respuesta.status and respuesta.status.state else None
        if estado != "SUCCEEDED":
            detalle = respuesta.status.error.message if respuesta.status and respuesta.status.error else estado
            return {"error": _Recortar(str(detalle))}
        return (respuesta.result.data_array if respuesta.result else None) or []
    except Exception as error:  # noqa: BLE001 - la sonda registra cualquier fallo
        return {"error": _Recortar(f"{type(error).__name__}: {error}")}


# --------------------------------------------------------------------- #
# 1.1 Vistas de privilegios por tipo de objeto.
# --------------------------------------------------------------------- #


def TestVistasDePrivilegiosPorTipo(Sql, ClienteRestringido):
    vistas = {}
    existentes = {
        fila[0]
        for fila in Sql.EjecutarYLeer(
            "SELECT DISTINCT table_name FROM system.information_schema.tables "
            "WHERE table_catalog = 'system' AND table_schema = 'information_schema' "
            "AND table_name LIKE '%privileges'"
        )
    }
    for tipo, vista in VISTA_POR_TIPO.items():
        registro = {"vista": vista, "existe": bool(vista and vista in existentes)}
        if registro["existe"]:
            columnas = Sql.EjecutarYLeer(
                "SELECT column_name FROM system.information_schema.columns "
                "WHERE table_catalog = 'system' AND table_schema = 'information_schema' "
                f"AND table_name = '{vista}' ORDER BY ordinal_position"
            )
            registro["columnas"] = [fila[0] for fila in columnas]
            registro["consultable_administrador_workspace"] = not isinstance(
                _Intentar(Sql, f"SELECT 1 FROM system.information_schema.{vista} LIMIT 1"), dict
            )
            if ClienteRestringido is None:
                registro["consultable_no_administrador"] = SIN_SECRET
            else:
                resultado = _SqlComo(
                    ClienteRestringido,
                    Sql.warehouse_id,
                    f"SELECT count(*) FROM system.information_schema.{vista}",
                )
                registro["consultable_no_administrador"] = resultado
        vistas[tipo] = registro
    EVIDENCIA["vistas_privilegios"] = vistas
    EVIDENCIA["vistas_privilegios_existentes"] = sorted(existentes)

    for tipo, registro in vistas.items():
        if registro["existe"]:
            assert {"grantor", "grantee", "privilege_type", "inherited_from"} <= set(registro["columnas"]), tipo
    # Los modelos de ML no tienen vista propia: el diseño prevé consulta por objeto.
    assert not vistas["modelo_ml"]["existe"]


# --------------------------------------------------------------------- #
# 1.2 Formato del beneficiario y criterio de «directo».
# --------------------------------------------------------------------- #


def TestFormatoBeneficiarioYHerencia(Sql, Esquemas, UsuarioActual):
    esquema = Esquemas("formato")
    tabla = f"{esquema}.t_formato"
    Sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
    grupo = fixtures_computo.NOMBRE_GRUPO_AZURE
    sp = fixtures_computo.APP_ID_SP_AZURE
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{grupo}`")
    Sql.EjecutarYLeer(f"GRANT MODIFY ON TABLE {tabla} TO `{sp}`")
    # Otorgamiento en el contenedor, que la tabla hereda.
    Sql.EjecutarYLeer(f"GRANT SELECT ON SCHEMA {esquema} TO `{sp}`")

    catalogo, nombre_esquema, nombre_tabla = tabla.split(".")
    filas_vista = Sql.EjecutarYLeer(
        "SELECT grantor, grantee, privilege_type, inherited_from "
        "FROM system.information_schema.table_privileges "
        f"WHERE table_catalog = '{catalogo}' AND table_schema = '{nombre_esquema}' "
        f"AND table_name = '{nombre_tabla}' ORDER BY grantee, privilege_type"
    )
    filas_show = Sql.EjecutarYLeer(f"SHOW GRANTS ON TABLE {tabla}")
    EVIDENCIA["formato_beneficiario"] = {
        "usuario_como_otorgante": UsuarioActual,
        "filas_vista_tabla": filas_vista,
        "filas_show_grants": filas_show,
        "columnas_show_grants": ["Principal", "ActionType", "ObjectType", "ObjectKey"],
    }

    beneficiarios = {fila[1] for fila in filas_vista}
    assert grupo in beneficiarios, "El grupo figura por su nombre."
    assert sp in beneficiarios, "El service principal figura por su application_id."
    directas = {(fila[1], fila[2]) for fila in filas_vista if fila[3] == "NONE"}
    heredadas = {(fila[1], fila[2], fila[3]) for fila in filas_vista if fila[3] != "NONE"}
    assert (grupo, "SELECT") in directas and (sp, "MODIFY") in directas
    assert (sp, "SELECT", "SCHEMA") in heredadas, "La herencia se marca con el contenedor."
    assert all(fila[0] == UsuarioActual for fila in filas_vista if fila[3] == "NONE")

    # SHOW GRANTS: la fila heredada lleva el tipo y la clave del contenedor.
    filas_sp_esquema = [f for f in filas_show if f[0] == sp and f[1] == "SELECT"]
    criterio = "objeto_de_la_fila_igual_al_consultado"
    if filas_sp_esquema:
        assert filas_sp_esquema[0][2] == "SCHEMA"
    else:
        criterio = "show_grants_no_devuelve_heredadas"
    EVIDENCIA["criterio_directo"] = {
        "vistas_system": "inherited_from = 'NONE'",
        "show_grants": criterio,
    }


# --------------------------------------------------------------------- #
# 1.3 Plano de control: marca de herencia y tiempo por objeto.
# --------------------------------------------------------------------- #


def _IdentificadorControl(recurso):
    if recurso == "sql/warehouses":
        return fixtures_computo.DescubrirWarehouseId(PERFIL)
    if recurso == "serverless-compute":
        return fixtures_computo.DescubrirServerlessDefaultId(PERFIL)
    if recurso == "apps":
        return ConfiguracionApp.Cargar().ObtenerAtributo("marca_visual")["nombre_aplicacion"].lower()
    return ""


def TestPlanoDeControlHerenciaYTiempo():
    sondas = {}
    for recurso in RECURSOS_CONTROL:
        try:
            identificador = _IdentificadorControl(recurso)
        except Exception as error:  # noqa: BLE001
            sondas[recurso] = {"error": _Recortar(str(error))}
            continue
        ruta = f"/api/2.0/permissions/{recurso}" + (f"/{identificador}" if identificador else "")
        inicio = time.perf_counter()
        try:
            respuesta = EjecutarComandoCli(["get", ruta], PERFIL)
        except ErrorTransporteDatabricks as error:
            sondas[recurso] = {"error": _Recortar(str(error))}
            continue
        segundos = round(time.perf_counter() - inicio, 3)
        entradas = []
        for entrada in respuesta.get("access_control_list", []):
            principal = (
                entrada.get("user_name") or entrada.get("group_name") or entrada.get("service_principal_name")
            )
            for permiso in entrada.get("all_permissions", []):
                entradas.append(
                    {
                        "principal": principal,
                        "nivel": permiso.get("permission_level"),
                        "inherited": permiso.get("inherited"),
                        "inherited_from_object": permiso.get("inherited_from_object"),
                    }
                )
        sondas[recurso] = {"segundos_lectura": segundos, "entradas": entradas}
    EVIDENCIA["plano_control"] = sondas

    leidos = [s for s in sondas.values() if "entradas" in s]
    assert leidos, "Al menos un recurso del plano de control debe poder leerse."
    for sonda in leidos:
        assert all(isinstance(e["inherited"], bool) for e in sonda["entradas"]), sonda


# --------------------------------------------------------------------- #
# 1.4 Propietario del metastore.
# --------------------------------------------------------------------- #


def TestPropietarioDelMetastore(Sql, ClienteRestringido):
    vias = {}
    fila = _Intentar(Sql, "SELECT metastore_owner FROM system.information_schema.metastores")
    vias["sql_vista_metastores_usuario"] = fila
    propietario = fila[0][0] if isinstance(fila, list) and fila else None
    if propietario:
        vias["sql_pertenencia_grupo_usuario"] = _Intentar(
            Sql, f"SELECT is_account_group_member('{propietario}'), current_user() = '{propietario}'"
        )
    try:
        from databricks.sdk import WorkspaceClient

        resumen = WorkspaceClient(profile=PERFIL).metastores.summary()
        vias["sdk_resumen_identidad_perfil"] = {"owner": resumen.owner}
    except Exception as error:  # noqa: BLE001
        vias["sdk_resumen_identidad_perfil"] = {"error": _Recortar(str(error))}

    if ClienteRestringido is None:
        vias["sql_vista_metastores_sp_restringido"] = SIN_SECRET
        vias["sdk_resumen_sp_restringido"] = SIN_SECRET
    else:
        vias["sql_vista_metastores_sp_restringido"] = _SqlComo(
            ClienteRestringido, Sql.warehouse_id, "SELECT metastore_owner FROM system.information_schema.metastores"
        )
        try:
            vias["sdk_resumen_sp_restringido"] = {"owner": ClienteRestringido.metastores.summary().owner}
        except Exception as error:  # noqa: BLE001
            vias["sdk_resumen_sp_restringido"] = {"error": _Recortar(str(error))}
    EVIDENCIA["propietario_metastore"] = {"propietario": propietario, "vias": vias}
    assert propietario, "La vista de metastores debe devolver el propietario al usuario del perfil."


# --------------------------------------------------------------------- #
# 1.5 Alcance de un segundo llamante por condición.
# --------------------------------------------------------------------- #


def _FilasVista(ejecutar, tabla):
    catalogo, esquema, nombre = tabla.split(".")
    return ejecutar(
        "SELECT grantor, grantee, privilege_type, inherited_from FROM system.information_schema.table_privileges "
        f"WHERE table_catalog = '{catalogo}' AND table_schema = '{esquema}' AND table_name = '{nombre}' "
        "AND inherited_from = 'NONE' ORDER BY grantee, privilege_type"
    )


def TestAlcanceDelSegundoLlamante(Sql, Esquemas, Catalogo, ClienteRestringido):
    if ClienteRestringido is None:
        EVIDENCIA["alcance_por_condicion"] = SIN_SECRET
        pytest.skip(SIN_SECRET)

    sp = fixtures_computo.APP_ID_SP_AISLAMIENTO_AZURE
    grupo = fixtures_computo.NOMBRE_GRUPO_AZURE
    esquema = Esquemas("alcance")
    esquema_del_sp = Esquemas("alcance_contenedor")
    tablas = {
        "a_solo_otorgante": f"{esquema}.t_otorgante",
        "a2_otorgante_con_select": f"{esquema}.t_otorgante_select",
        "b_propietario_objeto": f"{esquema}.t_propietario",
        "c_propietario_contenedor": f"{esquema_del_sp}.t_contenedor",
        "d_manage": f"{esquema}.t_manage",
        "e_sin_condicion": f"{esquema}.t_ajena",
    }
    for tabla in tablas.values():
        Sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
        Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{grupo}`")
    Sql.EjecutarYLeer(f"GRANT USE CATALOG ON CATALOG {Catalogo} TO `{sp}`")
    for nombre in (esquema, esquema_del_sp):
        Sql.EjecutarYLeer(f"GRANT USE SCHEMA ON SCHEMA {nombre} TO `{sp}`")

    # (a) otorgante sin otra condición: el SP otorga con MANAGE y lo pierde.
    tabla_a = tablas["a_solo_otorgante"]
    Sql.EjecutarYLeer(f"GRANT MANAGE ON TABLE {tabla_a} TO `{sp}`")
    otorgado_por_sp = _SqlComo(
        ClienteRestringido, Sql.warehouse_id, f"GRANT MODIFY ON TABLE {tabla_a} TO `{grupo}`"
    )
    Sql.EjecutarYLeer(f"REVOKE MANAGE ON TABLE {tabla_a} FROM `{sp}`")
    # (a2) otorgante que conserva un privilegio de uso (SELECT) sobre el objeto.
    tabla_a2 = tablas["a2_otorgante_con_select"]
    Sql.EjecutarYLeer(f"GRANT MANAGE ON TABLE {tabla_a2} TO `{sp}`")
    matriz_a2 = _SqlComo(ClienteRestringido, Sql.warehouse_id, f"GRANT MODIFY ON TABLE {tabla_a2} TO `{grupo}`")
    Sql.EjecutarYLeer(f"REVOKE MANAGE ON TABLE {tabla_a2} FROM `{sp}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla_a2} TO `{sp}`")
    # (b) propietario del objeto.
    Sql.EjecutarYLeer(f"ALTER TABLE {tablas['b_propietario_objeto']} OWNER TO `{sp}`")
    # (c) propietario del esquema contenedor.
    Sql.EjecutarYLeer(f"ALTER SCHEMA {esquema_del_sp} OWNER TO `{sp}`")
    # (d) MANAGE sobre el objeto.
    Sql.EjecutarYLeer(f"GRANT MANAGE ON TABLE {tablas['d_manage']} TO `{sp}`")

    matriz = {"otorgamiento_del_sp_en_a": otorgado_por_sp, "otorgamiento_del_sp_en_a2": matriz_a2}
    try:
        for condicion, tabla in tablas.items():
            matriz[condicion] = {
                "vista_system_administrador": _FilasVista(Sql.EjecutarYLeer, tabla),
                "vista_system_sp": _FilasVista(
                    lambda s: _SqlComo(ClienteRestringido, Sql.warehouse_id, s), tabla
                ),
                "show_grants_sp": _SqlComo(ClienteRestringido, Sql.warehouse_id, f"SHOW GRANTS ON TABLE {tabla}"),
            }
    finally:
        # La propiedad vuelve al usuario para que la limpieza pueda borrar.
        usuario = Sql.EjecutarYLeer("SELECT current_user()")[0][0]
        _Intentar(Sql, f"ALTER TABLE {tablas['b_propietario_objeto']} OWNER TO `{usuario}`")
        _Intentar(Sql, f"ALTER SCHEMA {esquema_del_sp} OWNER TO `{usuario}`")
        _Intentar(Sql, f"REVOKE USE CATALOG ON CATALOG {Catalogo} FROM `{sp}`")
    EVIDENCIA["alcance_por_condicion"] = matriz
    assert not isinstance(matriz["e_sin_condicion"]["vista_system_administrador"], dict)


# --------------------------------------------------------------------- #
# 1.6 Rol de administrador de la cuenta (informativo).
# --------------------------------------------------------------------- #


def TestRolAdministradorCuentaInformativo():
    try:
        yo = EjecutarComandoCli(["get", "/api/2.0/preview/scim/v2/Me"], PERFIL)
        registro = {
            "roles": yo.get("roles"),
            "entitlements": [e.get("value") for e in yo.get("entitlements", [])],
            "grupos": [g.get("display") for g in yo.get("groups", [])],
        }
    except ErrorTransporteDatabricks as error:
        registro = {"error": _Recortar(str(error))}
    registro["nota"] = "Informativo: la regla de alcance no depende del rol de administrador de la cuenta."
    EVIDENCIA["rol_administrador_cuenta"] = registro


# --------------------------------------------------------------------- #
# 1.7 Costo de SHOW GRANTS objeto por objeto.
# --------------------------------------------------------------------- #


def TestCostoConsultaPorObjeto(Sql, Esquemas):
    esquema = Esquemas("costo")
    vistas = [f"{esquema}.v_{indice:02d}" for indice in range(CANTIDAD_OBJETOS_COSTO)]
    for vista in vistas:
        Sql.EjecutarYLeer(f"CREATE VIEW {vista} AS SELECT 1 AS id")
    tiempos = []
    for vista in vistas:
        inicio = time.perf_counter()
        Sql.EjecutarYLeer(f"SHOW GRANTS ON TABLE {vista}")
        tiempos.append(time.perf_counter() - inicio)
    inicio = time.perf_counter()
    catalogo, nombre_esquema = esquema.split(".")
    Sql.EjecutarYLeer(
        "SELECT grantee, privilege_type FROM system.information_schema.table_privileges "
        f"WHERE table_catalog = '{catalogo}' AND table_schema = '{nombre_esquema}'"
    )
    segundos_vista = time.perf_counter() - inicio
    ordenados = sorted(tiempos)
    mediana = ordenados[len(ordenados) // 2]
    EVIDENCIA["costo_consulta_por_objeto"] = {
        "objetos": CANTIDAD_OBJETOS_COSTO,
        "segundos_total_secuencial": round(sum(tiempos), 2),
        "segundos_mediana_por_objeto": round(mediana, 3),
        "segundos_maximo_por_objeto": round(max(tiempos), 3),
        "segundos_una_consulta_vista_system": round(segundos_vista, 3),
        "nota": "Medido por la Statement Execution API desde el CLI (incluye el transporte del CLI).",
    }
    assert len(tiempos) == CANTIDAD_OBJETOS_COSTO
