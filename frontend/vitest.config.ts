/**
 * Configuración de las pruebas de componentes (change fronted-mejorado-base,
 * design.md D13, tarea 3.2).
 *
 * Vitest reutiliza la configuración de Vite y ejecuta las pruebas en jsdom con
 * Testing Library. Además de la salida por consola genera un informe JUnit en
 * `results/<change>/frontend-unitarias.xml`, el mismo formato que la suite de
 * pytest. El change activo se toma de la variable de entorno CHANGE_ACTIVO;
 * por defecto, el de este change.
 */
import { defineConfig, mergeConfig } from "vitest/config";
import configuracionVite from "./vite.config";

const CHANGE_POR_DEFECTO = "fronted-mejorado-seleccion";

// Variables de entorno del proceso de Node que ejecuta Vitest. Se tipan aquí
// para no depender de @types/node, que no forma parte de las bibliotecas
// aprobadas (design.md D12).
const entornoProceso =
  (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};
const changeActivo = entornoProceso["CHANGE_ACTIVO"] ?? CHANGE_POR_DEFECTO;

export default mergeConfig(
  configuracionVite,
  defineConfig({
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.{ts,tsx}"],
      exclude: ["e2e/**", "node_modules/**"],
      setupFiles: ["./src/pruebas/preparacion.ts"],
      restoreMocks: true,
      // Se procesan las hojas de estilo para que la prueba estática de
      // estilos (src/estilos/sinLiterales.test.ts) lea su contenido real.
      css: { include: [/.+/] },
      reporters: ["default", "junit"],
      outputFile: {
        junit: `../results/${changeActivo}/frontend-unitarias.xml`,
      },
    },
  }),
);
