"""S3: políticas ABAC por Databricks SQL (change `spikes-extension-capacidades`, tareas 1.3 y 4.1 a 4.6).

Capa integral (marker `free`) contra `andresFree`, design.md D6. Todas las
sentencias usan la credencial del usuario del perfil CLI, por el SQL
warehouse. Las sondas son de exploración: **el error que devuelve el
workspace es un dato** y queda registrado tal cual; la prueba solo falla si
la propia sonda no pudo registrar su resultado o si deja objetos residuales.

- 1.3 `disponibilidad_previa`: solo lectura (governed tags visibles y si
  `SHOW POLICIES` / la API de políticas responden).
- 4.1 fixtures desechables: esquema, tabla delta, streaming table, vista
  materializada, funciones de filtro y de máscara y, si se puede, un catálogo
  desechable. Lo que no puede crearse queda «no evaluado» con su causa.
- 4.2 disponibilidad, governed tags y alcance sobre los cinco tipos de objeto.
- 4.3 lectura: `SHOW POLICIES`, `SHOW EFFECTIVE POLICIES`, `DESCRIBE POLICY`
  e `information_schema.abac_policy_definitions`.
- 4.4 idempotencia: nombre duplicado, `CREATE OR REPLACE`, eliminar una
  política inexistente, `IF EXISTS` / `IF NOT EXISTS`.
- 4.5 funciones candidatas (filtro frente a máscara).
- 4.6 errores (cuotas, falta de `MANAGE` y de `EXECUTE` con el service
  principal restringido) y conflictos entre dos filtros o dos máscaras.

Seguridad (D8): las políticas solo se crean sobre objetos propios del spike;
el nivel catálogo solo sobre un catálogo desechable. Todo se elimina al
terminar aunque una sonda falle, y se comprueba que no quedó nada.
"""

import os
import shutil
import uuid

import pytest

import fixtures_computo
from adaptador_sql_databricks import ErrorTransporteDatabricks, SesionSqlDatabricks

from soporte_spike_extension import (
    CONFIGURACION,
    ESTADO_FALLO,
    ESTADO_OK,
    PERFIL_FREE,
    PerfilDelModulo,
    SpRestringidoDePerfil,
    WarehouseDePerfil,
    VARIABLE_SECRETO_SP,
    CatalogoDePerfil,
    CodigoError,
    ConsultarConColumnas,
    EjecutarSonda,
    EsquemaDesechable,
    Evidencia,
    NoEvaluada,
    SesionSqlSdk,
    Sonda,
    TextoError,
)

pytestmark = pytest.mark.free

PERFIL = PerfilDelModulo(globals())
ID_SP_RESTRINGIDO, VARIABLE_SECRETO_SP_PERFIL = SpRestringidoDePerfil(PERFIL)
EVIDENCIA = Evidencia("s3_abac_sql.json", PERFIL)

OBJETOS = CONFIGURACION.Obtener("objetos_prueba")
S3 = CONFIGURACION.Obtener("s3")
CLAVE_ETIQUETA = S3["etiqueta_gobernada"]["clave"]
VALOR_ETIQUETA = S3["etiqueta_gobernada"]["valor"]
PRINCIPAL_POLITICA = S3["principal_politica"]
COLUMNA_FILTRO = S3["columna_filtro"]
COLUMNA_MASCARA = S3["columna_enmascarada"]

# Tipos de objeto del alcance (design.md D6) y su palabra clave en `ON ...`.
TIPOS_ALCANCE = {
    "catalogo": "CATALOG",
    "esquema": "SCHEMA",
    "tabla_delta": "TABLE",
    "streaming_table": "TABLE",
    "vista_materializada": "TABLE",
}
CLASES_POLITICA = ("filtro_sin_etiquetas", "filtro_con_etiquetas", "mascara_con_etiquetas")
SUFIJO_FILTRO_SIN_ARGUMENTOS = "_sin_argumentos"


# --------------------------------------------------------------------- #
# Fixtures.
# --------------------------------------------------------------------- #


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
def IdWarehouse():
    return WarehouseDePerfil(PERFIL)


@pytest.fixture(scope="module")
def Sql(IdWarehouse):
    return SesionSqlDatabricks(IdWarehouse, PERFIL)


@pytest.fixture(scope="module")
def EtiquetaDisponible(Cliente):
    """¿Existe el governed tag de la configuración y lo ve el usuario?"""
    try:
        claves = [politica.tag_key for politica in Cliente.tag_policies.list_tag_policies()]
    except Exception:  # noqa: BLE001 - la disponibilidad se registra en 1.3
        return False
    return CLAVE_ETIQUETA in claves


class Politicas:
    """Registro de las políticas creadas, para eliminarlas siempre al terminar."""

    def __init__(self, sql):
        self.sql = sql
        self.creadas = []
        self.sufijo = uuid.uuid4().hex[:6]

    def Nombre(self, base):
        return f"{OBJETOS['prefijo_politica']}{base}_{self.sufijo}"

    def Crear(self, sentencia, nombre, palabra, objeto):
        sonda, _ = EjecutarSonda(self.sql, sentencia)
        if sonda["estado"] == ESTADO_OK:
            self.Anotar(nombre, palabra, objeto)
        return sonda

    def Anotar(self, nombre, palabra, objeto):
        if (nombre, palabra, objeto) not in self.creadas:
            self.creadas.append((nombre, palabra, objeto))

    def Eliminar(self, nombre, palabra, objeto):
        sonda, _ = EjecutarSonda(self.sql, f"DROP POLICY {nombre} ON {palabra} {objeto}")
        if sonda["estado"] == ESTADO_OK and (nombre, palabra, objeto) in self.creadas:
            self.creadas.remove((nombre, palabra, objeto))
        return sonda

    def EliminarTodas(self):
        pendientes = []
        for nombre, palabra, objeto in list(self.creadas):
            sonda = self.Eliminar(nombre, palabra, objeto)
            if sonda["estado"] != ESTADO_OK:
                pendientes.append({"politica": nombre, "objeto": objeto, "error": sonda.get("error")})
        return pendientes


@pytest.fixture(scope="module")
def Entorno(Sql, Cliente, EtiquetaDisponible):
    """Fixtures desechables de S3 (tarea 4.1). Se eliminan aunque una sonda falle."""
    politicas = Politicas(Sql)
    fixtures = {}
    catalogo_desechable = None
    with EsquemaDesechable(Sql, PERFIL, EVIDENCIA) as esquema:
        try:
            fixtures = _CrearFixtures(Sql, esquema, EtiquetaDisponible)
            catalogo_desechable = fixtures.get("catalogo", {}).get("nombre")
            yield {"esquema": esquema, "objetos": fixtures, "politicas": politicas}
        finally:
            pendientes = politicas.EliminarTodas()
            EVIDENCIA.Registrar("fixtures", "politicas_no_eliminadas", pendientes)
            if catalogo_desechable:
                EjecutarSonda(Sql, f"DROP CATALOG IF EXISTS {catalogo_desechable} CASCADE")
                restantes = Sql.EjecutarYLeer(
                    "SELECT catalog_name FROM system.information_schema.catalogs "
                    f"WHERE catalog_name = '{catalogo_desechable}'"
                )
                EVIDENCIA.Registrar("estado_residual", "catalogo_desechable", {"catalogos_restantes": restantes})
                assert restantes == [], f"Quedó el catálogo desechable: {restantes}"


def _Intentar(sql, sentencias):
    """Prueba variantes de una sentencia hasta que una funcione; devuelve la sonda y los intentos."""
    intentos = []
    for sentencia in sentencias:
        sonda, _ = EjecutarSonda(sql, sentencia)
        intentos.append(sonda)
        if sonda["estado"] == ESTADO_OK:
            return sonda, intentos
    return intentos[-1], intentos


def _CrearFixtures(sql, esquema, etiqueta_disponible):
    """Crea cada fixture y registra su resultado; lo que falla queda «no evaluado»."""
    registro = {}
    tabla = f"{esquema}.{OBJETOS['tabla_delta']}"
    streaming = f"{esquema}.{OBJETOS['streaming_table']}"
    vista_materializada = f"{esquema}.{OBJETOS['vista_materializada']}"
    funcion_filtro = f"{esquema}.{OBJETOS['funcion_filtro']}"
    funcion_filtro_sin_argumentos = f"{funcion_filtro}{SUFIJO_FILTRO_SIN_ARGUMENTOS}"
    funcion_mascara = f"{esquema}.{OBJETOS['funcion_mascara']}"
    funcion_sin_execute = f"{esquema}.{OBJETOS['funcion_sin_execute']}"

    pasos = {
        "esquema": [],
        "tabla_delta": [
            f"CREATE TABLE {tabla} (ID INT, {COLUMNA_FILTRO.upper()} STRING, {COLUMNA_MASCARA.upper()} STRING)",
            f"INSERT INTO {tabla} VALUES (1, 'norte', 'uno@example.com'), (2, 'sur', 'dos@example.com')",
        ],
        "funcion_filtro": [
            f"CREATE FUNCTION {funcion_filtro}(VALOR STRING) RETURNS BOOLEAN RETURN VALOR <> 'sur'"
        ],
        "funcion_filtro_sin_argumentos": [
            f"CREATE FUNCTION {funcion_filtro_sin_argumentos}() RETURNS BOOLEAN RETURN FALSE"
        ],
        "funcion_mascara": [f"CREATE FUNCTION {funcion_mascara}(VALOR STRING) RETURNS STRING RETURN '***'"],
        "funcion_sin_execute": [
            f"CREATE FUNCTION {funcion_sin_execute}(VALOR STRING) RETURNS BOOLEAN RETURN TRUE"
        ],
        "streaming_table": [f"CREATE STREAMING TABLE {streaming} AS SELECT * FROM STREAM {tabla}"],
        "vista_materializada": [f"CREATE MATERIALIZED VIEW {vista_materializada} AS SELECT * FROM {tabla}"],
    }
    nombres = {
        "esquema": esquema,
        "tabla_delta": tabla,
        "streaming_table": streaming,
        "vista_materializada": vista_materializada,
        "funcion_filtro": funcion_filtro,
        "funcion_filtro_sin_argumentos": funcion_filtro_sin_argumentos,
        "funcion_mascara": funcion_mascara,
        "funcion_sin_execute": funcion_sin_execute,
    }
    for clave, sentencias in pasos.items():
        resultado = Sonda(ESTADO_OK, nombre=nombres[clave])
        for sentencia in sentencias:
            sonda, _ = EjecutarSonda(sql, sentencia)
            if sonda["estado"] != ESTADO_OK:
                resultado = NoEvaluada("No pudo crearse en el workspace", nombre=nombres[clave], intento=sonda)
                break
        registro[clave] = resultado

    # Catálogo desechable para el nivel catálogo (D8): nunca uno con datos ajenos.
    nombre_catalogo = f"{OBJETOS['prefijo_catalogo_desechable']}{uuid.uuid4().hex[:8]}"
    sonda, intentos = _Intentar(sql, [f"CREATE CATALOG {nombre_catalogo}"])
    registro["catalogo"] = (
        Sonda(ESTADO_OK, nombre=nombre_catalogo)
        if sonda["estado"] == ESTADO_OK
        else NoEvaluada("No pudo crearse un catálogo desechable", intentos=intentos)
    )

    # Etiquetas gobernadas en las columnas de las tablas propias (si el tag existe).
    asignaciones = {}
    for clave in ("tabla_delta", "streaming_table", "vista_materializada"):
        if registro[clave]["estado"] != ESTADO_OK:
            continue
        if not etiqueta_disponible:
            asignaciones[clave] = NoEvaluada(f"No existe el governed tag '{CLAVE_ETIQUETA}' (tarea 1.4)")
            continue
        objeto = nombres[clave]
        por_columna = {}
        for columna in (COLUMNA_FILTRO, COLUMNA_MASCARA):
            sonda, intentos = _Intentar(
                sql,
                [
                    f"ALTER TABLE {objeto} ALTER COLUMN {columna.upper()} SET TAGS ('{CLAVE_ETIQUETA}' = '{VALOR_ETIQUETA}')",
                    f"SET TAG ON COLUMN {objeto}.{columna.upper()} `{CLAVE_ETIQUETA}` = `{VALOR_ETIQUETA}`",
                ],
            )
            por_columna[columna] = {"estado": sonda["estado"], "intentos": intentos}
        asignaciones[clave] = por_columna
    registro["etiquetas_en_columnas"] = asignaciones

    EVIDENCIA.Registrar("fixtures", "objetos", registro)
    return registro


def _Objeto(entorno, tipo):
    """Nombre del objeto del tipo, o None si no pudo crearse."""
    registro = entorno["objetos"].get(tipo) or {}
    return registro.get("nombre") if registro.get("estado") == ESTADO_OK else None


def _SentenciaPolitica(nombre, palabra, objeto, clase, esquema, principales=None, prefijo="CREATE POLICY", comentario="spike"):
    """Sentencia `CREATE POLICY` de la clase indicada (sintaxis de la documentación, 2026-12-13)."""
    principales = principales or [PRINCIPAL_POLITICA]
    destinatarios = ", ".join(f"`{p}`" for p in principales)
    funcion_filtro = f"{esquema}.{OBJETOS['funcion_filtro']}"
    funcion_mascara = f"{esquema}.{OBJETOS['funcion_mascara']}"
    condicion = f"has_tag_value('{CLAVE_ETIQUETA}', '{VALOR_ETIQUETA}')"
    cabecera = f"{prefijo} {nombre} ON {palabra} {objeto} COMMENT '{comentario}'"
    if clase == "filtro_sin_etiquetas":
        return f"{cabecera} ROW FILTER {funcion_filtro}{SUFIJO_FILTRO_SIN_ARGUMENTOS} TO {destinatarios} FOR TABLES"
    if clase == "filtro_con_etiquetas":
        return (
            f"{cabecera} ROW FILTER {funcion_filtro} TO {destinatarios} FOR TABLES "
            f"MATCH COLUMNS {condicion} AS c USING COLUMNS (c)"
        )
    if clase == "mascara_con_etiquetas":
        return (
            f"{cabecera} COLUMN MASK {funcion_mascara} TO {destinatarios} FOR TABLES "
            f"MATCH COLUMNS {condicion} AS c ON COLUMN c"
        )
    raise ValueError(clase)


# --------------------------------------------------------------------- #
# 1.3 Disponibilidad previa (solo lectura).
# --------------------------------------------------------------------- #


class TestDisponibilidadPrevia:
    def TestAbacYGovernedTagsEnSoloLectura(self, Cliente, Sql):
        catalogo = CatalogoDePerfil(PERFIL)
        resultado = {}
        try:
            etiquetas = [
                {"clave": p.tag_key, "valores": [v.name for v in (p.values or [])]}
                for p in Cliente.tag_policies.list_tag_policies()
            ]
            resultado["governed_tags_visibles"] = Sonda(ESTADO_OK, etiquetas=etiquetas, cantidad=len(etiquetas))
        except Exception as excepcion:  # noqa: BLE001
            resultado["governed_tags_visibles"] = Sonda(ESTADO_FALLO, error=TextoError(excepcion))

        resultado["show_policies_catalogo"], _ = EjecutarSonda(Sql, f"SHOW POLICIES ON CATALOG {catalogo}")
        try:
            politicas = list(Cliente.policies.list_policies("CATALOG", catalogo, include_inherited=True))
            resultado["api_list_policies_catalogo"] = Sonda(ESTADO_OK, cantidad=len(politicas))
        except Exception as excepcion:  # noqa: BLE001
            resultado["api_list_policies_catalogo"] = Sonda(ESTADO_FALLO, error=TextoError(excepcion))

        resultado["conclusion"] = {
            "abac_responde_por_sql": resultado["show_policies_catalogo"]["estado"] == ESTADO_OK,
            "abac_responde_por_api": resultado["api_list_policies_catalogo"]["estado"] == ESTADO_OK,
            "governed_tag_de_la_configuracion_visible": any(
                e["clave"] == CLAVE_ETIQUETA for e in resultado["governed_tags_visibles"].get("etiquetas", [])
            ),
        }
        EVIDENCIA.Registrar("disponibilidad_previa", "resultado", resultado)
        assert resultado["show_policies_catalogo"]["estado"] in (ESTADO_OK, ESTADO_FALLO)


# --------------------------------------------------------------------- #
# 4.1 y 4.2 Fixtures, disponibilidad, governed tags y alcance.
# --------------------------------------------------------------------- #


class TestFixturesYAlcance:
    def TestFixturesRegistradas(self, Entorno):
        objetos = Entorno["objetos"]
        for clave in ("esquema", "tabla_delta", "streaming_table", "vista_materializada", "funcion_filtro", "funcion_mascara", "catalogo"):
            assert clave in objetos, f"Falta el registro de la fixture {clave}."
            assert objetos[clave]["estado"] == ESTADO_OK or objetos[clave].get("causa"), clave

    def TestAlcancePorTipoDeObjetoYDePolitica(self, Entorno, Sql, EtiquetaDisponible):
        politicas = Entorno["politicas"]
        matriz = {}
        for tipo, palabra in TIPOS_ALCANCE.items():
            objeto = _Objeto(Entorno, tipo)
            matriz[tipo] = {}
            for clase in CLASES_POLITICA:
                if objeto is None:
                    matriz[tipo][clase] = NoEvaluada(f"No existe la fixture {tipo}")
                    continue
                nombre = politicas.Nombre(f"{tipo}_{clase}")
                sonda = politicas.Crear(
                    _SentenciaPolitica(nombre, palabra, objeto, clase, Entorno["esquema"]), nombre, palabra, objeto
                )
                if clase.endswith("con_etiquetas") and not EtiquetaDisponible and sonda["estado"] != ESTADO_OK:
                    sonda = NoEvaluada(f"No existe el governed tag '{CLAVE_ETIQUETA}' (tarea 1.4)", intento=sonda)
                if sonda["estado"] == ESTADO_OK and palabra == "TABLE":
                    # Efecto observable con la credencial del usuario (incluido en `account users`).
                    efecto, filas = EjecutarSonda(
                        Sql, f"SELECT COUNT(*), MAX({COLUMNA_MASCARA.upper()}) FROM {objeto}"
                    )
                    sonda["efecto_consulta"] = efecto if filas is None else {"filas": filas}
                sonda["eliminacion"] = politicas.Eliminar(nombre, palabra, objeto) if sonda["estado"] == ESTADO_OK else None
                matriz[tipo][clase] = sonda
        EVIDENCIA.Registrar("alcance", "matriz", matriz)
        assert set(matriz) == set(TIPOS_ALCANCE)


# --------------------------------------------------------------------- #
# 4.3 Lectura.
# --------------------------------------------------------------------- #


class TestLectura:
    def TestComandosDeLectura(self, Entorno, Sql, EtiquetaDisponible):
        esquema = Entorno["esquema"]
        tabla = _Objeto(Entorno, "tabla_delta")
        if tabla is None:
            EVIDENCIA.Registrar("lectura", "resultado", NoEvaluada("No existe la tabla delta"))
            pytest.skip("Sin tabla delta.")
        politicas = Entorno["politicas"]
        en_esquema = politicas.Nombre("lectura_esquema")
        en_tabla = politicas.Nombre("lectura_tabla")
        creacion = {
            "esquema": politicas.Crear(
                _SentenciaPolitica(en_esquema, "SCHEMA", esquema, "filtro_sin_etiquetas", esquema), en_esquema, "SCHEMA", esquema
            ),
            "tabla": politicas.Crear(
                _SentenciaPolitica(en_tabla, "TABLE", tabla, "filtro_sin_etiquetas", esquema), en_tabla, "TABLE", tabla
            ),
        }
        # Con governed tag: políticas con MATCH COLUMNS / USING COLUMNS / ON COLUMN,
        # para comprobar si la lectura por SQL permite reconstruirlas enteras.
        con_etiquetas = {}
        if EtiquetaDisponible:
            for clase in ("filtro_con_etiquetas", "mascara_con_etiquetas"):
                nombre = politicas.Nombre(f"lectura_{clase}")
                creacion[clase] = politicas.Crear(_SentenciaPolitica(nombre, "TABLE", tabla, clase, esquema), nombre, "TABLE", tabla)
                con_etiquetas[f"describe_policy_{clase}"] = f"DESCRIBE POLICY {nombre} ON TABLE {tabla}"
        catalogo, esquema_corto = esquema.split(".")
        consultas = {
            "show_policies_esquema": f"SHOW POLICIES ON SCHEMA {esquema}",
            "show_policies_tabla": f"SHOW POLICIES ON TABLE {tabla}",
            "show_effective_policies_tabla": f"SHOW EFFECTIVE POLICIES ON TABLE {tabla}",
            "describe_policy_esquema": f"DESCRIBE POLICY {en_esquema} ON SCHEMA {esquema}",
            "describe_policy_tabla": f"DESCRIBE POLICY {en_tabla} ON TABLE {tabla}",
            "information_schema_catalogo": (
                f"SELECT * FROM {catalogo}.information_schema.abac_policy_definitions "
                f"WHERE schema_name = '{esquema_corto}'"
            ),
            "information_schema_catalogo_sin_filtro": f"SELECT * FROM {catalogo}.information_schema.abac_policy_definitions LIMIT 20",
            "information_schema_system": "SELECT * FROM system.information_schema.abac_policy_definitions LIMIT 20",
        }
        consultas.update(con_etiquetas)
        lectura = {"creacion": creacion}
        for clave, sentencia in consultas.items():
            try:
                columnas, filas = ConsultarConColumnas(Sql, sentencia)
                lectura[clave] = Sonda(ESTADO_OK, sentencia=sentencia, columnas=columnas, ejemplo=filas[:MAXIMO_FILAS_EJEMPLO], filas=len(filas))
            except ErrorTransporteDatabricks as excepcion:
                texto = TextoError(excepcion)
                lectura[clave] = Sonda(ESTADO_FALLO, sentencia=sentencia, error=texto, codigo=CodigoError(texto))
        EVIDENCIA.Registrar("lectura", "resultado", lectura)
        assert all(clave in lectura for clave in consultas)


# --------------------------------------------------------------------- #
# 4.4 Idempotencia.
# --------------------------------------------------------------------- #


class TestIdempotencia:
    def TestCasosDeIdempotencia(self, Entorno, Sql):
        esquema = Entorno["esquema"]
        tabla = _Objeto(Entorno, "tabla_delta")
        if tabla is None:
            EVIDENCIA.Registrar("idempotencia", "resultado", NoEvaluada("No existe la tabla delta"))
            pytest.skip("Sin tabla delta.")
        politicas = Entorno["politicas"]
        nombre = politicas.Nombre("idempotencia")
        inexistente = politicas.Nombre("inexistente")
        clase = "filtro_sin_etiquetas"

        casos = {}
        casos["crear"] = politicas.Crear(_SentenciaPolitica(nombre, "TABLE", tabla, clase, esquema), nombre, "TABLE", tabla)
        casos["crear_nombre_duplicado"] = politicas.Crear(
            _SentenciaPolitica(nombre, "TABLE", tabla, clase, esquema, comentario="duplicado"), nombre, "TABLE", tabla
        )
        casos["create_or_replace"] = politicas.Crear(
            _SentenciaPolitica(nombre, "TABLE", tabla, clase, esquema, prefijo="CREATE OR REPLACE POLICY", comentario="reemplazada"),
            nombre,
            "TABLE",
            tabla,
        )
        casos["describe_tras_reemplazo"], _ = EjecutarSonda(Sql, f"DESCRIBE POLICY {nombre} ON TABLE {tabla}")
        casos["create_if_not_exists_existente"] = politicas.Crear(
            _SentenciaPolitica(nombre, "TABLE", tabla, clase, esquema, prefijo="CREATE POLICY IF NOT EXISTS", comentario="if_not_exists"),
            nombre,
            "TABLE",
            tabla,
        )
        casos["drop_inexistente"], _ = EjecutarSonda(Sql, f"DROP POLICY {inexistente} ON TABLE {tabla}")
        casos["drop_if_exists_inexistente"], _ = EjecutarSonda(Sql, f"DROP POLICY IF EXISTS {inexistente} ON TABLE {tabla}")
        casos["drop_existente"] = politicas.Eliminar(nombre, "TABLE", tabla)
        casos["drop_repetido"], _ = EjecutarSonda(Sql, f"DROP POLICY {nombre} ON TABLE {tabla}")
        casos["alter_policy"], _ = EjecutarSonda(Sql, f"ALTER POLICY {nombre} ON TABLE {tabla} COMMENT 'x'")

        EVIDENCIA.Registrar("idempotencia", "resultado", casos)
        assert casos["crear"]["estado"] in (ESTADO_OK, ESTADO_FALLO)


# --------------------------------------------------------------------- #
# 4.5 Funciones candidatas.
# --------------------------------------------------------------------- #


class TestFuncionesCandidatas:
    def TestListarYDistinguirFiltroDeMascara(self, Entorno, Sql):
        catalogo, esquema_corto = Entorno["esquema"].split(".")
        consultas = {
            "rutinas_y_tipo_de_retorno": (
                "SELECT routine_catalog, routine_schema, routine_name, routine_type, data_type, full_data_type, routine_owner "
                f"FROM system.information_schema.routines WHERE routine_catalog = '{catalogo}' "
                f"AND routine_schema = '{esquema_corto}' ORDER BY routine_name"
            ),
            "parametros": (
                "SELECT specific_name, ordinal_position, parameter_name, data_type "
                f"FROM system.information_schema.parameters WHERE specific_catalog = '{catalogo}' "
                f"AND specific_schema = '{esquema_corto}' ORDER BY specific_name, ordinal_position"
            ),
            "execute_del_usuario": (
                "SELECT grantee, routine_name, privilege_type, inherited_from "
                f"FROM system.information_schema.routine_privileges WHERE routine_catalog = '{catalogo}' "
                f"AND routine_schema = '{esquema_corto}' AND privilege_type IN ('EXECUTE', 'ALL PRIVILEGES')"
            ),
            "show_user_functions": f"SHOW USER FUNCTIONS IN {Entorno['esquema']}",
        }
        resultado = {}
        for clave, sentencia in consultas.items():
            try:
                columnas, filas = ConsultarConColumnas(Sql, sentencia)
                resultado[clave] = Sonda(ESTADO_OK, sentencia=sentencia, columnas=columnas, filas=filas)
            except ErrorTransporteDatabricks as excepcion:
                resultado[clave] = Sonda(ESTADO_FALLO, sentencia=sentencia, error=TextoError(excepcion))

        clasificacion = {}
        rutinas = resultado["rutinas_y_tipo_de_retorno"]
        if rutinas["estado"] == ESTADO_OK:
            for fila in rutinas["filas"]:
                nombre, tipo_rutina, tipo_retorno = fila[2], fila[3], (fila[4] or "").upper()
                if tipo_rutina != "FUNCTION":
                    clasificacion[nombre] = "no_valida"
                else:
                    clasificacion[nombre] = "filtro" if tipo_retorno == "BOOLEAN" else "mascara"
        resultado["clasificacion"] = {
            "regla": "Función escalar que devuelve BOOLEAN → filtro de filas; función escalar con otro tipo de retorno → máscara de columna.",
            "por_funcion": clasificacion,
        }
        EVIDENCIA.Registrar("funciones_candidatas", "resultado", resultado)
        assert "rutinas_y_tipo_de_retorno" in resultado


# --------------------------------------------------------------------- #
# 4.6 Errores y conflictos.
# --------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def SqlRestringido(IdWarehouse):
    """Sesión SQL del service principal restringido, o None sin su secreto (tarea 1.2)."""
    secreto = os.environ.get(VARIABLE_SECRETO_SP_PERFIL)
    if not secreto:
        return None
    from databricks.sdk import WorkspaceClient

    cliente = WorkspaceClient(
        host=fixtures_computo.HostDePerfil(PERFIL),
        client_id=ID_SP_RESTRINGIDO,
        client_secret=secreto,
        auth_type="oauth-m2m",
    )
    return SesionSqlSdk(cliente, IdWarehouse)


TIPO_RECURSO_GRUPO_LOCAL = "WorkspaceGroup"
# DESCRIBE POLICY devuelve una fila por propiedad (12 o más): se guarda entera.
MAXIMO_FILAS_EJEMPLO = 40


def _PrincipalesExistentes(cliente, maximo):
    """Principals reales del workspace (solo lectura) para la sonda de cuota."""
    nombres = [PRINCIPAL_POLITICA]
    try:
        # Solo grupos de cuenta: las políticas rechazan los grupos locales del
        # workspace (POLICY_PRINCIPAL_DOES_NOT_EXIST).
        nombres += [
            g.display_name
            for g in cliente.groups.list(attributes="displayName,meta")
            if g.display_name and g.meta is not None and g.meta.resource_type != TIPO_RECURSO_GRUPO_LOCAL
        ]
        nombres += [u.user_name for u in cliente.users.list(attributes="userName") if u.user_name]
        nombres += [s.application_id for s in cliente.service_principals.list(attributes="applicationId") if s.application_id]
    except Exception:  # noqa: BLE001 - se usa lo que haya
        pass
    return list(dict.fromkeys(nombres))[:maximo]


def _TieneUseCatalog(sql, catalogo, principal):
    """¿El principal tiene `USE CATALOG` directo sobre el catálogo? (solo lectura)."""
    filas = sql.EjecutarYLeer(f"SHOW GRANTS `{principal}` ON CATALOG {catalogo}")
    return any(f[1] == "USE CATALOG" and f[3].lower() == catalogo.lower() for f in filas)


class TestErroresYConflictos:
    def TestCuotaDePrincipales(self, Entorno, Cliente):
        tabla = _Objeto(Entorno, "tabla_delta")
        if tabla is None:
            EVIDENCIA.Registrar("errores", "cuota_principales", NoEvaluada("No existe la tabla delta"))
            pytest.skip("Sin tabla delta.")
        principales = _PrincipalesExistentes(Cliente, S3["maximo_principales_sonda_cuota"])
        politicas = Entorno["politicas"]
        nombre = politicas.Nombre("cuota_principales")
        sonda = politicas.Crear(
            _SentenciaPolitica(nombre, "TABLE", tabla, "filtro_sin_etiquetas", Entorno["esquema"], principales=principales),
            nombre,
            "TABLE",
            tabla,
        )
        sonda["principales_usados"] = len(principales)
        if sonda["estado"] == ESTADO_OK:
            sonda["conclusion"] = f"No se alcanzó la cuota con {len(principales)} principals (los que existen en el workspace)."
        EVIDENCIA.Registrar("errores", "cuota_principales", sonda)

    def TestCuotaDeCondicionesDeColumna(self, Entorno, EtiquetaDisponible):
        tabla = _Objeto(Entorno, "tabla_delta")
        if tabla is None or not EtiquetaDisponible:
            EVIDENCIA.Registrar(
                "errores", "cuota_condiciones", NoEvaluada(f"Requiere la tabla delta y el governed tag '{CLAVE_ETIQUETA}'")
            )
            pytest.skip("Sin governed tag.")
        maximo = S3["maximo_condiciones_sonda_cuota"]
        condicion = f"has_tag_value('{CLAVE_ETIQUETA}', '{VALOR_ETIQUETA}')"
        coincidencias = ", ".join(f"{condicion} AS c{i}" for i in range(1, maximo + 1))
        politicas = Entorno["politicas"]
        nombre = politicas.Nombre("cuota_condiciones")
        sentencia = (
            f"CREATE POLICY {nombre} ON TABLE {tabla} COMMENT 'spike' "
            f"ROW FILTER {Entorno['esquema']}.{OBJETOS['funcion_filtro']} TO `{PRINCIPAL_POLITICA}` FOR TABLES "
            f"MATCH COLUMNS {coincidencias} USING COLUMNS (c1)"
        )
        sonda = politicas.Crear(sentencia, nombre, "TABLE", tabla)
        sonda["condiciones_usadas"] = maximo
        EVIDENCIA.Registrar("errores", "cuota_condiciones", sonda)

    def TestFaltaDeManageYDeExecute(self, Entorno, Sql, SqlRestringido):
        tabla = _Objeto(Entorno, "tabla_delta")
        if SqlRestringido is None or tabla is None:
            causa = (
                f"Falta el secreto del service principal restringido en {VARIABLE_SECRETO_SP_PERFIL} (tarea 1.2)"
                if SqlRestringido is None
                else "No existe la tabla delta"
            )
            EVIDENCIA.Registrar("errores", "falta_manage", NoEvaluada(causa))
            EVIDENCIA.Registrar("errores", "falta_execute", NoEvaluada(causa))
            pytest.skip(causa)
        esquema = Entorno["esquema"]
        catalogo = esquema.split(".")[0]
        sp = ID_SP_RESTRINGIDO
        funcion_filtro = f"{esquema}.{OBJETOS['funcion_filtro']}{SUFIJO_FILTRO_SIN_ARGUMENTOS}"
        funcion_sin_execute = f"{esquema}.{OBJETOS['funcion_sin_execute']}"
        politicas = Entorno["politicas"]
        # El catálogo es preexistente: su `USE CATALOG` solo se concede si el SP no
        # lo tenía, y solo en ese caso se retira (vuelve a su estado previo).
        tenia_use_catalog = _TieneUseCatalog(Sql, catalogo, sp)
        preparacion = {"use_catalog_previo": Sonda(ESTADO_OK, tenia=tenia_use_catalog)}
        for sentencia in (
            *(() if tenia_use_catalog else (f"GRANT USE CATALOG ON CATALOG {catalogo} TO `{sp}`",)),
            f"GRANT USE SCHEMA ON SCHEMA {esquema} TO `{sp}`",
            f"GRANT EXECUTE ON FUNCTION {funcion_filtro} TO `{sp}`",
        ):
            preparacion[sentencia], _ = EjecutarSonda(Sql, sentencia)

        # Falta MANAGE: el SP tiene EXECUTE sobre la función pero no MANAGE sobre la tabla.
        nombre_manage = politicas.Nombre("sin_manage")
        sentencia_manage = (
            f"CREATE POLICY {nombre_manage} ON TABLE {tabla} COMMENT 'spike' "
            f"ROW FILTER {funcion_filtro} TO `{PRINCIPAL_POLITICA}` FOR TABLES"
        )
        falta_manage, _ = EjecutarSonda(SqlRestringido, sentencia_manage)
        if falta_manage["estado"] == ESTADO_OK:
            politicas.Anotar(nombre_manage, "TABLE", tabla)

        # Falta EXECUTE: el SP recibe MANAGE sobre la tabla propia, pero no EXECUTE sobre la función.
        preparacion["manage"], _ = EjecutarSonda(Sql, f"GRANT MANAGE ON TABLE {tabla} TO `{sp}`")
        nombre_execute = politicas.Nombre("sin_execute")
        sentencia_execute = (
            f"CREATE POLICY {nombre_execute} ON TABLE {tabla} COMMENT 'spike' "
            f"ROW FILTER {funcion_sin_execute} TO `{PRINCIPAL_POLITICA}` FOR TABLES "
            f"MATCH COLUMNS has_tag_value('{CLAVE_ETIQUETA}', '{VALOR_ETIQUETA}') AS c USING COLUMNS (c)"
        )
        sentencia_execute_sin_etiquetas = (
            f"CREATE POLICY {nombre_execute} ON TABLE {tabla} COMMENT 'spike' "
            f"ROW FILTER {funcion_sin_execute} TO `{PRINCIPAL_POLITICA}` FOR TABLES USING COLUMNS ('x')"
        )
        falta_execute, intentos = _Intentar(SqlRestringido, [sentencia_execute, sentencia_execute_sin_etiquetas])
        if falta_execute["estado"] == ESTADO_OK:
            politicas.Anotar(nombre_execute, "TABLE", tabla)

        limpieza = {}
        for sentencia in (
            f"REVOKE MANAGE ON TABLE {tabla} FROM `{sp}`",
            f"REVOKE EXECUTE ON FUNCTION {funcion_filtro} FROM `{sp}`",
            f"REVOKE USE SCHEMA ON SCHEMA {esquema} FROM `{sp}`",
            *(() if tenia_use_catalog else (f"REVOKE USE CATALOG ON CATALOG {catalogo} FROM `{sp}`",)),
        ):
            limpieza[sentencia], _ = EjecutarSonda(Sql, sentencia)
        assert _TieneUseCatalog(Sql, catalogo, sp) == tenia_use_catalog, "El USE CATALOG del SP no volvió a su estado previo."

        EVIDENCIA.Registrar("errores", "preparacion_sp_restringido", preparacion)
        EVIDENCIA.Registrar("errores", "falta_manage", falta_manage)
        EVIDENCIA.Registrar("errores", "falta_execute", {**falta_execute, "intentos": intentos})
        EVIDENCIA.Registrar("errores", "limpieza_sp_restringido", limpieza)
        assert all(s["estado"] == ESTADO_OK for s in limpieza.values()), "No se revocaron los privilegios temporales del SP."

    def TestConflictosEntreFiltrosYEntreMascaras(self, Entorno, Sql, EtiquetaDisponible):
        tabla = _Objeto(Entorno, "tabla_delta")
        if tabla is None:
            EVIDENCIA.Registrar("conflictos", "resultado", NoEvaluada("No existe la tabla delta"))
            pytest.skip("Sin tabla delta.")
        esquema = Entorno["esquema"]
        politicas = Entorno["politicas"]
        conflictos = {}
        clases = [("filtros", "filtro_sin_etiquetas")]
        if EtiquetaDisponible:
            clases.append(("mascaras", "mascara_con_etiquetas"))
        else:
            conflictos["mascaras"] = NoEvaluada(f"No existe el governed tag '{CLAVE_ETIQUETA}' (tarea 1.4)")
        for clave, clase in clases:
            primera = politicas.Nombre(f"conflicto_{clave}_1")
            segunda = politicas.Nombre(f"conflicto_{clave}_2")
            registro = {
                "primera": politicas.Crear(_SentenciaPolitica(primera, "TABLE", tabla, clase, esquema), primera, "TABLE", tabla),
                "segunda": politicas.Crear(_SentenciaPolitica(segunda, "SCHEMA", esquema, clase, esquema), segunda, "SCHEMA", esquema),
            }
            registro["consulta_afectada"], _ = EjecutarSonda(Sql, f"SELECT * FROM {tabla}")
            try:
                columnas, filas = ConsultarConColumnas(Sql, f"SHOW EFFECTIVE POLICIES ON TABLE {tabla}")
                registro["show_effective_policies"] = Sonda(ESTADO_OK, columnas=columnas, filas=filas)
            except ErrorTransporteDatabricks as excepcion:
                registro["show_effective_policies"] = Sonda(ESTADO_FALLO, error=TextoError(excepcion))
            registro["eliminacion"] = [
                politicas.Eliminar(primera, "TABLE", tabla),
                politicas.Eliminar(segunda, "SCHEMA", esquema),
            ]
            conflictos[clave] = registro
        EVIDENCIA.Registrar("conflictos", "resultado", conflictos)
        assert "filtros" in conflictos
