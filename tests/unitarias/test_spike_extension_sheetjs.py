"""Sonda S2 con SheetJS CE (change `spikes-extension-capacidades`, tarea 3.4).

Ejecuta `spikes/extension_capacidades/excel/sonda_sheetjs.mjs` (API del
navegador: bytes como ArrayBuffer, sin acceso a disco desde la biblioteca) y
compara lo leído con el contenido que genera `generar_archivos_prueba.py`.
Registra el resultado por archivo y el tiempo de lectura de 500 filas en
`results/spikes-extension-capacidades/s2_excel.json` (sección `sheetjs`).

Se omite si Node o la instalación aprobada de SheetJS (tarea 3.2) no existen.
"""

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from spikes.extension_capacidades.configuracion import ConfiguracionSpikeExtension
from spikes.extension_capacidades.excel.generar_archivos_prueba import FilaFicticia

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
CONFIGURACION = ConfiguracionSpikeExtension.Cargar()
DIRECTORIO_EXCEL = RAIZ_PROYECTO / CONFIGURACION.Obtener("s2.directorio_excel")
RUTA_CONFIGURACION = RAIZ_PROYECTO / "spikes" / "extension_capacidades" / "configuracion_spike.json"
RUTA_EVIDENCIA = RAIZ_PROYECTO / CONFIGURACION.Obtener("directorio_resultados") / "s2_excel.json"
COLUMNAS = list(CONFIGURACION.Obtener("s2.columnas_formato"))
COLUMNA_MOTIVO = CONFIGURACION.Obtener("s2.nombre_columna_motivo")
FILAS_GRANDE = CONFIGURACION.Obtener("s2.filas_archivo_grande")
SEGUNDOS_LIMITE_SONDA = 120

FILA_ESPECIAL = ["grupo_prueba_ñandú", "sql_warehouse", 'Warehouse "ficticio", región; sur', "CAN_USE"]
FILAS_BASE = [FilaFicticia(i) for i in range(1, 9)]
FILAS_CON_ESPECIAL = [*FILAS_BASE, FILA_ESPECIAL]
FILAS_GRANDES = [FilaFicticia(i) for i in range(1, FILAS_GRANDE + 1)]

ESPERADO_POR_ARCHIVO = {
    "formato_completo.xlsx": ("Otorgamientos", FILAS_CON_ESPECIAL),
    "hoja_datos_segunda.xlsx": ("Otorgamientos", FILAS_BASE),
    f"grande_{FILAS_GRANDE}_filas.xlsx": ("Otorgamientos", FILAS_GRANDES),
    f"grande_{FILAS_GRANDE}_filas.csv": (None, FILAS_GRANDES),
    "csv_utf8_bom_coma_crlf.csv": (None, FILAS_CON_ESPECIAL),
    "csv_utf8_sin_bom_coma_lf.csv": (None, FILAS_CON_ESPECIAL),
    "csv_utf8_bom_punto_y_coma_crlf.csv": (None, FILAS_CON_ESPECIAL),
    "csv_utf8_sin_bom_punto_y_coma_crlf.csv": (None, FILAS_CON_ESPECIAL),
    "csv_comillas_siempre_coma_crlf.csv": (None, FILAS_CON_ESPECIAL),
}


def _FilaFormula():
    """La fila 2 de `formato_completo.xlsx` trae el privilegio por fórmula."""
    fila = list(FILAS_BASE[1])
    fila[3] = "SELECT"
    return fila


ESPERADO_POR_ARCHIVO["formato_completo.xlsx"] = (
    "Otorgamientos",
    [FILAS_BASE[0], _FilaFormula(), *FILAS_BASE[2:], FILA_ESPECIAL],
)


@pytest.fixture(scope="module")
def Resultado(tmp_path_factory):
    if shutil.which("node") is None:
        pytest.skip("Node no está instalado.")
    if not (DIRECTORIO_EXCEL / "node_modules" / "xlsx").is_dir():
        pytest.skip("SheetJS no está instalado en la carpeta del spike (tarea 3.2).")
    salida = tmp_path_factory.mktemp("salida_s2")
    proceso = subprocess.run(
        ["node", "sonda_sheetjs.mjs", str(RUTA_CONFIGURACION), str(salida)],
        cwd=DIRECTORIO_EXCEL,
        capture_output=True,
        text=True,
        timeout=SEGUNDOS_LIMITE_SONDA,
        check=True,
    )
    return json.loads(proceso.stdout)


def _Evaluar(nombre, entrada):
    hoja_esperada, filas_esperadas = ESPERADO_POR_ARCHIVO[nombre]
    errores = entrada.get("archivo_errores", {})
    comprobaciones = {
        "sin_error": "error" not in entrada,
        "encabezado": entrada.get("encabezado") == COLUMNAS,
        "filas_identicas": entrada.get("filas") == filas_esperadas,
        "hoja_correcta": hoja_esperada is None or entrada.get("hoja_leida") == hoja_esperada,
        "errores_con_motivo": errores.get("encabezado_releido") == [*COLUMNAS, COLUMNA_MOTIVO],
        "errores_mismas_filas": errores.get("filas_releidas") == len(filas_esperadas),
        "errores_mismo_formato_csv": all(errores.get(k) in (True, None) for k in ("mismo_separador", "mismo_bom", "mismo_salto")),
    }
    return comprobaciones


def TestSheetJsLeeTodosLosArchivosYGeneraErrores(Resultado):
    por_archivo = {}
    for nombre in ESPERADO_POR_ARCHIVO:
        entrada = Resultado["archivos"].get(nombre, {"error": "no leído"})
        comprobaciones = _Evaluar(nombre, entrada)
        por_archivo[nombre] = {
            "estado": "ok" if all(comprobaciones.values()) else "fallo",
            "comprobaciones": comprobaciones,
            "hoja_leida": entrada.get("hoja_leida"),
            "hojas": entrada.get("hojas"),
            "filas_leidas": len(entrada.get("filas", [])),
            "csv": entrada.get("csv"),
            "milisegundos_lectura_mediana": entrada.get("milisegundos_lectura_mediana"),
            "lectura_ingenua_fila_especial": (entrada.get("lectura_ingenua") or {}).get("fila_especial"),
            "error": entrada.get("error"),
        }

    evidencia = json.loads(RUTA_EVIDENCIA.read_text(encoding="utf-8")) if RUTA_EVIDENCIA.exists() else {}
    evidencia["sheetjs"] = {
        "fecha": datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
        "biblioteca": Resultado["biblioteca"],
        "version": Resultado["version"],
        "origen": "https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz (aprobado 2026-12-14, tarea 3.2)",
        "entorno": Resultado["entorno"],
        "archivos_xlsx": "guardados con Excel para Mac por el humano (2026-12-14)",
        "tiempo_lectura_500_filas_ms": {
            "xlsx": por_archivo[f"grande_{FILAS_GRANDE}_filas.xlsx"]["milisegundos_lectura_mediana"],
            "csv": por_archivo[f"grande_{FILAS_GRANDE}_filas.csv"]["milisegundos_lectura_mediana"],
        },
        "por_archivo": por_archivo,
        "segunda_finalista": {"estado": "no_evaluado", "causa": "El humano no autorizó su instalación (2026-12-14)."},
    }
    RUTA_EVIDENCIA.write_text(json.dumps(evidencia, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    fallidos = {n: r["comprobaciones"] for n, r in por_archivo.items() if r["estado"] != "ok"}
    assert not fallidos, fallidos
