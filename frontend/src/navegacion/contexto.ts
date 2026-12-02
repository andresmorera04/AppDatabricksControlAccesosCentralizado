/**
 * Contexto de navegación (change fronted-mejorado-base, design.md D9): ruta
 * actual por fragmento, navegación con aviso de descarte y registro del
 * trabajo en curso de la pantalla.
 */
import { createContext, useContext } from "react";
import { RUTA_INICIO } from "./funciones";

export interface ValorNavegacion {
  rutaActual: string;
  navegar: (destino: string) => void;
  registrarTrabajoEnCurso: (hayTrabajo: boolean) => void;
}

export const ContextoNavegacion = createContext<ValorNavegacion | null>(null);

export function rutaNormalizada(fragmento: string): string {
  if (!fragmento || fragmento === "#" || fragmento === "#/") return RUTA_INICIO;
  return fragmento;
}

export function useNavegacion(): ValorNavegacion {
  const valor = useContext(ContextoNavegacion);
  if (!valor) throw new Error("useNavegacion requiere ProveedorNavegacion.");
  return valor;
}
