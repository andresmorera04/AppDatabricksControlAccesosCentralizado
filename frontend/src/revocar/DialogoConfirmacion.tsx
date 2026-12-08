/**
 * Mensaje de confirmación único de Revocar accesos (change
 * fronted-mejorado-revocar, tarea 7.6; design.md D8), sobre
 * `@radix-ui/react-dialog`, que retiene el foco mientras está abierto.
 *
 * - Con una fila ejecutable usa la frase exacta de la spec con sus datos; con
 *   varias, la frase de N privilegios y la lista de cada uno.
 * - Las filas bloqueadas por la clasificación previa van aparte con su
 *   motivo y no se revocan; si no hay ejecutables, solo se ofrece cerrar.
 * - Las filas de privilegio propio llevan su advertencia.
 * - Foco inicial en «No»; escape o pulsar fuera equivalen a «No». Al cerrar,
 *   el foco vuelve a la acción de retirar.
 * - Desde el umbral configurado de filas ejecutables hay que escribir la
 *   cantidad para habilitar «Sí».
 */
import * as Dialogo from "@radix-ui/react-dialog";
import { useId, useRef, useState, type RefObject } from "react";
import type { ItemClasificado, RespuestaClasificacion } from "../datos/tiposRevocacion";
import { TEXTOS } from "../textos/es";
import estilos from "./DialogoConfirmacion.module.css";

const R = TEXTOS.revocar;
const C = R.confirmacion;

export interface PropiedadesConfirmacion {
  clasificacion: RespuestaClasificacion | null;
  umbral: number;
  /** Etiqueta para mostrar del principal de un ítem (service principals: `Client Id (Display Name)`). */
  etiquetaDe: (item: ItemClasificado) => string;
  /** Texto del objeto de un ítem: con nombre legible, `nombre (identificador)`. */
  objetoDe: (item: ItemClasificado) => string;
  onSi: (ejecutables: ItemClasificado[]) => void;
  onNo: () => void;
  /** Control al que vuelve el foco al cerrar. */
  retorno: RefObject<HTMLElement | null>;
}

export function DialogoConfirmacion({ clasificacion, ...resto }: PropiedadesConfirmacion) {
  return (
    <Dialogo.Root open={clasificacion !== null} onOpenChange={(abierto) => !abierto && resto.onNo()}>
      {clasificacion ? <Contenido key={clasificacion.id_confirmacion ?? "sin-ejecutables"} clasificacion={clasificacion} {...resto} /> : null}
    </Dialogo.Root>
  );
}

function Contenido({ clasificacion, umbral, etiquetaDe, objetoDe, onSi, onNo, retorno }: PropiedadesConfirmacion & { clasificacion: RespuestaClasificacion }) {
  const no = useRef<HTMLButtonElement>(null);
  const [cantidadEscrita, setCantidadEscrita] = useState("");
  const idReforzada = useId();
  const ejecutables = clasificacion.items.filter((item) => item.ejecutable);
  const bloqueadas = clasificacion.items.filter((item) => !item.ejecutable);
  const reforzada = ejecutables.length >= umbral;
  const habilitado = !reforzada || cantidadEscrita.trim() === String(ejecutables.length);
  const fila = (item: ItemClasificado) => C.fila(item.privilegio, objetoDe(item), etiquetaDe(item));
  const unica = ejecutables.length === 1 ? ejecutables[0] : undefined;

  return (
    <Dialogo.Portal>
      <Dialogo.Overlay className={estilos.velo} />
      <Dialogo.Content
        role="alertdialog"
        className={estilos.dialogo}
        onOpenAutoFocus={(evento) => {
          evento.preventDefault();
          no.current?.focus();
        }}
        onCloseAutoFocus={(evento) => {
          evento.preventDefault();
          retorno.current?.focus();
        }}
      >
        <Dialogo.Title className={estilos.titulo}>{C.titulo}</Dialogo.Title>
        <Dialogo.Description className={estilos.pregunta}>
          {unica
            ? C.una(unica.privilegio, objetoDe(unica), etiquetaDe(unica))
            : ejecutables.length
              ? C.varias(ejecutables.length)
              : C.ninguna}
        </Dialogo.Description>

        {ejecutables.length ? (
          <ul aria-label={C.ejecutables} className={estilos.lista} hidden={Boolean(unica) && !unica?.es_propio}>
            {ejecutables.map((item) => (
              <li key={fila(item)} className={estilos.item}>
                <span>{fila(item)}</span>
                {item.es_propio ? <span className={estilos.propio}>{C.propio}</span> : null}
              </li>
            ))}
          </ul>
        ) : null}

        {bloqueadas.length ? (
          <section className={estilos.bloqueadas}>
            <h3 className={estilos.subtitulo}>{C.bloqueadas}</h3>
            <ul aria-label={C.bloqueadas} className={estilos.lista}>
              {bloqueadas.map((item) => (
                <li key={fila(item)} className={estilos.item}>
                  <span>{fila(item)}</span>
                  <span className={estilos.motivo}>{item.motivo ? R.motivos[item.motivo] : null}</span>
                  {item.detalle ? <span className={estilos.motivo}>{item.detalle}</span> : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        {ejecutables.length && reforzada ? (
          <div className={estilos.reforzada}>
            <label htmlFor={idReforzada}>{C.reforzada(ejecutables.length)}</label>
            <input
              id={idReforzada}
              type="text"
              inputMode="numeric"
              autoComplete="off"
              value={cantidadEscrita}
              onChange={(evento) => setCantidadEscrita(evento.target.value)}
            />
          </div>
        ) : null}

        <div className={estilos.acciones}>
          {ejecutables.length ? (
            <>
              <button ref={no} type="button" className="boton-secundario" onClick={onNo}>
                {C.no}
              </button>
              <button type="button" className="boton-principal" disabled={!habilitado} onClick={() => onSi(ejecutables)}>
                {C.si}
              </button>
            </>
          ) : (
            <button ref={no} type="button" className="boton-principal" onClick={onNo}>
              {C.cerrar}
            </button>
          )}
        </div>
      </Dialogo.Content>
    </Dialogo.Portal>
  );
}
