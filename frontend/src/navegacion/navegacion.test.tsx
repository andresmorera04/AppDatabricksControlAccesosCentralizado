/**
 * Pruebas de la navegación por fragmento y del aviso de descarte (tarea 7.5,
 * spec `ui-navigation` «Navegación sin pérdida de trabajo no advertida»).
 */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { TEXTOS } from "../textos/es";
import { ProveedorNavegacion, rutaNormalizada, useNavegacion } from "./navegacion";

function Sonda({ trabajo = false }: { trabajo?: boolean }) {
  const { rutaActual, navegar, registrarTrabajoEnCurso } = useNavegacion();
  useEffect(() => registrarTrabajoEnCurso(trabajo), [trabajo, registrarTrabajoEnCurso]);
  return (
    <div>
      <output aria-label="ruta">{rutaActual}</output>
      <button type="button" onClick={() => navegar("#/inicio")}>
        ir
      </button>
    </div>
  );
}

describe("navegación", () => {
  beforeEach(() => {
    window.location.hash = "";
  });
  afterEach(() => {
    window.location.hash = "";
  });

  it("normaliza la ruta: vacía o raíz es el inicio", () => {
    expect(rutaNormalizada("")).toBe("#/inicio");
    expect(rutaNormalizada("#/")).toBe("#/inicio");
    expect(rutaNormalizada("#/otorgar")).toBe("#/otorgar");
  });

  it("toma la ruta de la dirección, de modo que recargar conserva la pantalla", () => {
    window.location.hash = "#/otorgar";
    render(
      <ProveedorNavegacion>
        <Sonda />
      </ProveedorNavegacion>,
    );

    expect(screen.getByLabelText("ruta")).toHaveTextContent("#/otorgar");
  });

  it("sigue los cambios de la dirección (atrás y adelante del navegador)", () => {
    render(
      <ProveedorNavegacion>
        <Sonda />
      </ProveedorNavegacion>,
    );

    act(() => {
      window.location.hash = "#/otorgar";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });

    expect(screen.getByLabelText("ruta")).toHaveTextContent("#/otorgar");
  });

  it("sin trabajo en curso navega directamente", async () => {
    window.location.hash = "#/otorgar";
    render(
      <ProveedorNavegacion>
        <Sonda />
      </ProveedorNavegacion>,
    );

    await userEvent.click(screen.getByRole("button", { name: "ir" }));

    expect(window.location.hash).toBe("#/inicio");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("con trabajo en curso pide confirmar y no navega si se cancela", async () => {
    window.location.hash = "#/otorgar";
    render(
      <ProveedorNavegacion>
        <Sonda trabajo />
      </ProveedorNavegacion>,
    );

    await userEvent.click(screen.getByRole("button", { name: "ir" }));
    expect(screen.getByRole("alertdialog", { name: TEXTOS.descarte.titulo })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: TEXTOS.descarte.cancelar }));

    expect(window.location.hash).toBe("#/otorgar");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("con trabajo en curso navega solo si se confirma el descarte", async () => {
    window.location.hash = "#/otorgar";
    render(
      <ProveedorNavegacion>
        <Sonda trabajo />
      </ProveedorNavegacion>,
    );

    await userEvent.click(screen.getByRole("button", { name: "ir" }));
    await userEvent.click(screen.getByRole("button", { name: TEXTOS.descarte.confirmar }));

    expect(window.location.hash).toBe("#/inicio");
  });
});
