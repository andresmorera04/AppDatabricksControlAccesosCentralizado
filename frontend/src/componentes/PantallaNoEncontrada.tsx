/**
 * Aviso para una dirección que no corresponde a ninguna pantalla.
 */
import type { MouseEvent } from "react";
import { RUTA_INICIO } from "../navegacion/funciones";
import { TEXTOS } from "../textos/es";

export function PantallaNoEncontrada({ onNavegar }: { onNavegar: (ruta: string) => void }) {
  const volver = (evento: MouseEvent<HTMLAnchorElement>) => {
    evento.preventDefault();
    onNavegar(RUTA_INICIO);
  };
  return (
    <section className="tarjeta">
      <h1>{TEXTOS.pantallaNoEncontrada.titulo}</h1>
      <p>
        <a href={RUTA_INICIO} onClick={volver}>
          {TEXTOS.pantallaNoEncontrada.accion}
        </a>
      </p>
    </section>
  );
}
