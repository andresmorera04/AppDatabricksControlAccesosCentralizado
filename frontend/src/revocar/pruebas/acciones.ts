/**
 * Acciones de usuario comunes a las pruebas de la pantalla Revocar accesos.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect } from "vitest";
import { RUTAS_API } from "../../configuracion/rutasApi";
import { TEXTOS } from "../../textos/es";
import type { InstalarServidorRevocar } from "./servidorSimulado";

const R = TEXTOS.revocar;
const escapar = (texto: string) => texto.replace(/[.()[\]*+?^$|\\]/g, "\\$&");

export async function ElegirEnLista(etiqueta: string, ...opciones: string[]) {
  const boton = await screen.findByRole("button", { name: new RegExp(`^${etiqueta}`) });
  await waitFor(() => expect(boton).toBeEnabled());
  await userEvent.click(boton);
  for (const opcion of opciones) {
    await userEvent.click(await screen.findByRole("checkbox", { name: new RegExp(`^${escapar(opcion)}$`) }));
  }
  await userEvent.keyboard("{Escape}");
}

export async function Pegar(etiqueta: string, texto: string) {
  const entrada = await screen.findByRole("textbox", { name: TEXTOS.selector.escribirOPegar(etiqueta) });
  await waitFor(() => expect(entrada).toBeEnabled());
  await act(async () => {
    fireEvent.paste(entrada, { clipboardData: { getData: () => texto } });
  });
}

export const ElegirPrincipal = (etiqueta: string) => ElegirEnLista(R.principal, etiqueta);

/** Cuerpos de las consultas de inventario enviadas, en orden. */
export function ConsultasInventario(servidor: ReturnType<typeof InstalarServidorRevocar>) {
  return servidor.mock.calls
    .filter(([ruta]) => ruta === RUTAS_API.inventario)
    .map(([, opciones]) => JSON.parse(String(opciones?.body)) as { principal: unknown; objetos: unknown[]; planos: string[] });
}

export function Tabla() {
  return within(screen.getByRole("table", { name: R.tabla }));
}

/** Filas de datos del grid (sin el encabezado). */
export function FilasDelGrid() {
  return Tabla().queryAllByRole("row").slice(1);
}

/**
 * Nombre accesible de la casilla con ese privilegio, objeto y principal. El
 * objeto se indica por su identificador: la casilla de un objeto con nombre
 * legible lo nombra como `nombre (identificador)`.
 */
export function NombreCasilla(privilegio: string, objeto: string, principal: string) {
  const [antes, despues] = R.casilla(privilegio, "\u0000", principal).split("\u0000").map(escapar);
  return new RegExp(`^${antes}(?:${escapar(objeto)}|.+ \\(${escapar(objeto)}\\))${despues}$`);
}

/** Casilla «Privilegio Activo» de la fila con ese privilegio, objeto (identificador) y principal. */
export function Casilla(privilegio: string, objeto: string, principal: string) {
  return Tabla().getByRole("checkbox", { name: NombreCasilla(privilegio, objeto, principal) });
}

export async function EsperarFilas(cantidad: number) {
  await waitFor(() => expect(FilasDelGrid()).toHaveLength(cantidad));
}
