/**
 * Prueba de humo de la infraestructura de pruebas de componentes (tarea 3.2).
 *
 * Verifica que React, jsdom, Testing Library, user-event y los comparadores
 * del DOM funcionan juntos. El componente vive en la propia prueba: no es
 * código de la aplicación.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

function ContadorDePrueba() {
  const [pulsaciones, setPulsaciones] = useState(0);
  return (
    <button type="button" onClick={() => setPulsaciones(pulsaciones + 1)}>
      Pulsado {pulsaciones} veces
    </button>
  );
}

describe("infraestructura de pruebas de componentes", () => {
  it("renderiza un componente y lo encuentra por su rol accesible", () => {
    render(<ContadorDePrueba />);
    expect(screen.getByRole("button", { name: "Pulsado 0 veces" })).toBeInTheDocument();
  });

  it("simula la interacción del usuario y refleja el nuevo estado", async () => {
    const usuario = userEvent.setup();
    render(<ContadorDePrueba />);

    await usuario.click(screen.getByRole("button"));

    expect(screen.getByRole("button", { name: "Pulsado 1 veces" })).toBeInTheDocument();
  });
});
