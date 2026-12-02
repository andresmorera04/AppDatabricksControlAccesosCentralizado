/**
 * Selección múltiple con buscador (change fronted-mejorado-base, tarea 8.2).
 *
 * Desplegable accesible (Radix Popover) con un buscador que filtra en el
 * navegador, casillas por opción y fichas con lo elegido. Con listados
 * extensos virtualiza las filas (tarea 8.5), de modo que cientos de opciones
 * se desplazan y filtran con fluidez. Indica cuándo está listando y, sin
 * opciones, lo avisa sin ofrecer una opción ficticia.
 */
import * as Popover from "@radix-ui/react-popover";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useId, useMemo, useRef, useState } from "react";
import { TEXTOS } from "../textos/es";
import { IconoActualizar, IconoCerrar } from "./Iconos";
import estilos from "./SeleccionMultiple.module.css";

export interface OpcionSeleccion {
  valor: string;
  etiqueta: string;
}

interface PropiedadesSeleccionMultiple {
  etiqueta: string;
  opciones: readonly OpcionSeleccion[];
  seleccionados: readonly string[];
  onCambiar: (seleccionados: string[]) => void;
  textoVacio: string;
  cargando?: boolean;
  deshabilitado?: boolean;
  onActualizar?: () => void;
}

// A partir de esta cantidad de opciones la lista se virtualiza.
const UMBRAL_VIRTUALIZACION = 60;
const ALTO_FILA = 40;
const FILAS_ADICIONALES = 8;

export function SeleccionMultiple({
  etiqueta,
  opciones,
  seleccionados,
  onCambiar,
  textoVacio,
  cargando = false,
  deshabilitado = false,
  onActualizar,
}: PropiedadesSeleccionMultiple) {
  const id = useId();
  const [busqueda, setBusqueda] = useState("");
  const elegidos = useMemo(() => new Set(seleccionados), [seleccionados]);
  const etiquetaDe = useMemo(() => new Map(opciones.map((opcion) => [opcion.valor, opcion.etiqueta])), [opciones]);
  const filtradas = useMemo(() => {
    const texto = busqueda.trim().toLowerCase();
    return texto ? opciones.filter((opcion) => opcion.etiqueta.toLowerCase().includes(texto)) : opciones;
  }, [opciones, busqueda]);
  const sinOpciones = !cargando && opciones.length === 0;

  const alternar = (valor: string) => {
    onCambiar(elegidos.has(valor) ? seleccionados.filter((elegido) => elegido !== valor) : [...seleccionados, valor]);
  };

  const resumen = seleccionados.length ? TEXTOS.seleccion.cantidadElegida(seleccionados.length) : TEXTOS.seleccion.ningunoElegido;

  return (
    <div className={estilos.campo}>
      <div className={estilos.cabecera}>
        <span id={`${id}-etiqueta`} className={estilos.etiqueta}>
          {etiqueta}
        </span>
        {onActualizar ? (
          <button
            type="button"
            className={estilos.actualizar}
            onClick={onActualizar}
            aria-label={`${TEXTOS.seleccion.actualizar} ${etiqueta}`}
            disabled={cargando}
          >
            <IconoActualizar />
          </button>
        ) : null}
      </div>

      <Popover.Root onOpenChange={(abierto) => !abierto && setBusqueda("")}>
        <Popover.Trigger
          className={estilos.disparador}
          disabled={cargando || deshabilitado || sinOpciones}
          aria-labelledby={`${id}-etiqueta ${id}-resumen`}
        >
          <span id={`${id}-resumen`}>{resumen}</span>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content className={estilos.panel} align="start" sideOffset={6}>
            <input
              type="search"
              className={estilos.buscador}
              value={busqueda}
              onChange={(evento) => setBusqueda(evento.target.value)}
              aria-label={TEXTOS.seleccion.buscar}
              placeholder={TEXTOS.seleccion.buscar}
              autoFocus
            />
            <ListaOpciones
              etiqueta={etiqueta}
              opciones={filtradas}
              elegidos={elegidos}
              onAlternar={alternar}
            />
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>

      {cargando ? (
        <p className={estilos.estado} aria-live="polite">
          {TEXTOS.seleccion.listando}
        </p>
      ) : sinOpciones ? (
        <p className={estilos.estado}>{textoVacio}</p>
      ) : null}

      {seleccionados.length ? (
        <ul className={estilos.fichas} aria-label={TEXTOS.seleccion.elegidos}>
          {seleccionados.map((valor) => {
            const texto = etiquetaDe.get(valor) ?? valor;
            return (
              <li key={valor} className={estilos.ficha}>
                <span className={estilos.textoFicha}>{texto}</span>
                <button
                  type="button"
                  className={estilos.quitar}
                  onClick={() => alternar(valor)}
                  aria-label={`${TEXTOS.seleccion.quitar} ${texto}`}
                >
                  <IconoCerrar />
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}

interface PropiedadesListaOpciones {
  etiqueta: string;
  opciones: readonly OpcionSeleccion[];
  elegidos: ReadonlySet<string>;
  onAlternar: (valor: string) => void;
}

function Opcion({ opcion, elegida, onAlternar }: { opcion: OpcionSeleccion; elegida: boolean; onAlternar: (valor: string) => void }) {
  return (
    <label className={estilos.opcion}>
      <input type="checkbox" checked={elegida} onChange={() => onAlternar(opcion.valor)} />
      <span>{opcion.etiqueta}</span>
    </label>
  );
}

function ListaOpciones({ etiqueta, opciones, elegidos, onAlternar }: PropiedadesListaOpciones) {
  if (!opciones.length) {
    return <p className={estilos.estado}>{TEXTOS.seleccion.sinCoincidencias}</p>;
  }
  if (opciones.length < UMBRAL_VIRTUALIZACION) {
    return (
      <div role="group" aria-label={etiqueta} className={estilos.lista}>
        {opciones.map((opcion) => (
          <Opcion key={opcion.valor} opcion={opcion} elegida={elegidos.has(opcion.valor)} onAlternar={onAlternar} />
        ))}
      </div>
    );
  }
  return <ListaVirtual etiqueta={etiqueta} opciones={opciones} elegidos={elegidos} onAlternar={onAlternar} />;
}

function ListaVirtual({ etiqueta, opciones, elegidos, onAlternar }: PropiedadesListaOpciones) {
  const contenedor = useRef<HTMLDivElement>(null);
  // eslint-disable-next-line react-hooks/incompatible-library -- el virtualizador devuelve funciones no memoizables; es el uso documentado.
  const virtualizador = useVirtualizer({
    count: opciones.length,
    getScrollElement: () => contenedor.current,
    estimateSize: () => ALTO_FILA,
    overscan: FILAS_ADICIONALES,
  });
  return (
    <div ref={contenedor} role="group" aria-label={etiqueta} className={estilos.lista}>
      <div className={estilos.espacioVirtual} style={{ height: virtualizador.getTotalSize() }}>
        {virtualizador.getVirtualItems().map((fila) => {
          const opcion = opciones[fila.index];
          if (!opcion) return null;
          return (
            <div key={opcion.valor} className={estilos.filaVirtual} style={{ transform: `translateY(${fila.start}px)` }}>
              <Opcion opcion={opcion} elegida={elegidos.has(opcion.valor)} onAlternar={onAlternar} />
            </div>
          );
        })}
      </div>
    </div>
  );
}
