/**
 * Pruebas de la composición de la aplicación (tarea 7.4 y 7.5): identidad,
 * menú principal, rutas y estado sin identidad.
 */
import { QueryClient } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { TEXTOS } from "./textos/es";

const TEMA = {
  nombre_aplicacion: "SecurityManager",
  descripcion_aplicacion: "Centraliza el otorgamiento de accesos.",
  colores: {},
  tipografia: {},
  logo: { disponible: false, origen: null, url: null, texto_alternativo: "SecurityManager" },
};
const SESION = { identificador: "ana@empresa.com", nombre_mostrable: "Ana Mora", tipo: "usuario" };

function servidor(rutas: Record<string, [number, unknown]>) {
  return vi.fn(async (ruta: string) => {
    const clave = Object.keys(rutas).find((candidata) => ruta.startsWith(candidata));
    const [estado, cuerpo] = clave ? rutas[clave]! : [404, { codigo: "operacion_inexistente", mensaje: "" }];
    return new Response(JSON.stringify(cuerpo), { status: estado, headers: { "Content-Type": "application/json" } });
  });
}

function renderizar() {
  const clienteConsultas = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<App clienteConsultas={clienteConsultas} />);
}

describe("App", () => {
  beforeEach(() => {
    window.location.hash = "";
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("con identidad válida muestra el menú principal y la identidad", async () => {
    vi.stubGlobal("fetch", servidor({ "api/sesion": [200, SESION], "api/marca": [200, TEMA] }));

    renderizar();

    expect(await screen.findByRole("heading", { level: 1, name: "SecurityManager" })).toBeInTheDocument();
    expect(await screen.findByText("Ana Mora")).toBeInTheDocument();
    expect(screen.getByText("Centraliza el otorgamiento de accesos.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: TEXTOS.navegacion.abrirMenu })).toBeInTheDocument();
  });

  it("sin identidad válida explica la situación y no ofrece las funciones", async () => {
    vi.stubGlobal(
      "fetch",
      servidor({ "api/sesion": [401, { codigo: "no_autenticado", mensaje: "" }], "api/marca": [401, { codigo: "no_autenticado", mensaje: "" }] }),
    );

    renderizar();

    expect(await screen.findByRole("alert")).toHaveTextContent(TEXTOS.identidad.sinIdentidadTitulo);
    expect(screen.queryByRole("button", { name: TEXTOS.navegacion.abrirMenu })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: new RegExp(TEXTOS.funciones.otorgar.nombre) })).not.toBeInTheDocument();
  });

  it("abre directamente la pantalla de la dirección (recarga)", async () => {
    window.location.hash = "#/otorgar";
    vi.stubGlobal("fetch", servidor({ "api/sesion": [200, SESION], "api/marca": [200, TEMA] }));

    renderizar();

    expect(await screen.findByRole("heading", { level: 1, name: TEXTOS.funciones.otorgar.nombre })).toBeInTheDocument();
  });

  it("la dirección de Revocar accesos muestra la pantalla de revocación (fronted-mejorado-revocar)", async () => {
    window.location.hash = "#/revocar";
    vi.stubGlobal("fetch", servidor({ "api/sesion": [200, SESION], "api/marca": [200, TEMA] }));

    renderizar();

    expect(await screen.findByRole("heading", { level: 1, name: TEXTOS.funciones.revocar.nombre })).toBeInTheDocument();
  });

  it("una dirección desconocida muestra un aviso con vuelta al inicio", async () => {
    window.location.hash = "#/no-existe";
    vi.stubGlobal("fetch", servidor({ "api/sesion": [200, SESION], "api/marca": [200, TEMA] }));

    renderizar();

    expect(await screen.findByRole("heading", { name: TEXTOS.pantallaNoEncontrada.titulo })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: TEXTOS.pantallaNoEncontrada.accion })).toHaveAttribute("href", "#/inicio");
  });
});
