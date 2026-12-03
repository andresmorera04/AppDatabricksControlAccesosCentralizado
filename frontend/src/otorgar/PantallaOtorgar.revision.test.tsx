/**
 * Pruebas de la previsualización, la confirmación y el reporte (tareas 8.3 y
 * 8.4; spec `grant-management-ui` «Previsualización del split ejecutable y
 * bloqueado», «Confirmación explícita y revalidación al ejecutar»,
 * «Resultados parciales y reporte final por ítem» y «Motivo comprensible»;
 * change fronted-mejorado-seleccion, tareas 6.6 y 6.7: etiqueta de los
 * service principals y variante real de cada objeto).
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TEXTOS } from "../textos/es";
import { InstalarServidor, Pendiente, type Manejador } from "./pruebas/servidorSimulado";
import { RenderizarPantalla } from "./pruebas/renderizar";

const T = TEXTOS.otorgar;
const R = TEXTOS.revision;

function fila(estado: string, privilegio = "CAN_USE", extra: Record<string, unknown> = {}) {
  return {
    principal_identificador: "ana@empresa.com",
    principal_tipo: "usuario",
    privilegio,
    objeto_identificador: "abc123",
    objeto_tipo: "sql_warehouse",
    estado,
    detalle: null,
    trazabilidad: [],
    privilegio_requerido: null,
    privilegio_faltante: null,
    indicacion: null,
    motivo: null,
    ...extra,
  };
}

const PREVISUALIZACION_MIXTA: Manejador = () => [
  200,
  {
    id_previsualizacion: "p1",
    filas: [
      fila("ejecutable", "CAN_USE", { indicacion: "no determinada; decide Unity Catalog" }),
      fila("privilegios_insuficientes", "CAN_MONITOR", { motivo: "Rechazo por autoridad: no administras el warehouse." }),
    ],
    totales: { ejecutables: 1, bloqueados: 1 },
  },
];

async function elegir(etiqueta: string, valor: string) {
  const lista = await screen.findByRole("combobox", { name: etiqueta });
  await waitFor(() => expect(lista.querySelector(`option[value="${valor}"]`)).not.toBeNull());
  await waitFor(() => expect(lista).toBeEnabled());
  await userEvent.selectOptions(lista, valor);
}

async function marcar(etiqueta: string, ...opciones: string[]) {
  const boton = await screen.findByRole("button", { name: new RegExp(`^${etiqueta}`) });
  await waitFor(() => expect(boton).toBeEnabled());
  await userEvent.click(boton);
  for (const opcion of opciones) {
    await userEvent.click(await screen.findByRole("checkbox", { name: new RegExp(`^${opcion.replace(/[.()]/g, "\\$&")}`) }));
  }
  await userEvent.keyboard("{Escape}");
}

async function completarYPrevisualizar() {
  await marcar(T.principales, "ana@empresa.com");
  await elegir(T.tipoObjeto, "sql_warehouse");
  await marcar(T.objetos, "Warehouse de ventas (abc123)");
  await marcar(T.privilegios, "CAN_USE", "CAN_MONITOR");
  const boton = screen.getByRole("button", { name: T.previsualizar });
  await waitFor(() => expect(boton).toBeEnabled());
  await userEvent.click(boton);
}

describe("PantallaOtorgar: revisión", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("previsualiza ejecutables y bloqueados con su motivo y su indicación", async () => {
    InstalarServidor({ "api/previsualizaciones": PREVISUALIZACION_MIXTA });
    RenderizarPantalla();

    await completarYPrevisualizar();

    const tabla = await screen.findByRole("table", { name: R.tablaPrevisualizacion });
    const filas = within(tabla).getAllByRole("row").slice(1);
    expect(filas).toHaveLength(2);
    expect(filas[0]).toHaveTextContent(R.estados.ejecutable);
    expect(filas[0]).toHaveTextContent("no determinada; decide Unity Catalog");
    expect(filas[1]).toHaveTextContent(R.estados.privilegios_insuficientes);
    expect(filas[1]).toHaveTextContent("Rechazo por autoridad");
    expect(screen.getByText(R.resumenPrevisualizacion(1, 1))).toBeInTheDocument();
    expect(screen.getByRole("button", { name: R.confirmar })).toBeEnabled();
  });

  it("si todo queda bloqueado no ofrece confirmar y lo explica", async () => {
    InstalarServidor({
      "api/previsualizaciones": () => [200, { id_previsualizacion: null, filas: [fila("privilegios_insuficientes")], totales: { ejecutables: 0, bloqueados: 1 } }],
    });
    RenderizarPantalla();

    await completarYPrevisualizar();

    expect(await screen.findByText(R.ningunoEjecutable)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: R.confirmar })).not.toBeInTheDocument();
  });

  it("cambiar la selección tras previsualizar retira la previsualización", async () => {
    InstalarServidor({ "api/previsualizaciones": PREVISUALIZACION_MIXTA });
    RenderizarPantalla();
    await completarYPrevisualizar();
    await screen.findByRole("table", { name: R.tablaPrevisualizacion });

    await userEvent.click(screen.getByRole("button", { name: `${TEXTOS.seleccion.quitar} CAN_MONITOR` }));

    expect(screen.queryByRole("table", { name: R.tablaPrevisualizacion })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: R.confirmar })).not.toBeInTheDocument();
  });

  it("confirmar ejecuta una sola vez y presenta el reporte", async () => {
    const confirmacion = Pendiente();
    const servidor = InstalarServidor({ "api/previsualizaciones": PREVISUALIZACION_MIXTA, "api/confirmaciones": () => confirmacion.promesa });
    RenderizarPantalla();
    await completarYPrevisualizar();
    const confirmar = await screen.findByRole("button", { name: R.confirmar });

    await userEvent.click(confirmar);
    expect(screen.getByRole("button", { name: R.confirmando })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: R.confirmando }));
    confirmacion.resolver([200, { filas: [fila("otorgado")], totales: null }]);

    const reporte = await screen.findByRole("table", { name: R.tablaReporte });
    expect(within(reporte).getAllByRole("row").slice(1)[0]).toHaveTextContent(R.estados.otorgado);
    expect(servidor.mock.calls.filter(([ruta]) => String(ruta).startsWith("api/confirmaciones"))).toHaveLength(1);
    expect(screen.queryByRole("button", { name: R.confirmar })).not.toBeInTheDocument();
  });

  it("cada celda de las tablas lleva el nombre de su columna para la vista de teléfono", async () => {
    InstalarServidor({
      "api/previsualizaciones": PREVISUALIZACION_MIXTA,
      "api/confirmaciones": () => [200, { filas: [fila("otorgado")], totales: null }],
    });
    RenderizarPantalla();
    await completarYPrevisualizar();
    const columnas = [R.columnaPrincipal, R.columnaPrivilegio, R.columnaObjeto, R.columnaEstado, R.columnaDetalle];

    for (const nombreTabla of [R.tablaPrevisualizacion]) {
      const tabla = await screen.findByRole("table", { name: nombreTabla });
      for (const filaTabla of within(tabla).getAllByRole("row").slice(1)) {
        const etiquetas = within(filaTabla).getAllByRole("cell").map((celda) => celda.getAttribute("data-etiqueta"));
        expect(etiquetas).toEqual(columnas);
      }
    }
    await userEvent.click(await screen.findByRole("button", { name: R.confirmar }));
    const reporte = await screen.findByRole("table", { name: R.tablaReporte });
    const [, primeraFila] = within(reporte).getAllByRole("row");
    expect(primeraFila).toBeDefined();
    const celdas = within(primeraFila as HTMLElement).getAllByRole("cell");
    expect(celdas.map((celda) => celda.getAttribute("data-etiqueta"))).toEqual(columnas);
  });

  it("una previsualización que ya no es vigente se avisa y se retira", async () => {
    InstalarServidor({
      "api/previsualizaciones": PREVISUALIZACION_MIXTA,
      "api/confirmaciones": () => [409, { codigo: "previsualizacion_no_vigente", mensaje: "La previsualización ya no está vigente. Previsualiza de nuevo." }],
    });
    RenderizarPantalla();
    await completarYPrevisualizar();

    await userEvent.click(await screen.findByRole("button", { name: R.confirmar }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Previsualiza de nuevo");
    expect(screen.queryByRole("table", { name: R.tablaPrevisualizacion })).not.toBeInTheDocument();
  });

  it("un objeto que desapareció antes de confirmar se nombra en el aviso", async () => {
    InstalarServidor({
      "api/previsualizaciones": PREVISUALIZACION_MIXTA,
      "api/confirmaciones": () => [409, { codigo: "objeto_no_disponible", mensaje: "No se ejecutó nada porque ya no está disponible: abc123." }],
    });
    RenderizarPantalla();
    await completarYPrevisualizar();

    await userEvent.click(await screen.findByRole("button", { name: R.confirmar }));

    expect(await screen.findByRole("alert")).toHaveTextContent("ya no está disponible: abc123");
  });

  it("una selección que el servidor rechaza se explica en español", async () => {
    InstalarServidor({
      "api/previsualizaciones": () => [422, { codigo: "solicitud_no_valida", mensaje: "La solicitud de grants requiere al menos un principal." }],
    });
    RenderizarPantalla();

    await completarYPrevisualizar();

    expect(await screen.findByRole("alert")).toHaveTextContent("requiere al menos un principal");
  });

  it("el reporte de un lote muestra los totales por estado, incluidos los ceros", async () => {
    InstalarServidor({
      "api/previsualizaciones": PREVISUALIZACION_MIXTA,
      "api/confirmaciones": () => [
        200,
        {
          filas: [fila("otorgado"), fila("fallido", "CAN_MONITOR", { motivo: "Fallo técnico al otorgar CAN_MONITOR sobre abc123." })],
          totales: { total_items: 2, totales_por_estado: { otorgado: 1, fallido: 1, privilegios_insuficientes: 0 } },
        },
      ],
    });
    RenderizarPantalla();
    await completarYPrevisualizar();

    await userEvent.click(await screen.findByRole("button", { name: R.confirmar }));

    const resumen = await screen.findByRole("list", { name: R.totales });
    expect(resumen).toHaveTextContent(R.totalItems(2));
    expect(resumen).toHaveTextContent(`${R.estados.otorgado}: 1`);
    expect(resumen).toHaveTextContent(`${R.estados.fallido}: 1`);
    expect(resumen).toHaveTextContent(`${R.estados.privilegios_insuficientes}: 0`);
    expect(screen.getByText(/Fallo técnico al otorgar CAN_MONITOR/)).toBeInTheDocument();
  });

  it("nueva solicitud limpia la selección y el reporte", async () => {
    InstalarServidor({
      "api/previsualizaciones": PREVISUALIZACION_MIXTA,
      "api/confirmaciones": () => [200, { filas: [fila("otorgado")], totales: null }],
    });
    RenderizarPantalla();
    await completarYPrevisualizar();
    await userEvent.click(await screen.findByRole("button", { name: R.confirmar }));

    await userEvent.click(await screen.findByRole("button", { name: R.nuevaSolicitud }));

    expect(screen.queryByRole("table", { name: R.tablaReporte })).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: TEXTOS.seleccion.elegidos })).not.toBeInTheDocument();
  });

  it("la previsualización y el reporte muestran la etiqueta del service principal y la variante del objeto", async () => {
    const sp = "11111111-2222-3333-4444-555555555555";
    const filaSp = fila("ejecutable", "SELECT", {
      principal_identificador: sp,
      principal_tipo: "service_principal",
      principal_etiqueta: `${sp} (SP-Databricks-Jobs)`,
      objeto_identificador: "ventas.core.resumen",
      objeto_tipo: "vista_materializada",
    });
    InstalarServidor({
      "api/previsualizaciones": () => [200, { id_previsualizacion: "p1", filas: [filaSp], totales: { ejecutables: 1, bloqueados: 0 } }],
      "api/confirmaciones": () => [200, { filas: [{ ...filaSp, estado: "otorgado" }], totales: null }],
    });
    RenderizarPantalla();
    await completarYPrevisualizar();

    const previsualizacion = await screen.findByRole("table", { name: R.tablaPrevisualizacion });
    expect(within(previsualizacion).getByText(`${sp} (SP-Databricks-Jobs)`)).toBeInTheDocument();
    expect(within(previsualizacion).getByText(TEXTOS.tiposObjeto.vista_materializada)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: R.confirmar }));
    const reporte = await screen.findByRole("table", { name: R.tablaReporte });
    expect(within(reporte).getByText(`${sp} (SP-Databricks-Jobs)`)).toBeInTheDocument();
    expect(within(reporte).getByText(TEXTOS.tiposObjeto.vista_materializada)).toBeInTheDocument();
  });
});
