/**
 * Segmentación de nombres por sus separadores (change fronted-mejorado-revocar,
 * design.md D8 «Ajustes de la prueba de uso real», H2). Lógica pura que usa
 * `NombrePartible` (grid de Revocar accesos y fichas del selector).
 */
export const SEPARADORES = {
  objeto: ".",
  principal: "@.",
  privilegio: "_",
  /** Fichas del selector: principals u objetos. */
  ficha: "@._",
} as const;

/** Segmentos del texto, cada uno terminado en su separador (salvo el último). */
export function segmentosPartibles(texto: string, separadores: string): string[] {
  const segmentos: string[] = [];
  let actual = "";
  for (const caracter of texto) {
    actual += caracter;
    if (separadores.includes(caracter)) {
      segmentos.push(actual);
      actual = "";
    }
  }
  if (actual || segmentos.length === 0) segmentos.push(actual);
  return segmentos;
}
