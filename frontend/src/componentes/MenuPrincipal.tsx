/**
 * Menú principal (change fronted-mejorado-base, tarea 7.2; spec
 * `ui-navigation` «Menú principal con descripción y funciones»).
 *
 * Presenta el logo, el nombre y la descripción de la aplicación (desde la
 * configuración) y una tarjeta por cada función del registro.
 */
import type { MouseEvent } from "react";
import type { FuncionAplicacion } from "../navegacion/funciones";
import type { DescripcionLogo } from "../tema/tipos";
import { TEXTOS } from "../textos/es";
import { IconoFlecha } from "./Iconos";
import { Logo } from "./Logo";
import estilos from "./MenuPrincipal.module.css";

interface PropiedadesMenuPrincipal {
  nombreAplicacion: string;
  descripcion: string | null | undefined;
  logo: DescripcionLogo | undefined;
  rutaLogoApi: string;
  funciones: readonly FuncionAplicacion[];
  onNavegar: (ruta: string) => void;
}

export function MenuPrincipal({ nombreAplicacion, descripcion, logo, rutaLogoApi, funciones, onNavegar }: PropiedadesMenuPrincipal) {
  const alElegir = (ruta: string) => (evento: MouseEvent<HTMLAnchorElement>) => {
    evento.preventDefault();
    onNavegar(ruta);
  };

  return (
    <div className={estilos.menu}>
      <section className={estilos.presentacion}>
        <div className={estilos.logo}>
          <Logo logo={logo} nombreAplicacion={nombreAplicacion} rutaLogoApi={rutaLogoApi} />
        </div>
        <h1 className={estilos.nombre}>{nombreAplicacion}</h1>
        {descripcion ? <p className={estilos.descripcion}>{descripcion}</p> : null}
      </section>

      <section className={estilos.funciones} aria-labelledby="titulo-funciones">
        <h2 id="titulo-funciones" className={estilos.tituloFunciones}>
          {TEXTOS.menuPrincipal.tituloFunciones}
        </h2>
        <ul className={estilos.lista}>
          {funciones.map((funcion) => (
            <li key={funcion.id}>
              <a href={funcion.ruta} className={estilos.tarjeta} onClick={alElegir(funcion.ruta)}>
                <span className={estilos.nombreFuncion}>{funcion.nombre}</span>
                <span className={estilos.descripcionFuncion}>{funcion.descripcion}</span>
                <span className={estilos.accion} aria-hidden="true">
                  {TEXTOS.menuPrincipal.accionEntrar}
                  <IconoFlecha />
                </span>
              </a>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
