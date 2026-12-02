/**
 * Encabezado de todas las pantallas (change fronted-mejorado-base, tarea 7.4;
 * spec `ui-navigation` «Identidad del llamante siempre visible»).
 *
 * Muestra el menú de hamburguesa (solo con identidad válida), el logo con
 * enlace al inicio y la identidad del llamante.
 */
import type { MouseEvent } from "react";
import type { EstadoIdentidad } from "../datos/tipos";
import { RUTA_INICIO, type FuncionAplicacion } from "../navegacion/funciones";
import type { DescripcionLogo } from "../tema/tipos";
import { TEXTOS } from "../textos/es";
import estilos from "./Encabezado.module.css";
import { Logo } from "./Logo";
import { MenuHamburguesa } from "./MenuHamburguesa";

interface PropiedadesEncabezado {
  nombreAplicacion: string;
  logo: DescripcionLogo | undefined;
  rutaLogoApi: string;
  funciones: readonly FuncionAplicacion[];
  rutaActual: string;
  identidad: EstadoIdentidad;
  onNavegar: (ruta: string) => void;
}

export function Encabezado({ nombreAplicacion, logo, rutaLogoApi, funciones, rutaActual, identidad, onNavegar }: PropiedadesEncabezado) {
  const irAlInicio = (evento: MouseEvent<HTMLAnchorElement>) => {
    evento.preventDefault();
    onNavegar(RUTA_INICIO);
  };

  return (
    <header className={estilos.encabezado}>
      <div className={estilos.contenido}>
        <div className={estilos.inicio}>
          {identidad.estado === "valida" ? (
            <MenuHamburguesa funciones={funciones} rutaActual={rutaActual} onNavegar={onNavegar} />
          ) : null}
          <a href={RUTA_INICIO} className={estilos.marca} onClick={irAlInicio} aria-label={nombreAplicacion}>
            <Logo logo={logo} nombreAplicacion={nombreAplicacion} rutaLogoApi={rutaLogoApi} />
          </a>
        </div>
        <div className={estilos.identidad} aria-live="polite">
          {identidad.estado === "valida" ? (
            <span>
              <span className={estilos.etiqueta}>{TEXTOS.identidad.conectadoComo} </span>
              <strong title={identidad.sesion.identificador}>{identidad.sesion.nombre_mostrable}</strong>
            </span>
          ) : identidad.estado === "verificando" ? (
            <span className={estilos.etiqueta}>{TEXTOS.identidad.verificando}</span>
          ) : null}
        </div>
      </div>
    </header>
  );
}
