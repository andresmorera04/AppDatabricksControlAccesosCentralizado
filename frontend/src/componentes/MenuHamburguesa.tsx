/**
 * Menú de hamburguesa (change fronted-mejorado-base, tarea 7.3; spec
 * `ui-navigation` «Menú de hamburguesa»).
 *
 * Panel lateral sobre el diálogo accesible de Radix: atrapa el foco mientras
 * está abierto, se cierra con escape, al pulsar fuera o al elegir un destino,
 * y devuelve el foco al botón que lo abrió. La pantalla actual se marca con
 * `aria-current="page"`.
 */
import * as Dialogo from "@radix-ui/react-dialog";
import { useState, type MouseEvent } from "react";
import { RUTA_INICIO, type FuncionAplicacion } from "../navegacion/funciones";
import { TEXTOS } from "../textos/es";
import { IconoCerrar, IconoHamburguesa } from "./Iconos";
import estilos from "./MenuHamburguesa.module.css";

interface PropiedadesMenuHamburguesa {
  funciones: readonly FuncionAplicacion[];
  rutaActual: string;
  onNavegar: (ruta: string) => void;
}

export function MenuHamburguesa({ funciones, rutaActual, onNavegar }: PropiedadesMenuHamburguesa) {
  const [abierto, setAbierto] = useState(false);
  const destinos = [{ id: "inicio", ruta: RUTA_INICIO, nombre: TEXTOS.navegacion.inicio }, ...funciones];

  const alElegir = (ruta: string) => (evento: MouseEvent<HTMLAnchorElement>) => {
    evento.preventDefault();
    setAbierto(false);
    onNavegar(ruta);
  };

  return (
    <Dialogo.Root open={abierto} onOpenChange={setAbierto}>
      <Dialogo.Trigger className={estilos.boton} aria-label={TEXTOS.navegacion.abrirMenu}>
        <IconoHamburguesa />
      </Dialogo.Trigger>
      <Dialogo.Portal>
        <Dialogo.Overlay className={estilos.velo} />
        <Dialogo.Content className={estilos.panel}>
          <div className={estilos.cabecera}>
            <Dialogo.Title className={estilos.titulo}>{TEXTOS.navegacion.tituloMenu}</Dialogo.Title>
            <Dialogo.Close className={estilos.cerrar} aria-label={TEXTOS.navegacion.cerrarMenu}>
              <IconoCerrar />
            </Dialogo.Close>
          </div>
          <Dialogo.Description className={estilos.descripcion}>{TEXTOS.navegacion.descripcionMenu}</Dialogo.Description>
          <nav>
            <ul className={estilos.lista}>
              {destinos.map((destino) => {
                const actual = destino.ruta === rutaActual;
                return (
                  <li key={destino.id}>
                    <a
                      href={destino.ruta}
                      className={actual ? `${estilos.enlace} ${estilos.actual}` : estilos.enlace}
                      aria-current={actual ? "page" : undefined}
                      onClick={alElegir(destino.ruta)}
                    >
                      {destino.nombre}
                    </a>
                  </li>
                );
              })}
            </ul>
          </nav>
        </Dialogo.Content>
      </Dialogo.Portal>
    </Dialogo.Root>
  );
}
