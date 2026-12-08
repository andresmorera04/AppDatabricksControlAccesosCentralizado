"""Revocación real contra `andresAzureDev` (change `fronted-mejorado-revocar`, tarea 10.4).

Capa integral (marker `azure_approval`). Recorre el API real de la App construido en
local (`ApiLocal`) sobre la composición de producción, con la credencial del
perfil o con la del service principal restringido como llamante. A
diferencia del resto de integrales locales, la bitácora de eventos es la
**real**: se restituye `BitacoraEventosRemota` en la composición y los
eventos se leen de `<catalogo>.control_acceso_app.bitacora_eventos` (usuario
llamante, identidad de ejecución, origen y operación `revocar`). La bitácora
de errores queda en memoria para no ensuciar la tabla real.

Casos (specs `grant-revocation` y `audit-logging`):

- revocación de un ítem en el plano de datos y en el de control, y de un
  lote con ítems de ambos planos, verificadas contra el estado real;
- revocación de un privilegio externo y de uno otorgado por la App (primero
  se otorga por la ruta real de otorgamiento, con su evento en la bitácora);
- el propietario de una tabla (el service principal restringido) revoca un
  privilegio que otorgó otro usuario;
- intentos sin autoridad (plano de control y plano de datos) que no
  modifican nada.

Fixtures autocontenidas: esquemas `revocar_ejec_<sufijo>_*` creados y
eliminados por el módulo, `USE CATALOG` del service principal y ACL del
warehouse restaurados. Los eventos escritos en la bitácora real son la
auditoría de las pruebas y se conservan (identifican objetos efímeros).

El secret del service principal llega solo por la variable
`CONTROL_ACCESOS_SP_AZURE_CLIENT_SECRET`; sin ella, los casos del service
principal se saltan. La evidencia (`results/fronted-mejorado-revocar/
revocar_ejecucion_azure.json`) no contiene secretos ni tokens.

Gemelo de `test_revocar_ejecucion_andresfree.py` (regla de paridad del proyecto): los mismos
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
import control_accesos.ui.composicion as composicion
import fixtures_computo
from adaptador_sql_databricks import (
    DescubrirWarehouseServerless,
    ErrorTransporteDatabricks,
    SesionSqlDatabricks,
)
from control_accesos.bitacora.escritores_remotos import BitacoraEventosRemota
from control_accesos.bitacora.modelos import AhoraUtc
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
    Estados,
    Seleccion,
)

pytestmark = pytest.mark.azure_approval

PERFIL = fixtures_computo.PERFIL_AZURE
GRUPO = fixtures_computo.NOMBRE_GRUPO_AZURE
SP = fixtures_computo.APP_ID_SP_AISLAMIENTO_AZURE
PREFIJO_ESQUEMA = "revocar_ejec_"
TABLA = "tabla_delta"
WAREHOUSE = "sql_warehouse"
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_EVIDENCIA = RAIZ_PROYECTO / "results" / "fronted-mejorado-revocar" / "revocar_ejecucion_azure.json"
PATRONES_SECRETO = (re.compile(r"eyJ[\w-]{10,}\.[\w-]{10,}"), re.compile(r"dapi[0-9a-f]{16,}"))
COLUMNAS_EVENTO = (
    "usuario",
    "accion",
    "operacion",
    "principal",
    "tipo_principal",
    "objeto",
    "tipo_objeto",
    "privilegio",
    "identidad_ejecucion",
    "origen_privilegio",
    "resultado",
    "detalle",
)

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
    tenia = _TieneDirecto(Sql, "CATALOG", Catalogo, SP, "USE CATALOG")
    if not tenia:
        Sql.EjecutarYLeer(f"GRANT USE CATALOG ON CATALOG {Catalogo} TO `{SP}`")
    yield
    if not tenia:
        Sql.EjecutarYLeer(f"REVOKE USE CATALOG ON CATALOG {Catalogo} FROM `{SP}`")
    assert _TieneDirecto(Sql, "CATALOG", Catalogo, SP, "USE CATALOG") == tenia, (
        "El USE CATALOG del service principal no volvió a su estado previo."
    )


@pytest.fixture(scope="module")
def Warehouse():
    """Canal e id del warehouse; comprueba al terminar que su ACL no cambió."""
    canal = fixtures_computo.CanalParaPerfil(PERFIL)
    identificador = fixtures_computo.DescubrirWarehouseId(PERFIL)
    antes = _Acl(canal, identificador)
    assert GRUPO not in [principal for principal, _ in antes], "El grupo ya figura en la ACL del warehouse."
    yield canal, identificador
    despues = _Acl(canal, identificador)
    EVIDENCIA.setdefault("estado_residual", {})["acl_warehouse_igual"] = despues == antes
    assert despues == antes, "La ACL del warehouse quedó distinta."


@pytest.fixture(autouse=True)
def SinCacheAcl(monkeypatch):
    """Caché de listas de permisos del plano de control vacía en cada prueba."""
    monkeypatch.setattr(composicion_inventario, "_CACHE_PROCESO", {})


@pytest.fixture
def Inicio():
    """Instante de inicio con el reloj con que la bitácora sella los eventos.

    La bitácora sella siempre en UTC sin zona (`AhoraUtc`), tanto `ApiLocal` en
    este proceso como la App desplegada. Sin margen: con margen, el evento de la
    prueba anterior sobre la misma terna (el warehouse compartido) entraba en la
    ventana.
    """
    return AhoraUtc()


# --------------------------------------------------------------------- #
# Utilidades.
# --------------------------------------------------------------------- #


def _Intentar(sql, sentencia):
    try:
        return sql.EjecutarYLeer(sentencia)
    except ErrorTransporteDatabricks as error:
        return {"error": re.sub(r"\s+", " ", str(error))[:300]}


def _TieneDirecto(sql, tipo, nombre, principal, privilegio):
    """El principal tiene el privilegio otorgado directamente sobre el securable."""
    filas = sql.EjecutarYLeer(f"SHOW GRANTS `{principal}` ON {tipo} {nombre}")
    return any(f[1] == privilegio and f[2] == tipo and f[3].lower() == nombre.lower() for f in filas)


def _Acl(canal, identificador):
    return sorted((e.principal.identificador, e.nivel) for e in canal.transporte.LeerAcl(RECURSO_WAREHOUSE, identificador))


def _AnadirAlWarehouse(canal, warehouse, nivel="CAN_USE"):
    """Asigna un nivel al grupo por fuera de la App (Permissions API directa)."""
    original = canal.transporte.LeerAcl(RECURSO_WAREHOUSE, warehouse)
    entrada = EntradaAcl(principal=Principal(identificador=GRUPO, tipo=TipoPrincipal.GRUPO), nivel=nivel)
    canal.transporte.EscribirAcl(RECURSO_WAREHOUSE, warehouse, list(original) + [entrada])


def ApiConBitacoraReal(monkeypatch, cliente_llamante=None):
    """API local de producción con la bitácora de eventos real (la de errores, en memoria)."""
    api = ApiLocal(monkeypatch, ENTORNO_AZURE, cliente_llamante)
    monkeypatch.setattr(composicion, "BitacoraEventosRemota", BitacoraEventosRemota)
    return api


def Item(tipo_principal, principal, privilegio, tipo_objeto, objeto):
    return {
        "principal": {"tipo": tipo_principal, "identificador": principal},
        "privilegio": privilegio,
        "objeto": {"tipo": tipo_objeto, "identificador": objeto},
    }


def Clasificar(api, items):
    respuesta = api._cliente.post(api.Ruta("ruta_clasificacion_revocacion"), json={"items": items})
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def ConfirmarRespuesta(api, id_confirmacion, items):
    return api._cliente.post(
        api.Ruta("ruta_confirmacion_revocacion"),
        json={"id_confirmacion": id_confirmacion, "items": items},
        headers=api._marca,
    )


def Revocar(api, items):
    """Clasifica y confirma; devuelve (clasificación, confirmación)."""
    clasificacion = Clasificar(api, items)
    assert clasificacion["id_confirmacion"], clasificacion
    respuesta = ConfirmarRespuesta(api, clasificacion["id_confirmacion"], items)
    assert respuesta.status_code == 200, respuesta.text
    return clasificacion, respuesta.json()


def Inventario(api, objetos, planos):
    cuerpo = {"objetos": [{"tipo": t, "identificador": i} for t, i in objetos], "planos": list(planos)}
    respuesta = api._cliente.post(api.Ruta("ruta_inventario"), json=cuerpo)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def EntradaInventario(resultado, principal, privilegio, objeto):
    return next(
        (
            e
            for e in resultado["entradas"]
            if e["principal"]["identificador"].casefold() == principal.casefold()
            and e["privilegio"] == privilegio
            and e["objeto"]["identificador"] == objeto
        ),
        None,
    )


def Eventos(sql, catalogo, inicio, objeto=None, operacion=None, solo_consolidados=False, usuario=None):
    """Eventos de la bitácora real desde `inicio`, como diccionarios."""
    condiciones = [f"marca_tiempo >= CAST('{inicio.isoformat()}' AS TIMESTAMP)"]
    if objeto is not None:
        condiciones.append(f"objeto = '{objeto}'")
    if operacion is not None:
        condiciones.append(f"operacion = '{operacion}'")
    if solo_consolidados:
        condiciones.append("principal IS NULL")
    if usuario is not None:
        condiciones.append(f"usuario = '{usuario}'")
    filas = sql.EjecutarYLeer(
        f"SELECT {', '.join(COLUMNAS_EVENTO)} FROM {catalogo}.control_acceso_app.bitacora_eventos "
        f"WHERE {' AND '.join(condiciones)} ORDER BY marca_tiempo"
    )
    return [dict(zip(COLUMNAS_EVENTO, fila)) for fila in filas]


def EventoRevocacion(sql, catalogo, inicio, objeto, principal, privilegio):
    """Único evento por ítem de la revocación de esa terna desde `inicio`."""
    eventos = [
        e
        for e in Eventos(sql, catalogo, inicio, objeto=objeto, operacion="revocar")
        if (e["principal"] or "").casefold() == principal.casefold() and e["privilegio"] == privilegio
    ]
    assert len(eventos) == 1, eventos
    return eventos[0]


def Linea(confirmacion, principal, privilegio, objeto):
    return next(
        linea
        for linea in confirmacion["lineas"]
        if linea["principal"]["identificador"].casefold() == principal.casefold()
        and linea["privilegio"] == privilegio
        and linea["objeto"]["identificador"] == objeto
    )


def _Tabla(sql, esquema, nombre):
    tabla = f"{esquema}.{nombre}"
    sql.EjecutarYLeer(f"CREATE TABLE {tabla} (id INT)")
    return tabla


# --------------------------------------------------------------------- #
# Un ítem en cada plano (privilegios externos).
# --------------------------------------------------------------------- #


def TestRevocarUnItemPlanoDeDatosExterno(monkeypatch, Sql, Catalogo, Esquemas, UsuarioPerfil, Inicio):
    tabla = _Tabla(Sql, Esquemas("item_datos"), "t_item")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{GRUPO}`")
    Sql.EjecutarYLeer(f"GRANT MODIFY ON TABLE {tabla} TO `{GRUPO}`")
    api = ApiConBitacoraReal(monkeypatch)
    items = [Item("grupo", GRUPO, "SELECT", TABLA, tabla)]

    clasificacion, confirmacion = Revocar(api, items)

    linea = Linea(confirmacion, GRUPO, "SELECT", tabla)
    evento = EventoRevocacion(Sql, Catalogo, Inicio, tabla, GRUPO, "SELECT")
    despues = Inventario(api, [(TABLA, tabla)], ["datos"])
    EVIDENCIA["casos"]["item_datos_externo"] = {"linea": linea, "evento": evento}
    assert clasificacion["items"][0]["ejecutable"] is True
    assert linea["estado"] == "revocado" and linea["origen"] == "externo" and linea["identidad_ejecucion"] == "llamante"
    assert not _TieneDirecto(Sql, "TABLE", tabla, GRUPO, "SELECT")
    assert _TieneDirecto(Sql, "TABLE", tabla, GRUPO, "MODIFY"), "Los demás privilegios del principal se conservan."
    assert evento["usuario"] == UsuarioPerfil
    assert (evento["identidad_ejecucion"], evento["origen_privilegio"], evento["resultado"]) == ("llamante", "externo", "revocado")
    assert (evento["tipo_principal"], evento["tipo_objeto"]) == ("grupo", TABLA)
    assert EntradaInventario(despues, GRUPO, "SELECT", tabla) is None, "El inventario refleja la revocación."
    assert EntradaInventario(despues, GRUPO, "MODIFY", tabla) is not None


def TestRevocarUnItemPlanoDeControlExterno(monkeypatch, Sql, Catalogo, Warehouse, UsuarioPerfil, Inicio):
    canal, warehouse = Warehouse
    antes = _Acl(canal, warehouse)

    with fixtures_computo.ACLRestaurada(canal, RECURSO_WAREHOUSE, warehouse):
        _AnadirAlWarehouse(canal, warehouse)
        assert _Acl(canal, warehouse) == sorted(antes + [(GRUPO, "CAN_USE")])
        api = ApiConBitacoraReal(monkeypatch)
        items = [Item("grupo", GRUPO, "CAN_USE", WAREHOUSE, warehouse)]

        _, confirmacion = Revocar(api, items)

        despues = _Acl(canal, warehouse)

    linea = Linea(confirmacion, GRUPO, "CAN_USE", warehouse)
    evento = EventoRevocacion(Sql, Catalogo, Inicio, warehouse, GRUPO, "CAN_USE")
    EVIDENCIA["casos"]["item_control_externo"] = {"linea": linea, "evento": evento}
    assert linea["estado"] == "revocado" and linea["identidad_ejecucion"] == "app" and linea["origen"] == "externo"
    assert despues == antes, "Solo se retiró el permiso del grupo; los demás no cambian."
    assert evento["usuario"] == UsuarioPerfil, "El usuario del evento es el llamante, no la identidad de la App."
    assert (evento["identidad_ejecucion"], evento["origen_privilegio"], evento["resultado"]) == ("app", "externo", "revocado")


# --------------------------------------------------------------------- #
# Lote con ítems de ambos planos.
# --------------------------------------------------------------------- #


def TestRevocarLoteDeDatosYControl(monkeypatch, Sql, Catalogo, Esquemas, Warehouse, UsuarioPerfil, Inicio):
    esquema = Esquemas("lote")
    tabla_uno, tabla_dos = _Tabla(Sql, esquema, "t_uno"), _Tabla(Sql, esquema, "t_dos")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla_uno} TO `{GRUPO}`")
    Sql.EjecutarYLeer(f"GRANT MODIFY ON TABLE {tabla_dos} TO `{SP}`")
    canal, warehouse = Warehouse
    antes = _Acl(canal, warehouse)
    items = [
        Item("grupo", GRUPO, "SELECT", TABLA, tabla_uno),
        Item("service_principal", SP, "MODIFY", TABLA, tabla_dos),
        Item("grupo", GRUPO, "CAN_USE", WAREHOUSE, warehouse),
    ]

    with fixtures_computo.ACLRestaurada(canal, RECURSO_WAREHOUSE, warehouse):
        _AnadirAlWarehouse(canal, warehouse)
        api = ApiConBitacoraReal(monkeypatch)

        clasificacion, confirmacion = Revocar(api, items)

        despues = _Acl(canal, warehouse)

    consolidados = Eventos(Sql, Catalogo, Inicio, operacion="revocar", solo_consolidados=True, usuario=UsuarioPerfil)
    eventos = [
        EventoRevocacion(Sql, Catalogo, Inicio, tabla_uno, GRUPO, "SELECT"),
        EventoRevocacion(Sql, Catalogo, Inicio, tabla_dos, SP, "MODIFY"),
        EventoRevocacion(Sql, Catalogo, Inicio, warehouse, GRUPO, "CAN_USE"),
    ]
    EVIDENCIA["casos"]["lote_datos_control"] = {"confirmacion": confirmacion, "eventos": eventos, "consolidados": consolidados}
    assert clasificacion["totales"] == {"ejecutables": 3, "bloqueados": 0}
    assert [linea["estado"] for linea in confirmacion["lineas"]] == ["revocado"] * 3
    assert confirmacion["totales"]["revocado"] == 3
    assert [linea["identidad_ejecucion"] for linea in confirmacion["lineas"]] == ["llamante", "llamante", "app"]
    assert not _TieneDirecto(Sql, "TABLE", tabla_uno, GRUPO, "SELECT")
    assert not _TieneDirecto(Sql, "TABLE", tabla_dos, SP, "MODIFY")
    assert despues == antes
    assert all(e["usuario"] == UsuarioPerfil and e["resultado"] == "revocado" for e in eventos)
    assert [e["identidad_ejecucion"] for e in eventos] == ["llamante", "llamante", "app"]
    assert any(c["detalle"].startswith("3 ítem(s) procesado(s): revocado=3") for c in consolidados), consolidados


# --------------------------------------------------------------------- #
# Privilegio otorgado por la App.
# --------------------------------------------------------------------- #


def TestRevocarPrivilegioOtorgadoPorLaApp(monkeypatch, Sql, Catalogo, Esquemas, UsuarioPerfil, Inicio):
    tabla = _Tabla(Sql, Esquemas("app"), "t_app")
    api = ApiConBitacoraReal(monkeypatch)
    seleccion = Seleccion(TABLA, [tabla], ["SELECT"], [GRUPO])
    previa = api.Previsualizar(seleccion)
    otorgamiento = api.Confirmar(previa["id_previsualizacion"], seleccion)
    assert otorgamiento.status_code == 200, otorgamiento.text
    assert Estados(otorgamiento.json()["filas"]) == ["otorgado"]
    assert _TieneDirecto(Sql, "TABLE", tabla, GRUPO, "SELECT")
    otorgados = [
        e for e in Eventos(Sql, Catalogo, Inicio, objeto=tabla, operacion="otorgar") if e["resultado"] == "otorgado"
    ]
    assert len(otorgados) == 1 and otorgados[0]["usuario"] == UsuarioPerfil, otorgados
    antes = Inventario(api, [(TABLA, tabla)], ["datos"])
    assert EntradaInventario(antes, GRUPO, "SELECT", tabla)["origen"] == "app"

    _, confirmacion = Revocar(api, [Item("grupo", GRUPO, "SELECT", TABLA, tabla)])

    linea = Linea(confirmacion, GRUPO, "SELECT", tabla)
    evento = EventoRevocacion(Sql, Catalogo, Inicio, tabla, GRUPO, "SELECT")
    EVIDENCIA["casos"]["otorgado_por_la_app"] = {"evento_otorgar": otorgados[0], "linea": linea, "evento": evento}
    assert linea["estado"] == "revocado" and linea["origen"] == "app"
    assert not _TieneDirecto(Sql, "TABLE", tabla, GRUPO, "SELECT")
    assert evento["usuario"] == UsuarioPerfil
    assert (evento["identidad_ejecucion"], evento["origen_privilegio"], evento["resultado"]) == ("llamante", "app", "revocado")


# --------------------------------------------------------------------- #
# Propietario que revoca un privilegio otorgado por otro.
# --------------------------------------------------------------------- #


def TestPropietarioRevocaPrivilegioOtorgadoPorOtro(monkeypatch, Sql, Catalogo, Esquemas, UsoCatalogoSp, UsuarioPerfil, Inicio):
    cliente_sp, secreto = ClienteRestringido(ENTORNO_AZURE)
    esquema = Esquemas("propietario")
    tabla = _Tabla(Sql, esquema, "t_del_sp")
    Sql.EjecutarYLeer(f"GRANT USE SCHEMA ON SCHEMA {esquema} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{GRUPO}`")
    Sql.EjecutarYLeer(f"ALTER TABLE {tabla} OWNER TO `{SP}`")
    catalogo, nombre_esquema, nombre_tabla = tabla.split(".")
    otorgante = Sql.EjecutarYLeer(
        "SELECT grantor FROM system.information_schema.table_privileges "
        f"WHERE table_catalog = '{catalogo}' AND table_schema = '{nombre_esquema}' AND table_name = '{nombre_tabla}' "
        f"AND grantee = '{GRUPO}' AND privilege_type = 'SELECT' AND inherited_from = 'NONE'"
    )
    assert otorgante == [[UsuarioPerfil]], "El privilegio lo otorgó otro usuario (el del perfil)."
    usuario_sp = cliente_sp.current_user.me().user_name
    api = ApiConBitacoraReal(monkeypatch, cliente_sp)

    _, confirmacion = Revocar(api, [Item("grupo", GRUPO, "SELECT", TABLA, tabla)])

    linea = Linea(confirmacion, GRUPO, "SELECT", tabla)
    evento = EventoRevocacion(Sql, Catalogo, Inicio, tabla, GRUPO, "SELECT")
    EVIDENCIA["casos"]["propietario_revoca"] = {"linea": linea, "evento": evento}
    assert linea["estado"] == "revocado" and linea["identidad_ejecucion"] == "llamante", linea
    assert not _TieneDirecto(Sql, "TABLE", tabla, GRUPO, "SELECT")
    assert evento["usuario"] == usuario_sp, "El evento registra al service principal llamante."
    assert (evento["identidad_ejecucion"], evento["origen_privilegio"], evento["resultado"]) == ("llamante", "externo", "revocado")
    assert secreto not in json.dumps(confirmacion)


# --------------------------------------------------------------------- #
# Intentos sin autoridad.
# --------------------------------------------------------------------- #


def TestSinAutoridadEnElPlanoDeControlNoModificaNada(monkeypatch, Sql, Catalogo, Warehouse, Inicio):
    cliente_sp, secreto = ClienteRestringido(ENTORNO_AZURE)
    canal, warehouse = Warehouse
    items = [Item("grupo", GRUPO, "CAN_USE", WAREHOUSE, warehouse)]

    with fixtures_computo.ACLRestaurada(canal, RECURSO_WAREHOUSE, warehouse):
        _AnadirAlWarehouse(canal, warehouse)
        con_grupo = _Acl(canal, warehouse)
        api = ApiConBitacoraReal(monkeypatch, cliente_sp)

        clasificacion = Clasificar(api, items)
        forzada = ConfirmarRespuesta(api, "confirmacion-inexistente", items)

        despues = _Acl(canal, warehouse)

    eventos = Eventos(Sql, Catalogo, Inicio, objeto=warehouse, operacion="revocar")
    EVIDENCIA["casos"]["sin_autoridad_control"] = {"clasificacion": clasificacion, "confirmacion_forzada": forzada.json()}
    (clasificado,) = clasificacion["items"]
    assert clasificado["ejecutable"] is False and clasificado["motivo"] == "sin_autoridad", clasificado
    assert clasificado["detalle"], "El bloqueo explica el motivo."
    assert clasificacion["id_confirmacion"] is None, "Sin ejecutables no hay confirmación utilizable."
    assert forzada.status_code == 409 and forzada.json()["codigo"] == "confirmacion_no_vigente"
    assert despues == con_grupo, "La ACL no cambió: el grupo conserva su permiso."
    assert eventos == [], "No se ejecutó ni se registró ninguna revocación."
    assert secreto not in json.dumps(clasificacion) + forzada.text


def TestSinAutoridadEnElPlanoDeDatosNoModificaNada(monkeypatch, Sql, Catalogo, Esquemas, UsoCatalogoSp, Inicio):
    """El SP solo tiene SELECT sobre la tabla (no es propietario ni tiene MANAGE).

    Intenta retirar su propio SELECT (Unity Catalog decide y lo rechaza) y el
    SELECT del grupo (que no puede ver). Ningún privilegio cambia.
    """
    cliente_sp, secreto = ClienteRestringido(ENTORNO_AZURE)
    esquema = Esquemas("sin_autoridad")
    tabla = _Tabla(Sql, esquema, "t_ajena")
    Sql.EjecutarYLeer(f"GRANT USE SCHEMA ON SCHEMA {esquema} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{GRUPO}`")
    usuario_sp = cliente_sp.current_user.me().user_name
    api = ApiConBitacoraReal(monkeypatch, cliente_sp)
    propio = [Item("service_principal", SP, "SELECT", TABLA, tabla)]
    ajeno = [Item("grupo", GRUPO, "SELECT", TABLA, tabla)]

    clasificacion_propio = Clasificar(api, propio)
    confirmacion_propio = None
    if clasificacion_propio["id_confirmacion"]:
        respuesta = ConfirmarRespuesta(api, clasificacion_propio["id_confirmacion"], propio)
        assert respuesta.status_code == 200, respuesta.text
        confirmacion_propio = respuesta.json()
    clasificacion_ajeno = Clasificar(api, ajeno)

    eventos = Eventos(Sql, Catalogo, Inicio, objeto=tabla, operacion="revocar")
    EVIDENCIA["casos"]["sin_autoridad_datos"] = {
        "clasificacion_propio": clasificacion_propio,
        "confirmacion_propio": confirmacion_propio,
        "clasificacion_ajeno": clasificacion_ajeno,
        "eventos": eventos,
    }
    # Nada cambió en Unity Catalog.
    assert _TieneDirecto(Sql, "TABLE", tabla, SP, "SELECT")
    assert _TieneDirecto(Sql, "TABLE", tabla, GRUPO, "SELECT")
    # Propio: marcado como propio; en el plano de datos decide Unity Catalog al ejecutar y lo rechaza.
    assert clasificacion_propio["items"][0]["es_propio"] is True
    assert confirmacion_propio is not None, clasificacion_propio
    (linea,) = confirmacion_propio["lineas"]
    assert linea["estado"] == "privilegios_insuficientes" and linea["detalle"], linea
    (evento,) = [e for e in eventos if e["principal"] == SP]
    assert (evento["usuario"], evento["resultado"]) == (usuario_sp, "privilegios_insuficientes")
    # Ajeno: no ejecutable y sin confirmación.
    assert clasificacion_ajeno["items"][0]["ejecutable"] is False
    assert clasificacion_ajeno["id_confirmacion"] is None
    assert not [e for e in eventos if e["principal"] == GRUPO]
    assert secreto not in json.dumps(EVIDENCIA["casos"]["sin_autoridad_datos"])


# --------------------------------------------------------------------- #
# Hallazgos: motivo del bloqueo sin autoridad (spec `grant-revocation`).
# --------------------------------------------------------------------- #


def TestMotivoSinAutoridadEnElPlanoDeDatos(monkeypatch, Sql, Esquemas, UsoCatalogoSp):
    """Clasificación previa: el motivo de un ítem sin autoridad es «sin autoridad», no «ya no vigente»."""
    cliente_sp, _ = ClienteRestringido(ENTORNO_AZURE)
    esquema = Esquemas("motivo_datos")
    tabla = _Tabla(Sql, esquema, "t_ajena")
    Sql.EjecutarYLeer(f"GRANT USE SCHEMA ON SCHEMA {esquema} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{SP}`")
    Sql.EjecutarYLeer(f"GRANT SELECT ON TABLE {tabla} TO `{GRUPO}`")
    api = ApiConBitacoraReal(monkeypatch, cliente_sp)

    clasificacion = Clasificar(api, [Item("grupo", GRUPO, "SELECT", TABLA, tabla)])

    (clasificado,) = clasificacion["items"]
    EVIDENCIA["casos"]["hallazgo_motivo_datos"] = clasificado
    assert _TieneDirecto(Sql, "TABLE", tabla, GRUPO, "SELECT"), "El privilegio sigue vigente."
    assert clasificado["motivo"] == "sin_autoridad", clasificado
    assert "ya no estaba vigente" not in (clasificado["detalle"] or "")


def TestMotivoSinAutoridadNombraLaRevocacion(monkeypatch, Warehouse):
    """Motivo comprensible: identifica la operación (revocar), el objeto y la causa."""
    cliente_sp, _ = ClienteRestringido(ENTORNO_AZURE)
    canal, warehouse = Warehouse
    with fixtures_computo.ACLRestaurada(canal, RECURSO_WAREHOUSE, warehouse):
        _AnadirAlWarehouse(canal, warehouse)
        api = ApiConBitacoraReal(monkeypatch, cliente_sp)
        clasificacion = Clasificar(api, [Item("grupo", GRUPO, "CAN_USE", WAREHOUSE, warehouse)])

    detalle = clasificacion["items"][0]["detalle"] or ""
    EVIDENCIA["casos"]["hallazgo_motivo_control"] = detalle
    assert warehouse in detalle
    assert "revocar" in detalle.lower() and "otorgar" not in detalle.lower(), detalle
