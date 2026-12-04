/**
 * Separador de nombres escritos o pegados (change fronted-mejorado-seleccion,
 * tarea 6.1, design.md D1 y D2).
 *
 * Convierte el texto en la lista de nombres distintos, en su orden de
 * aparición, con los separadores que sirve el API (nunca fijos en el código).
 * Es el mismo algoritmo que `SeparadorNombres` en Python; una prueba de
 * contrato evalúa los dos sobre el mismo archivo de casos. El navegador separa
 * para pintar las fichas al instante, pero el servidor vuelve a comprobar cada
 * nombre y su resultado es el que vale.
 *
 * - Un nombre (o una parte) entre acentos graves protege su contenido: los
 *   separadores que contenga no separan. Un acento grave sin cerrar protege
 *   hasta el final, sin perder ni inventar caracteres.
 * - `\r\n` cuenta como un único salto de línea.
 * - Se recortan los espacios exteriores, se descartan los vacíos y se
 *   conserva la primera escritura de los repetidos (sin distinguir
 *   mayúsculas).
 */

/** Reglas de separación servidas por el API (`reglas-seleccion`). */
export interface ReglasSeparacion {
  separadores_de_elementos: string[];
  maximo_nombres_por_pegado: number;
}

/** Resultado de separar un texto. */
export interface ResultadoSeparacion {
  /** Nombres distintos; vacío si el texto excede el máximo. */
  nombres: string[];
  /** Cantidad de nombres distintos recibidos. */
  cantidad: number;
  /** Si la cantidad supera `maximo_nombres_por_pegado`. */
  excedeMaximo: boolean;
}

const DELIMITADOR_IDENTIFICADOR = "`";

/** Divide el texto por los separadores que estén fuera de acentos graves. */
export function dividirFueraDeDelimitadores(texto: string, separadores: ReadonlySet<string>): string[] {
  const fragmentos: string[] = [];
  let actual = "";
  let dentroDeDelimitador = false;
  for (const caracter of texto.replaceAll("\r\n", "\n")) {
    if (caracter === DELIMITADOR_IDENTIFICADOR) {
      dentroDeDelimitador = !dentroDeDelimitador;
      actual += caracter;
    } else if (separadores.has(caracter) && !dentroDeDelimitador) {
      fragmentos.push(actual);
      actual = "";
    } else {
      actual += caracter;
    }
  }
  fragmentos.push(actual);
  return fragmentos;
}

/** Clave de comparación sin distinguir mayúsculas (equivalente a `casefold`). */
export function claveDeNombre(nombre: string): string {
  return nombre.toLowerCase();
}

/** Separa un texto en nombres distintos según las reglas recibidas. */
export function separarNombres(texto: string | null | undefined, reglas: ReglasSeparacion): ResultadoSeparacion {
  const separadores = new Set(reglas.separadores_de_elementos);
  const distintos = new Map<string, string>();
  for (const elemento of dividirFueraDeDelimitadores(texto ?? "", separadores)) {
    const recortado = elemento.trim();
    const clave = claveDeNombre(recortado);
    if (recortado && !distintos.has(clave)) {
      distintos.set(clave, recortado);
    }
  }
  const nombres = [...distintos.values()];
  const excedeMaximo = nombres.length > reglas.maximo_nombres_por_pegado;
  return { nombres: excedeMaximo ? [] : nombres, cantidad: nombres.length, excedeMaximo };
}
