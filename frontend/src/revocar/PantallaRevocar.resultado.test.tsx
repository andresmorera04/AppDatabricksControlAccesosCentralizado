/**
 * Reflejo del resultado de la revocación (change fronted-mejorado-revocar,
 * tarea 7.7; spec `revocation-ui` «Reflejo del resultado de la revocación»,
 * «Filas bloqueadas en la confirmación», «Privilegios no revocables
 * identificados» y «Carga, fallos parciales y actualización»).
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ItemRevocacion, LineaRevocacion } from "../datos/tiposRevocacion";
import { Pendiente, type Manejador } from "../otorgar/pruebas/servidorSimulado";
import { TEXTOS } from "../textos/es";
import { Casilla, ConsultasInventario, ElegirEnLista, ElegirPrincipal, EsperarFilas, Tabla } from "./pruebas/acciones";
import { RenderizarRevocar } from "./pruebas/renderizar";
import { ENTRADAS_CONTROL, ENTRADAS_DATOS, InstalarServidorRevocar, LLAMANTE, ManejadoresRevocar } from "./pruebas/servidorSimulado";

const R = TEXTOS.revocar;
const C = R.confirmacion;
const ANA = "ana@empresa.com";
const FILAS_ANA = [...ENTRADAS_DATOS, ...ENTRADAS_CONTROL].filter((e) => e.principal.identificador === ANA).length;
const BOTON_RETIRAR = /^Retirar \d+ privilegios?$/;
const DETALLE_MODIFY = "No se pudo revocar MODIFY: el llamante perdió la autoridad.";

async function PantallaConAna(sustituciones: Record<string, Manejador> = {}) {
  const servidor = InstalarServidorRevocar(sustituciones);
  RenderizarRevocar();
  await ElegirPrincipal(ANA);
  await EsperarFilas(FILAS_ANA);
  return servidor;
}

/** Desmarca las filas, retira y responde «Sí» (escribiendo la cantidad si hace falta). */
async function RevocarFilas(...filas: [string, string][]) {
  for (const [privilegio, objeto] of filas) await userEvent.click(Casilla(privilegio, objeto, ANA));
  await userEvent.click(screen.getByRole("button", { name: BOTON_RETIRAR }));
  const mensaje = await screen.findByRole("alertdialog", { name: C.titulo });
  const cantidad = within(mensaje).queryByRole("textbox");
  if (cantidad) {
    const ejecutables = within(within(mensaje).getByRole("list", { name: C.ejecutables })).getAllByRole("listitem").length;
    await userEvent.type(cantidad, String(ejecutables));
  }
  await userEvent.click(within(mensaje).getByRole("button", { name: C.si }));
}

/** Confirmación del simulado con las líneas de `cambiar` modificadas. */
function ConfirmacionCon(cambiar: (linea: LineaRevocacion) => Partial<LineaRevocacion>): Record<string, Manejador> {
  return {
    "api/revocaciones/confirmaciones": (_ruta, opciones) => {
      const { items } = JSON.parse(String(opciones?.body)) as { items: ItemRevocacion[] };
      const lineas = items.map((item) => {
        const base: LineaRevocacion = { ...item, estado: "revocado", detalle: null, motivo: null, es_propio: false, origen: "externo", identidad_ejecucion: "llamante", ya_no_vigente: false };
        return { ...base, ...cambiar(base) };
      });
      const totales = { revocado: 0, fallido: 0, privilegios_insuficientes: 0 };
      for (const linea of lineas) totales[linea.estado] += 1;
      return [200, { lineas, totales, ya_no_vigentes: lineas.filter((l) => l.ya_no_vigente).length }];
    },
  };
}

const FilaDe = (privilegio: string, objeto: string, principal = ANA) => Casilla(privilegio, objeto, principal).closest("tr")!;
const Totales = (texto: string) => R.totales(texto);

describe("PantallaRevocar: resultado", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("revocación completada: la fila queda desmarcada e identificada como revocada y la pantalla lo confirma", async () => {
    await PantallaConAna();
    await RevocarFilas(["SELECT", "ventas.core.clientes"]);
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(R.estadosFila.revocada)).toBeInTheDocument());
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).not.toBeChecked();
    expect(screen.getByText(Totales(`${R.estadosResultado.revocado}: 1`))).toBeInTheDocument();
  });

  it("lote con resultado mixto: tres revocadas, la fallida vuelve marcada con su motivo y totales tres y una", async () => {
    await PantallaConAna();
    await RevocarFilas(["SELECT", "ventas.core.clientes"], ["MODIFY", "ventas.core.clientes"], ["USE CATALOG", "ventas"], ["CAN_USE", "abc123"]);
    await waitFor(() => expect(Tabla().getAllByText(R.estadosFila.revocada)).toHaveLength(3));
    expect(Casilla("MODIFY", "ventas.core.clientes", ANA)).toBeChecked();
    expect(within(FilaDe("MODIFY", "ventas.core.clientes")).getByText(DETALLE_MODIFY)).toBeInTheDocument();
    expect(screen.getByText(Totales(`${R.estadosResultado.revocado}: 3, ${R.estadosResultado.privilegios_insuficientes}: 1`))).toBeInTheDocument();
  });

  it("revocación fallida: la casilla vuelve a quedar marcada y se muestra el motivo en español", async () => {
    const motivo = "El servicio de Databricks no respondió; inténtalo de nuevo.";
    await PantallaConAna(ConfirmacionCon(() => ({ estado: "fallido", detalle: motivo })));
    await RevocarFilas(["SELECT", "ventas.core.clientes"]);
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(motivo)).toBeInTheDocument());
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).toBeChecked();
    expect(screen.getByText(Totales(`${R.estadosResultado.fallido}: 1`))).toBeInTheDocument();
  });

  it("sin autoridad para revocar: la casilla vuelve a quedar marcada y explica la autoridad que falta", async () => {
    await PantallaConAna();
    await RevocarFilas(["MODIFY", "ventas.core.clientes"]);
    await waitFor(() => expect(within(FilaDe("MODIFY", "ventas.core.clientes")).getByText(DETALLE_MODIFY)).toBeInTheDocument());
    expect(Casilla("MODIFY", "ventas.core.clientes", ANA)).toBeChecked();
  });

  it("privilegio que ya no estaba vigente: lo informa y la fila deja de mostrarse como activa", async () => {
    await PantallaConAna(ConfirmacionCon(() => ({ estado: "privilegios_insuficientes", ya_no_vigente: true, motivo: "no_vigente" })));
    await RevocarFilas(["SELECT", "ventas.core.clientes"]);
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(R.estadosFila.no_vigente)).toBeInTheDocument());
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).not.toBeChecked();
    expect(screen.getByText(R.yaNoVigentes(1))).toBeInTheDocument();
  });

  it("fila revocada no reactivable: la casilla no cambia e indica que se otorga desde Otorgar accesos", async () => {
    await PantallaConAna();
    await RevocarFilas(["SELECT", "ventas.core.clientes"]);
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(R.estadosFila.revocada)).toBeInTheDocument());
    await userEvent.click(Casilla("SELECT", "ventas.core.clientes", ANA));
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).not.toBeChecked();
    expect(screen.getByText(R.revocadaNoReactivable)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: BOTON_RETIRAR })).toHaveAttribute("aria-disabled", "true");
  });

  it("lote en curso: sus filas lo indican y no se admite desmarcar ni retirar hasta que termine", async () => {
    const respuesta = Pendiente();
    const base = ManejadoresRevocar();
    const servidor = await PantallaConAna({ "api/revocaciones/confirmaciones": () => respuesta.promesa });
    await RevocarFilas(["SELECT", "ventas.core.clientes"]);
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(R.estadosFila.en_curso)).toBeInTheDocument());
    await userEvent.click(Casilla("CAN_USE", "abc123", ANA));
    expect(Casilla("CAN_USE", "abc123", ANA)).toBeChecked();
    expect(screen.getByRole("button", { name: BOTON_RETIRAR })).toHaveAttribute("aria-disabled", "true");
    const llamada = servidor.mock.calls.find(([ruta]) => String(ruta).includes("revocaciones/confirmaciones"))!;
    respuesta.resolver(await base["api/revocaciones/confirmaciones"]!(llamada[0], llamada[1]));
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(R.estadosFila.revocada)).toBeInTheDocument());
  });

  it("fila bloqueada tras cerrar el mensaje: vuelve a quedar marcada con su motivo y no se revoca", async () => {
    const base = ManejadoresRevocar()["api/revocaciones/clasificaciones"]!;
    await PantallaConAna({
      "api/revocaciones/clasificaciones": async (ruta, opciones) => {
        const [estado, cuerpo] = await base(ruta, opciones);
        const respuesta = cuerpo as { items: { privilegio: string; ejecutable: boolean; motivo: string | null }[]; totales: { ejecutables: number; bloqueados: number } };
        for (const item of respuesta.items) if (item.privilegio === "CAN_USE") Object.assign(item, { ejecutable: false, motivo: "sin_autoridad" });
        respuesta.totales = { ejecutables: 1, bloqueados: 1 };
        return [estado, respuesta];
      },
    });
    await RevocarFilas(["SELECT", "ventas.core.clientes"], ["CAN_USE", "abc123"]);
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(R.estadosFila.revocada)).toBeInTheDocument());
    expect(Casilla("CAN_USE", "abc123", ANA)).toBeChecked();
    expect(within(FilaDe("CAN_USE", "abc123")).getByText(R.motivos.sin_autoridad)).toBeInTheDocument();
  });

  it("propiedad de un objeto del plano de control: casilla deshabilitada con el motivo", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirEnLista(R.objetos, "securitymanager");
    await EsperarFilas(1);
    const casilla = Casilla("IS_OWNER", "securitymanager", LLAMANTE);
    expect(casilla).toBeDisabled();
    expect(within(casilla.closest("tr")!).getByText(ENTRADAS_CONTROL.find((e) => e.privilegio === "IS_OWNER")!.motivo_no_revocable!)).toBeInTheDocument();
    await userEvent.click(casilla);
    expect(screen.queryByText(R.estadosFila.pendiente)).not.toBeInTheDocument();
  });

  it("actualizar tras revocar vuelve a consultar el estado vigente y quita las revocadas", async () => {
    const servidor = await PantallaConAna();
    await RevocarFilas(["SELECT", "ventas.core.clientes"]);
    await waitFor(() => expect(within(FilaDe("SELECT", "ventas.core.clientes")).getByText(R.estadosFila.revocada)).toBeInTheDocument());
    const consultas = ConsultasInventario(servidor).length;
    await userEvent.click(screen.getByRole("button", { name: R.actualizar }));
    await waitFor(() => expect(ConsultasInventario(servidor).length).toBe(consultas + 2));
    await EsperarFilas(FILAS_ANA - 1);
    expect(screen.queryByText(R.estadosFila.revocada)).not.toBeInTheDocument();
  });

  it("una confirmación rechazada restaura las filas y muestra el motivo del servidor", async () => {
    const mensaje = "La confirmación ya no está vigente. Vuelva a retirar los privilegios.";
    await PantallaConAna({ "api/revocaciones/confirmaciones": () => [409, { codigo: "confirmacion_no_vigente", mensaje }] });
    await RevocarFilas(["SELECT", "ventas.core.clientes"]);
    expect(await screen.findByText(mensaje)).toBeInTheDocument();
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).toBeChecked();
    expect(screen.queryByText(R.estadosFila.en_curso)).not.toBeInTheDocument();
  });
});
