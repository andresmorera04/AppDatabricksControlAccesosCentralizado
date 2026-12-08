/**
 * Filtros de la pantalla Revocar accesos (change fronted-mejorado-revocar,
 * tarea 7.3; spec `revocation-ui` «Filtro por principal» y «Filtro por
 * objetos dependiente del principal»).
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RUTAS_API } from "../configuracion/rutasApi";
import { TEXTOS } from "../textos/es";
import { ConsultasInventario, ElegirEnLista, ElegirPrincipal, Pegar } from "./pruebas/acciones";
import { RenderizarRevocar } from "./pruebas/renderizar";
import { InstalarServidorRevocar, NOMBRE_WAREHOUSE } from "./pruebas/servidorSimulado";

const R = TEXTOS.revocar;
const S = TEXTOS.selector;
const ANA = { tipo: "usuario", identificador: "ana@empresa.com" };

function FichasDe(etiqueta: string) {
  return within(within(screen.getByRole("group", { name: etiqueta })).getByRole("list", { name: TEXTOS.seleccion.elegidos }));
}

describe("PantallaRevocar: filtros", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("presenta el título y los dos filtros", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    expect(screen.getByRole("heading", { level: 1, name: TEXTOS.funciones.revocar.nombre })).toBeInTheDocument();
    expect(await screen.findByRole("group", { name: R.principal })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: R.objetos })).toBeInTheDocument();
  });

  it("principal elegido de la lista: consulta sus privilegios directos", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await waitFor(() => expect(ConsultasInventario(servidor).length).toBeGreaterThan(0));
    for (const consulta of ConsultasInventario(servidor)) {
      expect(consulta).toMatchObject({ principal: ANA, objetos: [] });
    }
  });

  it("principal escrito y válido: se valida, queda resaltado y filtra", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await Pegar(R.principal, "ana@empresa.com");
    expect(await FichasDe(R.principal).findByText(S.estados.valida)).toBeInTheDocument();
    await waitFor(() => expect(ConsultasInventario(servidor)[0]).toMatchObject({ principal: ANA }));
  });

  it("principal escrito e inexistente: queda con error y no filtra", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await Pegar(R.principal, "nadie@empresa.com");
    expect(await FichasDe(R.principal).findByText(S.estados.error)).toBeInTheDocument();
    expect(ConsultasInventario(servidor)).toHaveLength(0);
    expect(screen.getByText(R.indicacionBuscar)).toBeInTheDocument();
  });

  it("principal: pegar varios nombres indica que es de uno en uno y no cambia el filtro", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await Pegar(R.principal, "ana@empresa.com, beto@empresa.com");
    expect(await screen.findByText(S.soloUno)).toBeInTheDocument();
    expect(within(screen.getByRole("group", { name: R.principal })).queryAllByRole("listitem")).toHaveLength(0);
    expect(ConsultasInventario(servidor)).toHaveLength(0);
  });

  it("lista de objetos con principal elegido: solo sus objetos", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${R.objetos}`) }));
    expect(await screen.findByRole("checkbox", { name: /^ventas\.core\.clientes/ })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: NOMBRE_WAREHOUSE, description: R.detalleObjeto(TEXTOS.tiposObjeto.sql_warehouse, "abc123") })).toBeInTheDocument();
    // securitymanager es un objeto registrado por la App, pero Ana no tiene privilegios sobre él.
    expect(screen.queryByRole("checkbox", { name: /^securitymanager/ })).not.toBeInTheDocument();
  });

  it("ninguna petición de objetos candidatos lleva principal: con principal se derivan del inventario", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${R.objetos}`) }));
    expect(await screen.findByRole("checkbox", { name: /^ventas\.core\.clientes/ })).toBeInTheDocument();
    const candidatos = servidor.mock.calls.map(([ruta]) => ruta).filter((ruta) => ruta.startsWith(RUTAS_API.objetosCandidatos));
    for (const ruta of candidatos) expect(ruta).toBe(RUTAS_API.objetosCandidatos);
    // Un inventario por plano: los candidatos no lo piden otra vez.
    expect(ConsultasInventario(servidor)).toHaveLength(2);
  });

  it("lista de objetos sin principal: los registrados por la App, mezclando tipos con su tipo visible", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await waitFor(() => expect(servidor.mock.calls.map(([ruta]) => ruta)).toContain(RUTAS_API.objetosCandidatos));
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${R.objetos}`) }));
    expect(await screen.findByRole("checkbox", { name: NOMBRE_WAREHOUSE, description: R.detalleObjeto(TEXTOS.tiposObjeto.sql_warehouse, "abc123") })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "ventas", description: TEXTOS.tiposObjeto.catalogo })).toBeInTheDocument();
  });

  it("lista de objetos: un objeto del plano de control se muestra por su nombre y se busca también por su identificador", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${R.objetos}`) }));
    await userEvent.type(await screen.findByRole("searchbox", { name: TEXTOS.seleccion.buscar }), "abc123");
    expect(await screen.findByRole("checkbox", { name: NOMBRE_WAREHOUSE })).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /^ventas/ })).not.toBeInTheDocument();
  });

  it("objetos pegados con resultado mixto: los existentes filtran y los inexistentes quedan con error", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await Pegar(R.objetos, "ventas.core.clientes, nada.nada.nada");
    expect(await FichasDe(R.objetos).findByText(S.estados.error)).toBeInTheDocument();
    await waitFor(() =>
      expect(ConsultasInventario(servidor).at(-1)).toMatchObject({
        principal: null,
        objetos: [{ tipo: "tabla_delta", identificador: "ventas.core.clientes" }],
      }),
    );
  });

  it("nombre de objetos de tipos distintos: ficha ambigua con candidatos y filtro tras elegir uno", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await Pegar(R.objetos, "ventas");
    expect(await FichasDe(R.objetos).findByText(S.estados.ambigua)).toBeInTheDocument();
    expect(ConsultasInventario(servidor)).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: S.elegirCandidato("ventas") }));
    await waitFor(() =>
      expect(ConsultasInventario(servidor).at(-1)).toMatchObject({ objetos: [{ tipo: "catalogo", identificador: "ventas" }] }),
    );
  });

  it("cambio del principal con objetos elegidos: repuebla la lista y conserva los objetos", async () => {
    const servidor = InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirEnLista(R.objetos, "ventas.core.clientes");
    await ElegirPrincipal("ana@empresa.com");
    await ElegirPrincipal("beto@empresa.com");
    await waitFor(() =>
      expect(ConsultasInventario(servidor)).toContainEqual({
        principal: { tipo: "usuario", identificador: "beto@empresa.com" },
        objetos: [],
        planos: ["datos"],
      }),
    );
    expect(FichasDe(R.objetos).getByText("ventas.core.clientes")).toBeInTheDocument();
    await waitFor(() =>
      expect(ConsultasInventario(servidor).at(-1)).toMatchObject({
        principal: { tipo: "usuario", identificador: "beto@empresa.com" },
        objetos: [{ tipo: "tabla_delta", identificador: "ventas.core.clientes" }],
      }),
    );
  });
});
