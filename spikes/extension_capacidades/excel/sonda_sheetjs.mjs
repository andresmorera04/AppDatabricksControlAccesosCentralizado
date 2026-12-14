// Sonda S2 (tarea 3.4): lectura de los archivos de prueba y generación del
// archivo de errores con SheetJS CE, usando solo la API que existe en el
// navegador: los bytes llegan como ArrayBuffer (como `File.arrayBuffer()`) y
// el archivo de errores sale como bytes (como un `Blob` descargable). El disco
// solo se usa para leer las entradas y guardar las salidas de la sonda.
//
// Uso: node sonda_sheetjs.mjs <configuracion_spike.json> <directorio_salida>
// Imprime en stdout un JSON con el resultado por archivo.

import { readFileSync, readdirSync, writeFileSync, mkdirSync } from "node:fs";
import { join, extname } from "node:path";
import * as XLSX from "xlsx";

const DIRECTORIO_ARCHIVOS = new URL("./archivos_prueba/", import.meta.url).pathname;
const EXTENSION_XLSX = ".xlsx";
const EXTENSION_CSV = ".csv";
const BOM_UTF8 = "﻿";
const SALTO_CRLF = "\r\n";
const REPETICIONES_TIEMPO = 5;
const SEPARADORES_CANDIDATOS = [",", ";"];

const [, , RUTA_CONFIGURACION, DIRECTORIO_SALIDA] = process.argv;
if (!RUTA_CONFIGURACION || !DIRECTORIO_SALIDA) {
  console.error("Uso: node sonda_sheetjs.mjs <configuracion_spike.json> <directorio_salida>");
  process.exit(2);
}
const CONFIGURACION = JSON.parse(readFileSync(RUTA_CONFIGURACION, "utf-8"));
const COLUMNAS_FORMATO = CONFIGURACION.s2.columnas_formato;
const COLUMNA_MOTIVO = CONFIGURACION.s2.nombre_columna_motivo;

function ComoArrayBuffer(ruta) {
  const datos = readFileSync(ruta);
  return datos.buffer.slice(datos.byteOffset, datos.byteOffset + datos.byteLength);
}

function Filas(hoja) {
  return XLSX.utils.sheet_to_json(hoja, { header: 1, raw: false, defval: "", blankrows: false });
}

function EsEncabezado(fila) {
  return fila.length >= COLUMNAS_FORMATO.length && COLUMNAS_FORMATO.every((c, i) => String(fila[i]).trim() === c);
}

// Estrategia del navegador para CSV: decodificar como UTF-8 (TextDecoder quita
// el BOM) y detectar el separador en el encabezado.
function LeerCsvComoTexto(buffer) {
  const conBom = new Uint8Array(buffer.slice(0, 3)).join(",") === "239,187,191";
  const texto = new TextDecoder("utf-8").decode(buffer);
  const primeraLinea = texto.split(/\r?\n/, 1)[0];
  const separador = SEPARADORES_CANDIDATOS.find((s) => EsEncabezado(primeraLinea.split(s))) ?? ",";
  const salto = texto.includes("\r\n") ? "crlf" : "lf";
  const libro = XLSX.read(texto, { type: "string", FS: separador, raw: true });
  return { libro, separador, conBom, salto };
}

function Leer(ruta) {
  const buffer = ComoArrayBuffer(ruta);
  const esCsv = extname(ruta) === EXTENSION_CSV;
  const inicio = performance.now();
  let libro;
  let detalleCsv = null;
  if (esCsv) {
    detalleCsv = LeerCsvComoTexto(buffer);
    libro = detalleCsv.libro;
  } else {
    libro = XLSX.read(buffer, { type: "array", cellFormula: false });
  }
  // Regla candidata: se lee la primera hoja cuyo encabezado es el del formato.
  const hojaConFormato = libro.SheetNames.find((n) => EsEncabezado(Filas(libro.Sheets[n])[0] ?? []));
  const filas = hojaConFormato ? Filas(libro.Sheets[hojaConFormato]) : [];
  const milisegundos = performance.now() - inicio;
  return { buffer, libro, filas, hojaConFormato, detalleCsv, milisegundos };
}

// Variante ingenua (sin decodificar ni detectar separador), para registrar qué
// pasa si se lee el CSV como cualquier otro archivo.
function LeerCsvIngenuo(buffer) {
  const libro = XLSX.read(buffer, { type: "array" });
  const filas = Filas(libro.Sheets[libro.SheetNames[0]]);
  return { encabezado: filas[0] ?? [], fila_especial: filas.at(-1) ?? [] };
}

function GenerarArchivoErrores(nombre, lectura) {
  const [encabezado, ...datos] = lectura.filas;
  const conMotivo = [
    [...encabezado, COLUMNA_MOTIVO],
    ...datos.map((fila, i) => [...fila, i % 2 ? "" : `Motivo de prueba ${i + 1}: privilegio no válido`]),
  ];
  const hoja = XLSX.utils.aoa_to_sheet(conMotivo);
  let bytes;
  if (extname(nombre) === EXTENSION_XLSX) {
    const libro = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(libro, hoja, lectura.hojaConFormato);
    bytes = XLSX.write(libro, { type: "array", bookType: "xlsx" });
  } else {
    const { separador, conBom, salto } = lectura.detalleCsv;
    const csv = XLSX.utils.sheet_to_csv(hoja, { FS: separador, RS: salto === "crlf" ? SALTO_CRLF : "\n", blankrows: false });
    bytes = new TextEncoder().encode((conBom ? BOM_UTF8 : "") + csv + (salto === "crlf" ? SALTO_CRLF : "\n"));
  }
  mkdirSync(DIRECTORIO_SALIDA, { recursive: true });
  const ruta = join(DIRECTORIO_SALIDA, `errores_${nombre}`);
  writeFileSync(ruta, Buffer.from(bytes));
  const relectura = Leer(ruta);
  return {
    archivo: `errores_${nombre}`,
    bytes: bytes.byteLength ?? bytes.length,
    encabezado_releido: relectura.filas[0] ?? [],
    filas_releidas: Math.max(relectura.filas.length - 1, 0),
    mismo_separador: relectura.detalleCsv ? relectura.detalleCsv.separador === lectura.detalleCsv.separador : null,
    mismo_bom: relectura.detalleCsv ? relectura.detalleCsv.conBom === lectura.detalleCsv.conBom : null,
    mismo_salto: relectura.detalleCsv ? relectura.detalleCsv.salto === lectura.detalleCsv.salto : null,
  };
}

const resultado = { biblioteca: "SheetJS CE", version: XLSX.version, entorno: `node ${process.version} (API del navegador)`, archivos: {} };
for (const nombre of readdirSync(DIRECTORIO_ARCHIVOS).sort()) {
  const ruta = join(DIRECTORIO_ARCHIVOS, nombre);
  try {
    const lectura = Leer(ruta);
    const tiempos = [];
    for (let i = 0; i < REPETICIONES_TIEMPO; i++) tiempos.push(Leer(ruta).milisegundos);
    tiempos.sort((a, b) => a - b);
    const entrada = {
      hojas: lectura.libro.SheetNames,
      hoja_leida: lectura.hojaConFormato ?? null,
      encabezado: lectura.filas[0] ?? [],
      filas: lectura.filas.slice(1),
      milisegundos_lectura_mediana: Number(tiempos[Math.floor(tiempos.length / 2)].toFixed(2)),
      csv: lectura.detalleCsv
        ? { separador: lectura.detalleCsv.separador, con_bom: lectura.detalleCsv.conBom, salto: lectura.detalleCsv.salto }
        : null,
      archivo_errores: GenerarArchivoErrores(nombre, lectura),
    };
    if (lectura.detalleCsv) entrada.lectura_ingenua = LeerCsvIngenuo(lectura.buffer);
    resultado.archivos[nombre] = entrada;
  } catch (error) {
    resultado.archivos[nombre] = { error: String(error?.message ?? error) };
  }
}
process.stdout.write(JSON.stringify(resultado));
