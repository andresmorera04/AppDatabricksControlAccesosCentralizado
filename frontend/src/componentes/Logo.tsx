/**
 * Logo de la marca (change fronted-mejorado-base, spec `ui-branding`).
 *
 * - Logo remoto: lo carga el navegador desde su URL.
 * - Logo local: lo sirve la propia App por su operación de logo.
 * - Sin logo, o si la imagen no carga: se presenta el nombre de la
 *   aplicación; nunca se muestra una imagen rota.
 */
import { useState } from "react";
import type { DescripcionLogo } from "../tema/tipos";
import estilos from "./Logo.module.css";

interface PropiedadesLogo {
  logo: DescripcionLogo | undefined;
  nombreAplicacion: string;
  rutaLogoApi: string;
}

export function Logo({ logo, nombreAplicacion, rutaLogoApi }: PropiedadesLogo) {
  const [imagenFallida, setImagenFallida] = useState(false);

  const fuente =
    logo?.disponible && logo.origen === "remoto"
      ? logo.url
      : logo?.disponible && logo.origen === "aplicacion"
        ? rutaLogoApi
        : null;

  if (!fuente || imagenFallida) {
    return <span className={estilos.nombre}>{nombreAplicacion}</span>;
  }

  return (
    <img
      className={estilos.logo}
      src={fuente}
      alt={logo?.texto_alternativo ?? nombreAplicacion}
      onError={() => setImagenFallida(true)}
      decoding="async"
    />
  );
}
