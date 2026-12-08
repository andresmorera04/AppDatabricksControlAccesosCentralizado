/**
 * Renderiza la pantalla Revocar accesos con sus proveedores para las pruebas.
 */
import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { CrearClienteConsultas } from "../../datos/consultas";
import { ContextoNavegacion, type ValorNavegacion } from "../../navegacion/contexto";
import { PantallaRevocar } from "../PantallaRevocar";

export function RenderizarRevocar(navegacion?: Partial<ValorNavegacion>) {
  const valor: ValorNavegacion = {
    rutaActual: "#/revocar",
    navegar: () => undefined,
    registrarTrabajoEnCurso: () => undefined,
    ...navegacion,
  };
  return render(
    <QueryClientProvider client={CrearClienteConsultas()}>
      <ContextoNavegacion.Provider value={valor}>
        <PantallaRevocar />
      </ContextoNavegacion.Provider>
    </QueryClientProvider>,
  );
}
