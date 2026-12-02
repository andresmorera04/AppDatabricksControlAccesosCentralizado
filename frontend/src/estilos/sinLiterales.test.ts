/**
 * Prueba estática de los estilos (tarea 4.8, design.md D7 y D11).
 *
 * ESLint revisa el código TypeScript; esta prueba revisa las hojas de estilo:
 * ningún color ni familia tipográfica puede escribirse de forma literal. Todo
 * sale de las variables de estilo que aplica el tema.
 */
import { describe, expect, it } from "vitest";

const HOJAS_DE_ESTILO = import.meta.glob("../**/*.css", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const PATRON_COLOR_LITERAL =
  /(^|[^\w&-])#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b|\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch)\s*\(/;
const COLORES_CON_NOMBRE = /:\s*[^;]*\b(white|black|red|blue|green|gray|grey|silver|orange|yellow|purple)\b/i;
const DECLARACION_FAMILIA = /font-family\s*:\s*([^;]+);/g;

function sinComentarios(css: string): string {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
}

describe("hojas de estilo sin literales de marca", () => {
  it("hay al menos una hoja de estilo que revisar", () => {
    expect(Object.keys(HOJAS_DE_ESTILO).length).toBeGreaterThan(0);
  });

  for (const [ruta, contenido] of Object.entries(HOJAS_DE_ESTILO)) {
    const css = sinComentarios(contenido);

    it(`${ruta} no contiene colores literales`, () => {
      expect(css).not.toMatch(PATRON_COLOR_LITERAL);
      expect(css).not.toMatch(COLORES_CON_NOMBRE);
    });

    it(`${ruta} solo declara familias tipográficas con variables del tema`, () => {
      for (const coincidencia of css.matchAll(DECLARACION_FAMILIA)) {
        expect(coincidencia[1]?.trim()).toMatch(/^var\(--fuente-[a-z]+\)$/);
      }
    });
  }
});
