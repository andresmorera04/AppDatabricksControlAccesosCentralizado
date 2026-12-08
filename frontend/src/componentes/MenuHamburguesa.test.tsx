/**
 * Pruebas del menú de hamburguesa (tarea 7.3, spec `ui-navigation` «Menú de
 * hamburguesa»).
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FUNCIONES, RUTA_INICIO } from "../navegacion/funciones";
import { TEXTOS } from "../textos/es";
import { MenuHamburguesa } from "./MenuHamburguesa";

function renderizar(rutaActual = "#/otorgar") {
  const onNavegar = vi.fn();
  render(<MenuHamburguesa funciones={FUNCIONES} rutaActual={rutaActual} onNavegar={onNavegar} />);
  return { onNavegar, boton: screen.getByRole("button", { name: TEXTOS.navegacion.abrirMenu }) };
}

describe("MenuHamburguesa", () => {
  it("está cerrado al inicio", () => {
    renderizar();

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("al abrirse lista el inicio y las funciones", async () => {
    const { boton } = renderizar();

    await userEvent.click(boton);

    const menu = screen.getByRole("dialog", { name: TEXTOS.navegacion.tituloMenu });
    expect(menu).toBeInTheDocument();
    expect(screen.getByRole("link", { name: TEXTOS.navegacion.inicio })).toHaveAttribute("href", RUTA_INICIO);
    expect(screen.getByRole("link", { name: TEXTOS.funciones.otorgar.nombre })).toBeInTheDocument();
  });

  it("destaca la pantalla actual", async () => {
    const { boton } = renderizar("#/otorgar");

    await userEvent.click(boton);

    expect(screen.getByRole("link", { name: TEXTOS.funciones.otorgar.nombre })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: TEXTOS.navegacion.inicio })).not.toHaveAttribute("aria-current");
  });

  it("destaca Revocar accesos desde la pantalla de revocación (fronted-mejorado-revocar)", async () => {
    const { boton } = renderizar("#/revocar");

    await userEvent.click(boton);

    expect(screen.getByRole("link", { name: TEXTOS.funciones.revocar.nombre })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: TEXTOS.funciones.otorgar.nombre })).not.toHaveAttribute("aria-current");
  });

  it("al elegir un destino navega y se cierra", async () => {
    const { boton, onNavegar } = renderizar("#/otorgar");

    await userEvent.click(boton);
    await userEvent.click(screen.getByRole("link", { name: TEXTOS.navegacion.inicio }));

    expect(onNavegar).toHaveBeenCalledWith(RUTA_INICIO);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("se abre y se recorre con el teclado, y escape lo cierra devolviendo el foco", async () => {
    const usuario = userEvent.setup();
    const { boton } = renderizar();

    boton.focus();
    await usuario.keyboard("{Enter}");
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await usuario.tab();
    expect(document.activeElement?.closest("[role=dialog]")).not.toBeNull();

    await usuario.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(boton).toHaveFocus();
  });

  it("se cierra con el botón de cerrar", async () => {
    const { boton } = renderizar();

    await userEvent.click(boton);
    await userEvent.click(screen.getByRole("button", { name: TEXTOS.navegacion.cerrarMenu }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
