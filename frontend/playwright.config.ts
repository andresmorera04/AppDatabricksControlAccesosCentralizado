/**
 * Configuración de las pruebas de navegador (change fronted-mejorado-base,
 * design.md D13, tarea 3.3).
 *
 * Playwright arranca y detiene dos servidores locales:
 * 1. FastAPI con uvicorn en modo de canales simulados (fábrica
 *    `CrearAplicacionLocalSimulada`, sin conexión a ningún workspace), con el
 *    Python de ~/.venv, como exige el estándar del proyecto.
 * 2. El servidor de desarrollo de Vite, que sirve el frontend y reenvía el
 *    prefijo del API a FastAPI añadiendo el encabezado on-behalf-of simulado,
 *    como haría la plataforma (ver vite.config.ts).
 *
 * El informe JUnit se escribe en `results/<change>/frontend-navegador.xml`,
 * el mismo formato que la suite de pytest. Solo se usa Chromium, el único
 * navegador instalado (tarea 1.5).
 */
import { defineConfig, devices } from "@playwright/test";

const CHANGE_POR_DEFECTO = "fronted-mejorado-seleccion";
const ANFITRION_LOCAL = "127.0.0.1";
const PUERTO_API_POR_DEFECTO = "8001";
const PUERTO_FRONTEND_POR_DEFECTO = "5174";
const MILISEGUNDOS_ARRANQUE_SERVIDOR = 60_000;
// Token simulado: el servidor local en modo simulado acepta cualquier valor.
const TOKEN_OBO_SIMULADO = "token-local-simulado";

// Variables de entorno del proceso de Node, tipadas aquí para no depender de
// @types/node (design.md D12).
const entornoProceso =
  (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};

const changeActivo = entornoProceso["CHANGE_ACTIVO"] ?? CHANGE_POR_DEFECTO;
const puertoApi = entornoProceso["PUERTO_API_PRUEBAS"] ?? PUERTO_API_POR_DEFECTO;
const puertoFrontend = entornoProceso["PUERTO_FRONTEND_PRUEBAS"] ?? PUERTO_FRONTEND_POR_DEFECTO;
const pythonEntorno =
  entornoProceso["PYTHON_PRUEBAS"] ?? `${entornoProceso["HOME"] ?? ""}/.venv/bin/python`;
const urlApi = `http://${ANFITRION_LOCAL}:${puertoApi}`;
const urlFrontend = `http://${ANFITRION_LOCAL}:${puertoFrontend}`;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  reporter: [
    ["list"],
    ["junit", { outputFile: `../results/${changeActivo}/frontend-navegador.xml` }],
  ],
  use: {
    baseURL: urlFrontend,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `${pythonEntorno} -m uvicorn --factory control_accesos.api.servidor_local:CrearAplicacionLocalSimulada --host ${ANFITRION_LOCAL} --port ${puertoApi} --workers 1`,
      cwd: "..",
      url: `${urlApi}/api/salud`,
      reuseExistingServer: false,
      timeout: MILISEGUNDOS_ARRANQUE_SERVIDOR,
    },
    {
      command: `npx vite --host ${ANFITRION_LOCAL} --port ${puertoFrontend} --strictPort`,
      // Se espera a la salud a través del reenvío: confirma a la vez que Vite
      // responde y que el reenvío hacia FastAPI funciona.
      url: `${urlFrontend}/api/salud`,
      env: { SERVIDOR_API_LOCAL: urlApi, TOKEN_OBO_LOCAL: TOKEN_OBO_SIMULADO },
      reuseExistingServer: false,
      timeout: MILISEGUNDOS_ARRANQUE_SERVIDOR,
    },
  ],
});
