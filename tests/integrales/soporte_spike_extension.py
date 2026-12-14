"""Soporte común de las sondas integrales del change `spikes-extension-capacidades`.

Infraestructura de pruebas (design.md D2 y D8), compartida por las sondas de
S1, S3 y S4:

- carga de la configuración del spike (ningún valor embebido);
- evidencia por spike, que se fusiona con la existente y se escribe sin
  secretos (se rechaza cualquier valor con forma de token o igual al secreto
  del service principal restringido);
- estadísticos de los tiempos (mediana, percentil 95, proyección);
- esquema desechable con limpieza garantizada y comprobación de residuos;
- registro uniforme de sondas: `ok`, `fallo` (el workspace respondió con un
  error, que es el dato) o `no_evaluado` (no pudo ejecutarse, con su causa).
"""

import json
import os
import re
import statistics
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from adaptador_sql_databricks import ErrorTransporteDatabricks
from spikes.extension_capacidades.configuracion import ConfiguracionSpikeExtension

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
CONFIGURACION = ConfiguracionSpikeExtension.Cargar()
DIRECTORIO_RESULTADOS = RAIZ_PROYECTO / CONFIGURACION.Obtener("directorio_resultados")
PERFIL_FREE = CONFIGURACION.Obtener("perfiles.primario")
PERFIL_AZURE = CONFIGURACION.Obtener("perfiles.azure")
VARIABLE_SECRETO_SP = CONFIGURACION.Obtener("variable_entorno_secreto_sp_restringido")
VARIABLES_SECRETO_SP = tuple(
    datos["variable_entorno_secreto"] for datos in CONFIGURACION.Obtener("sp_restringido_por_perfil").values()
)


def PerfilDelModulo(globales):
    """Perfil de un módulo de sondas: `andresFree`, salvo que su gemelo de Azure lo fuerce.

    Los gemelos `*_andresazuredev.py` cargan el módulo de `andresFree` con
    `PERFIL_FORZADO` ya definido, para ejecutar las mismas sondas en Azure sin
    duplicarlas (tarea 6.3).
    """
    return globales.get("PERFIL_FORZADO", PERFIL_FREE)


def WarehouseDePerfil(perfil):
    """Warehouse autorizado para el perfil; si la configuración no fija uno, el que descubre el proyecto."""
    import fixtures_computo

    return CONFIGURACION.Obtener("warehouse_por_perfil").get(perfil) or fixtures_computo.DescubrirWarehouseId(perfil)


def SpRestringidoDePerfil(perfil):
    """`(client_id, variable_de_entorno_del_secreto)` del service principal restringido del perfil."""
    datos = CONFIGURACION.Obtener("sp_restringido_por_perfil")[perfil]
    return datos["client_id"], datos["variable_entorno_secreto"]


def CargarGemeloAzure(ruta_modulo_free, globales_gemelo):
    """Ejecuta el módulo de `andresFree` con el perfil de Azure y copia sus pruebas y fixtures al gemelo."""
    import importlib.util

    nombre = Path(ruta_modulo_free).stem.replace("andresfree", "andresazuredev_base")
    especificacion = importlib.util.spec_from_file_location(nombre, ruta_modulo_free)
    modulo = importlib.util.module_from_spec(especificacion)
    modulo.PERFIL_FORZADO = PERFIL_AZURE
    especificacion.loader.exec_module(modulo)
    for clave, valor in vars(modulo).items():
        if clave.startswith("Test") or hasattr(valor, "_pytestfixturefunction") or type(valor).__name__ == "FixtureFunctionDefinition":
            globales_gemelo[clave] = valor
    return modulo

ESTADO_OK = "ok"
ESTADO_FALLO = "fallo"
ESTADO_NO_EVALUADO = "no_evaluado"

PATRONES_SECRETO = (re.compile(r"eyJ[\w-]{10,}\.[\w-]{10,}"), re.compile(r"dapi[0-9a-f]{16,}"))
PERCENTIL_95 = 95
LONGITUD_MAXIMA_ERROR = 1500


def Sonda(estado, **detalle):
    """Resultado uniforme de una sonda."""
    return {"estado": estado, **detalle}


def NoEvaluada(causa, **detalle):
    """Sonda que no pudo ejecutarse: nunca cuenta como superada (D2)."""
    return Sonda(ESTADO_NO_EVALUADO, causa=causa, **detalle)


def TextoError(excepcion):
    """Texto del error devuelto por el workspace, acotado y sin la sentencia completa."""
    texto = str(excepcion)
    return texto[:LONGITUD_MAXIMA_ERROR]


def CodigoError(texto):
    """Primer código de error de Databricks con forma `[CODIGO]` o `CODIGO:` del texto."""
    coincidencia = re.search(r"\[([A-Z][A-Z0-9_.]{3,})\]", texto) or re.search(r"\b([A-Z][A-Z_]{5,})\b:", texto)
    return coincidencia.group(1) if coincidencia else None


def EjecutarSonda(sql, sentencia):
    """Ejecuta una sentencia y devuelve `(sonda, filas)`; el error es un dato, no una excepción."""
    try:
        filas = sql.EjecutarYLeer(sentencia)
        return Sonda(ESTADO_OK, sentencia=sentencia, filas=filas), filas
    except ErrorTransporteDatabricks as excepcion:
        texto = TextoError(excepcion)
        return Sonda(ESTADO_FALLO, sentencia=sentencia, error=texto, codigo=CodigoError(texto)), None


class Evidencia:
    """Evidencia JSON de un spike, fusionada por secciones y escrita sin secretos."""

    def __init__(self, nombre_archivo, perfil):
        self.ruta = DIRECTORIO_RESULTADOS / nombre_archivo
        self.perfil = perfil
        self.datos = json.loads(self.ruta.read_text(encoding="utf-8")) if self.ruta.is_file() else {}
        self.datos.setdefault("workspaces", {})
        self.datos["workspaces"].setdefault(perfil, {})

    def Seccion(self, nombre):
        """Sección del workspace actual: cada dato queda bajo el perfil donde se midió (D2)."""
        return self.datos["workspaces"][self.perfil].setdefault(nombre, {})

    def Registrar(self, seccion, clave, valor):
        self.Seccion(seccion)[clave] = valor

    def Escribir(self):
        self.datos["workspaces"][self.perfil]["actualizado"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        # Se relee el archivo y solo se sustituye la sección de este perfil, para no
        # pisar lo que otro módulo (o el gemelo de otro workspace) escribió entretanto.
        if self.ruta.is_file():
            actual = json.loads(self.ruta.read_text(encoding="utf-8"))
            actual.setdefault("workspaces", {})[self.perfil] = self.datos["workspaces"][self.perfil]
            self.datos = {**actual, **{k: v for k, v in self.datos.items() if k != "workspaces"}, "workspaces": actual["workspaces"]}
        texto = json.dumps(self.datos, ensure_ascii=False, indent=2, default=str)
        for patron in PATRONES_SECRETO:
            assert not patron.search(texto), "La evidencia contendría un valor con forma de token."
        for variable in VARIABLES_SECRETO_SP:
            secreto = os.environ.get(variable)
            assert not secreto or secreto not in texto, "La evidencia contendría el secreto de un service principal."
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(texto + "\n", encoding="utf-8")


def Estadisticos(segundos, items_proyeccion):
    """Mediana, percentil 95 y proyección a `items_proyeccion` de una muestra de duraciones."""
    if not segundos:
        return {"muestras": 0}
    ordenados = sorted(segundos)
    if len(ordenados) > 1:
        percentil_95 = statistics.quantiles(ordenados, n=100, method="inclusive")[PERCENTIL_95 - 1]
    else:
        percentil_95 = ordenados[0]
    mediana = statistics.median(ordenados)
    return {
        "muestras": len(ordenados),
        "mediana_s": round(mediana, 3),
        "percentil_95_s": round(percentil_95, 3),
        "minimo_s": round(ordenados[0], 3),
        "maximo_s": round(ordenados[-1], 3),
        "proyeccion_mediana_s": round(mediana * items_proyeccion, 1),
        "proyeccion_percentil_95_s": round(percentil_95 * items_proyeccion, 1),
        "items_proyeccion": items_proyeccion,
    }


def Medir(funcion, *argumentos):
    """`(segundos, resultado)` de una llamada, con reloj monotónico."""
    inicio = time.monotonic()
    resultado = funcion(*argumentos)
    return time.monotonic() - inicio, resultado


class SesionSqlSdk:
    """Sesión SQL con la identidad de un `WorkspaceClient` dado (p. ej., el service principal restringido).

    Expone el mismo `EjecutarYLeer` que el transporte CLI y traduce cualquier
    fallo a `ErrorTransporteDatabricks`, para que las sondas lo registren igual.
    """

    def __init__(self, cliente, warehouse_id):
        from control_accesos.canales.reales.sesion_sql_remota import SesionSqlRemota

        self._sesion = SesionSqlRemota(cliente.statement_execution, warehouse_id)

    def EjecutarYLeer(self, sentencia):
        try:
            return self._sesion.sql(sentencia)
        except Exception as excepcion:  # noqa: BLE001 - se traduce para registrarlo como dato
            detalle = getattr(excepcion, "detalle_workspace", None) or str(excepcion)
            raise ErrorTransporteDatabricks(f"{detalle} | SQL: {sentencia}") from excepcion


def ConsultarConColumnas(sql, sentencia):
    """Ejecuta por la Statement Execution API y devuelve `(columnas, filas)`.

    `SesionSqlDatabricks.EjecutarYLeer` solo entrega las filas; las sondas de
    lectura (tarea 4.3) necesitan además los nombres y tipos de las columnas.
    """
    from adaptador_sql_databricks import (
        ESTADO_EXITO,
        ESTADOS_EN_CURSO,
        MAXIMO_SONDEOS,
        RUTA_API_SENTENCIAS,
        SEGUNDOS_ENTRE_SONDEOS,
        TIEMPO_ESPERA_INICIAL,
        EjecutarComandoCli,
    )

    respuesta = EjecutarComandoCli(
        ["post", RUTA_API_SENTENCIAS],
        sql.perfil,
        {"warehouse_id": sql.warehouse_id, "statement": sentencia, "wait_timeout": TIEMPO_ESPERA_INICIAL},
    )
    sondeos = 0
    while (respuesta.get("status") or {}).get("state") in ESTADOS_EN_CURSO and sondeos < MAXIMO_SONDEOS:
        time.sleep(SEGUNDOS_ENTRE_SONDEOS)
        respuesta = EjecutarComandoCli(["get", f"{RUTA_API_SENTENCIAS}/{respuesta['statement_id']}"], sql.perfil)
        sondeos += 1
    estado = (respuesta.get("status") or {}).get("state")
    if estado != ESTADO_EXITO:
        mensaje = ((respuesta.get("status") or {}).get("error") or {}).get("message")
        raise ErrorTransporteDatabricks(f"(estado: {estado}): {mensaje} | SQL: {sentencia}")
    columnas = [
        {"nombre": columna.get("name"), "tipo": columna.get("type_text")}
        for columna in ((respuesta.get("manifest") or {}).get("schema") or {}).get("columns", [])
    ]
    return columnas, (respuesta.get("result") or {}).get("data_array") or []


def CatalogoDePerfil(perfil):
    return CONFIGURACION.Obtener("catalogo_por_perfil")[perfil]


@contextmanager
def EsquemaDesechable(sql, perfil, evidencia, seccion="estado_residual"):
    """Crea un esquema propio del spike y lo elimina al terminar, falle lo que falle (D8).

    Yields:
        str: nombre calificado `catalogo.esquema`.
    """
    catalogo = CatalogoDePerfil(perfil)
    prefijo = CONFIGURACION.Obtener("objetos_prueba.prefijo_esquema")
    nombre_corto = f"{prefijo}{uuid.uuid4().hex[:8]}"
    nombre = f"{catalogo}.{nombre_corto}"
    sql.EjecutarYLeer(f"CREATE SCHEMA {nombre}")
    try:
        yield nombre
    finally:
        usuario = sql.EjecutarYLeer("SELECT CURRENT_USER()")[0][0]
        try:
            sql.EjecutarYLeer(f"ALTER SCHEMA {nombre} OWNER TO `{usuario}`")
        except ErrorTransporteDatabricks:
            pass
        sql.EjecutarYLeer(f"DROP SCHEMA IF EXISTS {nombre} CASCADE")
        restantes = sql.EjecutarYLeer(
            "SELECT schema_name FROM system.information_schema.schemata "
            f"WHERE catalog_name = '{catalogo}' AND schema_name = '{nombre_corto}'"
        )
        evidencia.Registrar(seccion, nombre_corto, {"esquemas_restantes": restantes})
        assert restantes == [], f"Quedó el esquema del spike: {restantes}"
