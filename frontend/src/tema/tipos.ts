/**
 * Contrato del tema resuelto que entrega la operación de marca del API
 * (change fronted-mejorado-base, design.md D7). Los campos conservan los
 * nombres en snake_case con que los emite Python (design.md D11).
 */

export const ROLES_COLOR = [
  "primario",
  "secundario",
  "acento",
  "fondo",
  "superficie",
  "texto",
  "exito",
  "advertencia",
  "error",
] as const;

export const ROLES_TIPOGRAFIA = ["cuerpo", "titulos", "monoespaciada"] as const;

export type RolColor = (typeof ROLES_COLOR)[number];
export type RolTipografia = (typeof ROLES_TIPOGRAFIA)[number];

export interface EstadosColor {
  base: string;
  sobre: string;
  activo: string;
  sobre_activo: string;
  enfocado: string;
  deshabilitado: string;
  sobre_deshabilitado: string;
}

export interface FamiliaResuelta {
  familia: string;
  pila: string;
  origen: string | null;
}

export interface DescripcionLogo {
  disponible: boolean;
  origen: "remoto" | "aplicacion" | null;
  url: string | null;
  texto_alternativo: string;
}

export interface TemaResuelto {
  nombre_aplicacion: string;
  descripcion_aplicacion?: string | null;
  colores: Record<RolColor, EstadosColor>;
  tipografia: Record<RolTipografia, FamiliaResuelta>;
  logo: DescripcionLogo;
}
