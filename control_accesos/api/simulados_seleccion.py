"""Workspace simulado para la selección por nombres (change `fronted-mejorado-seleccion`, tarea 5.6).

Design.md, «Modo simulado»: el servidor local de canales simulados necesita
contraparte de las operaciones nuevas para que las pruebas de navegador
recorran la interfaz sin red. En lugar de respuestas fijas, aquí se simulan
los **clientes del workspace** (SCIM, Unity Catalog, SQL y plano de control)
y se usan los resolutores y buscadores reales sobre ellos, de modo que el
modo simulado ejercita la misma lógica que la App desplegada.

Casos de demostración:

- el listado mixto de principals está truncado: `dario.paz@empresa.com` no
  figura en él, pero la resolución y la búsqueda remota lo encuentran;
- «Robot ETL» es el nombre para mostrar de dos service principals (ambiguo);
- el catálogo `inestable` falla al consultarlo (no verificable).
"""

import re
from types import SimpleNamespace

from control_accesos.canales.reales.descubrimiento_control import ObjetoControlDescubierto
from control_accesos.dominio.enumeraciones import TipoObjeto

# Principals del workspace simulado: (correo, nombre) / nombre / (Client Id, nombre).
USUARIOS_SIMULADOS = (
    ("ana.mora@empresa.com", "Ana Mora"),
    ("beto.solis@empresa.com", "Beto Solís"),
    ("carla.vega@empresa.com", "Carla Vega"),
    ("dario.paz@empresa.com", "Darío Paz"),
)
GRUPOS_SIMULADOS = ("analistas", "ingenieria-datos", "auditoria")
SERVICE_PRINCIPALS_SIMULADOS = (
    ("11111111-2222-3333-4444-555555555555", "SP-Databricks-Jobs"),
    ("22222222-3333-4444-5555-666666666666", "Robot ETL"),
    ("33333333-4444-5555-6666-777777777777", "Robot ETL"),
)
# Usuarios que el listado (truncado) ofrece; el resto solo se halla por nombre.
USUARIOS_EN_LISTADO = 3

# Catálogo cuyas consultas fallan (resultado «no verificable»).
CATALOGO_INESTABLE = "inestable"
MENSAJE_FALLO_SIMULADO = "TEMPORARILY_UNAVAILABLE: el warehouse simulado no respondió"

# table_type de Unity Catalog por tipo tabular del dominio.
TABLE_TYPE_POR_TIPO = {
    TipoObjeto.TABLA_DELTA: "MANAGED",
    TipoObjeto.STREAMING_TABLE: "STREAMING_TABLE",
    TipoObjeto.VISTA_MATERIALIZADA: "MATERIALIZED_VIEW",
    TipoObjeto.VISTA_SQL: "VIEW",
}

_PATRON_CLAUSULA_SCIM = re.compile(r'(\w+)\s+(eq|co)\s+"((?:[^"\\]|\\.)*)"')
_ATRIBUTO_SDK = {"userName": "user_name", "displayName": "display_name", "applicationId": "application_id"}
_PATRON_FROM = re.compile(r"FROM\s+`((?:[^`]|``)+)`\.information_schema\.(\w+)", re.IGNORECASE)


class _ServicioScimSimulado:
    """Servicio SCIM con filtros `eq` y `co` unidos por `or`."""

    def __init__(self, registros):
        self._registros = tuple(registros)

    def list(self, filter=None, **_):
        if not filter:
            return iter(self._registros)
        clausulas = [
            (_ATRIBUTO_SDK[atributo], operador, re.sub(r"\\(.)", r"\1", valor).casefold())
            for atributo, operador, valor in _PATRON_CLAUSULA_SCIM.findall(filter)
        ]
        return iter([r for r in self._registros if any(_Cumple(r, c) for c in clausulas)])


def _Cumple(registro, clausula):
    atributo, operador, valor = clausula
    actual = str(getattr(registro, atributo, "") or "").casefold()
    return actual == valor if operador == "eq" else valor in actual


class ClienteScimSimulado:
    """Cliente SCIM de la App sobre los principals simulados."""

    def __init__(self):
        self.users = _ServicioScimSimulado(
            SimpleNamespace(user_name=correo, display_name=nombre) for correo, nombre in USUARIOS_SIMULADOS
        )
        self.groups = _ServicioScimSimulado(SimpleNamespace(display_name=nombre) for nombre in GRUPOS_SIMULADOS)
        self.service_principals = _ServicioScimSimulado(
            SimpleNamespace(application_id=client_id, display_name=nombre)
            for client_id, nombre in SERVICE_PRINCIPALS_SIMULADOS
        )


class _ListaSimulada:
    def __init__(self, registros, filtro=None):
        self._registros, self._filtro = tuple(registros), filtro

    def list(self, **filtros):
        return iter([r for r in self._registros if self._filtro is None or self._filtro(r, filtros)])


class WorkspaceSimulado:
    """Unity Catalog, SQL y plano de control simulados a partir del descubrimiento simulado.

    Attributes:
        descubrimiento (DescubrimientoSimulado): fuente de los datos de demostración.
    """

    def __init__(self, descubrimiento):
        self._descubrimiento = descubrimiento
        catalogos = [o.identificador for o in descubrimiento.DescubrirCatalogos()] + [CATALOGO_INESTABLE]
        self.esquemas = {
            (catalogo, o.identificador.split(".")[1])
            for catalogo in catalogos
            for o in descubrimiento.DescubrirEsquemas(catalogo)
        }
        self.tablas = {}
        self.volumenes = set()
        modelos = []
        for catalogo, esquema in self.esquemas:
            for objeto in descubrimiento.DescubrirTablas(catalogo, esquema):
                self.tablas[tuple(objeto.identificador.split("."))] = TABLE_TYPE_POR_TIPO[objeto.tipo]
            self.volumenes.update(tuple(o.identificador.split(".")) for o in descubrimiento.DescubrirVolumenes(catalogo, esquema))
            modelos.extend(tuple(o.identificador.split(".")) for o in descubrimiento.DescubrirModelosMl(catalogo, esquema))
        self.cliente_obo = SimpleNamespace(
            catalogs=_ListaSimulada(SimpleNamespace(name=nombre) for nombre in catalogos),
            registered_models=_ListaSimulada(
                (SimpleNamespace(catalog_name=c, schema_name=e, name=n) for c, e, n in modelos),
                filtro=lambda r, f: r.catalog_name == f.get("catalog_name") and r.schema_name == f.get("schema_name"),
            ),
            connections=_ListaSimulada(SimpleNamespace(name=o.identificador) for o in descubrimiento.DescubrirConexiones()),
        )

    # ------------------------------------------------------------------ #
    # Sesión SQL OBO simulada.
    # ------------------------------------------------------------------ #

    def sql(self, sentencia):
        if sentencia.strip().upper().startswith("SHOW EXTERNAL LOCATIONS"):
            return [[o.identificador, "abfss://simulado"] for o in self._descubrimiento.DescubrirExternalLocations()]
        raise RuntimeError(f"Sentencia no simulada: {sentencia}")

    def EjecutarParametrizado(self, sentencia, parametros):
        coincidencia = _PATRON_FROM.search(sentencia)
        if coincidencia is None:
            raise RuntimeError("Consulta no simulada.")
        catalogo = coincidencia.group(1).replace("``", "`")
        vista = coincidencia.group(2).lower()
        if catalogo == CATALOGO_INESTABLE:
            raise RuntimeError(MENSAJE_FALLO_SIMULADO)
        if vista == "tables":
            filas = [[e, t, tipo] for (c, e, t), tipo in self.tablas.items() if c == catalogo]
            return self._Filtrar(filas, parametros, columna_esquema=0, columna_nombre=1)
        if vista == "volumes":
            filas = [[e, v] for c, e, v in self.volumenes if c == catalogo]
            return self._Filtrar(filas, parametros, columna_esquema=0, columna_nombre=1)
        if vista == "schemata":
            filas = [[e] for c, e in self.esquemas if c == catalogo]
            return self._Filtrar(filas, parametros, columna_esquema=None, columna_nombre=0)
        raise RuntimeError(f"Vista no simulada: {vista}")

    @staticmethod
    def _Filtrar(filas, parametros, columna_esquema, columna_nombre):
        """Aplica el filtro por igualdad (`esquema_i`/`nombre_i`) o por `LIKE` (`patron`)."""
        if "patron" in parametros:
            buscado = (
                parametros["patron"].strip("%").replace("!%", "%").replace("!_", "_").replace("!!", "!")
            )
            esquema = parametros.get("esquema")
            return sorted(
                (
                    fila
                    for fila in filas
                    if buscado in fila[columna_nombre].casefold()
                    and (esquema is None or columna_esquema is None or fila[columna_esquema].casefold() == esquema)
                ),
                key=lambda fila: fila[columna_nombre],
            )
        if columna_esquema is None:
            valores = set(parametros.values())
            return [fila for fila in filas if fila[columna_nombre].casefold() in valores]
        pares = {
            (parametros[f"esquema_{i}"], parametros[f"nombre_{i}"]) for i in range(len(parametros) // 2)
        }
        return [
            fila for fila in filas if (fila[columna_esquema].casefold(), fila[columna_nombre].casefold()) in pares
        ]

    # ------------------------------------------------------------------ #
    # Descubridor del plano de control simulado (sin tope).
    # ------------------------------------------------------------------ #

    def _Control(self, objetos):
        return tuple(
            ObjetoControlDescubierto(o.tipo, o.identificador, self._descubrimiento.EtiquetaDe(o)) for o in objetos
        )

    def ListarClusters(self):
        return self._Control(self._descubrimiento.DescubrirClusters())

    def ListarServerless(self):
        return self._Control(self._descubrimiento.DescubrirServerless())

    def ListarWarehouses(self):
        return self._Control(self._descubrimiento.DescubrirWarehouses())

    def ListarApps(self):
        return self._Control(self._descubrimiento.DescubrirApps())

    def ListarUsoTokens(self):
        return self._Control(self._descubrimiento.DescubrirUsoTokens())
