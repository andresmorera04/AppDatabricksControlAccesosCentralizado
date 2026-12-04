/**
 * Pruebas de navegador de Otorgar accesos (tareas 8.5 y 8.6; adaptadas al
 * selector inteligente en el change fronted-mejorado-seleccion, tarea 6.9).
 *
 * Corren contra el servidor local en modo de canales simulados: el
 * descubrimiento ofrece datos de demostración (incluido un esquema con 300
 * tablas) y el pipeline real otorga sobre los canales simulados.
 */
import { expect, test, type Page } from "@playwright/test";

const T = {
  principales: "Principals",
  tipoObjeto: "Tipo de objeto",
  catalogo: "Catálogo",
  esquema: "Esquema",
  objetos: "Objetos",
  privilegios: "Privilegios",
  previsualizar: "Previsualizar",
  confirmar: "Confirmar y otorgar",
};

async function elegir(pagina: Page, etiqueta: string, valor: string) {
  const lista = pagina.getByRole("combobox", { name: etiqueta });
  await expect(lista.locator(`option[value="${valor}"]`)).toHaveCount(1);
  await expect(lista).toBeEnabled();
  await lista.selectOption(valor);
}

async function marcar(pagina: Page, etiqueta: string, ...opciones: string[]) {
  const disparador = pagina.getByRole("button", { name: new RegExp(`^${etiqueta}`) });
  await expect(disparador).toBeEnabled();
  await disparador.click();
  for (const opcion of opciones) await pagina.getByRole("checkbox", { name: opcion, exact: true }).check();
  await pagina.keyboard.press("Escape");
}

async function seleccionCompleta(pagina: Page) {
  await pagina.goto("/#/otorgar");
  await marcar(pagina, T.principales, "ana.mora@empresa.com");
  await elegir(pagina, T.tipoObjeto, "tablas_vistas");
  await elegir(pagina, T.catalogo, "ventas");
  await elegir(pagina, T.esquema, "core");
  await marcar(pagina, T.objetos, "ventas.core.clientes");
  await marcar(pagina, T.privilegios, "SELECT");
}

test.describe("Otorgar accesos", () => {
  test("flujo completo: selección, previsualización, confirmación y reporte", async ({ page }) => {
    await seleccionCompleta(page);

    await page.getByRole("button", { name: T.previsualizar }).click();
    const previsualizacion = page.getByRole("table", { name: "Previsualización de los ítems" });
    await expect(previsualizacion.getByRole("row").nth(1)).toContainText("Ejecutable");

    await page.getByRole("button", { name: T.confirmar }).click();
    const reporte = page.getByRole("table", { name: "Resultado de cada ítem" });
    await expect(reporte.getByRole("row").nth(1)).toContainText("Otorgado");
    await expect(reporte.getByRole("row").nth(1)).toContainText("ventas.core.clientes");
  });

  test("en un teléfono cada fila es una tarjeta legible sin desplazamiento horizontal", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await seleccionCompleta(page);
    // Dos objetos: es un lote, así que el resultado incluye los totales.
    await marcar(page, T.objetos, "ventas.core.pedidos");
    await page.getByRole("button", { name: T.previsualizar }).click();
    await page.getByRole("button", { name: T.confirmar }).click();
    const reporte = page.getByRole("table", { name: "Resultado de cada ítem" });
    await expect(reporte.getByRole("row").nth(1)).toContainText("Otorgado");

    const medidas = await reporte.evaluate((tabla) => {
      const contenedor = tabla.parentElement as HTMLElement;
      const celda = tabla.querySelector("tbody td") as HTMLElement;
      return {
        desbordeTabla: contenedor.scrollWidth - contenedor.clientWidth,
        desbordePagina: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        etiquetaVisible: getComputedStyle(celda, "::before").content,
        // La última celda de cada tarjeta no dibuja borde: lo cierra el de la tarjeta.
        bordesFinales: Array.from(tabla.querySelectorAll("tbody tr td:last-child")).map(
          (ultima) => getComputedStyle(ultima).borderBottomWidth,
        ),
      };
    });

    expect(medidas.desbordeTabla).toBeLessThanOrEqual(0);
    expect(medidas.desbordePagina).toBeLessThanOrEqual(0);
    expect(medidas.etiquetaVisible).toContain("Principal");
    expect(new Set(medidas.bordesFinales)).toEqual(new Set(["0px"]));
    await expect(page.getByRole("list", { name: "Totales por estado" })).toBeVisible();
  });

  test("la confirmación repetida ejecuta una sola vez", async ({ page }) => {
    await seleccionCompleta(page);
    await page.getByRole("button", { name: T.previsualizar }).click();
    const confirmar = page.getByRole("button", { name: T.confirmar });
    await expect(confirmar).toBeEnabled();

    const confirmaciones: string[] = [];
    page.on("request", (peticion) => {
      if (peticion.url().includes("/api/confirmaciones")) confirmaciones.push(peticion.url());
    });
    await confirmar.dblclick();

    await expect(page.getByRole("table", { name: "Resultado de cada ítem" })).toBeVisible();
    expect(confirmaciones).toHaveLength(1);
  });

  test("cambiar la selección tras previsualizar exige una nueva revisión", async ({ page }) => {
    await seleccionCompleta(page);
    await page.getByRole("button", { name: T.previsualizar }).click();
    await expect(page.getByRole("button", { name: T.confirmar })).toBeVisible();

    await marcar(page, T.privilegios, "MODIFY");

    await expect(page.getByRole("button", { name: T.confirmar })).toBeHidden();
    await expect(page.getByRole("table", { name: "Previsualización de los ítems" })).toBeHidden();
  });

  test("salir con una selección en curso pide confirmar el descarte", async ({ page }) => {
    await seleccionCompleta(page);

    await page.getByRole("button", { name: "Abrir el menú de navegación" }).click();
    await page.getByRole("dialog").getByRole("link", { name: "Inicio" }).click();

    const dialogo = page.getByRole("alertdialog");
    await expect(dialogo).toContainText("¿Descartar la selección en curso?");
    await dialogo.getByRole("button", { name: "Seguir aquí" }).click();
    await expect(page).toHaveURL(/#\/otorgar$/);
  });

  test("los mensajes de la pantalla están en español", async ({ page }) => {
    await page.goto("/#/otorgar");

    for (const texto of ["1. ¿A quién?", "2. ¿Sobre qué?", "3. ¿Con qué privilegios?"]) {
      await expect(page.getByRole("group", { name: texto })).toBeVisible();
    }
    await expect(page.getByRole("button", { name: T.previsualizar })).toBeDisabled();
  });

  test("un listado de cientos de opciones se virtualiza y se filtra sin bloquear", async ({ page }) => {
    await page.goto("/#/otorgar");
    await elegir(page, T.tipoObjeto, "tablas_vistas");
    await elegir(page, T.catalogo, "ventas");
    await elegir(page, T.esquema, "historico");
    const disparador = page.getByRole("button", { name: new RegExp(`^${T.objetos}`) });
    await expect(disparador).toBeEnabled();
    await disparador.click();

    const lista = page.getByRole("group", { name: T.objetos, exact: true });
    await expect(lista.getByRole("checkbox").first()).toBeVisible();
    const dibujadas = await lista.getByRole("checkbox").count();
    expect(dibujadas).toBeGreaterThan(0);
    expect(dibujadas).toBeLessThan(300);

    await lista.evaluate((elemento) => elemento.scrollTo({ top: elemento.scrollHeight }));
    await expect(lista.getByRole("checkbox", { name: "ventas.historico.tabla_300", exact: true })).toBeVisible();

    const inicio = Date.now();
    await page.getByRole("searchbox", { name: "Buscar" }).fill("tabla_29");
    // tabla_290 a tabla_299.
    await expect(lista.getByRole("checkbox")).toHaveCount(10);
    expect(Date.now() - inicio).toBeLessThan(1500);

    await lista.getByRole("checkbox", { name: "ventas.historico.tabla_295", exact: true }).check();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("group", { name: "2. ¿Sobre qué?" }).getByRole("list", { name: "Elegidos" })).toContainText(
      "ventas.historico.tabla_295",
    );
  });
});
