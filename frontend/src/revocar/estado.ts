/**
 * Lógica pura de la pantalla Revocar accesos (change fronted-mejorado-revocar,
 * design.md D8).
 *
 * - El criterio de búsqueda sale de las fichas **válidas** de los filtros: un
 *   borrador con error, en validación o ambiguo no se usa como filtro.
 * - Cada entrada del inventario tiene una clave estable (principal sin
 *   mayúsculas, privilegio y objeto) con la que se siguen sus estados.
 */
import type { CriterioInventario, EntradaInventario, ItemRevocacion, ObjetoRef, PrincipalRef } from "../datos/tiposRevocacion";
import { nombreLegible } from "../datos/revocacion";
import type { Ficha } from "../seleccion/fichas";
import { TEXTOS } from "../textos/es";

const elementosValidos = (fichas: readonly Ficha[]) =>
  fichas.flatMap((ficha) => (ficha.estado === "valida" && ficha.elemento ? [ficha.elemento] : []));

export function criterioDeFichas(principal: readonly Ficha[], objetos: readonly Ficha[]): CriterioInventario {
  const elegido = elementosValidos(principal)[0];
  return {
    principal: elegido ? ({ tipo: elegido.tipo, identificador: elegido.identificador } as PrincipalRef) : null,
    objetos: elementosValidos(objetos).map((objeto) => ({ tipo: objeto.tipo, identificador: objeto.identificador }) as ObjetoRef),
  };
}

export const hayCriterio = (criterio: CriterioInventario) => criterio.principal !== null || criterio.objetos.length > 0;

export function huellaCriterio(criterio: CriterioInventario): string {
  return JSON.stringify([
    criterio.principal ? [criterio.principal.tipo, criterio.principal.identificador.toLowerCase()] : null,
    criterio.objetos.map((objeto) => [objeto.tipo, objeto.identificador]),
  ]);
}

export function claveItem(item: ItemRevocacion): string {
  return [item.principal.tipo, item.principal.identificador.toLowerCase(), item.privilegio, item.objeto.tipo, item.objeto.identificador].join("|");
}

/**
 * Texto de un objeto en las frases (casilla y mensaje de confirmación): con
 * nombre legible, `nombre (identificador)`; si no, el identificador.
 */
export function textoObjeto(objeto: ObjetoRef): string {
  const nombre = nombreLegible(objeto);
  return nombre ? TEXTOS.revocar.objetoConNombre(nombre, objeto.identificador) : objeto.identificador;
}

export function itemDe(item: ItemRevocacion): ItemRevocacion {
  return {
    principal: { tipo: item.principal.tipo, identificador: item.principal.identificador },
    privilegio: item.privilegio,
    objeto: { tipo: item.objeto.tipo, identificador: item.objeto.identificador },
  };
}

/* ------------------------------------------------------------------------
 * Filas del grid y sus estados (design.md D8).
 * --------------------------------------------------------------------- */

export type EstadoFila = "activa" | "pendiente" | "en_curso" | "revocada" | "no_vigente";

export interface FilaGrid {
  clave: string;
  entrada: EntradaInventario;
  estado: EstadoFila;
  /** Motivo visible: no revocable, bloqueada o fallida al retirar. */
  motivo: string | null;
}
