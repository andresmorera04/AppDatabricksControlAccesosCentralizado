/**
 * Lógica de las fichas del selector inteligente (change
 * fronted-mejorado-seleccion, tareas 6.3 y 6.4; spec `smart-selector`).
 *
 * Una ficha es un elemento de la selección. Las que nacen de marcar una
 * casilla son válidas desde el principio; las que nacen de escribir o pegar
 * un nombre empiezan validando y terminan válidas, con error, ambiguas o no
 * verificables según la resolución del servidor, cuyo resultado es el que
 * vale. Todas las funciones son puras: devuelven una lista nueva.
 */
import { claveDeNombre } from "./separador";

export type EstadoFicha = "validando" | "valida" | "error" | "ambigua" | "no_verificable";
export type ModoSelector = "uno" | "varios";

/** Elemento seleccionable: principal u objeto con su tipo real. */
export interface ElementoSeleccionable {
  tipo: string;
  identificador: string;
  etiqueta: string;
}

export interface Ficha {
  id: string;
  /** Texto escrito o pegado; en las fichas de casilla, la etiqueta. */
  texto: string;
  estado: EstadoFicha;
  elemento: ElementoSeleccionable | null;
  motivo: string | null;
  candidatos: ElementoSeleccionable[];
}

/** Resultado por nombre de las operaciones de resolución del API. */
export interface ResultadoResolucionApi {
  nombre: string;
  estado: "valido" | "inexistente" | "formato_invalido" | "ambiguo" | "no_verificable";
  elemento: { tipo: string; identificador: string } | null;
  etiqueta: string | null;
  candidatos: ElementoSeleccionable[];
  motivo: string | null;
}

let contadorFichas = 0;

/** Clave estable de un elemento: tipo e identificador sin mayúsculas. */
export function claveElemento(elemento: { tipo: string; identificador: string }): string {
  return `${elemento.tipo}|${claveDeNombre(elemento.identificador)}`;
}

export function fichaDeElemento(elemento: ElementoSeleccionable): Ficha {
  return {
    id: `elemento|${claveElemento(elemento)}`,
    texto: elemento.etiqueta,
    estado: "valida",
    elemento,
    motivo: null,
    candidatos: [],
  };
}

function fichaValidando(texto: string): Ficha {
  contadorFichas += 1;
  return { id: `nombre|${contadorFichas}`, texto, estado: "validando", elemento: null, motivo: null, candidatos: [] };
}

/** Nombres con los que una ficha ya cubre un texto escrito (sin mayúsculas). */
function clavesDeFicha(ficha: Ficha): string[] {
  const claves = [claveDeNombre(ficha.texto)];
  if (ficha.elemento) {
    claves.push(claveDeNombre(ficha.elemento.identificador), claveDeNombre(ficha.elemento.etiqueta));
  }
  return claves;
}

/** Marca o desmarca un elemento de la lista; en modo `uno` sustituye la selección. */
export function alternarElemento(fichas: readonly Ficha[], elemento: ElementoSeleccionable, modo: ModoSelector): Ficha[] {
  const clave = claveElemento(elemento);
  const presente = fichas.some((ficha) => ficha.elemento && claveElemento(ficha.elemento) === clave);
  if (presente) {
    return fichas.filter((ficha) => !(ficha.elemento && claveElemento(ficha.elemento) === clave));
  }
  return modo === "uno" ? [fichaDeElemento(elemento)] : [...fichas, fichaDeElemento(elemento)];
}

export interface ResultadoAgregar {
  fichas: Ficha[];
  /** Fichas creadas que hay que validar, en el orden de los nombres. */
  nuevas: Ficha[];
  /** En modo `uno` se recibieron varios nombres y no se cambió nada. */
  soloUno: boolean;
}

/** Crea fichas validando para los nombres que aún no están en la selección. */
export function agregarNombres(fichas: readonly Ficha[], nombres: readonly string[], modo: ModoSelector): ResultadoAgregar {
  if (modo === "uno" && nombres.length > 1) {
    return { fichas: fichas as Ficha[], nuevas: [], soloUno: true };
  }
  const cubiertos = new Set(fichas.flatMap(clavesDeFicha));
  const nuevas = nombres.filter((nombre) => !cubiertos.has(claveDeNombre(nombre))).map(fichaValidando);
  if (!nuevas.length) {
    return { fichas: fichas as Ficha[], nuevas, soloUno: false };
  }
  return { fichas: modo === "uno" ? nuevas : [...fichas, ...nuevas], nuevas, soloUno: false };
}

function fichaDesdeResultado(ficha: Ficha, resultado: ResultadoResolucionApi): Ficha {
  switch (resultado.estado) {
    case "valido": {
      const elemento = resultado.elemento
        ? { ...resultado.elemento, etiqueta: resultado.etiqueta ?? resultado.elemento.identificador }
        : null;
      return { ...ficha, estado: "valida", elemento, motivo: null, candidatos: [] };
    }
    case "ambiguo":
      return { ...ficha, estado: "ambigua", elemento: null, motivo: resultado.motivo, candidatos: resultado.candidatos };
    case "no_verificable":
      return { ...ficha, estado: "no_verificable", elemento: null, motivo: resultado.motivo, candidatos: [] };
    default:
      return { ...ficha, estado: "error", elemento: null, motivo: resultado.motivo, candidatos: [] };
  }
}

/** Quita las fichas válidas cuyo elemento ya estaba elegido en una ficha anterior. */
function sinElementosRepetidos(fichas: readonly Ficha[]): Ficha[] {
  const vistos = new Set<string>();
  return fichas.filter((ficha) => {
    if (!ficha.elemento) return true;
    const clave = claveElemento(ficha.elemento);
    if (vistos.has(clave)) return false;
    vistos.add(clave);
    return true;
  });
}

/**
 * Aplica los resultados de una validación en lote, en el orden de `validadas`.
 * Las fichas que el usuario quitó o editó mientras tanto no cambian.
 */
export function aplicarResultados(
  fichas: readonly Ficha[],
  validadas: readonly Ficha[],
  resultados: readonly ResultadoResolucionApi[],
): Ficha[] {
  const porId = new Map<string, ResultadoResolucionApi>();
  validadas.forEach((ficha, indice) => {
    const resultado = resultados[indice];
    if (resultado) porId.set(ficha.id, resultado);
  });
  const textoValidado = new Map(validadas.map((ficha) => [ficha.id, ficha.texto]));
  return sinElementosRepetidos(
    fichas.map((ficha) => {
      const resultado = porId.get(ficha.id);
      const vigente = resultado && ficha.estado === "validando" && textoValidado.get(ficha.id) === ficha.texto;
      return vigente ? fichaDesdeResultado(ficha, resultado) : ficha;
    }),
  );
}

/** Deja como no verificables las fichas cuya validación no pudo hacerse. */
export function aplicarFalloDeValidacion(fichas: readonly Ficha[], validadas: readonly Ficha[], motivo: string): Ficha[] {
  const ids = new Set(validadas.map((ficha) => ficha.id));
  return fichas.map((ficha) =>
    ids.has(ficha.id) && ficha.estado === "validando" ? { ...ficha, estado: "no_verificable", motivo } : ficha,
  );
}

/** Cambia el texto de una ficha y la pone de nuevo en validación. */
export function editarFicha(fichas: readonly Ficha[], id: string, texto: string): { fichas: Ficha[]; ficha: Ficha | null } {
  let editada: Ficha | null = null;
  const resultado = fichas.map((ficha) => {
    if (ficha.id !== id) return ficha;
    editada = { ...ficha, texto: texto.trim(), estado: "validando", elemento: null, motivo: null, candidatos: [] };
    return editada;
  });
  return { fichas: resultado, ficha: editada };
}

/** Vuelve a validar una ficha no verificable con su mismo texto. */
export function reintentarFicha(fichas: readonly Ficha[], id: string): { fichas: Ficha[]; ficha: Ficha | null } {
  const ficha = fichas.find((candidata) => candidata.id === id);
  return ficha ? editarFicha(fichas, id, ficha.texto) : { fichas: fichas as Ficha[], ficha: null };
}

/** Resuelve una ficha ambigua con el candidato elegido. */
export function elegirCandidato(fichas: readonly Ficha[], id: string, candidato: ElementoSeleccionable): Ficha[] {
  return sinElementosRepetidos(
    fichas.map((ficha) =>
      ficha.id === id ? { ...ficha, estado: "valida", elemento: candidato, motivo: null, candidatos: [] } : ficha,
    ),
  );
}

export function quitarFicha(fichas: readonly Ficha[], id: string): Ficha[] {
  return fichas.filter((ficha) => ficha.id !== id);
}

export function quitarConError(fichas: readonly Ficha[]): Ficha[] {
  return fichas.filter((ficha) => ficha.estado !== "error");
}

export function recuento(fichas: readonly Ficha[]): { validas: number; conError: number; pendientes: number } {
  const contar = (estado: EstadoFicha) => fichas.filter((ficha) => ficha.estado === estado).length;
  return {
    validas: contar("valida"),
    conError: contar("error"),
    pendientes: fichas.length - contar("valida") - contar("error"),
  };
}

export function elementosValidos(fichas: readonly Ficha[]): ElementoSeleccionable[] {
  return fichas.flatMap((ficha) => (ficha.estado === "valida" && ficha.elemento ? [ficha.elemento] : []));
}

/** Una ficha con error, ambigua, no verificable o en validación impide previsualizar. */
export function hayFichasBloqueantes(fichas: readonly Ficha[]): boolean {
  return fichas.some((ficha) => ficha.estado !== "valida");
}
