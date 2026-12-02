/**
 * Prueba de humo de las pruebas de navegador (tarea 3.3).
 *
 * Verifica que Playwright arranca los dos servidores locales y que el
 * navegador alcanza la salud del API a través del reenvío del servidor de
 * desarrollo de Vite, es decir, por el mismo origen que usará la interfaz.
 */
import { expect, test } from "@playwright/test";

test("la salud del API responde a través del servidor del frontend", async ({ page }) => {
  const respuesta = await page.goto("/api/salud");

  expect(respuesta?.status()).toBe(200);
  expect(await respuesta?.json()).toEqual({ estado: "operativo" });
});
