/**
 * Estado de la selección de Otorgar accesos (change fronted-mejorado-base,
 * tarea 8.2; change fronted-mejorado-seleccion, tareas 6.6 a 6.8).
 *
 * Principals y objetos se guardan como fichas del selector inteligente, cada
 * una con su elemento y su tipo real: los principals pueden mezclar usuarios,
 * grupos y service principals, y los objetos de «Tablas / Vistas» mezclar sus
 * cuatro variantes.
 *
 * Reglas de limpieza (spec `grant-management-ui`):
 * - cambiar el grupo de tipo de objeto descarta contenedores, objetos y
 *   privilegios, y vuelve al modo de exploración;
 * - cambiar el catálogo descarta el esquema, pero conserva los objetos ya
 *   elegidos de otros contenedores (cada uno lleva su nombre completo);
 * - cambiar de modo conserva los objetos.
 *
 * La huella es independiente del orden de elección: la interfaz la usa para
 * saber si una previsualización sigue correspondiendo a la selección.
 */
import type { GrupoTipoObjeto, SeleccionGrant, TipoObjeto, TipoPrincipal } from "../datos/tiposOtorgamiento";
import { elementosValidos, recuento, type Ficha } from "../seleccion/fichas";

export type ModoObjetos = "explorar" | "nombres";
export type ActualizadorFichas = (anteriores: Ficha[]) => Ficha[];

export interface EstadoSeleccion {
  principales: Ficha[];
  grupo: GrupoTipoObjeto | null;
  modoObjetos: ModoObjetos;
  catalogo: string | null;
  esquema: string | null;
  objetos: Ficha[];
  privilegios: string[];
}

export type AccionSeleccion =
  | { tipo: "actualizarPrincipales"; actualizar: ActualizadorFichas }
  | { tipo: "elegirGrupo"; valor: GrupoTipoObjeto | null }
  | { tipo: "elegirModoObjetos"; valor: ModoObjetos }
  | { tipo: "elegirCatalogo"; valor: string | null }
  | { tipo: "elegirEsquema"; valor: string | null }
  | { tipo: "actualizarObjetos"; actualizar: ActualizadorFichas }
  | { tipo: "elegirPrivilegios"; valor: string[] }
  | { tipo: "limpiar" };

export const SELECCION_INICIAL: EstadoSeleccion = {
  principales: [],
  grupo: null,
  modoObjetos: "explorar",
  catalogo: null,
  esquema: null,
  objetos: [],
  privilegios: [],
};

export function reducirSeleccion(estado: EstadoSeleccion, accion: AccionSeleccion): EstadoSeleccion {
  switch (accion.tipo) {
    case "actualizarPrincipales":
      return { ...estado, principales: accion.actualizar(estado.principales) };
    case "elegirGrupo":
      return accion.valor === estado.grupo
        ? estado
        : { ...estado, grupo: accion.valor, modoObjetos: "explorar", catalogo: null, esquema: null, objetos: [], privilegios: [] };
    case "elegirModoObjetos":
      return accion.valor === estado.modoObjetos ? estado : { ...estado, modoObjetos: accion.valor };
    case "elegirCatalogo":
      return accion.valor === estado.catalogo ? estado : { ...estado, catalogo: accion.valor, esquema: null };
    case "elegirEsquema":
      return accion.valor === estado.esquema ? estado : { ...estado, esquema: accion.valor };
    case "actualizarObjetos":
      return { ...estado, objetos: accion.actualizar(estado.objetos) };
    case "elegirPrivilegios":
      return { ...estado, privilegios: accion.valor };
    case "limpiar":
      return SELECCION_INICIAL;
    default:
      return estado;
  }
}

export function haySeleccionEnCurso(estado: EstadoSeleccion): boolean {
  return estado.principales.length > 0 || estado.objetos.length > 0 || estado.privilegios.length > 0;
}

/** Hay al menos un principal válido, un objeto válido y un privilegio. */
export function seleccionCompleta(estado: EstadoSeleccion): boolean {
  return (
    estado.grupo !== null &&
    elementosValidos(estado.principales).length > 0 &&
    elementosValidos(estado.objetos).length > 0 &&
    estado.privilegios.length > 0
  );
}

/** Contrato del API con el tipo real de cada principal y de cada objeto válidos. */
export function seleccionParaApi(estado: EstadoSeleccion): SeleccionGrant {
  return {
    principales: elementosValidos(estado.principales).map(({ tipo, identificador }) => ({ tipo: tipo as TipoPrincipal, identificador })),
    objetos: elementosValidos(estado.objetos).map(({ tipo, identificador }) => ({ tipo: tipo as TipoObjeto, identificador })),
    privilegios: [...estado.privilegios],
  };
}

export function huellaSeleccion(estado: EstadoSeleccion): string {
  const seleccion = seleccionParaApi(estado);
  return JSON.stringify([
    seleccion.principales.map((p) => `${p.tipo}:${p.identificador}`).sort(),
    seleccion.objetos.map((o) => `${o.tipo}:${o.identificador}`).sort(),
    [...seleccion.privilegios].sort(),
  ]);
}

/** Ítems que generaría la selección: principals × objetos × privilegios distintos. */
export function cantidadDeItems(estado: EstadoSeleccion): number {
  const seleccion = seleccionParaApi(estado);
  const distintos = (valores: readonly string[]) => new Set(valores).size;
  return (
    distintos(seleccion.principales.map((p) => `${p.tipo}:${p.identificador.toLowerCase()}`)) *
    distintos(seleccion.objetos.map((o) => `${o.tipo}:${o.identificador.toLowerCase()}`)) *
    distintos(seleccion.privilegios)
  );
}

export type BloqueoPrevisualizacion =
  | { tipo: "ninguno" }
  | { tipo: "validando" }
  | { tipo: "fichas"; cantidad: number }
  | { tipo: "exceso"; limite: number; cantidad: number };

/**
 * Motivo por el que no se puede previsualizar todavía (spec
 * `grant-management-ui` «Validación de la solicitud antes de previsualizar»):
 * fichas en validación, fichas que deben corregirse o quitarse (con error,
 * ambiguas o no verificables) o exceso de ítems sobre el límite configurado.
 */
export function bloqueoDePrevisualizacion(estado: EstadoSeleccion, limiteItems: number | null): BloqueoPrevisualizacion {
  const fichas = [...estado.principales, ...estado.objetos];
  if (fichas.some((ficha) => ficha.estado === "validando")) return { tipo: "validando" };
  const { validas } = recuento(fichas);
  const porCorregir = fichas.length - validas;
  if (porCorregir > 0) return { tipo: "fichas", cantidad: porCorregir };
  const cantidad = cantidadDeItems(estado);
  if (limiteItems !== null && cantidad > limiteItems) return { tipo: "exceso", limite: limiteItems, cantidad };
  return { tipo: "ninguno" };
}
