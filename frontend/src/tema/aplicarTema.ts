/**
 * Aplicación del tema como variables de estilo (change fronted-mejorado-base,
 * design.md D7, tarea 4.8).
 *
 * Cada rol de color produce `--color-<rol>` y una variable por estado
 * (`--color-<rol>-sobre`, `-activo`, `-sobre-activo`, `-enfocado`,
 * `-deshabilitado`, `-sobre-deshabilitado`); cada rol tipográfico produce
 * `--fuente-<rol>` con su pila de respaldo. Las hojas de estilo solo usan
 * estas variables, así que cambiar la marca en el archivo de propiedades cambia
 * toda la interfaz sin tocar código.
 *
 * Defensa en profundidad: aunque el servidor ya valida la marca, aquí solo se
 * aplican colores hexadecimales y pilas sin caracteres que puedan cerrar la
 * declaración de estilo.
 */
import { ROLES_COLOR, ROLES_TIPOGRAFIA, type EstadosColor, type TemaResuelto } from "./tipos";

const PATRON_COLOR_HEXADECIMAL = /^#[0-9a-fA-F]{6}$/;
const CARACTERES_PROHIBIDOS_PILA = /[;{}<>\\]/;

// Sufijo de cada variable de estado; la base no lleva sufijo.
const SUFIJOS_ESTADO: Record<keyof EstadosColor, string> = {
  base: "",
  sobre: "-sobre",
  activo: "-activo",
  sobre_activo: "-sobre-activo",
  enfocado: "-enfocado",
  deshabilitado: "-deshabilitado",
  sobre_deshabilitado: "-sobre-deshabilitado",
};

export function aplicarTema(tema: TemaResuelto, raiz: HTMLElement = document.documentElement): void {
  for (const rol of ROLES_COLOR) {
    const estados = tema.colores[rol];
    if (!estados) continue;
    for (const [estado, sufijo] of Object.entries(SUFIJOS_ESTADO) as Array<[keyof EstadosColor, string]>) {
      const valor = estados[estado];
      if (typeof valor === "string" && PATRON_COLOR_HEXADECIMAL.test(valor)) {
        raiz.style.setProperty(`--color-${rol}${sufijo}`, valor);
      }
    }
  }

  for (const rol of ROLES_TIPOGRAFIA) {
    const pila = tema.tipografia[rol]?.pila;
    if (typeof pila === "string" && pila.trim() && !CARACTERES_PROHIBIDOS_PILA.test(pila)) {
      raiz.style.setProperty(`--fuente-${rol}`, pila);
    }
  }
}
