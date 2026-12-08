/**
 * Nombres partidos solo por sus separadores (change fronted-mejorado-revocar,
 * design.md D8 «Ajustes de la prueba de uso real», H2).
 *
 * En una columna estrecha, un nombre largo se parte únicamente tras sus
 * separadores naturales: una oportunidad de corte `<wbr>` tras cada `.` de un
 * objeto, tras `@` y `.` de un correo y tras `_` de un privilegio. El texto no
 * cambia (ni elipsis ni texto oculto); como último recurso, la hoja de estilos
 * parte dentro de la celda un segmento que por sí solo no cabe.
 */
import { Fragment } from "react";
import { segmentosPartibles } from "./nombresPartibles";

export function NombrePartible({ texto, separadores }: { texto: string; separadores: string }) {
  const segmentos = segmentosPartibles(texto, separadores);
  return (
    <>
      {segmentos.map((segmento, indice) => (
        <Fragment key={indice}>
          {segmento}
          {indice < segmentos.length - 1 ? <wbr /> : null}
        </Fragment>
      ))}
    </>
  );
}
