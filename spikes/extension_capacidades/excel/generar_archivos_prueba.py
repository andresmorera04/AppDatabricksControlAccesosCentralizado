"""Genera los archivos de prueba de S2 (change `spikes-extension-capacidades`, tarea 3.3).

Solo biblioteca estándar: un `.xlsx` es un ZIP con XML (Office Open XML), de
modo que se escribe sin instalar nada. Después, `resguardar_desde_excel.applescript`
abre cada `.xlsx` en Microsoft Excel y lo vuelve a guardar, para que la prueba
de lectura (tarea 3.4) use archivos tal como los escribe Excel.

Formato estricto de las filas (design.md D5): `principal,tipo_objeto,objeto,privilegio`.
Todos los datos son ficticios: principals bajo el dominio reservado
`example.com` (RFC 2606) o grupos `grupo_prueba_*`, y objetos bajo un
catálogo inexistente.

Uso:
    python spikes/extension_capacidades/excel/generar_archivos_prueba.py
"""

import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

DIRECTORIO_EXCEL = Path(__file__).resolve().parent
sys.path.insert(0, str(DIRECTORIO_EXCEL.parents[2]))

from spikes.extension_capacidades.configuracion import ConfiguracionSpikeExtension  # noqa: E402

DIRECTORIO_ARCHIVOS = DIRECTORIO_EXCEL / "archivos_prueba"

# Datos ficticios (no son configuración: son el contenido de los archivos).
DOMINIO_FICTICIO = "example.com"
CATALOGO_FICTICIO = "catalogo_ficticio"
TIPOS_Y_PRIVILEGIOS = (
    ("tabla_delta", "SELECT"),
    ("esquema", "USE SCHEMA"),
    ("catalogo", "USE CATALOG"),
    ("volumen", "READ VOLUME"),
    ("sql_warehouse", "CAN_USE"),
)

BOM_UTF8 = "﻿"
SALTO_CRLF = "\r\n"
SALTO_LF = "\n"


def FilaFicticia(indice):
    """Fila `[principal, tipo_objeto, objeto, privilegio]` número `indice`."""
    tipo, privilegio = TIPOS_Y_PRIVILEGIOS[indice % len(TIPOS_Y_PRIVILEGIOS)]
    principal = f"usuario.prueba{indice:03d}@{DOMINIO_FICTICIO}" if indice % 3 else f"grupo_prueba_{indice:03d}"
    objetos = {
        "tabla_delta": f"{CATALOGO_FICTICIO}.esquema_ficticio.tabla_{indice:03d}",
        "esquema": f"{CATALOGO_FICTICIO}.esquema_{indice:03d}",
        "catalogo": f"{CATALOGO_FICTICIO}_{indice:03d}",
        "volumen": f"{CATALOGO_FICTICIO}.esquema_ficticio.volumen_{indice:03d}",
        "sql_warehouse": f"Warehouse ficticio {indice:03d}",
    }
    return [principal, tipo, objetos[tipo], privilegio]


# --------------------------------------------------------------------- xlsx


def _Columna(numero):
    """Letra de columna de Excel para un número 0-based (0 → A)."""
    letras = ""
    numero += 1
    while numero:
        numero, resto = divmod(numero - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _Celda(referencia, valor, estilo=0):
    """Celda XML: texto en línea, número o fórmula `("=", formula, valor_cacheado)`."""
    atributo_estilo = f' s="{estilo}"' if estilo else ""
    if isinstance(valor, tuple):
        _, formula, cacheado = valor
        return f'<c r="{referencia}" t="str"{atributo_estilo}><f>{escape(formula)}</f><v>{escape(cacheado)}</v></c>'
    if isinstance(valor, (int, float)):
        return f'<c r="{referencia}"{atributo_estilo}><v>{valor}</v></c>'
    return f'<c r="{referencia}" t="inlineStr"{atributo_estilo}><is><t xml:space="preserve">{escape(valor)}</t></is></c>'


def _Hoja(filas):
    """XML de una hoja. `filas`: lista de `(numero_fila, [(valor, estilo), ...])`."""
    cuerpo = []
    for numero, celdas in filas:
        xml_celdas = "".join(
            _Celda(f"{_Columna(indice)}{numero}", valor, estilo)
            for indice, (valor, estilo) in enumerate(celdas)
            if valor is not None
        )
        cuerpo.append(f'<row r="{numero}">{xml_celdas}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(cuerpo)}</sheetData></worksheet>'
    )


# Estilos: 0 normal, 1 encabezado en negrita con relleno, 2 cursiva roja.
ESTILOS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font>'
    '<font><i/><sz val="11"/><color rgb="FFC00000"/><name val="Calibri"/></font></fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFDDEBF7"/></patternFill></fill></fills>'
    '<borders count="1"><border/></borders>'
    '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
    '<cellXfs count="3"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/>'
    '<xf fontId="2" applyFont="1"/></cellXfs>'
    "</styleSheet>"
)


def EscribirXlsx(ruta, hojas):
    """Escribe un `.xlsx` mínimo válido. `hojas`: lista de `(nombre, xml_hoja)`."""
    tipos = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(hojas) + 1)
    )
    relaciones = "".join(
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(hojas) + 1)
    )
    libro_hojas = "".join(
        f'<sheet name="{escape(nombre)}" sheetId="{i}" r:id="rId{i}"/>' for i, (nombre, _) in enumerate(hojas, 1)
    )
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as archivo:
        archivo.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            f"{tipos}</Types>",
        )
        archivo.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        )
        archivo.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{libro_hojas}</sheets></workbook>",
        )
        archivo.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{relaciones}<Relationship Id="rId{len(hojas) + 1}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>",
        )
        archivo.writestr("xl/styles.xml", ESTILOS_XML)
        for i, (_, xml_hoja) in enumerate(hojas, 1):
            archivo.writestr(f"xl/worksheets/sheet{i}.xml", xml_hoja)


def HojaDatos(columnas, filas, estilizar=False):
    """Hoja con encabezado y filas; con `estilizar`, mezcla formato, fórmula y filas vacías."""
    encabezado = (1, [(nombre, 1 if estilizar else 0) for nombre in columnas])
    contenido = [encabezado]
    numero = 2
    for indice, fila in enumerate(filas):
        celdas = [(valor, 0) for valor in fila]
        if estilizar and indice == 1:
            # Privilegio calculado por fórmula: el lector debe leer el valor, no la fórmula.
            celdas[3] = (("=", 'CONCATENATE("SEL","ECT")', "SELECT"), 0)
        if estilizar and indice == 2:
            celdas = [(valor, 2) for valor in fila]
        contenido.append((numero, celdas))
        numero += 1
        if estilizar and indice in (2, 4):
            numero += 1  # fila vacía intermedia
    return _Hoja(contenido)


# ---------------------------------------------------------------------- csv


def _CampoCsv(valor, separador):
    """Entrecomilla si el valor contiene separador, comillas o saltos."""
    if any(caracter in valor for caracter in (separador, '"', "\n", "\r")):
        return '"' + valor.replace('"', '""') + '"'
    return valor


def EscribirCsv(ruta, columnas, filas, separador, salto, con_bom, comillas_siempre=False):
    lineas = []
    for fila in [columnas, *filas]:
        if comillas_siempre:
            lineas.append(separador.join('"' + v.replace('"', '""') + '"' for v in fila))
        else:
            lineas.append(separador.join(_CampoCsv(v, separador) for v in fila))
    texto = (BOM_UTF8 if con_bom else "") + salto.join(lineas) + salto
    ruta.write_bytes(texto.encode("utf-8"))


def Generar():
    configuracion = ConfiguracionSpikeExtension.Cargar()
    columnas = list(configuracion.Obtener("s2.columnas_formato"))
    filas_grande = configuracion.Obtener("s2.filas_archivo_grande")
    DIRECTORIO_ARCHIVOS.mkdir(parents=True, exist_ok=True)

    filas = [FilaFicticia(i) for i in range(1, 9)]
    # Fila con caracteres que obligan a entrecomillar: acentos, separadores y comillas.
    filas_especiales = [*filas, ["grupo_prueba_ñandú", "sql_warehouse", 'Warehouse "ficticio", región; sur', "CAN_USE"]]

    notas = _Hoja([(1, [("Hoja de notas: no contiene filas de importación.", 0)]), (3, [("Texto libre", 0), (42, 0)])])
    EscribirXlsx(
        DIRECTORIO_ARCHIVOS / "formato_completo.xlsx",
        [("Otorgamientos", HojaDatos(columnas, filas_especiales, estilizar=True)), ("Notas", notas)],
    )
    EscribirXlsx(
        DIRECTORIO_ARCHIVOS / "hoja_datos_segunda.xlsx",
        [("Instrucciones", notas), ("Otorgamientos", HojaDatos(columnas, filas))],
    )
    EscribirXlsx(
        DIRECTORIO_ARCHIVOS / f"grande_{filas_grande}_filas.xlsx",
        [("Otorgamientos", HojaDatos(columnas, [FilaFicticia(i) for i in range(1, filas_grande + 1)]))],
    )

    variantes_csv = {
        "csv_utf8_bom_coma_crlf.csv": (",", SALTO_CRLF, True, False),
        "csv_utf8_sin_bom_coma_lf.csv": (",", SALTO_LF, False, False),
        "csv_utf8_bom_punto_y_coma_crlf.csv": (";", SALTO_CRLF, True, False),
        "csv_utf8_sin_bom_punto_y_coma_crlf.csv": (";", SALTO_CRLF, False, False),
        "csv_comillas_siempre_coma_crlf.csv": (",", SALTO_CRLF, False, True),
    }
    for nombre, (separador, salto, con_bom, comillas) in variantes_csv.items():
        EscribirCsv(DIRECTORIO_ARCHIVOS / nombre, columnas, filas_especiales, separador, salto, con_bom, comillas)
    EscribirCsv(
        DIRECTORIO_ARCHIVOS / f"grande_{filas_grande}_filas.csv",
        columnas,
        [FilaFicticia(i) for i in range(1, filas_grande + 1)],
        ",",
        SALTO_CRLF,
        True,
    )
    return sorted(p.name for p in DIRECTORIO_ARCHIVOS.iterdir())


if __name__ == "__main__":
    for nombre in Generar():
        print(nombre)
