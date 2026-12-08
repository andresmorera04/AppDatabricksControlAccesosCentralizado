/**
 * Pruebas del registro declarativo de funciones (tarea 7.1, design.md D9).
 *
 * El menú principal y el de hamburguesa se generan de este registro: cada
 * entrada tiene nombre, descripción y ruta, y sus textos salen del catálogo.
 */
import { describe, expect, it } from "vitest";
import { TEXTOS } from "../textos/es";
import { FUNCIONES, RUTA_INICIO, rutaDeFuncion } from "./funciones";

describe("registro de funciones", () => {
  it("ofrece la función Otorgar accesos", () => {
    expect(FUNCIONES.map((funcion) => funcion.id)).toContain("otorgar");
  });

  it("cada entrada tiene nombre, descripción y ruta no vacíos", () => {
    for (const funcion of FUNCIONES) {
      expect(funcion.nombre.trim()).not.toBe("");
      expect(funcion.descripcion.trim()).not.toBe("");
      expect(funcion.ruta).toMatch(/^#\/[a-z-]+$/);
    }
  });

  it("los textos de cada entrada provienen del catálogo", () => {
    const textosDelCatalogo = new Set<string>(Object.values(TEXTOS.funciones).flatMap((texto) => [texto.nombre, texto.descripcion]));
    for (const funcion of FUNCIONES) {
      expect(textosDelCatalogo.has(funcion.nombre)).toBe(true);
      expect(textosDelCatalogo.has(funcion.descripcion)).toBe(true);
    }
  });

  it("las rutas son únicas y distintas del inicio", () => {
    const rutas = FUNCIONES.map((funcion) => funcion.ruta);
    expect(new Set(rutas).size).toBe(rutas.length);
    expect(rutas).not.toContain(RUTA_INICIO);
  });

  it("resuelve la ruta de una función por su identificador", () => {
    expect(rutaDeFuncion("otorgar")).toBe("#/otorgar");
  });

  it("ofrece Revocar accesos junto a Otorgar accesos (fronted-mejorado-revocar)", () => {
    expect(FUNCIONES.map((funcion) => funcion.id)).toEqual(["otorgar", "revocar"]);
    expect(rutaDeFuncion("revocar")).toBe("#/revocar");
  });
});
