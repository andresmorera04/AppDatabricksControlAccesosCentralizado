/**
 * Pruebas de la selección en la pantalla Otorgar accesos (tarea 8.2).
 *
 * Cubren los casos de pantalla migrados desde Streamlit (ver
 * `results/fronted-mejorado-base/trazabilidad_pruebas_migradas.md`):
 * cascada visible, sin texto libre, limpieza al cambiar tipo o catálogo,
 * indicador de listado, privilegios sin esperar al listado, objetos encima de
 * los privilegios, avisos de listas vacías y fallo de descubrimiento.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TEXTOS } from "../textos/es";
import { InstalarServidor, Pendiente } from "./pruebas/servidorSimulado";
import { RenderizarPantalla } from "./pruebas/renderizar";

const T = TEXTOS.otorgar;

/** Elige un valor en una lista desplegable cuando su opción ya está cargada. */
async function elegir(etiqueta: string, valor: string) {
  const lista = await screen.findByRole("combobox", { name: etiqueta });
  await waitFor(() => expect(lista.querySelector(`option[value="${valor}"]`)).not.toBeNull());
  await waitFor(() => expect(lista).toBeEnabled());
  await userEvent.selectOptions(lista, valor);
}

async function elegirTipoObjeto(valor: string) {
  await elegir(T.tipoObjeto, valor);
}

async function elegirEnLista(etiqueta: string, ...opciones: string[]) {
  await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${etiqueta}`) }));
  for (const opcion of opciones) await userEvent.click(await screen.findByRole("checkbox", { name: opcion }));
  await userEvent.keyboard("{Escape}");
}

describe("PantallaOtorgar: selección", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("presenta los pasos con su título", async () => {
    InstalarServidor();
    RenderizarPantalla();

    expect(screen.getByRole("heading", { level: 1, name: TEXTOS.funciones.otorgar.nombre })).toBeInTheDocument();
    for (const paso of [T.pasoPrincipales, T.pasoObjetos, T.pasoPrivilegios]) {
      expect(screen.getByRole("group", { name: paso })).toBeInTheDocument();
    }
  });

  it("los principals se listan según el tipo elegido", async () => {
    InstalarServidor();
    RenderizarPantalla();

    await elegir(T.tipoPrincipal, "grupo");
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${T.principales}`) }));

    expect(screen.getAllByRole("checkbox").map((casilla) => casilla.getAttribute("aria-label") ?? casilla.parentElement?.textContent)).toEqual(["analistas"]);
  });

  it("un tipo de principal sin opciones lo avisa", async () => {
    InstalarServidor();
    RenderizarPantalla();

    await elegir(T.tipoPrincipal, "service_principal");

    expect(await screen.findByText(T.sinPrincipales)).toBeInTheDocument();
  });

  it("la cascada aparece según se elige y no hay campos de texto libre", async () => {
    InstalarServidor();
    RenderizarPantalla();

    expect(screen.queryByRole("combobox", { name: T.catalogo })).not.toBeInTheDocument();
    await elegirTipoObjeto("tabla_delta");
    expect(await screen.findByRole("combobox", { name: T.catalogo })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: T.esquema })).not.toBeInTheDocument();

    await elegir(T.catalogo, "ventas");
    expect(await screen.findByRole("combobox", { name: T.esquema })).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("un tipo sin contenedor lista directamente los objetos", async () => {
    InstalarServidor();
    RenderizarPantalla();

    await elegirTipoObjeto("sql_warehouse");
    await elegirEnLista(T.objetos, "Warehouse de ventas (abc123)");

    expect(screen.queryByRole("combobox", { name: T.catalogo })).not.toBeInTheDocument();
    expect(screen.getByText("Warehouse de ventas (abc123)")).toBeInTheDocument();
  });

  it("un contenedor vacío lo avisa sin opción ficticia", async () => {
    InstalarServidor();
    RenderizarPantalla();

    await elegirTipoObjeto("tabla_delta");
    await elegir(T.catalogo, "vacio");

    expect(await screen.findByText(T.sinEsquemas)).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: T.esquema })).toBeDisabled();
  });

  it("los privilegios del tipo elegido no esperan al listado de objetos e indica que lista", async () => {
    const objetosPendientes = Pendiente();
    InstalarServidor({ "api/objetos": () => objetosPendientes.promesa });
    RenderizarPantalla();

    await elegirTipoObjeto("sql_warehouse");

    expect(await screen.findByText(TEXTOS.seleccion.listando)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${T.privilegios}`) }));
    expect(screen.getByRole("checkbox", { name: "CAN_USE" })).toBeInTheDocument();
    objetosPendientes.resolver([200, { opciones: [] }]);
  });

  it("los objetos siguen encima de los privilegios", async () => {
    InstalarServidor();
    RenderizarPantalla();

    const objetos = screen.getByRole("group", { name: T.pasoObjetos });
    const privilegios = screen.getByRole("group", { name: T.pasoPrivilegios });

    expect(objetos.compareDocumentPosition(privilegios) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("cambiar el tipo de objeto descarta objetos y privilegios", async () => {
    InstalarServidor();
    RenderizarPantalla();
    await elegirTipoObjeto("sql_warehouse");
    await elegirEnLista(T.objetos, "Warehouse de ventas (abc123)");
    await elegirEnLista(T.privilegios, "CAN_USE");

    await elegirTipoObjeto("catalogo");

    expect(screen.queryByRole("list", { name: TEXTOS.seleccion.elegidos })).not.toBeInTheDocument();
  });

  it("cambiar el catálogo descarta el esquema y los objetos", async () => {
    InstalarServidor();
    RenderizarPantalla();
    await elegirTipoObjeto("tabla_delta");
    await elegir(T.catalogo, "ventas");
    await elegir(T.esquema, "core");
    await elegirEnLista(T.objetos, "ventas.core.clientes");

    await elegir(T.catalogo, "vacio");

    expect(screen.queryByText("ventas.core.clientes")).not.toBeInTheDocument();
  });

  it("un fallo de descubrimiento se muestra y deshabilita la previsualización", async () => {
    InstalarServidor({
      "api/principales": () => [503, { codigo: "descubrimiento_fallido", mensaje: "No se pudieron listar las opciones: listado denegado" }],
    });
    RenderizarPantalla();

    await elegir(T.tipoPrincipal, "usuario");

    const alerta = await screen.findByRole("alert");
    expect(alerta).toHaveTextContent("listado denegado");
    expect(screen.getByRole("button", { name: T.previsualizar })).toBeDisabled();
  });

  it("previsualizar está deshabilitado hasta completar la selección", async () => {
    InstalarServidor();
    RenderizarPantalla();
    const boton = await screen.findByRole("button", { name: T.previsualizar });
    expect(boton).toBeDisabled();

    await elegir(T.tipoPrincipal, "usuario");
    await elegirEnLista(T.principales, "ana@empresa.com");
    await elegirTipoObjeto("sql_warehouse");
    await elegirEnLista(T.objetos, "Warehouse de ventas (abc123)");
    await elegirEnLista(T.privilegios, "CAN_USE");

    await waitFor(() => expect(boton).toBeEnabled());
  });

  it("registra el trabajo en curso para el aviso de descarte", async () => {
    InstalarServidor();
    const registrar = vi.fn();
    RenderizarPantalla({ registrarTrabajoEnCurso: registrar });

    await elegir(T.tipoPrincipal, "usuario");
    await elegirEnLista(T.principales, "ana@empresa.com");

    await waitFor(() => expect(registrar).toHaveBeenLastCalledWith(true));
  });

  it("los tipos se ofrecen con su nombre en español", async () => {
    InstalarServidor();
    RenderizarPantalla();

    const tipos = await screen.findByRole("combobox", { name: T.tipoObjeto });
    await waitFor(() => expect(within(tipos).getByRole("option", { name: TEXTOS.tiposObjeto.tabla_delta })).toBeInTheDocument());
  });
});
