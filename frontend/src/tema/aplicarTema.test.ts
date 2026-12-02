/**
 * Pruebas de la aplicación del tema como variables de estilo (tarea 4.8).
 *
 * El tema llega resuelto del API (`/marca`) y se aplica como propiedades
 * personalizadas de CSS en el elemento raíz. Los componentes solo usan esas
 * variables: cambiar la marca en el archivo de propiedades cambia la interfaz
 * sin tocar código (spec `ui-branding`).
 */
import { beforeEach, describe, expect, it } from "vitest";
import { aplicarTema } from "./aplicarTema";
import type { TemaResuelto } from "./tipos";

function estados(base: string) {
  return {
    base,
    sobre: "#FFFFFF",
    activo: "#C40025",
    sobre_activo: "#FFFFFF",
    enfocado: base,
    deshabilitado: "#F2A3B2",
    sobre_deshabilitado: "#5A5A5A",
  };
}

const TEMA: TemaResuelto = {
  nombre_aplicacion: "SecurityManager",
  colores: {
    primario: estados("#1F5F8B"),
    secundario: estados("#94001C"),
    acento: estados("#FCD9E0"),
    fondo: estados("#FFFFFF"),
    superficie: estados("#F5F5F5"),
    texto: estados("#1F1F1F"),
    exito: estados("#1E7B34"),
    advertencia: estados("#9A5B00"),
    error: estados("#B3261E"),
  },
  tipografia: {
    cuerpo: { familia: "Inter", pila: '"Inter", system-ui, sans-serif', origen: "empaquetada" },
    titulos: { familia: "Inter", pila: '"Inter", system-ui, sans-serif', origen: "empaquetada" },
    monoespaciada: { familia: "Inter", pila: '"Inter", ui-monospace, monospace', origen: null },
  },
  logo: { disponible: false, origen: null, url: null, texto_alternativo: "SecurityManager" },
};

describe("aplicarTema", () => {
  let raiz: HTMLElement;

  beforeEach(() => {
    raiz = document.createElement("div");
  });

  it("define una variable por cada rol de color y estado", () => {
    aplicarTema(TEMA, raiz);

    expect(raiz.style.getPropertyValue("--color-primario")).toBe("#1F5F8B");
    expect(raiz.style.getPropertyValue("--color-primario-sobre")).toBe("#FFFFFF");
    expect(raiz.style.getPropertyValue("--color-primario-activo")).toBe("#C40025");
    expect(raiz.style.getPropertyValue("--color-primario-sobre-activo")).toBe("#FFFFFF");
    expect(raiz.style.getPropertyValue("--color-primario-enfocado")).toBe("#1F5F8B");
    expect(raiz.style.getPropertyValue("--color-primario-deshabilitado")).toBe("#F2A3B2");
    expect(raiz.style.getPropertyValue("--color-error")).toBe("#B3261E");
    expect(raiz.style.getPropertyValue("--color-fondo")).toBe("#FFFFFF");
  });

  it("define la pila tipográfica de cada rol, con su respaldo genérico", () => {
    aplicarTema(TEMA, raiz);

    expect(raiz.style.getPropertyValue("--fuente-cuerpo")).toBe('"Inter", system-ui, sans-serif');
    expect(raiz.style.getPropertyValue("--fuente-monoespaciada")).toContain("monospace");
  });

  it("ignora colores que no son hexadecimales y familias con caracteres peligrosos", () => {
    const temaAlterado = {
      ...TEMA,
      colores: { ...TEMA.colores, primario: { ...estados("#1F5F8B"), base: "red;background:url(x)" } },
      tipografia: {
        ...TEMA.tipografia,
        cuerpo: { familia: "x", pila: "x; color: red", origen: null },
      },
    };

    aplicarTema(temaAlterado, raiz);

    expect(raiz.style.getPropertyValue("--color-primario")).toBe("");
    expect(raiz.style.getPropertyValue("--fuente-cuerpo")).toBe("");
    expect(raiz.style.getPropertyValue("--color-primario-activo")).toBe("#C40025");
  });

  it("es idempotente: aplicar dos veces el mismo tema deja los mismos valores", () => {
    aplicarTema(TEMA, raiz);
    const primero = raiz.getAttribute("style");
    aplicarTema(TEMA, raiz);

    expect(raiz.getAttribute("style")).toBe(primero);
  });

  it("usa el elemento raíz del documento cuando no se indica otro", () => {
    aplicarTema(TEMA);

    expect(document.documentElement.style.getPropertyValue("--color-primario")).toBe("#1F5F8B");
  });
});
