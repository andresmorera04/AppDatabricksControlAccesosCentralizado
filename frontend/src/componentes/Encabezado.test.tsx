/**
 * Pruebas del encabezado con la identidad del llamante (tarea 7.4, spec
 * `ui-navigation` «Identidad del llamante siempre visible»).
 */
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FUNCIONES } from "../navegacion/funciones";
import { TEXTOS } from "../textos/es";
import { Encabezado } from "./Encabezado";

const BASE = {
  nombreAplicacion: "SecurityManager",
  logo: undefined,
  rutaLogoApi: "api/marca/logo",
  funciones: FUNCIONES,
  rutaActual: "#/inicio",
  onNavegar: vi.fn(),
};

describe("Encabezado", () => {
  it("muestra la identidad resuelta del llamante", () => {
    render(
      <Encabezado
        {...BASE}
        identidad={{ estado: "valida", sesion: { identificador: "ana@empresa.com", nombre_mostrable: "Ana Mora", tipo: "usuario" } }}
      />,
    );

    expect(screen.getByText(TEXTOS.identidad.conectadoComo, { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Ana Mora")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: TEXTOS.navegacion.abrirMenu })).toBeInTheDocument();
  });

  it("mientras se verifica la identidad no ofrece el menú", () => {
    render(<Encabezado {...BASE} identidad={{ estado: "verificando" }} />);

    expect(screen.getByText(TEXTOS.identidad.verificando)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: TEXTOS.navegacion.abrirMenu })).not.toBeInTheDocument();
  });

  it("sin identidad válida no ofrece acceso a las funciones", () => {
    render(<Encabezado {...BASE} identidad={{ estado: "invalida" }} />);

    expect(screen.queryByRole("button", { name: TEXTOS.navegacion.abrirMenu })).not.toBeInTheDocument();
  });

  it("el logo o el nombre enlazan al inicio", () => {
    render(<Encabezado {...BASE} identidad={{ estado: "invalida" }} />);

    expect(screen.getByRole("link", { name: "SecurityManager" })).toHaveAttribute("href", "#/inicio");
  });
});
