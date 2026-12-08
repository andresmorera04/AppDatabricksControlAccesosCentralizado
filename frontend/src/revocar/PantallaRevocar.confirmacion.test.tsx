/**
 * Mensaje de confirmación único (change fronted-mejorado-revocar, tarea 7.6;
 * spec `revocation-ui` «Confirmación emergente única», «Filas bloqueadas en
 * la confirmación», «Confirmación reforzada para lotes grandes»,
 * «Advertencia al retirar un privilegio propio» y «Pantalla y mensajes en
 * español y accesibles»).
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RUTAS_API } from "../configuracion/rutasApi";
import type { ItemRevocacion } from "../datos/tiposRevocacion";
import type { Manejador } from "../otorgar/pruebas/servidorSimulado";
import { TEXTOS } from "../textos/es";
import { Casilla, ElegirEnLista, ElegirPrincipal, EsperarFilas } from "./pruebas/acciones";
import { RenderizarRevocar } from "./pruebas/renderizar";
import {
  ENTRADAS_CONTROL,
  ENTRADAS_DATOS,
  InstalarServidorRevocar,
  LLAMANTE,
  ManejadoresRevocar,
  NOMBRE_WAREHOUSE,
} from "./pruebas/servidorSimulado";

const R = TEXTOS.revocar;
const C = R.confirmacion;
const ANA = "ana@empresa.com";
const FILAS_ANA = [...ENTRADAS_DATOS, ...ENTRADAS_CONTROL].filter((e) => e.principal.identificador === ANA).length;
const BOTON_RETIRAR = /^Retirar \d+ privilegios?$/;

// La spec de la pantalla, viva en el change o ya archivada en las specs principales.
const SPECS = import.meta.glob(
  ["../../../openspec/changes/fronted-mejorado-revocar/specs/revocation-ui/spec.md", "../../../openspec/specs/revocation-ui/spec.md"],
  { query: "?raw", import: "default", eager: true },
) as Record<string, string>;

/** Clasificación del simulado, con los ítems de `bloquear` bloqueados por falta de autoridad. */
function ClasificacionConBloqueos(...bloquear: string[]): Record<string, Manejador> {
  const base = ManejadoresRevocar()["api/revocaciones/clasificaciones"]!;
  return {
    "api/revocaciones/clasificaciones": async (ruta, opciones) => {
      const [estado, cuerpo] = await base(ruta, opciones);
      const respuesta = cuerpo as { id_confirmacion: string | null; items: (ItemRevocacion & { ejecutable: boolean; motivo: string | null })[]; totales: { ejecutables: number; bloqueados: number } };
      for (const item of respuesta.items) {
        if (bloquear.includes(item.privilegio)) Object.assign(item, { ejecutable: false, motivo: "sin_autoridad" });
      }
      const ejecutables = respuesta.items.filter((item) => item.ejecutable).length;
      respuesta.totales = { ejecutables, bloqueados: respuesta.items.length - ejecutables };
      if (!ejecutables) respuesta.id_confirmacion = null;
      return [estado, respuesta];
    },
  };
}

async function PantallaConAna(sustituciones: Record<string, Manejador> = {}) {
  const servidor = InstalarServidorRevocar(sustituciones);
  RenderizarRevocar();
  await ElegirPrincipal(ANA);
  await EsperarFilas(FILAS_ANA);
  return servidor;
}

async function DesmarcarYRetirar(...filas: [string, string, string?][]) {
  for (const [privilegio, objeto, principal = ANA] of filas) await userEvent.click(Casilla(privilegio, objeto, principal));
  await userEvent.click(screen.getByRole("button", { name: BOTON_RETIRAR }));
  return screen.findByRole("alertdialog", { name: C.titulo });
}

const CuerposEnviados = (servidor: ReturnType<typeof InstalarServidorRevocar>, ruta: string) =>
  servidor.mock.calls.filter(([url]) => url === ruta).map(([, opciones]) => JSON.parse(String(opciones?.body)));

describe("PantallaRevocar: confirmación", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("los textos del mensaje de una fila y de varias filas son los de la spec", () => {
    const [spec] = Object.values(SPECS);
    expect(spec).toBeDefined();
    expect(spec).toContain(`«${C.una("<privilegio>", "<objeto>", "<principal>")}»`);
    expect(spec).toContain(`«${C.varias("<N>" as unknown as number)}»`);
  });

  it("mensaje con una fila: nombra el privilegio, el objeto y el principal, con «Sí» y «No»", async () => {
    const servidor = await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"]);
    expect(within(mensaje).getByText(C.una("SELECT", "ventas.core.clientes", ANA))).toBeInTheDocument();
    expect(within(mensaje).getByRole("button", { name: C.si })).toBeInTheDocument();
    expect(within(mensaje).getByRole("button", { name: C.no })).toBeInTheDocument();
    expect(CuerposEnviados(servidor, RUTAS_API.confirmacionRevocacion)).toHaveLength(0);
  });

  it("mensaje con una fila del plano de control: nombra el objeto por su nombre y al servidor solo viaja el identificador", async () => {
    const servidor = await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(["CAN_USE", "abc123"]);
    expect(within(mensaje).getByText(C.una("CAN_USE", R.objetoConNombre(NOMBRE_WAREHOUSE, "abc123"), ANA))).toBeInTheDocument();
    await userEvent.click(within(mensaje).getByRole("button", { name: C.si }));
    await waitFor(() => expect(CuerposEnviados(servidor, RUTAS_API.confirmacionRevocacion)).toHaveLength(1));
    for (const ruta of [RUTAS_API.clasificacionRevocacion, RUTAS_API.confirmacionRevocacion]) {
      expect(CuerposEnviados(servidor, ruta)[0].items).toEqual([
        { principal: { tipo: "usuario", identificador: ANA }, privilegio: "CAN_USE", objeto: { tipo: "sql_warehouse", identificador: "abc123" } },
      ]);
    }
  });

  it("mensaje con varias filas: un único mensaje con la cantidad y la lista de cada privilegio", async () => {
    await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(
      ["SELECT", "ventas.core.clientes"],
      ["MODIFY", "ventas.core.clientes"],
      ["USE CATALOG", "ventas"],
      ["CAN_USE", "abc123"],
    );
    expect(screen.getAllByRole("alertdialog")).toHaveLength(1);
    expect(within(mensaje).getByText(C.varias(4))).toBeInTheDocument();
    const lista = within(within(mensaje).getByRole("list", { name: C.ejecutables }));
    expect(lista.getAllByRole("listitem")).toHaveLength(4);
    expect(lista.getByText(C.fila("USE CATALOG", "ventas", ANA))).toBeInTheDocument();
  });

  it("foco inicial en la opción segura «No»", async () => {
    await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"]);
    await waitFor(() => expect(within(mensaje).getByRole("button", { name: C.no })).toHaveFocus());
  });

  it("respuesta No: no se revoca nada, el mensaje se cierra y las casillas pendientes vuelven a quedar marcadas", async () => {
    const servidor = await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"], ["CAN_USE", "abc123"]);
    await userEvent.click(within(mensaje).getByRole("button", { name: C.no }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).toBeChecked();
    expect(Casilla("CAN_USE", "abc123", ANA)).toBeChecked();
    expect(CuerposEnviados(servidor, RUTAS_API.confirmacionRevocacion)).toHaveLength(0);
  });

  it("cierre con escape: se trata como «No»", async () => {
    const servidor = await PantallaConAna();
    await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"]);
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).toBeChecked();
    expect(CuerposEnviados(servidor, RUTAS_API.confirmacionRevocacion)).toHaveLength(0);
  });

  it("cierre pulsando fuera: se trata como «No»", async () => {
    const servidor = await PantallaConAna();
    await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"]);
    // El velo es el hermano anterior del mensaje dentro del portal.
    await userEvent.click(screen.getByRole("alertdialog").previousElementSibling!);
    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).toBeChecked();
    expect(CuerposEnviados(servidor, RUTAS_API.confirmacionRevocacion)).toHaveLength(0);
  });

  it("respuesta Sí: se revocan exactamente los privilegios ejecutables listados", async () => {
    const servidor = await PantallaConAna(ClasificacionConBloqueos("MODIFY"));
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"], ["MODIFY", "ventas.core.clientes"], ["CAN_USE", "abc123"]);
    await userEvent.click(within(mensaje).getByRole("button", { name: C.si }));
    await waitFor(() => expect(CuerposEnviados(servidor, RUTAS_API.confirmacionRevocacion)).toHaveLength(1));
    const [confirmacion] = CuerposEnviados(servidor, RUTAS_API.confirmacionRevocacion);
    expect(confirmacion.id_confirmacion).toBe("confirmacion-1");
    expect(confirmacion.items.map((item: ItemRevocacion) => item.privilegio)).toEqual(["SELECT", "CAN_USE"]);
  });

  it("pendientes ejecutables y bloqueadas: confirma las ejecutables y muestra aparte la bloqueada con su motivo", async () => {
    await PantallaConAna(ClasificacionConBloqueos("MODIFY"));
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"], ["MODIFY", "ventas.core.clientes"], ["CAN_USE", "abc123"]);
    expect(within(mensaje).getByText(C.varias(2))).toBeInTheDocument();
    const bloqueadas = within(within(mensaje).getByRole("list", { name: C.bloqueadas }));
    expect(bloqueadas.getAllByRole("listitem")).toHaveLength(1);
    expect(bloqueadas.getByText(C.fila("MODIFY", "ventas.core.clientes", ANA))).toBeInTheDocument();
    expect(bloqueadas.getByText(R.motivos.sin_autoridad)).toBeInTheDocument();
  });

  it("todas las pendientes bloqueadas: muestra los motivos y solo ofrece cerrar", async () => {
    await PantallaConAna(ClasificacionConBloqueos("SELECT"));
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"]);
    expect(within(mensaje).getByText(C.ninguna)).toBeInTheDocument();
    expect(within(mensaje).getByText(R.motivos.sin_autoridad)).toBeInTheDocument();
    expect(within(mensaje).queryByRole("button", { name: C.si })).not.toBeInTheDocument();
    expect(within(mensaje).queryByRole("button", { name: C.no })).not.toBeInTheDocument();
    expect(within(mensaje).getByRole("button", { name: C.cerrar })).toBeInTheDocument();
  });

  it("lote por debajo del umbral: «Sí» habilitado sin escribir nada", async () => {
    await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"], ["CAN_USE", "abc123"]);
    expect(within(mensaje).queryByRole("textbox")).not.toBeInTheDocument();
    expect(within(mensaje).getByRole("button", { name: C.si })).toBeEnabled();
  });

  it("lote en el umbral con la cantidad correcta: «Sí» se habilita", async () => {
    await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"], ["MODIFY", "ventas.core.clientes"], ["CAN_USE", "abc123"]);
    expect(within(mensaje).getByRole("button", { name: C.si })).toBeDisabled();
    await userEvent.type(within(mensaje).getByRole("textbox", { name: C.reforzada(3) }), "3");
    expect(within(mensaje).getByRole("button", { name: C.si })).toBeEnabled();
  });

  it("confirmación reforzada con una cantidad incorrecta: «Sí» permanece deshabilitado", async () => {
    await PantallaConAna();
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"], ["MODIFY", "ventas.core.clientes"], ["CAN_USE", "abc123"]);
    await userEvent.type(within(mensaje).getByRole("textbox", { name: C.reforzada(3) }), "4");
    expect(within(mensaje).getByRole("button", { name: C.si })).toBeDisabled();
  });

  it("retiro de un privilegio propio: el mensaje señala la fila con su advertencia", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirEnLista(R.objetos, NOMBRE_WAREHOUSE);
    await EsperarFilas(2);
    const mensaje = await DesmarcarYRetirar(["CAN_MANAGE", "abc123", LLAMANTE]);
    expect(within(mensaje).getByText(C.propio)).toBeInTheDocument();
  });

  it("foco al cerrar el mensaje: vuelve a la acción de retirar", async () => {
    await PantallaConAna();
    const boton = screen.getByRole("button", { name: BOTON_RETIRAR });
    const mensaje = await DesmarcarYRetirar(["SELECT", "ventas.core.clientes"]);
    await userEvent.click(within(mensaje).getByRole("button", { name: C.no }));
    await waitFor(() => expect(boton).toHaveFocus());
  });
});
