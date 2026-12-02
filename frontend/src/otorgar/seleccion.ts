/**
 * Estado de la selección de Otorgar accesos (change fronted-mejorado-base,
 * tarea 8.2).
 *
 * Reglas de limpieza (spec `grant-management-ui`):
 * - cambiar el tipo de objeto descarta contenedores, objetos y privilegios;
 * - cambiar el catálogo descarta el esquema y los objetos;
 * - cambiar el esquema descarta los objetos;
 * - cambiar el tipo de principal descarta los principals elegidos.
 *
 * La huella es independiente del orden de elección: la interfaz la usa para
 * saber si una previsualización sigue correspondiendo a la selección.
 */
import type { SeleccionGrant, TipoObjeto, TipoPrincipal } from "../datos/tiposOtorgamiento";

export interface EstadoSeleccion {
  tipoPrincipal: TipoPrincipal | null;
  principales: string[];
  tipoObjeto: TipoObjeto | null;
  catalogo: string | null;
  esquema: string | null;
  objetos: string[];
  privilegios: string[];
}

export type AccionSeleccion =
  | { tipo: "elegirTipoPrincipal"; valor: TipoPrincipal | null }
  | { tipo: "elegirPrincipales"; valor: string[] }
  | { tipo: "elegirTipoObjeto"; valor: TipoObjeto | null }
  | { tipo: "elegirCatalogo"; valor: string | null }
  | { tipo: "elegirEsquema"; valor: string | null }
  | { tipo: "elegirObjetos"; valor: string[] }
  | { tipo: "elegirPrivilegios"; valor: string[] }
  | { tipo: "limpiar" };

export const SELECCION_INICIAL: EstadoSeleccion = {
  tipoPrincipal: null,
  principales: [],
  tipoObjeto: null,
  catalogo: null,
  esquema: null,
  objetos: [],
  privilegios: [],
};

export function reducirSeleccion(estado: EstadoSeleccion, accion: AccionSeleccion | { tipo: string; valor?: unknown }): EstadoSeleccion {
  const a = accion as AccionSeleccion;
  switch (a.tipo) {
    case "elegirTipoPrincipal":
      return a.valor === estado.tipoPrincipal ? estado : { ...estado, tipoPrincipal: a.valor, principales: [] };
    case "elegirPrincipales":
      return { ...estado, principales: a.valor };
    case "elegirTipoObjeto":
      return a.valor === estado.tipoObjeto
        ? estado
        : { ...estado, tipoObjeto: a.valor, catalogo: null, esquema: null, objetos: [], privilegios: [] };
    case "elegirCatalogo":
      return a.valor === estado.catalogo ? estado : { ...estado, catalogo: a.valor, esquema: null, objetos: [] };
    case "elegirEsquema":
      return a.valor === estado.esquema ? estado : { ...estado, esquema: a.valor, objetos: [] };
    case "elegirObjetos":
      return { ...estado, objetos: a.valor };
    case "elegirPrivilegios":
      return { ...estado, privilegios: a.valor };
    case "limpiar":
      return SELECCION_INICIAL;
    default:
      return estado;
  }
}

export function haySeleccionEnCurso(estado: EstadoSeleccion): boolean {
  return estado.principales.length > 0 || estado.objetos.length > 0 || estado.privilegios.length > 0;
}

export function seleccionCompleta(estado: EstadoSeleccion): boolean {
  return (
    estado.tipoPrincipal !== null &&
    estado.tipoObjeto !== null &&
    estado.principales.length > 0 &&
    estado.objetos.length > 0 &&
    estado.privilegios.length > 0
  );
}

export function seleccionParaApi(estado: EstadoSeleccion): SeleccionGrant {
  const tipoPrincipal = estado.tipoPrincipal;
  const tipoObjeto = estado.tipoObjeto;
  return {
    principales: tipoPrincipal ? estado.principales.map((identificador) => ({ tipo: tipoPrincipal, identificador })) : [],
    objetos: tipoObjeto ? estado.objetos.map((identificador) => ({ tipo: tipoObjeto, identificador })) : [],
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
