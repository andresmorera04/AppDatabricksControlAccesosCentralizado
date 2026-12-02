/**
 * Pruebas de navegador de la navegación y la composición adaptable (tarea
 * 7.6, spec `ui-navigation` «Menú de hamburguesa», «Navegación sin pérdida de
 * trabajo no advertida» y «Adaptación al ancho de la pantalla»).
 *
 * Corren contra el servidor local en modo de canales simulados, con la
 * identidad simulada que añade el reenvío de Vite.
 */
import { expect, test, type Page } from "@playwright/test";

const ANCHOS = [
  { nombre: "escritorio", width: 1440, height: 900 },
  { nombre: "portátil", width: 1024, height: 768 },
  { nombre: "tableta", width: 768, height: 1024 },
] as const;

const ABRIR_MENU = "Abrir el menú de navegación";
const OTORGAR = "Otorgar accesos";

async function sinDesbordeHorizontal(pagina: Page) {
  const medidas = await pagina.evaluate(() => ({
    contenido: document.documentElement.scrollWidth,
    ventana: document.documentElement.clientWidth,
  }));
  expect(medidas.contenido).toBeLessThanOrEqual(medidas.ventana);
}

for (const ancho of ANCHOS) {
  test.describe(`navegación en ${ancho.nombre}`, () => {
    test.use({ viewport: { width: ancho.width, height: ancho.height } });

    test("menú principal sin desborde y con las funciones alcanzables", async ({ page }) => {
      await page.goto("/");

      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByRole("link", { name: new RegExp(OTORGAR) })).toBeVisible();
      await sinDesbordeHorizontal(page);
    });

    test("el menú de hamburguesa lleva a la función y vuelve al inicio", async ({ page }) => {
      await page.goto("/");

      await page.getByRole("button", { name: ABRIR_MENU }).click();
      await page.getByRole("dialog").getByRole("link", { name: OTORGAR }).click();
      await expect(page.getByRole("heading", { level: 1, name: OTORGAR })).toBeVisible();
      await expect(page).toHaveURL(/#\/otorgar$/);
      await sinDesbordeHorizontal(page);

      await page.getByRole("button", { name: ABRIR_MENU }).click();
      await expect(page.getByRole("dialog").getByRole("link", { name: OTORGAR })).toHaveAttribute("aria-current", "page");
      await page.getByRole("dialog").getByRole("link", { name: "Inicio" }).click();
      await expect(page.getByRole("dialog")).toBeHidden();
      await expect(page.getByRole("link", { name: new RegExp(OTORGAR) })).toBeVisible();
    });
  });
}

test("el contenido queda centrado con márgenes simétricos en escritorio", async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  await page.goto("/");

  const caja = await page.locator("main").boundingBox();
  expect(caja).not.toBeNull();
  const izquierda = caja!.x;
  const derecha = 1600 - (caja!.x + caja!.width);
  expect(Math.abs(izquierda - derecha)).toBeLessThanOrEqual(2);
  expect(izquierda).toBeGreaterThan(0);
});

test("recargar en la pantalla de otorgamiento la vuelve a mostrar sin error", async ({ page }) => {
  await page.goto("/#/otorgar");
  await page.reload();

  await expect(page.getByRole("heading", { level: 1, name: OTORGAR })).toBeVisible();
});

test("el menú de hamburguesa se usa con el teclado y escape devuelve el foco", async ({ page }) => {
  await page.goto("/");
  const boton = page.getByRole("button", { name: ABRIR_MENU });

  await boton.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Escape");

  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(boton).toBeFocused();
});
