/**
 * Pruebas de navegador de la selección por nombres (change
 * fronted-mejorado-seleccion, tarea 6.9; specs `smart-selector` y
 * `grant-management-ui`).
 *
 * Corren contra el servidor local en modo de canales simulados, que resuelve
 * y busca con la lógica real sobre un workspace simulado (tarea 5.6).
 *
 * Sobre el pegado por menú contextual: Playwright no puede accionar el menú
 * nativo del navegador. Ese menú, igual que el atajo, entrega al campo un
 * evento `paste` con el contenido del portapapeles; la prueba entrega ese
 * mismo evento con un `DataTransfer` real, de modo que ejercita el mismo
 * camino del selector que el menú.
 */
import { expect, test, type Page } from "@playwright/test";

const T = {
  pasoPrincipales: "1. ¿A quién?",
  pasoObjetos: "2. ¿Sobre qué?",
  principales: "Principals",
  tipoObjeto: "Tipo de objeto",
  catalogo: "Catálogo",
  esquema: "Esquema",
  objetos: "Objetos",
  privilegios: "Privilegios",
  previsualizar: "Previsualizar",
  confirmar: "Confirmar y otorgar",
  explorar: "Explorar por catálogo",
  nombres: "Escribir o pegar nombres",
  valido: "Válido",
  conError: "Con error",
  avisoCambio: /Cambiamos a «Escribir o pegar nombres»/,
};

const entradaDe = (pagina: Page, etiqueta: string) => pagina.getByRole("textbox", { name: `Escribir o pegar nombres: ${etiqueta}` });
const fichasDe = (pagina: Page, paso: string) => pagina.getByRole("group", { name: paso }).getByRole("list", { name: "Elegidos" });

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

async function explorarTablasDeCore(pagina: Page) {
  await elegir(pagina, T.tipoObjeto, "tablas_vistas");
  await elegir(pagina, T.catalogo, "ventas");
  await elegir(pagina, T.esquema, "core");
}

async function pegarConMenuContextual(pagina: Page, etiqueta: string, texto: string) {
  const entrada = entradaDe(pagina, etiqueta);
  await entrada.click({ button: "right" });
  await pagina.keyboard.press("Escape");
  await entrada.evaluate((elemento, contenido) => {
    const datos = new DataTransfer();
    datos.setData("text/plain", contenido);
    elemento.dispatchEvent(new ClipboardEvent("paste", { clipboardData: datos, bubbles: true, cancelable: true }));
  }, texto);
}

test.describe("Selección por nombres", () => {
  test("pegar desde el portapapeles con el atajo valida cada nombre con su tipo", async ({ page, context }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    await page.goto("/#/otorgar");
    await page.evaluate((texto) => navigator.clipboard.writeText(texto), "ana.mora@empresa.com, analistas\ndario.paz@empresa.com");

    // El campo se habilita cuando llegan las reglas de separación.
    await expect(entradaDe(page, T.principales)).toBeEnabled();
    await entradaDe(page, T.principales).focus();
    await page.keyboard.press("ControlOrMeta+V");

    const fichas = fichasDe(page, T.pasoPrincipales);
    await expect(fichas.getByText(T.valido, { exact: true })).toHaveCount(3);
    await expect(fichas).toContainText("dario.paz@empresa.com");
    await expect(fichas).toContainText("Grupo");
  });

  test("pegar por el menú contextual crea fichas con su estado", async ({ page }) => {
    await page.goto("/#/otorgar");

    await pegarConMenuContextual(page, T.principales, "beto.solis@empresa.com;nadie@empresa.com");

    const fichas = fichasDe(page, T.pasoPrincipales);
    await expect(fichas.getByText(T.valido, { exact: true })).toHaveCount(1);
    await expect(fichas.getByText(T.conError, { exact: true })).toHaveCount(1);
  });

  test("pegar nombres completos explorando cambia de modo, lo avisa y combina lo elegido", async ({ page }) => {
    await page.goto("/#/otorgar");
    await explorarTablasDeCore(page);
    await marcar(page, T.objetos, "ventas.core.clientes");
    await expect(page.getByRole("button", { name: T.explorar })).toHaveAttribute("aria-pressed", "true");

    await pegarConMenuContextual(page, T.objetos, "ventas.core.pedidos\nventas.core.resumen_mensual");

    await expect(page.getByText(T.avisoCambio)).toBeVisible();
    await expect(page.getByRole("button", { name: T.nombres })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("combobox", { name: T.catalogo })).toBeHidden();
    await expect(fichasDe(page, T.pasoObjetos).getByText(T.valido, { exact: true })).toHaveCount(3);

    await page.getByRole("button", { name: T.explorar }).click();
    await expect(page.getByRole("combobox", { name: T.catalogo })).toBeVisible();
    await expect(fichasDe(page, T.pasoObjetos).getByRole("listitem")).toHaveCount(3);
  });

  test("una ficha con error se corrige en línea", async ({ page }) => {
    await page.goto("/#/otorgar");
    await elegir(page, T.tipoObjeto, "tablas_vistas");
    await page.getByRole("button", { name: T.nombres }).click();

    await pegarConMenuContextual(page, T.objetos, "ventas.core.clientez");
    await expect(fichasDe(page, T.pasoObjetos).getByText(T.conError, { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Corregir ventas.core.clientez" }).click();
    const edicion = page.getByRole("textbox", { name: "Corregir ventas.core.clientez" });
    await edicion.fill("ventas.core.clientes");
    await edicion.press("Enter");

    await expect(fichasDe(page, T.pasoObjetos).getByText(T.valido, { exact: true })).toBeVisible();
    await expect(fichasDe(page, T.pasoObjetos)).toContainText("ventas.core.clientes");
  });

  test("flujo N a M con principals mixtos y variantes de tablas hasta el reporte", async ({ page }) => {
    await page.goto("/#/otorgar");
    await marcar(page, T.principales, "ana.mora@empresa.com", "analistas");
    await explorarTablasDeCore(page);
    await marcar(page, T.objetos, "ventas.core.clientes", "ventas.core.resumen_mensual");
    await marcar(page, T.privilegios, "SELECT");

    await page.getByRole("button", { name: T.previsualizar }).click();
    const previsualizacion = page.getByRole("table", { name: "Previsualización de los ítems" });
    await expect(previsualizacion.locator("tbody tr")).toHaveCount(4);
    await expect(previsualizacion).toContainText("Vista materializada");

    await page.getByRole("button", { name: T.confirmar }).click();
    const reporte = page.getByRole("table", { name: "Resultado de cada ítem" });
    await expect(reporte.locator("tbody tr")).toHaveCount(4);
    await expect(reporte).toContainText("analistas");
    await expect(reporte).toContainText("Vista materializada");
    await expect(reporte).toContainText("Otorgado");
  });

  test("recorrido solo con teclado: elegir con casillas y quitar una ficha", async ({ page }) => {
    await page.goto("/#/otorgar");
    const disparador = page.getByRole("button", { name: new RegExp(`^${T.principales}`) });
    await expect(disparador).toBeEnabled();
    await disparador.focus();
    await page.keyboard.press("Enter");
    await page.keyboard.type("beto");
    const casilla = page.getByRole("checkbox", { name: "beto.solis@empresa.com", exact: true });
    for (let pulsaciones = 0; pulsaciones < 5 && !(await casilla.evaluate((elemento) => elemento === document.activeElement)); pulsaciones += 1) {
      await page.keyboard.press("Tab");
    }
    await page.keyboard.press("Space");
    await page.keyboard.press("Escape");

    const fichas = fichasDe(page, T.pasoPrincipales);
    await expect(fichas).toContainText("beto.solis@empresa.com");
    await fichas.getByRole("listitem").first().focus();
    await page.keyboard.press("Delete");
    await expect(fichas).toBeHidden();
  });

  test("con más de 10 fichas cada área muestra 10 y se desplaza sin alargar la página", async ({ page }) => {
    // Tarea 6.14 (design.md D13): el máximo de 10 llega de las reglas servidas.
    const nombres = (prefijo: string, cantidad: number) =>
      Array.from({ length: cantidad }, (_, indice) => `${prefijo}${String(indice + 1).padStart(2, "0")}`).join("\n");
    const desplazable = async (paso: string) =>
      fichasDe(page, paso).evaluate((area) => area.scrollHeight > area.clientHeight + 1);
    const altoPagina = () => page.evaluate(() => document.documentElement.scrollHeight);
    // Fichas cuya parte inferior queda dentro de la parte visible del área.
    const visiblesEnArea = (paso: string) =>
      fichasDe(page, paso).evaluate((area) => {
        const limite = area.getBoundingClientRect().bottom + 1;
        return Array.from(area.children).filter((ficha) => ficha.getBoundingClientRect().bottom <= limite).length;
      });

    await page.goto("/#/otorgar");
    await elegir(page, T.tipoObjeto, "tablas_vistas");
    await page.getByRole("button", { name: T.nombres }).click();

    // Con 10 fichas no hay barra propia.
    await pegarConMenuContextual(page, T.principales, nombres("persona", 10).replaceAll("\n", "@empresa.com\n") + "@empresa.com");
    await pegarConMenuContextual(page, T.objetos, nombres("ventas.core.tabla_", 10));
    await expect(fichasDe(page, T.pasoPrincipales).getByRole("listitem")).toHaveCount(10);
    await expect(fichasDe(page, T.pasoObjetos).getByRole("listitem")).toHaveCount(10);
    expect(await desplazable(T.pasoPrincipales)).toBe(false);
    expect(await desplazable(T.pasoObjetos)).toBe(false);

    // Con 12 fichas cada área muestra 10 completas y tiene barra propia.
    await pegarConMenuContextual(page, T.principales, "persona11@empresa.com\npersona12@empresa.com");
    await pegarConMenuContextual(page, T.objetos, "ventas.core.tabla_11\nventas.core.tabla_12");
    await expect(fichasDe(page, T.pasoPrincipales).getByRole("listitem")).toHaveCount(12);
    await expect(fichasDe(page, T.pasoObjetos).getByRole("listitem")).toHaveCount(12);
    await expect(fichasDe(page, T.pasoPrincipales)).toHaveAttribute("data-desplazable", "true");
    await expect(fichasDe(page, T.pasoObjetos)).toHaveAttribute("data-desplazable", "true");
    // Se espera a que terminen las validaciones: el ancho de las fichas cambia con su estado.
    await expect(page.getByText("Validando", { exact: true })).toHaveCount(0);
    expect(await desplazable(T.pasoPrincipales)).toBe(true);
    expect(await desplazable(T.pasoObjetos)).toBe(true);
    expect(await visiblesEnArea(T.pasoPrincipales)).toBe(10);
    expect(await visiblesEnArea(T.pasoObjetos)).toBe(10);

    // Añadir más fichas no alarga la página.
    const altoAntes = await altoPagina();
    await pegarConMenuContextual(page, T.objetos, nombres("ventas.core.extra_", 8));
    await expect(fichasDe(page, T.pasoObjetos).getByRole("listitem")).toHaveCount(20);
    await expect(page.getByText("Validando", { exact: true })).toHaveCount(0);
    expect(await altoPagina()).toBe(altoAntes);
  });
});
