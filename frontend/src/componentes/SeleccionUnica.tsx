/**
 * Selección única (change fronted-mejorado-base, tarea 8.2).
 *
 * Lista desplegable nativa, accesible por defecto, para el tipo de principal,
 * el tipo de objeto y los contenedores (catálogo y esquema), que nunca se
 * escriben como texto libre (spec `grant-management-ui`).
 */
import { useId } from "react";
import { TEXTOS } from "../textos/es";
import estilos from "./SeleccionUnica.module.css";

export interface OpcionUnica {
  valor: string;
  etiqueta: string;
}

interface PropiedadesSeleccionUnica {
  etiqueta: string;
  opciones: readonly OpcionUnica[];
  valor: string | null;
  onCambiar: (valor: string | null) => void;
  textoVacio: string;
  cargando?: boolean;
}

export function SeleccionUnica({ etiqueta, opciones, valor, onCambiar, textoVacio, cargando = false }: PropiedadesSeleccionUnica) {
  const id = useId();
  const sinOpciones = !cargando && opciones.length === 0;
  return (
    <div className={estilos.campo}>
      <label htmlFor={id} className={estilos.etiqueta}>
        {etiqueta}
      </label>
      <select
        id={id}
        className={estilos.lista}
        value={valor ?? ""}
        onChange={(evento) => onCambiar(evento.target.value || null)}
        disabled={cargando || sinOpciones}
      >
        <option value="">{TEXTOS.seleccion.elegirUna}</option>
        {opciones.map((opcion) => (
          <option key={opcion.valor} value={opcion.valor}>
            {opcion.etiqueta}
          </option>
        ))}
      </select>
      {cargando ? (
        <p className={estilos.estado} aria-live="polite">
          {TEXTOS.seleccion.listando}
        </p>
      ) : sinOpciones ? (
        <p className={estilos.estado}>{textoVacio}</p>
      ) : null}
    </div>
  );
}
