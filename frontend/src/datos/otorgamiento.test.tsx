/**
 * Pruebas de la capa de datos de Otorgar accesos (tarea 8.1, design.md D6).
 *
 * Sobre un servidor simulado (`fetch` sustituido):
 * - los listados se guardan en la caché de la sesión y no se repiten;
 * - la actualización manual pide `actualizar=true` y reemplaza lo guardado;
 * - los listados dependientes no se piden sin su contenedor;
 * - previsualizar y confirmar envían el contrato del API y devuelven sus
 *   errores uniformes como `ErrorApi`.
 */
import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErrorApi } from "./clienteApi";
import { CrearClienteConsultas } from "./consultas";
import {
  useCatalogos,
  useConfirmar,
  useEsquemas,
  useObjetos,
  usePrevisualizar,
  usePrincipales,
  usePrivilegios,
} from "./otorgamiento";

function respuesta(estado: number, cuerpo: unknown) {
  return new Response(JSON.stringify(cuerpo), { status: estado, headers: { "Content-Type": "application/json" } });
}

function envoltorio() {
  const cliente = CrearClienteConsultas();
  return ({ children }: { children: ReactNode }) => <QueryClientProvider client={cliente}>{children}</QueryClientProvider>;
}

describe("capa de datos de Otorgar accesos", () => {
  const fetchSimulado = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchSimulado);
    fetchSimulado.mockImplementation(async (ruta: string) => {
      if (ruta.startsWith("api/catalogos")) return respuesta(200, { opciones: ruta.includes("actualizar") ? ["finanzas"] : ["ventas"] });
      if (ruta.startsWith("api/esquemas")) return respuesta(200, { opciones: ["core"] });
      if (ruta.startsWith("api/principales")) return respuesta(200, { opciones: [{ tipo: "usuario", identificador: "ana", etiqueta: "ana" }] });
      if (ruta.startsWith("api/objetos")) return respuesta(200, { opciones: [] });
      if (ruta.startsWith("api/privilegios")) return respuesta(200, { tipo_objeto: "catalogo", privilegios: ["SELECT"] });
      if (ruta.startsWith("api/previsualizaciones")) return respuesta(200, { id_previsualizacion: "p1", filas: [], totales: { ejecutables: 1, bloqueados: 0 } });
      if (ruta.startsWith("api/confirmaciones")) return respuesta(409, { codigo: "previsualizacion_no_vigente", mensaje: "Previsualiza de nuevo." });
      return respuesta(404, { codigo: "operacion_inexistente", mensaje: "" });
    });
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    fetchSimulado.mockReset();
  });

  it("guarda un listado en la caché de la sesión", async () => {
    const Envoltorio = envoltorio();
    const primero = renderHook(() => useCatalogos(true), { wrapper: Envoltorio });
    await waitFor(() => expect(primero.result.current.data).toEqual(["ventas"]));

    const segundo = renderHook(() => useCatalogos(true), { wrapper: Envoltorio });

    expect(segundo.result.current.data).toEqual(["ventas"]);
    expect(fetchSimulado.mock.calls.filter(([ruta]) => String(ruta).startsWith("api/catalogos"))).toHaveLength(1);
  });

  it("la actualización manual pide actualizar=true y reemplaza lo guardado", async () => {
    const { result } = renderHook(() => useCatalogos(true), { wrapper: envoltorio() });
    await waitFor(() => expect(result.current.data).toEqual(["ventas"]));

    await act(() => result.current.actualizar());

    await waitFor(() => expect(result.current.data).toEqual(["finanzas"]));
    expect(fetchSimulado.mock.calls.some(([ruta]) => String(ruta) === "api/catalogos?actualizar=true")).toBe(true);
  });

  it("no pide esquemas sin catálogo ni objetos contenidos sin esquema", async () => {
    renderHook(() => useEsquemas(null), { wrapper: envoltorio() });
    renderHook(() => useObjetos("tabla_delta", "ventas", null, ["catalogo", "esquema"]), { wrapper: envoltorio() });

    await new Promise((resolver) => setTimeout(resolver, 20));

    expect(fetchSimulado.mock.calls.some(([ruta]) => String(ruta).startsWith("api/esquemas"))).toBe(false);
    expect(fetchSimulado.mock.calls.some(([ruta]) => String(ruta).startsWith("api/objetos"))).toBe(false);
  });

  it("pide los principals del tipo y los privilegios del tipo de objeto", async () => {
    const principales = renderHook(() => usePrincipales("usuario"), { wrapper: envoltorio() });
    const privilegios = renderHook(() => usePrivilegios("catalogo"), { wrapper: envoltorio() });

    await waitFor(() => expect(principales.result.current.data).toHaveLength(1));
    await waitFor(() => expect(privilegios.result.current.data).toEqual(["SELECT"]));
    expect(fetchSimulado.mock.calls.some(([ruta]) => String(ruta) === "api/principales?tipo_principal=usuario")).toBe(true);
  });

  it("previsualizar envía la selección y devuelve el identificador", async () => {
    const { result } = renderHook(() => usePrevisualizar(), { wrapper: envoltorio() });
    const seleccion = { principales: [{ tipo: "usuario", identificador: "ana" }], objetos: [{ tipo: "catalogo", identificador: "ventas" }], privilegios: ["SELECT"] } as const;

    const datos = await act(() => result.current.mutateAsync(seleccion));

    expect(datos.id_previsualizacion).toBe("p1");
    const [, opciones] = fetchSimulado.mock.calls.find(([ruta]) => String(ruta).startsWith("api/previsualizaciones")) as [string, RequestInit];
    expect(JSON.parse(String(opciones.body))).toEqual({ seleccion });
  });

  it("confirmar devuelve el error uniforme como ErrorApi", async () => {
    const { result } = renderHook(() => useConfirmar(), { wrapper: envoltorio() });

    const error = await act(() =>
      result.current
        .mutateAsync({ id_previsualizacion: "p1", seleccion: { principales: [], objetos: [], privilegios: [] } })
        .catch((excepcion: unknown) => excepcion),
    );

    expect(error).toBeInstanceOf(ErrorApi);
    expect(error).toMatchObject({ codigo: "previsualizacion_no_vigente" });
  });
});
