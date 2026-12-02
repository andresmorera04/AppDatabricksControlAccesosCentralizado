/**
 * Preparación común de las pruebas de componentes (design.md D13).
 *
 * Registra los comparadores de Testing Library para el DOM (por ejemplo
 * `toBeInTheDocument`) y desmonta lo renderizado después de cada prueba.
 */
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
});
