/**
 * Filas pendientes y acción de retirar (change fronted-mejorado-revocar,
 * tarea 7.5; spec `revocation-ui` «Filas pendientes de retirar», «Acción de
 * retirar los privilegios pendientes», «Pendientes descartadas al cambiar la
 * búsqueda» y «Carga, fallos parciales y actualización»).
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RUTAS_API } from "../configuracion/rutasApi";
import { TEXTOS } from "../textos/es";
import { Casilla, ConsultasInventario, ElegirPrincipal, EsperarFilas, FilasDelGrid, Tabla } from "./pruebas/acciones";
import { RenderizarRevocar } from "./pruebas/renderizar";
import { ENTRADAS_CONTROL, ENTRADAS_DATOS, InstalarServidorRevocar, REGLAS_REVOCACION } from "./pruebas/servidorSimulado";

const R = TEXTOS.revocar;
const ANA = "ana@empresa.com";
const FILAS_ANA = [...ENTRADAS_DATOS, ...ENTRADAS_CONTROL].filter((e) => e.principal.identificador === ANA).length;
const BOTON_RETIRAR = /^Retirar \d+ privilegios?$/;

async function PantallaConAna(servidor = InstalarServidorRevocar(), navegacion?: Parameters<typeof RenderizarRevocar>[0]) {
  RenderizarRevocar(navegacion);
  await ElegirPrincipal(ANA);
  await EsperarFilas(FILAS_ANA);
  return servidor;
}

/** Elige otro principal en la lista sin cerrarla con escape (escape cerraría el aviso). */
async function CambiarPrincipalA(etiqueta: string) {
  await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${R.principal}`) }));
  await userEvent.click(await screen.findByRole("checkbox", { name: etiqueta }));
}

const Desmarcar = (privilegio: string, objeto: string) => userEvent.click(Casilla(privilegio, objeto, ANA));
const Retirar = () => screen.getByRole("button", { name: BOTON_RETIRAR });
const Llamadas = (servidor: ReturnType<typeof InstalarServidorRevocar>, ruta: string) =>
  servidor.mock.calls.filter(([url]) => url === ruta).length;

describe("PantallaRevocar: filas pendientes", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("desmarcar una casilla deja la fila pendiente sin revocar, sin pedir nada al servidor y sin mensaje", async () => {
    const servidor = await PantallaConAna();
    const llamadas = servidor.mock.calls.length;
    await Desmarcar("SELECT", "ventas.core.clientes");
    const casilla = Casilla("SELECT", "ventas.core.clientes", ANA);
    expect(casilla).not.toBeChecked();
    expect(within(casilla.closest("tr")!).getByText(R.estadosFila.pendiente)).toBeInTheDocument();
    expect(servidor.mock.calls.length).toBe(llamadas);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("volver a marcar una fila pendiente la deja activa y deja de contarse", async () => {
    await PantallaConAna();
    await Desmarcar("SELECT", "ventas.core.clientes");
    expect(Retirar()).toHaveTextContent(R.retirar(1));
    await Desmarcar("SELECT", "ventas.core.clientes");
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).toBeChecked();
    expect(screen.queryByText(R.estadosFila.pendiente)).not.toBeInTheDocument();
    expect(Retirar()).toHaveAttribute("aria-disabled", "true");
  });

  it("varias filas pendientes: quedan las tres pendientes y ninguna se revoca", async () => {
    const servidor = await PantallaConAna();
    await Desmarcar("SELECT", "ventas.core.clientes");
    await Desmarcar("MODIFY", "ventas.core.clientes");
    await Desmarcar("USE CATALOG", "ventas");
    expect(Tabla().getAllByText(R.estadosFila.pendiente)).toHaveLength(3);
    expect(Llamadas(servidor, RUTAS_API.confirmacionRevocacion)).toBe(0);
  });

  it("sin filas pendientes la acción de retirar está deshabilitada", async () => {
    await PantallaConAna();
    expect(Retirar()).toHaveAttribute("aria-disabled", "true");
  });

  it("contador de pendientes: «Retirar 3 privilegios» habilitado", async () => {
    await PantallaConAna();
    await Desmarcar("SELECT", "ventas.core.clientes");
    await Desmarcar("MODIFY", "ventas.core.clientes");
    await Desmarcar("CAN_USE", "abc123");
    expect(Retirar()).toHaveTextContent(R.retirar(3));
    expect(Retirar()).toHaveAttribute("aria-disabled", "false");
  });

  it("pendientes por encima del máximo: indica el máximo y la cantidad y no abre el mensaje", async () => {
    const muchas = Array.from({ length: REGLAS_REVOCACION.maximo_items_por_lote + 1 }, (_, indice) => ({
      ...ENTRADAS_DATOS[0]!,
      objeto: { tipo: "tabla_delta" as const, identificador: `ventas.core.t${indice}` },
    }));
    const servidor = InstalarServidorRevocar({
      "api/inventarios": (_ruta, opciones) => {
        const plano = (JSON.parse(String(opciones?.body)) as { planos: string[] }).planos[0];
        const entradas = plano === "datos" ? muchas : [];
        return [200, { entradas, alcance_datos: "todo", fuentes_fallidas: [], tipos_no_consultados: [], rol_no_determinado: false, avisos_incompleto: [], origen_no_determinado: false, posiblemente_incompleto: false, vacio: !entradas.length }];
      },
    });
    RenderizarRevocar();
    await ElegirPrincipal(ANA);
    await EsperarFilas(muchas.length);
    for (const entrada of muchas) await Desmarcar("SELECT", entrada.objeto.identificador);
    await userEvent.click(Retirar());
    expect(await screen.findByText(R.excesoPendientes(REGLAS_REVOCACION.maximo_items_por_lote, muchas.length))).toBeInTheDocument();
    expect(Llamadas(servidor, RUTAS_API.clasificacionRevocacion)).toBe(0);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("cambio de filtro con pendientes: avisa que se descartarán y, al cancelar, conserva búsqueda y pendientes", async () => {
    const servidor = await PantallaConAna();
    await Desmarcar("SELECT", "ventas.core.clientes");
    const consultas = ConsultasInventario(servidor).length;
    await CambiarPrincipalA("beto@empresa.com");
    const aviso = await screen.findByRole("alertdialog", { name: R.descarte.titulo });
    await userEvent.click(within(aviso).getByRole("button", { name: R.descarte.cancelar }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(ConsultasInventario(servidor).length).toBe(consultas);
    expect(Casilla("SELECT", "ventas.core.clientes", ANA)).not.toBeChecked();
    expect(Retirar()).toHaveTextContent(R.retirar(1));
  });

  it("cambio de filtro aceptado: la búsqueda cambia, nada queda pendiente y no se revoca nada", async () => {
    const servidor = await PantallaConAna();
    await Desmarcar("SELECT", "ventas.core.clientes");
    await CambiarPrincipalA("beto@empresa.com");
    const aviso = await screen.findByRole("alertdialog", { name: R.descarte.titulo });
    await userEvent.click(within(aviso).getByRole("button", { name: R.descarte.confirmar }));
    await waitFor(() =>
      expect(ConsultasInventario(servidor).at(-1)).toMatchObject({ principal: { identificador: "beto@empresa.com" } }),
    );
    expect(screen.queryByText(R.estadosFila.pendiente)).not.toBeInTheDocument();
    expect(Llamadas(servidor, RUTAS_API.confirmacionRevocacion)).toBe(0);
  });

  it("ordenar o filtrar por texto conserva las pendientes y el contador", async () => {
    await PantallaConAna();
    await Desmarcar("SELECT", "ventas.core.clientes");
    await Desmarcar("CAN_USE", "abc123");
    await userEvent.click(Tabla().getByRole("button", { name: R.ordenarPor(R.columnas.privilegio) }));
    await userEvent.type(screen.getByRole("searchbox", { name: R.filtroTexto }), "SELECT");
    await waitFor(() => expect(FilasDelGrid()).toHaveLength(1));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(Retirar()).toHaveTextContent(R.retirar(2));
  });

  it("salida de la pantalla con pendientes: registra trabajo en curso para que la navegación avise", async () => {
    const registrarTrabajoEnCurso = vi.fn();
    await PantallaConAna(undefined, { registrarTrabajoEnCurso });
    expect(registrarTrabajoEnCurso).toHaveBeenLastCalledWith(false);
    await Desmarcar("SELECT", "ventas.core.clientes");
    expect(registrarTrabajoEnCurso).toHaveBeenLastCalledWith(true);
  });

  it("actualización manual sin pendientes: vuelve a consultar el estado vigente", async () => {
    const servidor = await PantallaConAna();
    const consultas = ConsultasInventario(servidor).length;
    await userEvent.click(screen.getByRole("button", { name: R.actualizar }));
    await waitFor(() => expect(ConsultasInventario(servidor).length).toBe(consultas + 2));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("actualización con pendientes: avisa antes de descartarlas", async () => {
    const servidor = await PantallaConAna();
    await Desmarcar("SELECT", "ventas.core.clientes");
    const consultas = ConsultasInventario(servidor).length;
    await userEvent.click(screen.getByRole("button", { name: R.actualizar }));
    const aviso = await screen.findByRole("alertdialog", { name: R.descarte.titulo });
    await userEvent.click(within(aviso).getByRole("button", { name: R.descarte.confirmar }));
    await waitFor(() => expect(ConsultasInventario(servidor).length).toBe(consultas + 2));
    expect(screen.queryByText(R.estadosFila.pendiente)).not.toBeInTheDocument();
  });
});
