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

  it("expone las operaciones de selección por nombres desde la configuración (fronted-mejorado-seleccion)", () => {
    expect(`/${RUTAS_API.gruposTipoObjeto}`).toBe(`${api.prefijo}${api.ruta_grupos_tipo_objeto}`);
    expect(`/${RUTAS_API.privilegiosGrupo}`).toBe(`${api.prefijo}${api.ruta_privilegios_grupo}`);
    expect(`/${RUTAS_API.reglasSeleccion}`).toBe(`${api.prefijo}${api.ruta_reglas_seleccion}`);
    expect(`/${RUTAS_API.resolucionPrincipales}`).toBe(`${api.prefijo}${api.ruta_resolucion_principales}`);
    expect(`/${RUTAS_API.resolucionObjetos}`).toBe(`${api.prefijo}${api.ruta_resolucion_objetos}`);
    expect(`/${RUTAS_API.busquedaPrincipales}`).toBe(`${api.prefijo}${api.ruta_busqueda_principales}`);
    expect(`/${RUTAS_API.busquedaObjetos}`).toBe(`${api.prefijo}${api.ruta_busqueda_objetos}`);
  });

  it("expone las operaciones de Revocar accesos desde la configuración (fronted-mejorado-revocar)", () => {
    expect(`/${RUTAS_API.inventario}`).toBe(`${api.prefijo}${api.ruta_inventario}`);
    expect(`/${RUTAS_API.objetosCandidatos}`).toBe(`${api.prefijo}${api.ruta_objetos_candidatos}`);
    expect(`/${RUTAS_API.resolucionObjetosSinTipo}`).toBe(`${api.prefijo}${api.ruta_resolucion_objetos_sin_tipo}`);
    expect(`/${RUTAS_API.clasificacionRevocacion}`).toBe(`${api.prefijo}${api.ruta_clasificacion_revocacion}`);
    expect(`/${RUTAS_API.confirmacionRevocacion}`).toBe(`${api.prefijo}${api.ruta_confirmacion_revocacion}`);
    expect(`/${RUTAS_API.reglasRevocacion}`).toBe(`${api.prefijo}${api.ruta_reglas_revocacion}`);
  });

  it("usa rutas relativas para funcionar bajo cualquier prefijo de la App", () => {
    expect(RUTAS_API.marca.startsWith("/")).toBe(false);
    expect(RUTAS_API.logo.startsWith("/")).toBe(false);
  });
});
