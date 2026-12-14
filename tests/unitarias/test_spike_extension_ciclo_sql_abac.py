"""Ciclo ABAC solo con SQL (change `spikes-extension-capacidades`, decisión del 2026-12-14).

Pruebas de las piezas puras de `spikes/arquitectura/ciclo_sql_abac.py`: lectura
de `DESCRIBE POLICY` (filas reales observadas en `andresFree`), reconstrucción
de la sentencia, códigos de error y evaluación del ciclo con un ejecutor
simulado.
"""

import importlib.util
from pathlib import Path

RUTA_MODULO = Path(__file__).resolve().parents[2] / "spikes" / "arquitectura" / "ciclo_sql_abac.py"
_ESPECIFICACION = importlib.util.spec_from_file_location("ciclo_sql_abac", RUTA_MODULO)
ciclo = importlib.util.module_from_spec(_ESPECIFICACION)
_ESPECIFICACION.loader.exec_module(ciclo)

# Salida real de DESCRIBE POLICY (andresFree, 2026-12-14), con sus espacios iniciales.
DESCRIBE_FILTRO = [
    ["Name", "politica_x"],
    ["On Securable Type", "TABLE"],
    ["On Securable", "control.esq.tabla"],
    ["Comment", "spike"],
    ["To Principals", "account users"],
    ["For Securable Type", "TABLE"],
    ["Match Columns", "has_tag_value('clave', 'valor') AS c"],
    ["Policy Type", "ROW_FILTER"],
    ["  Function Name", "control.esq.funcion_filtro"],
    ["  Using Columns", "c"],
    ["Created By", "persona@example.com"],
    ["Created At", "2026-12-14 AD at 15:01:11 UTC"],
    ["Updated By", "persona@example.com"],
    ["Updated At", "2026-12-14 AD at 15:01:11 UTC"],
    ["Governed Tags", "clave:valor"],
]
DESCRIBE_MASCARA = [
    ["Name", "politica_m"],
    ["On Securable Type", "TABLE"],
    ["On Securable", "control.esq.tabla"],
    ["Comment", "spike"],
    ["To Principals", "account users"],
    ["For Securable Type", "TABLE"],
    ["Match Columns", "has_tag_value('clave', 'valor') AS c"],
    ["Policy Type", "COLUMN_MASK"],
    ["  On Column", "c"],
    ["  Function Name", "control.esq.funcion_mascara"],
]


def TestLeerDescribeNormalizaLosEspaciosIniciales():
    propiedades = ciclo.LeerDescribe(DESCRIBE_FILTRO)
    assert propiedades["Function Name"] == "control.esq.funcion_filtro"
    assert propiedades["Using Columns"] == "c"


def TestDefinicionExcluyeLaAuditoria():
    definicion = ciclo.Definicion(ciclo.LeerDescribe(DESCRIBE_FILTRO))
    assert not set(ciclo.PROPIEDADES_DE_AUDITORIA) & set(definicion)
    assert definicion["Governed Tags"] == "clave:valor"


def TestReconstruirFiltro():
    sentencia = ciclo.ReconstruirSentencia(ciclo.LeerDescribe(DESCRIBE_FILTRO))
    assert sentencia == (
        "CREATE OR REPLACE POLICY politica_x ON TABLE control.esq.tabla COMMENT 'spike' "
        "ROW FILTER control.esq.funcion_filtro TO `account users` FOR TABLES "
        "MATCH COLUMNS has_tag_value('clave', 'valor') AS c USING COLUMNS (c)"
    )


def TestReconstruirMascara():
    sentencia = ciclo.ReconstruirSentencia(ciclo.LeerDescribe(DESCRIBE_MASCARA))
    assert sentencia.endswith("COLUMN MASK control.esq.funcion_mascara TO `account users` FOR TABLES "
                              "MATCH COLUMNS has_tag_value('clave', 'valor') AS c ON COLUMN c")


def TestReconstruirConExceptWhenYComentarioConComilla():
    propiedades = dict(
        ciclo.LeerDescribe(DESCRIBE_FILTRO),
        **{"Except Principals": "a, b", "When Condition": "has_tag('k')", "Comment": "de O'Hara"},
    )
    sentencia = ciclo.ReconstruirSentencia(propiedades)
    assert "COMMENT 'de O''Hara'" in sentencia
    assert "TO `account users` EXCEPT `a`, `b` FOR TABLES WHEN has_tag('k') MATCH COLUMNS" in sentencia


def TestCodigoDeError():
    assert ciclo.CodigoDeError("[POLICY_NOT_FOUND] Cannot execute deletePolicy") == "POLICY_NOT_FOUND"
    assert ciclo.CodigoDeError("[RequestId=1 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.POLICY_PRINCIPAL_DOES_NOT_EXIST] x") == (
        "PRINCIPAL_DOES_NOT_EXIST.POLICY_PRINCIPAL_DOES_NOT_EXIST"
    )
    assert ciclo.CodigoDeError("sin código") is None


def TestEvaluarExigeLosFallosEsperados():
    pasos = {
        "crear_filtro": {"estado": "ok"},
        "crear_duplicado": {"estado": "fallo", "codigo": "POLICY_ALREADY_EXISTS"},
        "eliminar_inexistente": {"estado": "ok"},
        "definiciones_governed_tags": {"estado": "fallo"},
    }
    assert set(ciclo.Evaluar(pasos)) == {"eliminar_inexistente"}


def TestCicloCompletoConEjecutorSimulado():
    """Un ejecutor en memoria que se comporta como Databricks recorre el ciclo sin fallos inesperados."""
    politicas = {}

    def Ejecutar(sentencia):
        palabras = sentencia.split()
        if sentencia.startswith("SELECT"):
            return ["c"], []
        if sentencia.startswith(("CREATE POLICY", "CREATE OR REPLACE POLICY")):
            reemplazar = "REPLACE" in palabras[:4]
            nombre = palabras[4] if reemplazar else palabras[2]
            if nombre in politicas and not reemplazar:
                raise RuntimeError(f"[POLICY_ALREADY_EXISTS] {nombre}")
            comentario = sentencia.split("COMMENT '")[1].split("'")[0]
            nivel = palabras[6] if reemplazar else palabras[4]
            excepto = sentencia.split(" EXCEPT ")[1].split(" FOR ")[0].replace("`", "") if " EXCEPT " in sentencia else None
            tipo = "ROW_FILTER" if "ROW FILTER" in sentencia else "COLUMN_MASK"
            funcion = sentencia.split("ROW FILTER " if tipo == "ROW_FILTER" else "COLUMN MASK ")[1].split()[0]
            fila = [
                ["Name", nombre], ["On Securable Type", nivel], ["On Securable", palabras[7] if reemplazar else palabras[5]],
                ["Comment", comentario], ["To Principals", "account users"],
                *([["Except Principals", excepto]] if excepto else []),
                ["For Securable Type", "TABLE"], ["Policy Type", tipo], ["  Function Name", funcion],
            ]
            politicas[nombre] = (nivel, tipo, fila)
            return [], []
        if sentencia.startswith("DESCRIBE POLICY"):
            return ["info_name", "info_value"], politicas[palabras[2]][2]
        if sentencia.startswith("DROP POLICY"):
            if palabras[2] not in politicas:
                raise RuntimeError(f"[POLICY_NOT_FOUND] {palabras[2]}")
            politicas.pop(palabras[2])
            return [], []
        if sentencia.startswith("SHOW EFFECTIVE POLICIES"):
            return ["n"], [[n, t, 0, 0, 0, 0, nivel] for n, (nivel, t, _) in politicas.items()]
        if sentencia.startswith("SHOW POLICIES"):
            return ["n"], [[n, t] for n, (nivel, t, _) in politicas.items() if nivel == "TABLE"]
        raise AssertionError(sentencia)

    pasos = ciclo.EjecutarCiclo(
        Ejecutar,
        {
            "esquema": "control.esq", "tabla": "control.esq.tabla", "funcion_filtro": "control.esq.f",
            "funcion_mascara": "control.esq.m", "principal": "account users", "excepto": "sp",
            "clave_etiqueta": "k", "valor_etiqueta": "v", "prefijo": "p",
        },
    )
    assert ciclo.Evaluar(pasos) == {}
    assert pasos["diferencia_detectada"]["detalle"]["cambios"]["Comment"] == ["ciclo sql", "ciclo sql modificada"]
