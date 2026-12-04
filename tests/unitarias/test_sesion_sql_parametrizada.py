"""Pruebas unitarias de la ejecución SQL parametrizada (change `fronted-mejorado-seleccion`).

Tarea 3.2 (design.md D4): la resolución de nombres consulta
`information_schema` con los nombres pegados como **parámetros con nombre**,
nunca concatenados. Las sesiones SQL del proyecto exponen para ello
`EjecutarParametrizado(sentencia, parametros)`:

- `SesionSqlRemota` (Statement Execution API, credencial OBO): envía cada
  parámetro como `StatementParameterListItem` de tipo STRING;
- `SesionSparkSql` (Spark): usa los argumentos con nombre de `spark.sql`.
"""

from types import SimpleNamespace

import pytest

from control_accesos.canales.reales.canal_sql_datos import SesionSparkSql
from control_accesos.canales.reales.sesion_sql_remota import ErrorEjecucionRemota, SesionSqlRemota

WAREHOUSE_ID = "abcdef1234567890abcdef12"
TOKEN_OBO = "datoken_obo_secreto_123"


class _ApiEjecucionFalsa:
    """Doble de `StatementExecutionAPI` que registra los parámetros recibidos."""

    def __init__(self, filas, estado="SUCCEEDED", mensaje_error=None):
        self._respuesta = SimpleNamespace(
            statement_id="stmt-1",
            status=SimpleNamespace(
                state=estado, error=SimpleNamespace(message=mensaje_error) if mensaje_error else None
            ),
            result=SimpleNamespace(data_array=filas),
        )
        self.peticiones = []

    def execute_statement(self, statement=None, warehouse_id=None, wait_timeout=None, parameters=None, **extra):
        self.peticiones.append({"statement": statement, "warehouse_id": warehouse_id, "parameters": parameters})
        return self._respuesta

    def get_statement(self, statement_id):
        return self._respuesta


def TestSesionRemotaEnviaLosParametrosComoTextoConNombre():
    api = _ApiEjecucionFalsa(filas=[["core", "clientes", "MANAGED"]])
    sesion = SesionSqlRemota(api, WAREHOUSE_ID)

    filas = sesion.EjecutarParametrizado(
        "SELECT table_schema FROM `ventas`.information_schema.tables WHERE lower(table_name) = :nombre_0",
        {"nombre_0": "clientes' OR '1'='1"},
    )

    assert filas == [["core", "clientes", "MANAGED"]]
    (peticion,) = api.peticiones
    assert peticion["warehouse_id"] == WAREHOUSE_ID
    assert "OR '1'" not in peticion["statement"], "El valor nunca se concatena"
    (parametro,) = peticion["parameters"]
    assert (parametro.name, parametro.value, parametro.type) == ("nombre_0", "clientes' OR '1'='1", "STRING")


def TestSesionRemotaSinParametrosEnviaListaVacia():
    api = _ApiEjecucionFalsa(filas=[])
    SesionSqlRemota(api, WAREHOUSE_ID).EjecutarParametrizado("SELECT 1", {})
    assert api.peticiones[0]["parameters"] == []


def TestSesionRemotaRedactaElTokenEnLosErrores():
    api = _ApiEjecucionFalsa(filas=None, estado="FAILED", mensaje_error=f"fallo con {TOKEN_OBO}")
    with pytest.raises(ErrorEjecucionRemota) as error:
        SesionSqlRemota(api, WAREHOUSE_ID, token=TOKEN_OBO).EjecutarParametrizado("SELECT :a", {"a": "x"})
    assert TOKEN_OBO not in str(error.value)


def TestSesionRemotaRechazaParametrosNoTexto():
    """Solo se admiten valores de texto: los nombres pegados siempre son texto."""
    with pytest.raises(ValueError):
        SesionSqlRemota(_ApiEjecucionFalsa(filas=[]), WAREHOUSE_ID).EjecutarParametrizado("SELECT :a", {"a": 1})


def TestSesionSparkUsaArgumentosConNombre():
    llamadas = []

    class _Spark:
        def sql(self, sentencia, args=None):
            llamadas.append((sentencia, args))
            return SimpleNamespace(collect=lambda: [("core", "clientes")])

    filas = SesionSparkSql(_Spark()).EjecutarParametrizado("SELECT :a", {"a": "x"})

    assert llamadas == [("SELECT :a", {"a": "x"})]
    assert filas == [["core", "clientes"]]
