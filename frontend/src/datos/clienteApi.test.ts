/**
 * Pruebas del cliente del API (tareas 7.4 y 8.1, design.md D3 y D4).
 *
 * - Las lecturas piden JSON y devuelven el cuerpo.
 * - Las escrituras envían JSON con la marca propia de la interfaz, que el
 *   servidor exige en las operaciones que modifican permisos.
 * - Todo error del servidor se convierte en `ErrorApi` con su código y su
 *   mensaje uniformes.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import propiedades from "../../../config/app_properties.json";
import { ErrorApi, enviarJson, obtenerJson } from "./clienteApi";

const MARCA = propiedades.marca_peticion_interfaz;

function respuestaJson(estado: number, cuerpo: unknown) {
  return new Response(JSON.stringify(cuerpo), { status: estado, headers: { "Content-Type": "application/json" } });
}

describe("clienteApi", () => {
  const fetchSimulado = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchSimulado);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    fetchSimulado.mockReset();
  });

  it("obtiene JSON", async () => {
    fetchSimulado.mockResolvedValue(respuestaJson(200, { opciones: ["ventas"] }));

    await expect(obtenerJson("api/catalogos")).resolves.toEqual({ opciones: ["ventas"] });
    expect(fetchSimulado).toHaveBeenCalledWith("api/catalogos", expect.objectContaining({ method: "GET" }));
  });

  it("añade los parámetros de consulta", async () => {
    fetchSimulado.mockResolvedValue(respuestaJson(200, {}));

    await obtenerJson("api/objetos", { tipo_objeto: "tabla_delta", catalogo: "ventas", esquema: undefined });

    expect(fetchSimulado.mock.calls[0]?.[0]).toBe("api/objetos?tipo_objeto=tabla_delta&catalogo=ventas");
  });

  it("envía las escrituras con JSON y la marca de la interfaz", async () => {
    fetchSimulado.mockResolvedValue(respuestaJson(200, { ok: true }));

    await enviarJson("api/confirmaciones", { id_previsualizacion: "x" });

    const [, opciones] = fetchSimulado.mock.calls[0] as [string, RequestInit];
    const encabezados = new Headers(opciones.headers);
    expect(opciones.method).toBe("POST");
    expect(encabezados.get("Content-Type")).toBe("application/json");
    expect(encabezados.get(MARCA.encabezado)).toBe(MARCA.valor);
    expect(opciones.body).toBe(JSON.stringify({ id_previsualizacion: "x" }));
  });

  it("convierte un error uniforme del servidor en ErrorApi", async () => {
    fetchSimulado.mockResolvedValue(
      respuestaJson(409, { codigo: "previsualizacion_no_vigente", mensaje: "Previsualiza de nuevo." }),
    );

    const error = await obtenerJson("api/x").catch((excepcion: unknown) => excepcion);

    expect(error).toBeInstanceOf(ErrorApi);
    expect(error).toMatchObject({ estado: 409, codigo: "previsualizacion_no_vigente", message: "Previsualiza de nuevo." });
  });

  it("conserva los errores por campo de una validación", async () => {
    fetchSimulado.mockResolvedValue(
      respuestaJson(422, { codigo: "entrada_no_valida", mensaje: "Revisa", errores: [{ campo: "esquema", motivo: "es obligatorio" }] }),
    );

    const error = (await obtenerJson("api/x").catch((excepcion: unknown) => excepcion)) as ErrorApi;

    expect(error.errores).toEqual([{ campo: "esquema", motivo: "es obligatorio" }]);
  });

  it("un fallo de red o una respuesta no JSON también es un ErrorApi", async () => {
    fetchSimulado.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    fetchSimulado.mockResolvedValueOnce(new Response("<html>", { status: 502 }));

    const deRed = await obtenerJson("api/x").catch((excepcion: unknown) => excepcion);
    const noJson = await obtenerJson("api/x").catch((excepcion: unknown) => excepcion);

    expect(deRed).toBeInstanceOf(ErrorApi);
    expect(noJson).toMatchObject({ estado: 502 });
  });
});
