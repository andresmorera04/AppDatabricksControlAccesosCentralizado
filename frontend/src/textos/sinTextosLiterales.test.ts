/**
 * Prueba estática: ningún componente escribe textos visibles literales
 * (tarea 7.1, spec `ui-navigation` «Navegación y textos en español»).
 *
 * Analiza el código de los componentes con el compilador de TypeScript y
 * falla si encuentra texto literal dentro del JSX o en atributos visibles
 * (`aria-label`, `title`, `alt`, `placeholder`). Los textos deben salir del
 * catálogo (`src/textos/es.ts`) o de la configuración.
 */
import ts from "typescript";
import { describe, expect, it } from "vitest";

const COMPONENTES = import.meta.glob("../**/*.tsx", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const ATRIBUTOS_VISIBLES = new Set(["aria-label", "title", "alt", "placeholder", "aria-description"]);

function textosLiterales(ruta: string, codigo: string): string[] {
  const fuente = ts.createSourceFile(ruta, codigo, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const encontrados: string[] = [];
  const visitar = (nodo: ts.Node) => {
    if (ts.isJsxText(nodo) && nodo.getText().trim() !== "") {
      encontrados.push(nodo.getText().trim());
    }
    if (
      ts.isJsxAttribute(nodo) &&
      ATRIBUTOS_VISIBLES.has(nodo.name.getText()) &&
      nodo.initializer &&
      ts.isStringLiteral(nodo.initializer) &&
      nodo.initializer.text.trim() !== ""
    ) {
      encontrados.push(`${nodo.name.getText()}="${nodo.initializer.text}"`);
    }
    ts.forEachChild(nodo, visitar);
  };
  visitar(fuente);
  return encontrados;
}

describe("componentes sin textos visibles literales", () => {
  const componentes = Object.entries(COMPONENTES).filter(([ruta]) => !ruta.endsWith(".test.tsx"));

  it("hay componentes que revisar", () => {
    expect(componentes.length).toBeGreaterThan(0);
  });

  for (const [ruta, codigo] of componentes) {
    it(`${ruta} toma sus textos del catálogo`, () => {
      expect(textosLiterales(ruta, codigo)).toEqual([]);
    });
  }
});
