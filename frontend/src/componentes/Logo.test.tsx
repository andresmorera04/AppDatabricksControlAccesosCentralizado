/**
 * Pruebas del componente de logo con degradación (tarea 4.8).
 *
 * Spec `ui-branding`, «Degradación controlada ante un logo no disponible»: la
 * interfaz nunca muestra una imagen rota; si el logo no carga, presenta el
 * nombre de la aplicación.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Logo } from "./Logo";

const NOMBRE = "SecurityManager";
const RUTA_LOGO_API = "api/marca/logo";

describe("Logo", () => {
  it("muestra el logo remoto con su texto alternativo", () => {
    render(
      <Logo
        logo={{ disponible: true, origen: "remoto", url: "https://ejemplo.com/logo.svg", texto_alternativo: "Logo" }}
        nombreAplicacion={NOMBRE}
        rutaLogoApi={RUTA_LOGO_API}
      />,
    );

    const imagen = screen.getByRole("img", { name: "Logo" });
    expect(imagen).toHaveAttribute("src", "https://ejemplo.com/logo.svg");
  });

  it("pide el logo local a la operación del API", () => {
    render(
      <Logo
        logo={{ disponible: true, origen: "aplicacion", url: null, texto_alternativo: "Logo" }}
        nombreAplicacion={NOMBRE}
        rutaLogoApi={RUTA_LOGO_API}
      />,
    );

    expect(screen.getByRole("img", { name: "Logo" })).toHaveAttribute("src", RUTA_LOGO_API);
  });

  it("presenta el nombre de la aplicación cuando no hay logo", () => {
    render(
      <Logo
        logo={{ disponible: false, origen: null, url: null, texto_alternativo: NOMBRE }}
        nombreAplicacion={NOMBRE}
        rutaLogoApi={RUTA_LOGO_API}
      />,
    );

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText(NOMBRE)).toBeInTheDocument();
  });

  it("presenta el nombre si la imagen no carga, sin imagen rota", () => {
    render(
      <Logo
        logo={{ disponible: true, origen: "remoto", url: "https://bloqueado.com/logo.svg", texto_alternativo: "Logo" }}
        nombreAplicacion={NOMBRE}
        rutaLogoApi={RUTA_LOGO_API}
      />,
    );

    fireEvent.error(screen.getByRole("img", { name: "Logo" }));

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText(NOMBRE)).toBeInTheDocument();
  });

  it("presenta el nombre si el tema aún no está disponible", () => {
    render(<Logo logo={undefined} nombreAplicacion={NOMBRE} rutaLogoApi={RUTA_LOGO_API} />);

    expect(screen.getByText(NOMBRE)).toBeInTheDocument();
  });
});
