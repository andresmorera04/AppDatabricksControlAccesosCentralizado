/**
 * Registro declarativo de las funciones de la aplicación (change
 * fronted-mejorado-base, design.md D9).
 *
 * El menú principal y el menú de hamburguesa se generan de esta lista. Para
 * añadir una función (por ejemplo, «Revocar accesos» en el change
 * fronted-mejorado-revocar) basta con agregar una entrada aquí y su texto en
 * el catálogo.
 */
import { TEXTOS, type ClaveFuncion } from "../textos/es";

export const RUTA_INICIO = "#/inicio";

export interface FuncionAplicacion {
  id: ClaveFuncion;
  ruta: string;
  nombre: string;
  descripcion: string;
}

function definirFuncion(id: ClaveFuncion, ruta: string): FuncionAplicacion {
  return { id, ruta, ...TEXTOS.funciones[id] };
}

export const FUNCIONES: readonly FuncionAplicacion[] = [
  definirFuncion("otorgar", "#/otorgar"),
  definirFuncion("revocar", "#/revocar"),
];

export function rutaDeFuncion(id: ClaveFuncion): string {
  const funcion = FUNCIONES.find((candidata) => candidata.id === id);
  if (!funcion) throw new Error(`Función no registrada: ${id}`);
  return funcion.ruta;
}
