/**
 * Pruebas de la selección única (tarea 8.2).
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { TEXTOS } from "../textos/es";
import { SeleccionUnica } from "./SeleccionUnica";

const OPCIONES = [
  { valor: "ventas", etiqueta: "ventas" },
  { valor: "finanzas", etiqueta: "finanzas" },
];

describe("SeleccionUnica", () => {
  it("es una lista desplegable con la indicación de elegir", async () => {
    const onCambiar = vi.fn();
    render(<SeleccionUnica etiqueta="Catálogo" opciones={OPCIONES} valor={null} onCambiar={onCambiar} textoVacio="Sin catálogos" />);

    const lista = screen.getByRole("combobox", { name: "Catálogo" });
    expect(screen.getByRole("option", { name: TEXTOS.seleccion.elegirUna })).toBeInTheDocument();

    await userEvent.selectOptions(lista, "finanzas");
    expect(onCambiar).toHaveBeenCalledWith("finanzas");
  });

  it("indica que está listando y queda deshabilitada", () => {
    render(<SeleccionUnica etiqueta="Catálogo" opciones={[]} valor={null} onCambiar={vi.fn()} cargando textoVacio="Sin catálogos" />);

    expect(screen.getByText(TEXTOS.seleccion.listando)).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Catálogo" })).toBeDisabled();
  });

  it("sin opciones muestra el aviso sin opción ficticia elegible", () => {
    render(<SeleccionUnica etiqueta="Esquema" opciones={[]} valor={null} onCambiar={vi.fn()} textoVacio="Este catálogo no tiene esquemas" />);

    expect(screen.getByText("Este catálogo no tiene esquemas")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Esquema" })).toBeDisabled();
  });
});
