/**
 * Estado sin identidad válida (change fronted-mejorado-base, tarea 7.4; spec
 * `ui-navigation` «Identidad del llamante siempre visible»): explica la
 * situación y no ofrece acceso a las funciones.
 */
import { TEXTOS } from "../textos/es";
import estilos from "./EstadoSinIdentidad.module.css";

export function EstadoSinIdentidad({ onReintentar }: { onReintentar: () => void }) {
  return (
    <section role="alert" className={`tarjeta ${estilos.estado}`}>
      <h1 className={estilos.titulo}>{TEXTOS.identidad.sinIdentidadTitulo}</h1>
      <p className={estilos.mensaje}>{TEXTOS.identidad.sinIdentidadMensaje}</p>
      <button type="button" className="boton-principal" onClick={onReintentar}>
        {TEXTOS.identidad.reintentar}
      </button>
    </section>
  );
}
