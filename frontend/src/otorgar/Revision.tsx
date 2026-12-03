/**
 * Revisión de la solicitud: previsualización, confirmación y reporte
 * (change fronted-mejorado-base, tareas 8.3 y 8.4).
 *
 * - Previsualización: tabla de ítems ejecutables y bloqueados con su motivo o
 *   su indicación de autoridad; confirmar solo si hay ítems ejecutables.
 * - Confirmación de un solo uso: el botón se deshabilita mientras se otorga.
 * - Reporte: tabla por ítem y, en los lotes, totales por estado con ceros.
 * - Cada principal se muestra con su etiqueta (service principals como
 *   `Client Id (Display Name)`) y cada objeto con su variante real
 *   (change fronted-mejorado-seleccion).
 */
import type { FilaResultado, RespuestaConfirmacion, RespuestaPrevisualizacion } from "../datos/tiposOtorgamiento";
import { TEXTOS } from "../textos/es";
import estilos from "./Revision.module.css";

const R = TEXTOS.revision;
const ESTADOS: Record<string, string | undefined> = R.estados;
// Variante real de cada objeto (change fronted-mejorado-seleccion, «Reporte con la variante real»).
const TIPOS_OBJETO: Record<string, string | undefined> = TEXTOS.tiposObjeto;

export type EstadoRevision =
  | { fase: "previsualizada"; huella: string; previsualizacion: RespuestaPrevisualizacion }
  | { fase: "reportada"; reporte: RespuestaConfirmacion };

interface PropiedadesRevision {
  revision: EstadoRevision | null;
  confirmando: boolean;
  onConfirmar: (idPrevisualizacion: string) => void;
  onNuevaSolicitud: () => void;
}

const CLASE_POR_ESTADO: Record<string, string | undefined> = {
  ejecutable: estilos.exito,
  otorgado: estilos.exito,
  privilegios_insuficientes: estilos.advertencia,
  fallido: estilos.error,
};

function TablaResultados({ titulo, filas }: { titulo: string; filas: readonly FilaResultado[] }) {
  return (
    <div className={estilos.contenedorTabla}>
      <table className={estilos.tabla} aria-label={titulo}>
        <thead>
          <tr>
            <th scope="col">{R.columnaPrincipal}</th>
            <th scope="col">{R.columnaPrivilegio}</th>
            <th scope="col">{R.columnaObjeto}</th>
            <th scope="col">{R.columnaEstado}</th>
            <th scope="col">{R.columnaDetalle}</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((fila, indice) => (
            <tr key={`${fila.principal_identificador}|${fila.privilegio}|${fila.objeto_identificador}|${indice}`}>
              <td data-etiqueta={R.columnaPrincipal}>{fila.principal_etiqueta ?? fila.principal_identificador}</td>
              <td data-etiqueta={R.columnaPrivilegio}>
                <code>{fila.privilegio}</code>
              </td>
              <td data-etiqueta={R.columnaObjeto}>
                {fila.objeto_identificador}
                {TIPOS_OBJETO[fila.objeto_tipo] ? <span className={estilos.variante}>{TIPOS_OBJETO[fila.objeto_tipo]}</span> : null}
              </td>
              <td data-etiqueta={R.columnaEstado}>
                <span className={`${estilos.estado} ${CLASE_POR_ESTADO[fila.estado] ?? ""}`}>{ESTADOS[fila.estado] ?? fila.estado}</span>
              </td>
              <td className={estilos.detalle} data-etiqueta={R.columnaDetalle}>{fila.motivo ?? fila.detalle ?? fila.indicacion ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Revision({ revision, confirmando, onConfirmar, onNuevaSolicitud }: PropiedadesRevision) {
  if (!revision) return null;

  if (revision.fase === "previsualizada") {
    const { previsualizacion } = revision;
    const identificador = previsualizacion.id_previsualizacion;
    return (
      <section className={`tarjeta ${estilos.revision}`} aria-labelledby="titulo-revision">
        <h2 id="titulo-revision" className={estilos.titulo}>
          {R.titulo}
        </h2>
        <p className={estilos.resumen}>
          {R.resumenPrevisualizacion(previsualizacion.totales.ejecutables, previsualizacion.totales.bloqueados)}
        </p>
        <TablaResultados titulo={R.tablaPrevisualizacion} filas={previsualizacion.filas} />
        {identificador ? (
          <div className={estilos.acciones}>
            <p className={estilos.explicacion}>{R.explicacionConfirmar}</p>
            <button type="button" className="boton-principal" disabled={confirmando} onClick={() => onConfirmar(identificador)}>
              {confirmando ? R.confirmando : R.confirmar}
            </button>
          </div>
        ) : (
          <p className={estilos.explicacion}>{R.ningunoEjecutable}</p>
        )}
      </section>
    );
  }

  const { reporte } = revision;
  return (
    <section className={`tarjeta ${estilos.revision}`} aria-labelledby="titulo-resultado">
      <h2 id="titulo-resultado" className={estilos.titulo}>
        {R.tituloResultado}
      </h2>
      {reporte.totales ? (
        <ul className={estilos.totales} aria-label={R.totales}>
          <li>{R.totalItems(reporte.totales.total_items)}</li>
          {Object.entries(reporte.totales.totales_por_estado).map(([estado, cantidad]) => (
            <li key={estado} className={`${estilos.estado} ${CLASE_POR_ESTADO[estado] ?? ""}`}>
              {`${ESTADOS[estado] ?? estado}: ${cantidad}`}
            </li>
          ))}
        </ul>
      ) : null}
      <TablaResultados titulo={R.tablaReporte} filas={reporte.filas} />
      <div className={estilos.acciones}>
        <button type="button" className="boton-principal" onClick={onNuevaSolicitud}>
          {R.nuevaSolicitud}
        </button>
      </div>
    </section>
  );
}
