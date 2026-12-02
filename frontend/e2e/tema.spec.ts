/**
 * Prueba de navegador de la marca visual (tarea 4.8).
 *
 * Recorre el camino completo: el navegador carga la interfaz, pide el tema al
 * API a través del reenvío de Vite y lo aplica como variables de estilo. El
 * color primario esperado se lee del archivo de propiedades, no se escribe en
 * la prueba.
 */
import { expect, test } from "@playwright/test";
import propiedades from "../../config/app_properties.json" with { type: "json" };

const marcaVisual = propiedades.marca_visual;

const PRIMARIO_CONFIGURADO = marcaVisual.paleta_colores.find((elemento) => elemento.rol === "primario")?.color;

test("aplica el color primario del archivo de propiedades", async ({ page }) => {
  await page.goto("/");

  await expect
    .poll(() =>
      page.evaluate(() =>
        getComputedStyle(document.documentElement).getPropertyValue("--color-primario").trim(),
      ),
    )
    .toBe(PRIMARIO_CONFIGURADO);
});

test("el encabezado muestra el logo o, en su defecto, el nombre de la aplicación", async ({ page }) => {
  await page.goto("/");

  const encabezado = page.getByRole("banner");
  await expect(
    encabezado.getByRole("img", { name: marcaVisual.logo.texto_alternativo }).or(
      encabezado.getByText(marcaVisual.nombre_aplicacion),
    ),
  ).toBeVisible();
});

test("las variables tipográficas incluyen el respaldo genérico", async ({ page }) => {
  await page.goto("/");

  await expect
    .poll(() =>
      page.evaluate(() =>
        getComputedStyle(document.documentElement).getPropertyValue("--fuente-cuerpo"),
      ),
    )
    .toContain("sans-serif");
});

test("el encabezado es opaco y no transparenta el contenido al desplazar", async ({ page }) => {
  await page.goto("/");
  const encabezado = page.getByRole("banner");
  await expect(encabezado).toBeVisible();

  const estilo = await encabezado.evaluate((elemento) => {
    const calculado = getComputedStyle(elemento);
    const fondoDeLaPaleta = getComputedStyle(document.documentElement).getPropertyValue("--color-fondo").trim();
    const muestra = document.createElement("div");
    muestra.style.backgroundColor = fondoDeLaPaleta;
    document.body.appendChild(muestra);
    const fondoEsperado = getComputedStyle(muestra).backgroundColor;
    muestra.remove();
    return { fondo: calculado.backgroundColor, fondoEsperado, desenfoque: calculado.backdropFilter };
  });

  // Un color con canal alfa (rgba, color-mix con transparencia) dejaría ver lo que pasa por debajo.
  expect(estilo.fondo).toBe(estilo.fondoEsperado);
  expect(estilo.fondo).not.toMatch(/rgba|\/ ?0?\.\d/);
  expect(estilo.desenfoque).toBe("none");
});
