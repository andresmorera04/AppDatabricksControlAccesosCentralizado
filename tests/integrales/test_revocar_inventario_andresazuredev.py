"""Inventario de privilegios directos contra `andresAzureDev` (change `fronted-mejorado-revocar`, tarea 10.4).

Capa integral (marker `azure_approval`). Versión de producción de la matriz del spike
1.5: recorre el API real de la App construido en local (`ApiLocal`) sobre la
composición de producción, con la credencial del perfil (usuario
administrador del workspace) o con la del service principal restringido como
segundo llamante. Casos (spec `direct-grants-inventory`):

- privilegio directo frente a heredado de grupo y de contenedor (solo
  aparecen los directos);
- privilegio otorgado por fuera de la App (origen «Externo»);
- objeto del plano de control (el SQL warehouse, con su ACL restaurada);
- consulta por objetos sin principal;
- alcance del segundo llamante como propietario del objeto, como
  propietario del contenedor, con `MANAGE`, como otorgante sin otra
  condición (no ve) y sin ninguna condición (no ve), frente al usuario del
  perfil. En `andresAzureDev` el propietario del metastore es `System user`: el
  usuario del perfil **no** es administrador del metastore y su alcance es
  «posee o administra»; ve todo lo de la prueba por ser propietario del
  catálogo y de los esquemas. La prueba lo determina en ejecución y lo deja
  en la evidencia.

Fixtures autocontenidas: esquemas `revocar_inv_<sufijo>_*` del catálogo de
la configuración, creados y eliminados por el módulo; el `USE CATALOG` del
service principal restringido y la ACL del warehouse vuelven a su estado
previo. Al terminar se comprueba que no queda estado residual.

Para el caso «heredado de grupo» se usa el grupo de cuenta `account users`
(ya aprobado como grupo de respaldo en `test_grants_batch_andresfree.py`),
del que el service principal restringido es miembro, solo sobre una tabla
efímera de la prueba.

El secret del service principal llega solo por la variable
`CONTROL_ACCESOS_SP_AZURE_CLIENT_SECRET`; sin ella, los casos del segundo llamante
se saltan. La evidencia (`results/fronted-mejorado-revocar/
revocar_inventario_azure.json`) no contiene secretos ni tokens.

Gemelo de `test_revocar_inventario_andresfree.py` (regla de paridad del proyecto): los mismos
casos contra `andresAzureDev`, con el grupo `desarrollo_regional`, el service principal
de aislamiento como segundo llamante y el catálogo `control_dev`.
"""

import json
import os
import re
import uuid
from pathlib import Path

import pytest

import control_accesos.inventario.composicion as composicion_inventario
import fixtures_computo
from adaptador_sql_databricks import (
    DescubrirWarehouseServerless,
    ErrorTransporteDatabricks,
    SesionSqlDatabricks,
)
from control_accesos.canales.reales.entrada_acl import EntradaAcl
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoPrincipal
from control_accesos.dominio.modelos import Principal
from soporte_ui_integral import (
    ENTORNO_AZURE,
    _CatalogoDelEntorno,
    RECURSO_WAREHOUSE,
    ApiLocal,
    ClienteRestringido,
)

pytestmark = pytest.mark.azure_approval

PERFIL = fixtures_computo.PERFIL_AZURE
GRUPO = fixtures_computo.NOMBRE_GRUPO_AZURE
SP = fixtures_computo.APP_ID_SP_AISLAMIENTO_AZURE
GRUPO_CUENTA = "account users"
PREFIJO_ESQUEMA = "revocar_inv_"
TABLA = "tabla_delta"
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_EVIDENCIA = RAIZ_PROYECTO / "results" / "fronted-mejorado-revocar" / "revocar_inventario_azure.json"
PATRONES_SECRETO = (re.compile(r"eyJ[\w-]{10,}\.[\w-]{10,}"), re.compile(r"dapi[0-9a-f]{16,}"))

EVIDENCIA = {"perfil": PERFIL, "casos": {}}


# --------------------------------------------------------------------- #
# Fixtures del módulo.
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
    """Sesión SQL con la identidad del perfil."""
    return SesionSqlDatabricks(DescubrirWarehouseServerless(PERFIL), PERFIL)


@pytest.fixture(scope="module")
def Catalogo():
    return _CatalogoDelEntorno(ENTORNO_AZURE)


@pytest.fixture(scope="module")
def UsuarioPerfil(Sql):
    return Sql.EjecutarYLeer("SELECT current_user()")[0][0]


@pytest.fixture(scope="module")
def Esquemas(Sql, Catalogo, UsuarioPerfil):
    """Crea esquemas propios; al terminar recupera la propiedad, los borra y comprueba que no quedan."""
    sufijo = uuid.uuid4().hex[:8]
    creados = []

    def Crear(nombre_corto):
        nombre = f"{Catalogo}.{PREFIJO_ESQUEMA}{sufijo}_{nombre_corto}"
        Sql.EjecutarYLeer(f"CREATE SCHEMA {nombre}")
        creados.append(nombre)
        return nombre

    yield Crear
    for nombre in creados:
        _Intentar(Sql, f"ALTER SCHEMA {nombre} OWNER TO `{UsuarioPerfil}`")
        catalogo, esquema = nombre.split(".")
        tablas = _Intentar(
            Sql,
            "SELECT table_name FROM system.information_schema.tables "
            f"WHERE table_catalog = '{catalogo}' AND table_schema = '{esquema}'",
        )
        for (tabla,) in tablas if isinstance(tablas, list) else ():
            _Intentar(Sql, f"ALTER TABLE {nombre}.{tabla} OWNER TO `{UsuarioPerfil}`")
        Sql.EjecutarYLeer(f"DROP SCHEMA IF EXISTS {nombre} CASCADE")
    restantes = Sql.EjecutarYLeer(
        "SELECT schema_name FROM system.information_schema.schemata "
        f"WHERE catalog_name = '{Catalogo}' AND schema_name LIKE '{PREFIJO_ESQUEMA}{sufijo}%'"
    )
    EVIDENCIA["estado_residual"] = {"esquemas_restantes": restantes}
    assert restantes == [], f"Quedaron esquemas de la prueba: {restantes}"


@pytest.fixture(scope="module")
def UsoCatalogoSp(Sql, Catalogo):
    """Concede `USE CATALOG` al service principal si no lo tenía y lo retira al terminar."""
    tenia = _TieneDirecto(Sql, f"CATALOG {Catalogo}", SP, "USE CATALOG")
    if not tenia:
        Sql.EjecutarYLeer(f"GRANT USE CATALOG ON CATALOG {Catalogo} TO `{SP}`")
    yield
    if not tenia:
        Sql.EjecutarYLeer(f"REVOKE USE CATALOG ON CATALOG {Catalogo} FROM `{SP}`")
    assert _TieneDirecto(Sql, f"CATALOG {Catalogo}", SP, "USE CATALOG") == tenia, (
        "El USE CATALOG del service principal no volvió a su estado previo."
    )


@pytest.fixture(scope="module")
def Warehouse():
    """Canal, recurso e id del warehouse; comprueba al terminar que su ACL no cambió."""
    canal = fixtures_computo.CanalParaPerfil(PERFIL)
    identificador = fixtures_computo.DescubrirWarehouseId(PERFIL)
    antes = _Acl(canal, identificador)
    yield canal, identificador
    despues = _Acl(canal, identificador)
    EVIDENCIA.setdefault("estado_residual", {})["acl_warehouse_igual"] = despues == antes
    assert despues == antes, "La ACL del warehouse quedó distinta."


@pytest.fixture
def SinCacheAcl(monkeypatch):
    """Caché de listas de permisos del plano de control vacía para la prueba."""
    monkeypatch.setattr(composicion_inventario, "_CACHE_PROCESO", {})


# --------------------------------------------------------------------- #
# Utilidades.
# --------------------------------------------------------------------- #


def _Intentar(sql, sentencia):
    try:
        return sql.EjecutarYLeer(sentencia)
    except ErrorTransporteDatabricks as error:
        return {"error": re.sub(r"\s+", " ", str(error))[:300]}


def _TieneDirecto(sql, securable, principal, privilegio):
    filas = sql.EjecutarYLeer(f"SHOW GRANTS `{principal}` ON {securable}")
    return any(f[1] == privilegio and f[3].lower() == securable.split(" ", 1)[1].lower() for f in filas)


def _Acl(canal, identificador):
    return sorted((e.principal.identificador, e.nivel) for e in canal.transporte.LeerAcl(RECURSO_WAREHOUSE, identificador))


def _SqlComo(cliente, warehouse_id, sentencia):
    """Ejecuta SQL con la identidad del cliente dado; devuelve filas o lanza con el motivo."""
    respuesta = cliente.statement_execution.execute_statement(
        warehouse_id=warehouse_id, statement=sentencia, wait_timeout="50s"
    )
    estado = respuesta.status.state.value if respuesta.status and respuesta.status.state else None
    if estado != "SUCCEEDED":
        detalle = respuesta.status.error.message if respuesta.status and respuesta.status.error else estado
        raise AssertionError(f"Falló como segundo llamante: {detalle}")
    return (respuesta.result.data_array if respuesta.result else None) or []


def _Objeto(tipo, identificador):
    return {"tipo": tipo, "identificador": identificador}


def Inventario(api, objetos=None, principal=None, planos=None):
    """Consulta el inventario por el API; falla con el motivo si no responde 200."""
    cuerpo = {}
    if principal is not None:
        cuerpo["principal"] = {"tipo": principal[0], "identificador": principal[1]}
    if objetos:
        cuerpo["objetos"] = [_Objeto(tipo, identificador) for tipo, identificador in objetos]
    if planos:
        cuerpo["planos"] = list(planos)
    respuesta = api._cliente.post(api.Ruta("ruta_inventario"), json=cuerpo)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def Ternas(resultado, objetos=None):
    """(principal en minúsculas, privilegio, objeto) de las entradas, opcionalmente de unos objetos."""
    return {
        (e["principal"]["identificador"].casefold(), e["privilegio"], e["objeto"]["identificador"])
        for e in resultado["entradas"]
        if objetos is None or e["objeto"]["identificador"] in objetos
    }


def Entrada(resultado, principal, privilegio, objeto):
    return next(
        e
        for e in resultado["entradas"]
        if e["principal"]["identificador"].casefold() == principal.casefold()
        and e["privilegio"] == privilegio
        and e["objeto"]["identificador"] == objeto
    )


def EsAdministradorMetastore(sql, usuario):
    """Determina con SQL si el usuario del perfil administra el metastore."""
    (propietario,) = sql.EjecutarYLeer("SELECT metastore_owner FROM system.information_schema.metastores")[0]
    if propietario.casefold() == usuario.casefold():
        return propietario, True
    miembro = _Intentar(sql, f"SELECT is_account_group_member('{propietario}')")
    return propietario, isinstance(miembro, list) and str(miembro[0][0]).lower() == "true"


# --------------------------------------------------------------------- #
# Directo frente a heredado.
# --------------------------------------------------------------------- #


def TestSoloDirectosFrenteAHeredadosDeGrupoYContenedor(monkeypatch, Sql, Esquemas):
    esquema = Esquemas("herencia")
    tabla = f"{esquema}.t_herencia"
    Sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
    # Directo al service principal; el grupo de cuenta al que pertenece tiene MODIFY.
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT MODIFY ON TABLE {tabla} TO `{GRUPO_CUENTA}`")
    # Contenedor: privilegios del SP en el esquema, que la tabla hereda.
    Sql.EjecutarYLeer(f"GRANT USE SCHEMA ON SCHEMA {esquema} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT APPLY TAG ON SCHEMA {esquema} TO `{SP}`")
    # El grupo de pruebas tiene SELECT, MODIFY, etc. heredados del catálogo y solo SELECT directo.
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{GRUPO}`")
    api = ApiLocal(monkeypatch, ENTORNO_AZURE)
    objetos = [(TABLA, tabla), ("esquema", esquema)]

    del_sp = Inventario(api, objetos=objetos, principal=("service_principal", SP), planos=["datos"])
    del_grupo_cuenta = Inventario(api, objetos=objetos, principal=("grupo", GRUPO_CUENTA), planos=["datos"])
    de_la_tabla = Inventario(api, objetos=[(TABLA, tabla)], planos=["datos"])

    EVIDENCIA["casos"]["herencia"] = {
        "del_sp": sorted(Ternas(del_sp)),
        "del_grupo_cuenta": sorted(Ternas(del_grupo_cuenta)),
        "de_la_tabla": sorted(Ternas(de_la_tabla)),
    }
    sp = SP.casefold()
    # El SP: SELECT directo en la tabla y sus privilegios del esquema solo sobre el esquema.
    assert Ternas(del_sp) == {
        (sp, "SELECT", tabla),
        (sp, "USE SCHEMA", esquema),
        (sp, "APPLY TAG", esquema),
    }, "El MODIFY del grupo y lo heredado del esquema no deben figurar como directos del SP."
    # El grupo de cuenta: su MODIFY, sin los directos de sus miembros.
    assert Ternas(del_grupo_cuenta) == {(GRUPO_CUENTA, "MODIFY", tabla)}
    # La tabla: solo directos; nada heredado del catálogo (el grupo de pruebas tiene allí MODIFY, REFRESH...).
    assert Ternas(de_la_tabla) == {
        (sp, "SELECT", tabla),
        (GRUPO_CUENTA, "MODIFY", tabla),
        (GRUPO.casefold(), "SELECT", tabla),
    }
    assert de_la_tabla["fuentes_fallidas"] == [] and not de_la_tabla["posiblemente_incompleto"]


# --------------------------------------------------------------------- #
# Privilegio otorgado por fuera de la App.
# --------------------------------------------------------------------- #


def TestPrivilegioExternoPorPrincipal(monkeypatch, Sql, Esquemas):
    esquema = Esquemas("externo")
    tabla = f"{esquema}.t_externo"
    Sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
    Sql.EjecutarYLeer(f"GRANT MODIFY ON TABLE {tabla} TO `{GRUPO}`")
    api = ApiLocal(monkeypatch, ENTORNO_AZURE)

    resultado = Inventario(api, principal=("grupo", GRUPO), planos=["datos"])

    entrada = Entrada(resultado, GRUPO, "MODIFY", tabla)
    EVIDENCIA["casos"]["externo"] = {"entrada": entrada, "alcance_datos": resultado["alcance_datos"]}
    assert entrada["origen"] == "externo"
    assert entrada["revocable"] is True
    assert entrada["objeto"]["tipo"] == TABLA and entrada["plano"] == "datos"
    assert resultado["origen_no_determinado"] is False


# --------------------------------------------------------------------- #
# Objeto del plano de control.
# --------------------------------------------------------------------- #


def TestObjetoDelPlanoDeControl(monkeypatch, Warehouse, SinCacheAcl, UsuarioPerfil):
    canal, warehouse = Warehouse
    original = canal.transporte.LeerAcl(RECURSO_WAREHOUSE, warehouse)
    assert GRUPO not in [e.principal.identificador for e in original], "El grupo ya figura en la ACL."
    restringido = os.environ.get(fixtures_computo.VARIABLE_SECRET_AISLAMIENTO_AZURE)

    with fixtures_computo.ACLRestaurada(canal, RECURSO_WAREHOUSE, warehouse):
        # Permiso otorgado por fuera de la App (Permissions API directa).
        canal.transporte.EscribirAcl(
            RECURSO_WAREHOUSE,
            warehouse,
            list(original) + [EntradaAcl(principal=Principal(identificador=GRUPO, tipo=TipoPrincipal.GRUPO), nivel="CAN_USE")],
        )
        api = ApiLocal(monkeypatch, ENTORNO_AZURE)
        resultado = Inventario(api, objetos=[("sql_warehouse", warehouse)], planos=["control"])
        del_grupo = Inventario(api, principal=("grupo", GRUPO), planos=["control"])
        visto_por_sp = None
        if restringido:
            cliente_sp, _ = ClienteRestringido(ENTORNO_AZURE)
            api_sp = ApiLocal(monkeypatch, ENTORNO_AZURE, cliente_sp)
            visto_por_sp = Inventario(api_sp, objetos=[("sql_warehouse", warehouse)], planos=["control"])

    EVIDENCIA["casos"]["plano_control"] = {
        "entradas": resultado["entradas"],
        "del_grupo": sorted(Ternas(del_grupo)),
        "visto_por_sp": visto_por_sp and visto_por_sp["entradas"],
    }
    esperadas = {(e.principal.identificador.casefold(), e.nivel, warehouse) for e in original}
    esperadas.add((GRUPO.casefold(), "CAN_USE", warehouse))
    assert Ternas(resultado) == esperadas, "Solo los permisos directos de la ACL, incluido el externo."
    assert ("admins", "CAN_MANAGE", warehouse) not in Ternas(resultado), "El heredado de admins no figura."
    entrada = Entrada(resultado, GRUPO, "CAN_USE", warehouse)
    assert entrada["plano"] == "control" and entrada["origen"] == "externo" and entrada["revocable"]
    propietario = Entrada(resultado, UsuarioPerfil, "IS_OWNER", warehouse)
    assert propietario["revocable"] is False and propietario["motivo_no_revocable"]
    assert (GRUPO.casefold(), "CAN_USE", warehouse) in Ternas(del_grupo)
    if visto_por_sp is not None:
        assert visto_por_sp["entradas"] == [], "Quien no administra el warehouse no ve sus permisos."


# --------------------------------------------------------------------- #
# Consulta por objetos sin principal.
# --------------------------------------------------------------------- #


def TestConsultaPorObjetosSinPrincipal(monkeypatch, Sql, Esquemas):
    esquema = Esquemas("objetos")
    tabla_uno, tabla_dos, tabla_sin = (f"{esquema}.t_uno", f"{esquema}.t_dos", f"{esquema}.t_sin")
    for tabla in (tabla_uno, tabla_dos, tabla_sin):
        Sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla_uno} TO `{GRUPO}`")
    Sql.EjecutarYLeer(f"GRANT MODIFY ON TABLE {tabla_uno} TO `{GRUPO}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla_dos} TO `{SP}`")
    api = ApiLocal(monkeypatch, ENTORNO_AZURE)

    resultado = Inventario(api, objetos=[(TABLA, tabla_uno), (TABLA, tabla_dos), (TABLA, tabla_sin)], planos=["datos"])

    EVIDENCIA["casos"]["por_objetos"] = sorted(Ternas(resultado))
    assert Ternas(resultado) == {
        (GRUPO.casefold(), "SELECT", tabla_uno),
        (GRUPO.casefold(), "MODIFY", tabla_uno),
        (SP.casefold(), "SELECT", tabla_dos),
    }
    assert {e["principal"]["tipo"] for e in resultado["entradas"]} == {"grupo", "service_principal"}
    assert resultado["vacio"] is False


# --------------------------------------------------------------------- #
# Alcance del segundo llamante frente al usuario del perfil.
# --------------------------------------------------------------------- #


def TestAlcanceDelSegundoLlamante(monkeypatch, Sql, Catalogo, Esquemas, UsoCatalogoSp, UsuarioPerfil):
    cliente_sp, secreto = ClienteRestringido(ENTORNO_AZURE)
    esquema = Esquemas("alcance")
    esquema_del_sp = Esquemas("alcance_contenedor")
    tablas = {
        "propietario_objeto": f"{esquema}.t_propietario",
        "propietario_contenedor": f"{esquema_del_sp}.t_contenedor",
        "manage": f"{esquema}.t_manage",
        "solo_otorgante": f"{esquema}.t_otorgante",
        "sin_condicion": f"{esquema}.t_ajena",
    }
    for tabla in tablas.values():
        Sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
        Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{GRUPO}`")
    for nombre in (esquema, esquema_del_sp):
        Sql.EjecutarYLeer(f"GRANT USE SCHEMA ON SCHEMA {nombre} TO `{SP}`")

    # Otorgante sin otra condición: otorga MODIFY con MANAGE y pierde MANAGE.
    tabla_otorgante = tablas["solo_otorgante"]
    Sql.EjecutarYLeer(f"GRANT MANAGE ON TABLE {tabla_otorgante} TO `{SP}`")
    _SqlComo(cliente_sp, Sql.warehouse_id, f"GRANT MODIFY ON TABLE {tabla_otorgante} TO `{GRUPO}`")
    Sql.EjecutarYLeer(f"REVOKE MANAGE ON TABLE {tabla_otorgante} FROM `{SP}`")
    otorgante = Sql.EjecutarYLeer(
        "SELECT grantor FROM system.information_schema.table_privileges "
        f"WHERE table_catalog = '{Catalogo}' AND table_schema = '{tabla_otorgante.split('.')[1]}' "
        f"AND table_name = 't_otorgante' AND grantee = '{GRUPO}' AND privilege_type = 'MODIFY' "
        "AND inherited_from = 'NONE'"
    )
    assert otorgante == [[SP]], f"El SP debe figurar como otorgante del MODIFY: {otorgante}"
    # Propietario del objeto, del contenedor y titular de MANAGE.
    Sql.EjecutarYLeer(f"ALTER TABLE {tablas['propietario_objeto']} OWNER TO `{SP}`")
    Sql.EjecutarYLeer(f"ALTER SCHEMA {esquema_del_sp} OWNER TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT MANAGE ON TABLE {tablas['manage']} TO `{SP}`")

    objetos = [(TABLA, tabla) for tabla in tablas.values()]
    nuestras = set(tablas.values())
    api_sp = ApiLocal(monkeypatch, ENTORNO_AZURE, cliente_sp)
    por_objetos_sp = Inventario(api_sp, objetos=objetos, planos=["datos"])
    por_principal_sp = Inventario(api_sp, principal=("grupo", GRUPO), planos=["datos"])
    api_perfil = ApiLocal(monkeypatch, ENTORNO_AZURE)
    por_objetos_perfil = Inventario(api_perfil, objetos=objetos, planos=["datos"])
    propietario_metastore, es_admin = EsAdministradorMetastore(Sql, UsuarioPerfil)

    visibles_sp = {t for _, _, t in Ternas(por_objetos_sp)}
    EVIDENCIA["casos"]["alcance"] = {
        "propietario_metastore": propietario_metastore,
        "usuario_perfil_es_admin_metastore": es_admin,
        "nota": (
            "El usuario del perfil no es administrador del metastore en andresAzureDev: su alcance es "
            "'posee_o_administra' y ve todo lo de la prueba por ser propietario del catálogo y de los esquemas."
            if not es_admin
            else "El usuario del perfil administra el metastore: alcance 'todo'."
        ),
        "sp_por_objetos": sorted(Ternas(por_objetos_sp)),
        "sp_por_principal_en_la_prueba": sorted(Ternas(por_principal_sp, nuestras)),
        "perfil_por_objetos": sorted(Ternas(por_objetos_perfil)),
        "alcance_sp": por_objetos_sp["alcance_datos"],
        "alcance_perfil": por_objetos_perfil["alcance_datos"],
    }
    # Segundo llamante: ve lo que posee (objeto o contenedor) o administra con MANAGE.
    assert por_objetos_sp["alcance_datos"] == "posee_o_administra"
    assert visibles_sp == {tablas["propietario_objeto"], tablas["propietario_contenedor"], tablas["manage"]}
    assert (GRUPO.casefold(), "SELECT", tablas["propietario_objeto"]) in Ternas(por_objetos_sp)
    assert (SP.casefold(), "MANAGE", tablas["manage"]) in Ternas(por_objetos_sp)
    # Por principal, el mismo alcance (sin el objeto del que solo es otorgante ni el ajeno).
    assert {t for _, _, t in Ternas(por_principal_sp, nuestras)} == visibles_sp
    # Usuario del perfil: alcance de su rol real; ve todas las tablas de la prueba.
    assert por_objetos_perfil["alcance_datos"] == ("todo" if es_admin else "posee_o_administra")
    assert {t for _, _, t in Ternas(por_objetos_perfil)} == nuestras
    assert (GRUPO.casefold(), "MODIFY", tabla_otorgante) in Ternas(por_objetos_perfil)
    assert secreto not in json.dumps(por_objetos_sp) + json.dumps(por_principal_sp)


# --------------------------------------------------------------------- #
# Administrador del workspace que no administra el metastore (tarea 10.4).
# --------------------------------------------------------------------- #


def _GruposDe(cliente):
    return {grupo.display for grupo in (cliente.current_user.me().groups or [])}


def TestAdministradorDelWorkspaceSinMetastore(monkeypatch, Sql, Catalogo, Esquemas, UsoCatalogoSp, UsuarioPerfil):
    """Ser administrador del workspace no da alcance de metastore en Unity Catalog.

    El humano agrega temporalmente el service principal de aislamiento al grupo
    `admins` de `andresAzureDev` (decisión del 2026-12-08) y lo quita al
    terminar. Con eso es administrador del workspace sin administrar el
    metastore: con su propio SELECT ve la tabla, pero no el privilegio del
    grupo, y su revocación se bloquea como «sin autoridad», sin modificar nada.
    """
    cliente_sp, secreto = ClienteRestringido(ENTORNO_AZURE)
    if "admins" not in _GruposDe(cliente_sp):
        # Solo corre en la ventana en que el humano lo agrega a `admins`; fuera de
        # ella, el SP de aislamiento no es administrador y las pruebas «sin
        # autoridad» del plano de control dependen de que no lo sea.
        pytest.skip(
            "El service principal de aislamiento no está en el grupo `admins` de andresAzureDev: "
            "el caso requiere agregarlo temporalmente (decisión del humano del 2026-12-08)."
        )
    propietario_metastore, usuario_es_admin = EsAdministradorMetastore(Sql, UsuarioPerfil)
    assert propietario_metastore.casefold() != SP.casefold(), "El SP no debe administrar el metastore."
    esquema = Esquemas("admin_ws")
    tabla = f"{esquema}.t_ajena"
    Sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
    # Como en el caso «sin autoridad» de la ejecución: el SP ve la tabla (su
    # propio SELECT), pero no es propietario ni tiene MANAGE.
    Sql.EjecutarYLeer(f"GRANT USE SCHEMA ON SCHEMA {esquema} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{GRUPO}`")

    api_sp = ApiLocal(monkeypatch, ENTORNO_AZURE, cliente_sp)
    por_objetos = Inventario(api_sp, objetos=[(TABLA, tabla)], planos=["datos"])
    por_principal = Inventario(api_sp, principal=("grupo", GRUPO), planos=["datos"])
    item = {
        "principal": {"tipo": "grupo", "identificador": GRUPO},
        "privilegio": "SELECT",
        "objeto": {"tipo": TABLA, "identificador": tabla},
    }
    respuesta = api_sp._cliente.post(api_sp.Ruta("ruta_clasificacion_revocacion"), json={"items": [item]})
    assert respuesta.status_code == 200, respuesta.text
    clasificacion = respuesta.json()

    EVIDENCIA["casos"]["administrador_workspace_sin_metastore"] = {
        "propietario_metastore": propietario_metastore,
        "alcance_sp": por_objetos["alcance_datos"],
        "sp_por_objetos": sorted(Ternas(por_objetos)),
        "sp_por_principal_en_la_prueba": sorted(Ternas(por_principal, {tabla})),
        "clasificacion": clasificacion["items"],
    }
    assert por_objetos["alcance_datos"] == "posee_o_administra", por_objetos["alcance_datos"]
    assert (GRUPO.casefold(), "SELECT", tabla) not in Ternas(por_objetos), "No ve el privilegio del grupo."
    assert Ternas(por_principal, {tabla}) == set(), "Por principal no ve el privilegio del grupo."
    (clasificado,) = clasificacion["items"]
    assert clasificado["ejecutable"] is False and clasificado["motivo"] == "sin_autoridad", clasificado
    assert clasificacion["id_confirmacion"] is None
    assert _TieneDirecto(Sql, f"TABLE {tabla}", GRUPO, "SELECT"), "Nada se modificó."
    assert secreto not in json.dumps(por_objetos) + json.dumps(clasificacion)
