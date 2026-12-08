/**
 * Pruebas de navegador de Revocar accesos (change fronted-mejorado-revocar,
 * tarea 7.8).
 *
 * Corren contra el servidor local en modo de canales simulados (tarea 6.6):
 * un mundo simulado por proceso con privilegios vigentes de ambos planos, el
 * pipeline real de revocación y un privilegio cuya revocación rechaza el
 * canal (`MODIFY` de Ana sobre `ventas.core.clientes`), que produce el
 * resultado mixto.
 *
 * El mundo simulado es compartido por todas las pruebas, que corren en
 * paralelo: cada prueba que revoca usa filas que ninguna otra toca, y las
 * demás solo cancelan. El umbral de confirmación reforzada y la demora del
 * plano de control se fijan interceptando la respuesta en el navegador.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";
import { TEXTOS } from "../src/textos/es";
import { FILAS_LARGAS, ID_WAREHOUSE_LARGO, NOMBRE_WAREHOUSE_LARGO, servirInventarioLargo } from "./soporte/inventarioLargo";

const R = TEXTOS.revocar;
const C = R.confirmacion;
const ANA = "ana.mora@empresa.com";
const BETO = "beto.solis@empresa.com";
const BOTON_RETIRAR = /^Retirar \d+ privilegios?$/;
const MAXIMO_TABULACIONES = 30;

async function abrir(pagina: Page) {
  await pagina.goto("/#/revocar");
  await expect(pagina.getByRole("heading", { level: 1, name: TEXTOS.funciones.revocar.nombre })).toBeVisible();
}

async function elegirPrincipal(pagina: Page, principal: string, cerrar = true) {
  const disparador = pagina.getByRole("button", { name: new RegExp(`^${R.principal}`) });
  await expect(disparador).toBeEnabled();
  await disparador.click();
  // click y no check: con pendientes, el cambio espera al aviso de descarte.
  await pagina.getByRole("checkbox", { name: principal, exact: true }).click();
  if (cerrar) await pagina.keyboard.press("Escape");
}

const tabla = (pagina: Page) => pagina.getByRole("table", { name: R.tabla });
const escapar = (texto: string) => texto.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
/**
 * Nombre accesible de la casilla. El objeto se indica por su identificador: la
 * de un objeto del plano de control con nombre legible lo nombra como
 * `nombre (identificador)`.
 */
function nombreCasilla(privilegio: string, objeto: string, principal: string) {
  const [antes, despues] = R.casilla(privilegio, "\u0000", principal).split("\u0000").map(escapar);
  return new RegExp(`^${antes}(?:${escapar(objeto)}|.+ \\(${escapar(objeto)}\\))${despues}$`);
}
const casilla = (pagina: Page, privilegio: string, objeto: string, principal: string) =>
  tabla(pagina).getByRole("checkbox", { name: nombreCasilla(privilegio, objeto, principal) });
const fila = (pagina: Page, privilegio: string, objeto: string, principal: string) =>
  tabla(pagina)
    .getByRole("row")
    .filter({ has: pagina.getByRole("checkbox", { name: nombreCasilla(privilegio, objeto, principal) }) });
const mensaje = (pagina: Page) => pagina.getByRole("alertdialog", { name: C.titulo });

async function retirar(pagina: Page) {
  await pagina.getByRole("button", { name: BOTON_RETIRAR }).click();
  await expect(mensaje(pagina)).toBeVisible();
}

/** Pulsa Tab (o Mayús+Tab) hasta que el foco llega al control indicado. */
async function tabularHasta(pagina: Page, destino: Locator, atras = false) {
  for (let intento = 0; intento < MAXIMO_TABULACIONES; intento += 1) {
    if (await destino.evaluate((elemento) => elemento === document.activeElement)) return;
    await pagina.keyboard.press(atras ? "Shift+Tab" : "Tab");
  }
  await expect(destino).toBeFocused();
}

test.describe("Revocar accesos", () => {
  test("acceso desde el menú principal y desde el de hamburguesa, con la entrada destacada", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name: new RegExp(TEXTOS.funciones.revocar.nombre) }).click();
    await expect(page.getByRole("heading", { level: 1, name: TEXTOS.funciones.revocar.nombre })).toBeVisible();

    await page.getByRole("button", { name: TEXTOS.navegacion.abrirMenu }).click();
    const menu = page.getByRole("dialog", { name: TEXTOS.navegacion.tituloMenu });
    await expect(menu.getByRole("link", { name: TEXTOS.funciones.revocar.nombre })).toHaveAttribute("aria-current", "page");
    await menu.getByRole("link", { name: TEXTOS.funciones.otorgar.nombre }).click();
    await expect(page.getByRole("heading", { level: 1, name: TEXTOS.funciones.otorgar.nombre })).toBeVisible();

    await page.getByRole("button", { name: TEXTOS.navegacion.abrirMenu }).click();
    await page.getByRole("dialog", { name: TEXTOS.navegacion.tituloMenu }).getByRole("link", { name: TEXTOS.funciones.revocar.nombre }).click();
    await expect(page.getByRole("heading", { level: 1, name: TEXTOS.funciones.revocar.nombre })).toBeVisible();
  });

  test("revocación de una fila", async ({ page }) => {
    await abrir(page);
    await elegirPrincipal(page, BETO);
    const objetivo = casilla(page, "SELECT", "ventas.core.clientes", BETO);
    await expect(objetivo).toBeChecked();
    await objetivo.uncheck();
    await expect(fila(page, "SELECT", "ventas.core.clientes", BETO)).toContainText(R.estadosFila.pendiente);

    await retirar(page);
    await expect(mensaje(page)).toContainText(C.una("SELECT", "ventas.core.clientes", BETO));
    await mensaje(page).getByRole("button", { name: C.si }).click();

    await expect(fila(page, "SELECT", "ventas.core.clientes", BETO)).toContainText(R.estadosFila.revocada);
    await expect(objetivo).not.toBeChecked();
    await expect(page.getByText(R.totales(`${R.estadosResultado.revocado}: 1`))).toBeVisible();
  });

  test("revocación de un lote con resultado mixto", async ({ page }) => {
    await abrir(page);
    await elegirPrincipal(page, ANA);
    await casilla(page, "SELECT", "ventas.core.pedidos", ANA).uncheck();
    await casilla(page, "USE SCHEMA", "ventas.core", ANA).uncheck();
    await casilla(page, "MODIFY", "ventas.core.clientes", ANA).uncheck();
    await expect(page.getByRole("button", { name: BOTON_RETIRAR })).toHaveText(R.retirar(3));

    await retirar(page);
    await expect(mensaje(page)).toContainText(C.varias(3));
    await mensaje(page).getByRole("button", { name: C.si }).click();

    await expect(fila(page, "SELECT", "ventas.core.pedidos", ANA)).toContainText(R.estadosFila.revocada);
    await expect(fila(page, "USE SCHEMA", "ventas.core", ANA)).toContainText(R.estadosFila.revocada);
    await expect(casilla(page, "MODIFY", "ventas.core.clientes", ANA)).toBeChecked();
    await expect(page.getByText(new RegExp(`${R.estadosResultado.revocado}: 2, .+: 1`))).toBeVisible();
  });

  test("cancelación con «No» y con escape", async ({ page }) => {
    await abrir(page);
    await elegirPrincipal(page, ANA);
    const objetivo = casilla(page, "CAN_USE", "securitymanager", ANA);

    await objetivo.uncheck();
    await retirar(page);
    await expect(mensaje(page).getByRole("button", { name: C.no })).toBeFocused();
    await mensaje(page).getByRole("button", { name: C.no }).click();
    await expect(mensaje(page)).toBeHidden();
    await expect(objetivo).toBeChecked();

    await objetivo.uncheck();
    await retirar(page);
    await page.keyboard.press("Escape");
    await expect(mensaje(page)).toBeHidden();
    await expect(objetivo).toBeChecked();
    await expect(fila(page, "CAN_USE", "securitymanager", ANA)).not.toContainText(R.estadosFila.revocada);
  });

  test("confirmación reforzada", async ({ page }) => {
    await page.route("**/api/revocaciones/reglas", (ruta) =>
      ruta.fulfill({ json: { umbral_confirmacion_reforzada: 2, maximo_items_por_lote: 200 } }),
    );
    await abrir(page);
    await elegirPrincipal(page, ANA);
    await casilla(page, "SELECT", "ventas.core.clientes", ANA).uncheck();
    await casilla(page, "CAN_USE", "abc123def456", ANA).uncheck();
    await retirar(page);

    const si = mensaje(page).getByRole("button", { name: C.si });
    const cantidad = mensaje(page).getByRole("textbox", { name: C.reforzada(2) });
    await expect(si).toBeDisabled();
    await cantidad.fill("3");
    await expect(si).toBeDisabled();
    await cantidad.fill("2");
    await expect(si).toBeEnabled();

    await mensaje(page).getByRole("button", { name: C.no }).click();
    await expect(casilla(page, "SELECT", "ventas.core.clientes", ANA)).toBeChecked();
  });

  test("descarte de pendientes al cambiar la búsqueda", async ({ page }) => {
    await abrir(page);
    await elegirPrincipal(page, ANA);
    await casilla(page, "CAN_USE", "abc123def456", ANA).uncheck();

    await elegirPrincipal(page, BETO, false);
    const aviso = page.getByRole("alertdialog", { name: R.descarte.titulo });
    await expect(aviso).toBeVisible();
    await aviso.getByRole("button", { name: R.descarte.cancelar }).click();
    await expect(casilla(page, "CAN_USE", "abc123def456", ANA)).not.toBeChecked();

    await elegirPrincipal(page, BETO, false);
    await page.getByRole("alertdialog", { name: R.descarte.titulo }).getByRole("button", { name: R.descarte.confirmar }).click();
    // Fila de Beto que ninguna otra prueba revoca (el mundo simulado es compartido).
    await expect(casilla(page, "CAN_ATTACH_TO", "0123-456789-demo", BETO)).toBeVisible();
    await expect(page.getByText(R.estadosFila.pendiente)).toHaveCount(0);
    await expect(page.getByRole("button", { name: BOTON_RETIRAR })).toHaveAttribute("aria-disabled", "true");
  });

  test("recorrido solo con teclado con retorno de foco", async ({ page }) => {
    await abrir(page);
    await elegirPrincipal(page, "analistas");
    const filtro = page.getByRole("searchbox", { name: R.filtroTexto });
    const objetivo = casilla(page, "SELECT", "ventas.core.clientes", "analistas");
    const boton = page.getByRole("button", { name: BOTON_RETIRAR });
    await expect(objetivo).toBeChecked();

    // Cancelar con el teclado: el foco vuelve a la acción de retirar.
    await filtro.focus();
    await page.keyboard.type("clientes");
    await tabularHasta(page, objetivo);
    await page.keyboard.press("Space");
    await expect(objetivo).not.toBeChecked();
    await tabularHasta(page, boton, true);
    await page.keyboard.press("Enter");
    await expect(mensaje(page).getByRole("button", { name: C.no })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(mensaje(page)).toBeHidden();
    await expect(boton).toBeFocused();
    await expect(objetivo).toBeChecked();

    // Completar con el teclado.
    await tabularHasta(page, objetivo);
    await page.keyboard.press("Space");
    await tabularHasta(page, boton, true);
    await page.keyboard.press("Enter");
    await expect(mensaje(page).getByRole("button", { name: C.no })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(mensaje(page).getByRole("button", { name: C.si })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(fila(page, "SELECT", "ventas.core.clientes", "analistas")).toContainText(R.estadosFila.revocada);
  });

  test("carga conjunta de ambos planos", async ({ page }) => {
    await page.route("**/api/inventarios", async (ruta) => {
      const cuerpo = ruta.request().postDataJSON() as { planos: string[] };
      if (cuerpo.planos[0] === "control") await new Promise((resolver) => setTimeout(resolver, 1500));
      await ruta.continue();
    });
    await abrir(page);
    const respuestaDatos = page.waitForResponse(
      (respuesta) =>
        respuesta.url().endsWith("/api/inventarios") &&
        (respuesta.request().postDataJSON() as { planos: string[] }).planos[0] === "datos",
    );
    await elegirPrincipal(page, ANA);
    await respuestaDatos;
    // El plano de datos ya llegó, pero mientras el de control sigue demorado no se ve ninguna fila.
    await expect(page.getByText(R.buscando)).toBeVisible();
    await expect(tabla(page)).toBeHidden();
    await expect(casilla(page, "SELECT", "ventas.core.clientes", ANA)).toBeHidden();
    // Ambos planos aparecen juntos.
    await expect(casilla(page, "CAN_USE", "securitymanager", ANA)).toBeVisible();
    await expect(casilla(page, "SELECT", "ventas.core.clientes", ANA)).toBeVisible();
    await expect(page.getByText(R.buscando)).toBeHidden();
  });

  test("objeto del plano de control con nombre: nombre con el identificador debajo, también en el mensaje", async ({ page }) => {
    await abrir(page);
    await elegirPrincipal(page, ANA);
    const celda = fila(page, "CAN_USE", "abc123def456", ANA).getByRole("cell").nth(2);
    await expect(celda.getByText("Warehouse de ventas", { exact: true })).toBeVisible();
    await expect(celda.getByText("abc123def456", { exact: true })).toBeVisible();
    // Sin nombre distinto del identificador (la App): solo el identificador.
    await expect(fila(page, "CAN_USE", "securitymanager", ANA).getByRole("cell").nth(2).locator("[data-rol=valor]")).toHaveText("securitymanager");
    await expect(fila(page, "CAN_ATTACH_TO", "0123-456789-demo", BETO)).toHaveCount(0);

    // El mensaje nombra el objeto por su nombre (la clasificación no lo trae: sale del inventario).
    await casilla(page, "CAN_USE", "abc123def456", ANA).uncheck();
    await retirar(page);
    await expect(mensaje(page)).toContainText(C.una("CAN_USE", R.objetoConNombre("Warehouse de ventas", "abc123def456"), ANA));
    await mensaje(page).getByRole("button", { name: C.no }).click();
    await expect(casilla(page, "CAN_USE", "abc123def456", ANA)).toBeChecked();
  });

  test("pantalla estrecha: columnas visibles, alineadas y sin texto cortado", async ({ page }) => {
    await servirInventarioLargo(page);
    // Desde 30rem: tabla de cinco columnas. Por debajo, filas tipo tarjeta (prueba siguiente).
    for (const tamano of [
      { width: 800, height: 1280 },
      { width: 1280, height: 800 },
    ]) {
      await page.setViewportSize(tamano);
      // Carga limpia en cada tamaño (cambiar solo el fragmento no recargaría la pantalla).
      await page.goto("about:blank");
      await abrir(page);
      await elegirPrincipal(page, ANA);
      await expect(tabla(page).getByRole("row")).toHaveCount(FILAS_LARGAS + 1);

      // Objeto del plano de control: su nombre y, debajo, su identificador.
      const celdaWarehouse = fila(page, "CAN_USE", ID_WAREHOUSE_LARGO, "ana.mora.gonzalez@empresa-de-ejemplo.com").getByRole("cell").nth(2);
      await expect(celdaWarehouse.locator("[data-rol=valor]")).toHaveText(`${NOMBRE_WAREHOUSE_LARGO}${ID_WAREHOUSE_LARGO}`);

      const geometria = await tabla(page).evaluate((elemento) => {
        const TOLERANCIA = 1;
        const raiz = document.documentElement;
        const caja = (nodo: Element) => nodo.getBoundingClientRect();
        // Caja del texto de una celda (lo que realmente se dibuja).
        const cajaTexto = (nodo: Element) => {
          const rango = document.createRange();
          rango.selectNodeContents(nodo);
          return rango.getBoundingClientRect();
        };
        const problemas: string[] = [];
        if (raiz.scrollWidth > raiz.clientWidth) problemas.push(`desplazamiento horizontal: ${raiz.scrollWidth} > ${raiz.clientWidth}`);

        const encabezados = [...elemento.querySelectorAll("thead th")];
        if (encabezados.length !== 5) problemas.push(`encabezados: ${encabezados.length}`);
        const ancho = window.innerWidth;
        for (const th of encabezados) {
          const r = caja(th);
          if (r.width <= 0 || r.left < -TOLERANCIA || r.right > ancho + TOLERANCIA) problemas.push(`encabezado fuera de la vista: ${th.textContent}`);
          const t = cajaTexto(th);
          if (th.scrollWidth > th.clientWidth || t.left < r.left - TOLERANCIA || t.right > r.right + TOLERANCIA)
            problemas.push(`encabezado cortado: ${th.textContent}`);
        }

        const filas = [...elemento.querySelectorAll("tbody tr")].filter((tr) => tr.children.length === 5);
        const celdas = filas.flatMap((tr) => [...tr.children]);
        for (const tr of filas) {
          [...tr.children].forEach((td, columna) => {
            const r = caja(td);
            const t = cajaTexto(td);
            if (td.scrollWidth > td.clientWidth || t.left < r.left - TOLERANCIA || t.right > r.right + TOLERANCIA)
              problemas.push(`texto fuera de su celda: ${td.textContent}`);
            for (const hijo of td.querySelectorAll("*")) {
              const h = caja(hijo);
              if (h.width > 0 && (h.left < r.left - TOLERANCIA || h.right > r.right + TOLERANCIA)) problemas.push(`contenido fuera de su celda: ${td.textContent}`);
            }
            const cabecera = caja(encabezados[columna]!);
            if (Math.abs(cabecera.left - r.left) > TOLERANCIA || Math.abs(cabecera.width - r.width) > TOLERANCIA)
              problemas.push(`columna ${columna} desalineada: ${cabecera.left}/${cabecera.width} frente a ${r.left}/${r.width}`);
          });
        }
        for (let i = 0; i < celdas.length; i += 1) {
          for (let j = i + 1; j < celdas.length; j += 1) {
            const a = caja(celdas[i]!);
            const b = caja(celdas[j]!);
            const solapeX = Math.min(a.right, b.right) - Math.max(a.left, b.left);
            const solapeY = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
            if (solapeX > TOLERANCIA && solapeY > TOLERANCIA) problemas.push(`celdas superpuestas: ${celdas[i]!.textContent} / ${celdas[j]!.textContent}`);
          }
        }
        return problemas;
      });
      expect(geometria, `${tamano.width}×${tamano.height}`).toEqual([]);
    }
  });

  test("ancho de teléfono: filas tipo tarjeta alineadas y sin palabras partidas", async ({ page }) => {
    await servirInventarioLargo(page);
    for (const tamano of [
      { width: 360, height: 800 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(tamano);
      await page.goto("about:blank");
      await abrir(page);
      await elegirPrincipal(page, ANA);
      await expect(tabla(page).getByRole("row")).toHaveCount(FILAS_LARGAS + 1);
      // La semántica de tabla se conserva para los lectores de pantalla.
      await expect(tabla(page).getByRole("columnheader")).toHaveCount(5);
      await expect(tabla(page).getByRole("cell")).toHaveCount(FILAS_LARGAS * 5);
      await expect(casilla(page, "CAN_USE", ID_WAREHOUSE_LARGO, "ana.mora.gonzalez@empresa-de-ejemplo.com")).toBeVisible();

      const problemas = await tabla(page).evaluate((elemento) => {
        const TOLERANCIA = 1;
        const SEPARADORES = " .@_-(/";
        const raiz = document.documentElement;
        const caja = (nodo: Element) => nodo.getBoundingClientRect();
        const solapan = (a: DOMRect, b: DOMRect) =>
          Math.min(a.right, b.right) - Math.max(a.left, b.left) > TOLERANCIA &&
          Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > TOLERANCIA;
        const dentro = (a: DOMRect, b: DOMRect) =>
          a.left >= b.left - TOLERANCIA && a.right <= b.right + TOLERANCIA && a.top >= b.top - TOLERANCIA && a.bottom <= b.bottom + TOLERANCIA;
        const problemas: string[] = [];
        if (raiz.scrollWidth > raiz.clientWidth) problemas.push(`desplazamiento horizontal: ${raiz.scrollWidth} > ${raiz.clientWidth}`);

        // Barra de ordenación: botones visibles, dentro de la vista y sin superponerse.
        const botones = [...elemento.querySelectorAll("thead button")].map(caja);
        botones.forEach((b, i) => {
          if (b.width <= 0 || b.left < -TOLERANCIA || b.right > window.innerWidth + TOLERANCIA) problemas.push(`botón de ordenar fuera de la vista: ${i}`);
          botones.slice(i + 1).forEach((otro) => solapan(b, otro) && problemas.push(`botones de ordenar superpuestos: ${i}`));
        });

        /** Saltos de línea dentro de una palabra: solo se admiten tras un separador o en un espacio. */
        const palabrasPartidas = (nodo: Element) => {
          const recorrido = document.createTreeWalker(nodo, NodeFilter.SHOW_TEXT);
          let anterior: { caracter: string; arriba: number; alto: number } | null = null;
          let huboEspacio = false;
          let bloqueAnterior: Element | null = null;
          const partidas: string[] = [];
          // Bloque que contiene un texto: entre bloques distintos (nombre e identificador) el salto es legítimo.
          const bloqueDe = (texto: Text) => {
            let actual = texto.parentElement;
            while (actual && actual !== nodo && getComputedStyle(actual).display.startsWith("inline")) actual = actual.parentElement;
            return actual;
          };
          for (let texto = recorrido.nextNode() as Text | null; texto; texto = recorrido.nextNode() as Text | null) {
            const bloque = bloqueDe(texto);
            if (bloque !== bloqueAnterior) {
              anterior = null;
              bloqueAnterior = bloque;
            }
            for (let i = 0; i < texto.length; i += 1) {
              const caracter = texto.data[i]!;
              if (/\s/.test(caracter)) {
                huboEspacio = true;
                continue;
              }
              const rango = document.createRange();
              rango.setStart(texto, i);
              rango.setEnd(texto, i + 1);
              const r = rango.getBoundingClientRect();
              if (r.width === 0 && r.height === 0) continue;
              if (anterior && r.top > anterior.arriba + anterior.alto / 2 && !huboEspacio && !SEPARADORES.includes(anterior.caracter))
                partidas.push(`${nodo.textContent} (entre «${anterior.caracter}» y «${caracter}»)`);
              anterior = { caracter, arriba: r.top, alto: r.height };
              huboEspacio = false;
            }
          }
          return partidas;
        };

        const tarjetas = [...elemento.querySelectorAll("tbody tr")].filter((tr) => tr.children.length === 5);
        const columnas: { etiqueta: number[]; valor: number[] } = { etiqueta: [], valor: [] };
        tarjetas.forEach((tr, indice) => {
          const marco = caja(tr);
          if (marco.right > window.innerWidth + TOLERANCIA) problemas.push(`tarjeta ${indice} fuera de la vista`);
          const piezas: Element[] = [];
          const casilla = tr.querySelector("input[type=checkbox]");
          if (casilla) piezas.push(casilla);
          piezas.push(...tr.children[0]!.querySelectorAll("span"));
          [...tr.children].slice(1).forEach((td, columna) => {
            const etiqueta = td.querySelector("[data-rol=etiqueta]");
            const valor = td.querySelector("[data-rol=valor]");
            if (!etiqueta || !valor || caja(etiqueta).width <= 0) {
              problemas.push(`tarjeta ${indice}, columna ${columna + 1}: sin etiqueta o sin valor`);
              return;
            }
            columnas.etiqueta.push(caja(etiqueta).left);
            columnas.valor.push(caja(valor).left);
            piezas.push(etiqueta, valor);
          });
          for (const pieza of piezas) {
            if (!dentro(caja(pieza), marco)) problemas.push(`tarjeta ${indice}: contenido fuera de la tarjeta: ${pieza.textContent}`);
            problemas.push(...palabrasPartidas(pieza).map((partida) => `tarjeta ${indice}: palabra partida: ${partida}`));
          }
          piezas.forEach((a, i) =>
            piezas.slice(i + 1).forEach((b) => {
              if (!a.contains(b) && !b.contains(a) && solapan(caja(a), caja(b))) problemas.push(`tarjeta ${indice}: superpuestos «${a.textContent}» y «${b.textContent}»`);
            }),
          );
          tarjetas.slice(indice + 1).forEach((otra, j) => solapan(marco, caja(otra)) && problemas.push(`tarjetas ${indice} y ${indice + j + 1} superpuestas`));
        });
        for (const [nombre, posiciones] of Object.entries(columnas)) {
          if (posiciones.length && Math.max(...posiciones) - Math.min(...posiciones) > TOLERANCIA)
            problemas.push(`columna de ${nombre} desalineada: ${Math.min(...posiciones)}…${Math.max(...posiciones)}`);
        }
        if (columnas.valor.length && Math.min(...columnas.valor) <= Math.max(...columnas.etiqueta)) problemas.push("valor no está a la derecha de la etiqueta");
        return problemas;
      });
      expect(problemas, `${tamano.width}×${tamano.height}`).toEqual([]);
    }
  });
});
