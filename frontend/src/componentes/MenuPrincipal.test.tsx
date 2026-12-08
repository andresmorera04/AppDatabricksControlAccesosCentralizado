/**
 * Pruebas del menú principal (tarea 7.2, spec `ui-navigation` «Menú principal
 * con descripción y funciones»).
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FUNCIONES } from "../navegacion/funciones";
import { TEXTOS } from "../textos/es";
import { MenuPrincipal } from "./MenuPrincipal";

const PROPIEDADES = {
  nombreAplicacion: "SecurityManager",
  descripcion: "Centraliza el otorgamiento de accesos.",
  logo: { disponible: false, origen: null, url: null, texto_alternativo: "SecurityManager" } as const,
  rutaLogoApi: "api/marca/logo",
  funciones: FUNCIONES,
};

describe("MenuPrincipal", () => {
  it("presenta el nombre, la descripción y el título de las funciones", () => {
    render(<MenuPrincipal {...PROPIEDADES} onNavegar={vi.fn()} />);

    expect(screen.getByRole("heading", { level: 1, name: "SecurityManager" })).toBeInTheDocument();
    expect(screen.getByText("Centraliza el otorgamiento de accesos.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: TEXTOS.menuPrincipal.tituloFunciones })).toBeInTheDocument();
  });

  it("ofrece Otorgar accesos con su explicación", () => {
    render(<MenuPrincipal {...PROPIEDADES} onNavegar={vi.fn()} />);

    const entrada = screen.getByRole("link", { name: new RegExp(TEXTOS.funciones.otorgar.nombre) });
    expect(within(entrada).getByText(TEXTOS.funciones.otorgar.descripcion)).toBeInTheDocument();
    expect(entrada).toHaveAttribute("href", "#/otorgar");
  });

  it("ofrece Revocar accesos con su explicación (fronted-mejorado-revocar)", async () => {
    const onNavegar = vi.fn();
    render(<MenuPrincipal {...PROPIEDADES} onNavegar={onNavegar} />);

    const entrada = screen.getByRole("link", { name: new RegExp(TEXTOS.funciones.revocar.nombre) });
    expect(within(entrada).getByText(TEXTOS.funciones.revocar.descripcion)).toBeInTheDocument();
    await userEvent.click(entrada);
    expect(onNavegar).toHaveBeenCalledWith("#/revocar");
  });

  it("al elegir una función, navega a su pantalla", async () => {
    const onNavegar = vi.fn();
    render(<MenuPrincipal {...PROPIEDADES} onNavegar={onNavegar} />);

    await userEvent.click(screen.getByRole("link", { name: new RegExp(TEXTOS.funciones.otorgar.nombre) }));

    expect(onNavegar).toHaveBeenCalledWith("#/otorgar");
  });

  it("sin descripción configurada no deja un párrafo vacío", () => {
    const { container } = render(<MenuPrincipal {...PROPIEDADES} descripcion={null} onNavegar={vi.fn()} />);

    expect(container.querySelectorAll("p:empty")).toHaveLength(0);
  });
});
