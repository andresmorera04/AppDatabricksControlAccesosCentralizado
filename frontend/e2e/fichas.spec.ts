/**
 * Ficha elegida del selector inteligente (change fronted-mejorado-revocar,
 * tarea 7.15): el botón de quitar queda a la derecha del texto, centrado en
 * vertical y sin cambiar de línea, también con fichas de varias líneas, en
 * Revocar accesos y en Otorgar accesos (el selector es compartido).
 */
import { expect, test, type Page } from "@playwright/test";
import { TEXTOS } from "../src/textos/es";

const NOMBRE_LARGO = "nombre.muy.largo.de.una.persona.inexistente@empresa-de-ejemplo.com";

const PANTALLAS = [
  { ruta: "/#/revocar", titulo: TEXTOS.funciones.revocar.nombre, etiqueta: TEXTOS.revocar.principal },
  { ruta: "/#/otorgar", titulo: TEXTOS.funciones.otorgar.nombre, etiqueta: TEXTOS.otorgar.principales },
];

async function elegirFichas(pagina: Page, etiqueta: string) {
  const disparador = pagina.getByRole("button", { name: new RegExp(`^${etiqueta}`) });
  await expect(disparador).toBeEnabled();
  await disparador.click();
  await pagina.getByRole("checkbox", { name: "ana.mora@empresa.com", exact: true }).click();
  await pagina.keyboard.press("Escape");
  // Un nombre largo inexistente: ficha con error y motivo, de varias líneas.
  const entrada = pagina.getByRole("textbox", { name: TEXTOS.selector.escribirOPegar(etiqueta) });
  await entrada.fill(NOMBRE_LARGO);
  await entrada.press("Enter");
}

test.describe("Selector inteligente", () => {
  test("ficha elegida: la × queda a la derecha sin cambiar de línea", async ({ page }) => {
    for (const pantalla of PANTALLAS) {
      for (const ancho of [800, 360]) {
        await page.setViewportSize({ width: ancho, height: 900 });
        await page.goto("about:blank");
        await page.goto(pantalla.ruta);
        await expect(page.getByRole("heading", { level: 1, name: pantalla.titulo })).toBeVisible();
        await elegirFichas(page, pantalla.etiqueta);
        const fichas = page.locator("li", { has: page.getByRole("button", { name: new RegExp(`^${TEXTOS.seleccion.quitar} `) }) });
        // En Revocar el principal es de uno en uno: la ficha larga sustituye a la elegida.
        await expect(fichas.filter({ hasText: TEXTOS.selector.estados.error })).toHaveCount(1);

        for (const ficha of await fichas.all()) {
          const medidas = await ficha.evaluate((li, quitar) => {
            const boton = [...li.querySelectorAll("button")].find((b) => b.getAttribute("aria-label")?.startsWith(`${quitar} `))!;
            const caja = (nodo: Element) => nodo.getBoundingClientRect();
            const resto = [...li.querySelectorAll("*")].filter((nodo) => !boton.contains(nodo) && !nodo.contains(boton) && caja(nodo).width > 0);
            const derechaTexto = Math.max(...resto.map((nodo) => caja(nodo).right));
            const x = caja(boton);
            const marco = caja(li);
            const solapa = resto.some((nodo) => {
              const r = caja(nodo);
              return Math.min(r.right, x.right) - Math.max(r.left, x.left) > 0 && Math.min(r.bottom, x.bottom) - Math.max(r.top, x.top) > 0;
            });
            return {
              aLaDerecha: x.left >= derechaTexto - 0.5,
              centrado: Math.abs((x.top + x.bottom) / 2 - (marco.top + marco.bottom) / 2),
              solapa,
              dentro: x.right <= marco.right + 0.5,
            };
          }, TEXTOS.seleccion.quitar);
          const contexto = `${pantalla.titulo}, ${ancho} px`;
          expect(medidas.aLaDerecha, `la × a la derecha del texto (${contexto})`).toBe(true);
          expect(medidas.centrado, `la × centrada en vertical (${contexto})`).toBeLessThanOrEqual(2);
          expect(medidas.solapa, `la × no se superpone al texto (${contexto})`).toBe(false);
          expect(medidas.dentro, `la × dentro de la ficha (${contexto})`).toBe(true);
        }
      }
    }
  });
});
