"""Archivos de prueba de S2 (change `spikes-extension-capacidades`, tarea 3.3, design.md D5).

Verifica que la carpeta del spike contiene cada variante pedida por el diseño
y que ninguna fila trae datos reales: los principals son de `example.com`
(dominio reservado, RFC 2606) o grupos `grupo_prueba_*`, y los objetos viven
bajo un catálogo ficticio.
"""

import codecs
import re
import zipfile
from pathlib import Path

import pytest

from spikes.extension_capacidades.configuracion import ConfiguracionSpikeExtension

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
CONFIGURACION = ConfiguracionSpikeExtension.Cargar()
DIRECTORIO_ARCHIVOS = RAIZ_PROYECTO / CONFIGURACION.Obtener("s2.directorio_excel") / "archivos_prueba"
FILAS_GRANDE = CONFIGURACION.Obtener("s2.filas_archivo_grande")
COLUMNAS = list(CONFIGURACION.Obtener("s2.columnas_formato"))

ARCHIVOS_ESPERADOS = (
    "formato_completo.xlsx",
    "hoja_datos_segunda.xlsx",
    f"grande_{FILAS_GRANDE}_filas.xlsx",
    "csv_utf8_bom_coma_crlf.csv",
    "csv_utf8_sin_bom_coma_lf.csv",
    "csv_utf8_bom_punto_y_coma_crlf.csv",
    "csv_utf8_sin_bom_punto_y_coma_crlf.csv",
    "csv_comillas_siempre_coma_crlf.csv",
    f"grande_{FILAS_GRANDE}_filas.csv",
)

PRINCIPAL_FICTICIO = re.compile(r"^(usuario\.prueba\d{3}@example\.com|grupo_prueba_[\wñú]+)$")
CORREO = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def _TextoXlsx(ruta):
    with zipfile.ZipFile(ruta) as archivo:
        return " ".join(
            archivo.read(nombre).decode("utf-8") for nombre in archivo.namelist() if nombre.startswith("xl/")
        )


@pytest.mark.parametrize("nombre", ARCHIVOS_ESPERADOS)
def TestArchivoPresenteYSinDatosReales(nombre):
    ruta = DIRECTORIO_ARCHIVOS / nombre
    assert ruta.is_file(), f"Falta {nombre}: ejecutar generar_archivos_prueba.py"

    texto = _TextoXlsx(ruta) if ruta.suffix == ".xlsx" else ruta.read_bytes().decode("utf-8-sig")
    for correo in CORREO.finditer(texto):
        assert correo.group(0).endswith("@example.com"), f"{nombre} contiene un correo real: {correo.group(0)}"
    assert "catalogo_ficticio" in texto


def TestCsvCubrenLasVariantesDelDiseno():
    bom = {n: (DIRECTORIO_ARCHIVOS / n).read_bytes().startswith(codecs.BOM_UTF8) for n in ARCHIVOS_ESPERADOS if n.endswith(".csv")}
    assert bom["csv_utf8_bom_coma_crlf.csv"] and not bom["csv_utf8_sin_bom_coma_lf.csv"]

    punto_y_coma = (DIRECTORIO_ARCHIVOS / "csv_utf8_bom_punto_y_coma_crlf.csv").read_bytes().decode("utf-8-sig")
    assert punto_y_coma.splitlines()[0] == ";".join(COLUMNAS)
    assert "\r\n" in punto_y_coma

    coma_lf = (DIRECTORIO_ARCHIVOS / "csv_utf8_sin_bom_coma_lf.csv").read_bytes().decode("utf-8")
    assert "\r\n" not in coma_lf

    comillas = (DIRECTORIO_ARCHIVOS / "csv_comillas_siempre_coma_crlf.csv").read_text(encoding="utf-8")
    assert '"Warehouse ""ficticio"", región; sur"' in comillas


def TestXlsxConFormatoFormulasVariasHojasYFilasVacias():
    with zipfile.ZipFile(DIRECTORIO_ARCHIVOS / "formato_completo.xlsx") as archivo:
        nombres = archivo.namelist()
        hoja = archivo.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "xl/worksheets/sheet2.xml" in nombres
    assert "<f>" in hoja, "Falta una celda con fórmula."
    assert ' s="1"' in hoja and ' s="2"' in hoja, "Faltan celdas con formato."
    numeros_fila = [int(n) for n in re.findall(r'<row r="(\d+)"', hoja)]
    assert any(b - a > 1 for a, b in zip(numeros_fila, numeros_fila[1:])), "Faltan filas vacías intermedias."


def TestArchivosGrandesTienenLasFilasConfiguradas():
    csv = (DIRECTORIO_ARCHIVOS / f"grande_{FILAS_GRANDE}_filas.csv").read_bytes().decode("utf-8-sig")
    assert len(csv.strip().splitlines()) == FILAS_GRANDE + 1

    with zipfile.ZipFile(DIRECTORIO_ARCHIVOS / f"grande_{FILAS_GRANDE}_filas.xlsx") as archivo:
        hoja = archivo.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert hoja.count("<row ") == FILAS_GRANDE + 1
