/**
 * Renderiza la pantalla Otorgar accesos con sus proveedores para las pruebas.
 */
import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { CrearClienteConsultas } from "../../datos/consultas";
import { ContextoNavegacion, type ValorNavegacion } from "../../navegacion/contexto";
import { PantallaOtorgar } from "../PantallaOtorgar";

export function RenderizarPantalla(navegacion?: Partial<ValorNavegacion>) {
  const valor: ValorNavegacion = {
    rutaActual: "#/otorgar",
    navegar: () => undefined,
    registrarTrabajoEnCurso: () => undefined,
    ...navegacion,
  };
  const envolver = (hijos: ReactNode) => (
    <QueryClientProvider client={CrearClienteConsultas()}>
      <ContextoNavegacion.Provider value={valor}>{hijos}</ContextoNavegacion.Provider>
    </QueryClientProvider>
  );
  return render(envolver(<PantallaOtorgar />));
}
