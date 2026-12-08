/**
 * Prueba estática de las variables de estilo (change fronted-mejorado-revocar,
 * design.md D8 «Ajustes de la prueba de uso real», H4).
 *
 * Una variable inexistente no falla en el navegador: la declaración se
 * descarta en silencio (así ocurrió con `--borde-fino`, que dejó la tabla de
 * Revocar accesos sin bordes). Esta prueba rechaza cualquier `var(--x)` que no
 * defina `base.css` ni produzca el tema en tiempo de ejecución
 * (`frontend/src/tema/aplicarTema.ts`).
 */
import { describe, expect, it } from "vitest";
import { ROLES_COLOR, ROLES_TIPOGRAFIA } from "../tema/tipos";

const HOJAS_DE_ESTILO = import.meta.glob("../**/*.css", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const BASE = HOJAS_DE_ESTILO["./base.css"] ?? "";

const SUFIJOS_ESTADO_COLOR = ["", "-sobre", "-activo", "-sobre-activo", "-enfocado", "-deshabilitado", "-sobre-deshabilitado"];

const sinComentarios = (css: string) => css.replace(/\/\*[\s\S]*?\*\//g, "");

/** Variables declaradas (`--x:`) en `base.css` y las que aplica el tema. */
function variablesDefinidas(): Set<string> {
  const definidas = new Set<string>();
  for (const [, nombre] of sinComentarios(BASE).matchAll(/(--[\w-]+)\s*:/g)) definidas.add(nombre!);
  for (const rol of ROLES_COLOR) for (const sufijo of SUFIJOS_ESTADO_COLOR) definidas.add(`--color-${rol}${sufijo}`);
  for (const rol of ROLES_TIPOGRAFIA) definidas.add(`--fuente-${rol}`);
  return definidas;
}

describe("hojas de estilo sin variables inexistentes", () => {
  const definidas = variablesDefinidas();

  it("el tema y base.css definen las variables de referencia", () => {
    expect(definidas).toContain("--grosor-borde");
    expect(definidas).toContain("--color-exito");
    expect(definidas).toContain("--fuente-cuerpo");
  });

  for (const [ruta, contenido] of Object.entries(HOJAS_DE_ESTILO)) {
    it(`${ruta} solo usa variables definidas por base.css o por el tema`, () => {
      const usadas = [...sinComentarios(contenido).matchAll(/var\(\s*(--[\w-]+)/g)].map(([, nombre]) => nombre!);
      expect(usadas.filter((nombre) => !definidas.has(nombre))).toEqual([]);
    });
  }
});
