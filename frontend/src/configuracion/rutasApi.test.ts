/**
 * Pruebas de las rutas del API usadas por la interfaz (tarea 4.8).
 *
 * Las rutas salen de `config/app_properties.json` (atributo `api`), no se
 * escriben en el código del frontend.
 */
import { describe, expect, it } from "vitest";
import { api } from "../../../config/app_properties.json";
import { RUTAS_API } from "./rutasApi";

describe("rutas del API", () => {
  it("construye las rutas de marca y logo con el prefijo configurado", () => {
    expect(`/${RUTAS_API.marca}`).toBe(`${api.prefijo}${api.ruta_marca}`);
    expect(`/${RUTAS_API.logo}`).toBe(`${api.prefijo}${api.ruta_logo}`);
  });

  it("usa rutas relativas para funcionar bajo cualquier prefijo de la App", () => {
    expect(RUTAS_API.marca.startsWith("/")).toBe(false);
    expect(RUTAS_API.logo.startsWith("/")).toBe(false);
  });
});
