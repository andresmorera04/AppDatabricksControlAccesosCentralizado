/**
 * Configuración de compilación del frontend (change fronted-mejorado-base,
 * design.md D10).
 *
 * El resultado se escribe en `frontend/dist`, que FastAPI sirve como archivos
 * estáticos. Las rutas del frontend usan fragmento (`#/inicio`, design.md D9),
 * por lo que basta con rutas relativas (`base: "./"`) y no hace falta
 * configurar reescrituras en el servidor.
 *
 * En desarrollo y en las pruebas de navegador (tarea 3.3), el servidor de Vite
 * reenvía el prefijo del API a FastAPI. El prefijo se lee del archivo de
 * propiedades del proyecto, no se escribe aquí; la dirección de FastAPI llega
 * por la variable de entorno SERVIDOR_API_LOCAL.
 *
 * Solo en desarrollo local y en las pruebas de navegador, con la variable
 * TOKEN_OBO_LOCAL definida, el reenvío añade el encabezado on-behalf-of que en
 * Databricks Apps añade la plataforma. FastAPI corre entonces en modo de
 * canales simulados, que acepta ese token (tareas 5.4 y 6.8). En producción el
 * servidor de Vite no existe: FastAPI sirve el frontend compilado.
 */
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import propiedades from "../config/app_properties.json" with { type: "json" };
import type { ProxyOptions } from "vite";

const SERVIDOR_API_POR_DEFECTO = "http://127.0.0.1:8001";

// Variables de entorno del proceso de Node, tipadas aquí para no depender de
// @types/node, que no forma parte de las bibliotecas aprobadas (design.md D12).
const entornoProceso =
  (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};

const servidorApi = entornoProceso["SERVIDOR_API_LOCAL"] ?? SERVIDOR_API_POR_DEFECTO;
const tokenOboLocal = entornoProceso["TOKEN_OBO_LOCAL"];

const reenvioApi: ProxyOptions = {
  target: servidorApi,
  ...(tokenOboLocal ? { headers: { [propiedades.nombre_encabezado_token_obo]: tokenOboLocal } } : {}),
};

export default defineConfig({
  plugins: [react()],
  base: "./",
  server: {
    proxy: {
      [propiedades.api.prefijo]: reenvioApi,
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
  },
});
