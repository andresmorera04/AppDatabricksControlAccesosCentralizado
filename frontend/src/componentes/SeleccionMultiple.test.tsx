/**
 * Pruebas de la selección múltiple con buscador (tarea 8.2).
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { TEXTOS } from "../textos/es";
import { SeleccionMultiple, type OpcionSeleccion } from "./SeleccionMultiple";

const OPCIONES: OpcionSeleccion[] = [
  { valor: "ventas.core.clientes", etiqueta: "ventas.core.clientes" },
  { valor: "ventas.core.pedidos", etiqueta: "ventas.core.pedidos" },
  { valor: "abc123", etiqueta: "Warehouse de ventas (abc123)" },
];

function Controlado(propiedades: Partial<Parameters<typeof SeleccionMultiple>[0]>) {
  const [seleccionados, setSeleccionados] = useState<string[]>([]);
  return (
    <SeleccionMultiple
      etiqueta="Objetos"
      opciones={OPCIONES}
      seleccionados={seleccionados}
      onCambiar={setSeleccionados}
      textoVacio="No hay objetos"
      {...propiedades}
    />
  );
}

describe("SeleccionMultiple", () => {
  it("abre la lista de opciones con casillas", async () => {
    render(<Controlado />);

    await userEvent.click(screen.getByRole("button", { name: /Objetos/ }));

    const lista = screen.getByRole("group", { name: "Objetos" });
    expect(within(lista).getAllByRole("checkbox")).toHaveLength(3);
  });

  it("filtra las opciones con el buscador", async () => {
    render(<Controlado />);
    await userEvent.click(screen.getByRole("button", { name: /Objetos/ }));

    await userEvent.type(screen.getByRole("searchbox", { name: TEXTOS.seleccion.buscar }), "pedi");

    expect(screen.getAllByRole("checkbox")).toHaveLength(1);
    expect(screen.getByRole("checkbox", { name: "ventas.core.pedidos" })).toBeInTheDocument();
  });

  it("marca y desmarca opciones y muestra lo elegido como fichas", async () => {
    render(<Controlado />);
    await userEvent.click(screen.getByRole("button", { name: /Objetos/ }));

    await userEvent.click(screen.getByRole("checkbox", { name: "ventas.core.clientes" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Warehouse de ventas (abc123)" }));
    await userEvent.keyboard("{Escape}");

    const fichas = screen.getByRole("list", { name: TEXTOS.seleccion.elegidos });
    expect(within(fichas).getAllByRole("listitem")).toHaveLength(2);

    await userEvent.click(screen.getByRole("button", { name: `${TEXTOS.seleccion.quitar} ventas.core.clientes` }));
    expect(within(screen.getByRole("list", { name: TEXTOS.seleccion.elegidos })).getAllByRole("listitem")).toHaveLength(1);
  });

  it("indica que está listando y no se puede abrir", () => {
    render(<Controlado cargando />);

    expect(screen.getByText(TEXTOS.seleccion.listando)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Objetos/ })).toBeDisabled();
  });

  it("sin opciones muestra el aviso y ninguna opción ficticia", async () => {
    render(<Controlado opciones={[]} />);

    expect(screen.getByText("No hay objetos")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Objetos/ })).toBeDisabled();
  });

  it("ofrece actualizar el listado", async () => {
    const onActualizar = vi.fn();
    render(<Controlado onActualizar={onActualizar} />);

    await userEvent.click(screen.getByRole("button", { name: `${TEXTOS.seleccion.actualizar} Objetos` }));

    expect(onActualizar).toHaveBeenCalled();
  });
});
