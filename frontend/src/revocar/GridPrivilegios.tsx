/**
 * Grid de privilegios directos de Revocar accesos (change
 * fronted-mejorado-revocar, tarea 7.4; design.md D8).
 *
 * - `@tanstack/react-table` (v9): cinco columnas en el orden de la spec
 *   («Privilegio Activo», principal, objeto, privilegio y origen),
 *   ordenación por columna y filtro de texto. No hay casilla de encabezado:
 *   cada fila se desmarca por separado.
 * - `@tanstack/react-virtual`: con muchas filas solo se dibujan las visibles
 *   (más un margen), con filas espaciadoras ocultas a la accesibilidad y
 *   `aria-rowcount`/`aria-rowindex` para conservar la posición real.
 * - La casilla refleja el estado de la fila: marcada (activa o en curso),
 *   desmarcada (pendiente, revocada o ya no vigente) y deshabilitada cuando
 *   el privilegio no es revocable o el lote está en curso.
 * - Geometría (ajustes de la prueba de uso real, H2): `table-layout: fixed`
 *   con los anchos de columna declarados una sola vez (`<colgroup>`), de modo
 *   que encabezado y cuerpo quedan alineados. Los nombres se parten solo por
 *   sus separadores (`NombrePartible`); las filas pueden ocupar varias líneas
 *   y, al virtualizar, cada fila se mide para que nunca se superpongan.
 * - En un teléfono (por debajo de 30rem) cada fila se presenta como tarjeta,
 *   solo con estilos: la casilla y su estado arriba y debajo los pares
 *   rótulo-valor; la tabla y sus roles se conservan para los lectores de
 *   pantalla y los encabezados quedan como barra de ordenación.
 * - Objetos del plano de control con nombre legible (H3): la celda muestra el
 *   nombre y debajo, en texto secundario, el identificador; la ordenación usa
 *   el nombre y el filtro por texto busca en ambos.
 */
import {
  createColumnHelper,
  createFilteredRowModel,
  createSortedRowModel,
  filterFn_includesString,
  globalFilteringFeature,
  columnFilteringFeature,
  rowSortingFeature,
  sortFn_alphanumeric,
  tableFeatures,
  useTable,
  type SortingState,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useRef, useState, type ReactNode } from "react";
import { nombreLegible } from "../datos/revocacion";
import type { ObjetoRef } from "../datos/tiposRevocacion";
import { TEXTOS } from "../textos/es";
import { textoObjeto, type FilaGrid } from "./estado";
import estilos from "./GridPrivilegios.module.css";
import { NombrePartible } from "../componentes/NombrePartible";
import { SEPARADORES } from "../componentes/nombresPartibles";

const R = TEXTOS.revocar;

const CARACTERISTICAS = tableFeatures({
  columnFilteringFeature,
  globalFilteringFeature,
  rowSortingFeature,
  filteredRowModel: createFilteredRowModel(),
  sortedRowModel: createSortedRowModel(),
  filterFns: { includesString: filterFn_includesString },
  sortFns: { alphanumeric: sortFn_alphanumeric },
});

function valorObjeto(objeto: ObjetoRef): string {
  const nombre = nombreLegible(objeto);
  return nombre ? `${nombre} ${objeto.identificador}` : objeto.identificador;
}

const columna = createColumnHelper<typeof CARACTERISTICAS, FilaGrid>();

const COLUMNAS = columna.columns([
  columna.display({ id: "activo", header: R.columnas.activo, enableSorting: false, enableGlobalFilter: false }),
  columna.accessor((fila) => fila.entrada.principal.etiqueta, { id: "principal", header: R.columnas.principal }),
  // Empieza por el nombre legible (ordena por él) y lleva el identificador (el filtro busca en ambos).
  columna.accessor((fila) => valorObjeto(fila.entrada.objeto), { id: "objeto", header: R.columnas.objeto }),
  columna.accessor((fila) => fila.entrada.privilegio, { id: "privilegio", header: R.columnas.privilegio }),
  columna.accessor((fila) => R.origenes[fila.entrada.origen], { id: "origen", header: R.columnas.origen }),
]);

// Ancho de cada columna (clase de su `<col>`), definido una sola vez para encabezado y cuerpo.
const CLASE_COLUMNA: Record<string, string | undefined> = {
  activo: estilos.columnaActivo,
  principal: estilos.columnaPrincipal,
  objeto: estilos.columnaObjeto,
  privilegio: estilos.columnaPrivilegio,
  origen: estilos.columnaOrigen,
};

// A partir de esta cantidad de filas se virtualiza el cuerpo del grid.
const UMBRAL_VIRTUALIZACION = 60;
// Alto estimado de una fila de una línea; las filas reales se miden (pueden ocupar varias líneas).
const ALTO_FILA = 44;
const FILAS_ADICIONALES = 10;

export interface PropiedadesGrid {
  filas: readonly FilaGrid[];
  /** Desmarca o vuelve a marcar la casilla de una fila. */
  onAlternar: (fila: FilaGrid) => void;
  /** Lote en curso: no se admite desmarcar. */
  bloqueado?: boolean;
  /** Contenido sobre el grid (recuento, acciones). */
  children?: (recuento: { mostradas: number; total: number }) => ReactNode;
}

const MARCADA: Record<FilaGrid["estado"], boolean> = {
  activa: true,
  en_curso: true,
  pendiente: false,
  revocada: false,
  no_vigente: false,
};

export function GridPrivilegios({ filas, onAlternar, bloqueado = false, children }: PropiedadesGrid) {
  const [ordenacion, setOrdenacion] = useState<SortingState>([]);
  const [filtro, setFiltro] = useState("");
  const tabla = useTable({
    features: CARACTERISTICAS,
    columns: COLUMNAS,
    data: filas as FilaGrid[],
    getRowId: (fila) => fila.clave,
    state: { sorting: ordenacion, globalFilter: filtro },
    onSortingChange: setOrdenacion,
    onGlobalFilterChange: setFiltro,
    globalFilterFn: "includesString",
  });
  const visibles = tabla.getRowModel().rows;

  const contenedor = useRef<HTMLDivElement>(null);
  const virtualiza = visibles.length > UMBRAL_VIRTUALIZACION;
  // eslint-disable-next-line react-hooks/incompatible-library -- el virtualizador devuelve funciones no memoizables; es el uso documentado.
  const virtualizador = useVirtualizer({
    count: visibles.length,
    getScrollElement: () => contenedor.current,
    estimateSize: () => ALTO_FILA,
    overscan: FILAS_ADICIONALES,
    enabled: virtualiza,
    // Medida inicial hasta que el navegador informe la real del contenedor.
    initialRect: { width: 0, height: ALTO_FILA * FILAS_ADICIONALES },
    // Alto real de cada fila dibujada, con la separación entre tarjetas en un teléfono
    // (sin diseño calculado, la estimación).
    measureElement: (elemento) =>
      elemento.getBoundingClientRect().height + (Number.parseFloat(getComputedStyle(elemento).marginBottom) || 0) || ALTO_FILA,
  });
  const elementos = virtualiza
    ? virtualizador.getVirtualItems()
    : visibles.map((_, indice) => ({ index: indice, start: indice * ALTO_FILA, end: (indice + 1) * ALTO_FILA }));
  const espacioSuperior = virtualiza ? (elementos[0]?.start ?? 0) : 0;
  const espacioInferior = virtualiza ? virtualizador.getTotalSize() - (elementos.at(-1)?.end ?? 0) : 0;

  return (
    <div className={estilos.grid}>
      <div className={estilos.herramientas}>
        <input
          type="search"
          className={estilos.filtro}
          aria-label={R.filtroTexto}
          placeholder={R.filtroTexto}
          value={filtro}
          onChange={(evento) => setFiltro(evento.target.value)}
        />
        {children?.({ mostradas: visibles.length, total: filas.length })}
      </div>
      <div ref={contenedor} className={estilos.desplazamiento}>
        <table className={estilos.tabla} aria-label={R.tabla} aria-rowcount={visibles.length + 1}>
          <colgroup>
            {COLUMNAS.map((definicion) => (
              <col key={definicion.id} className={CLASE_COLUMNA[definicion.id ?? ""]} />
            ))}
          </colgroup>
          <thead>
            {tabla.getHeaderGroups().map((grupo) => (
              <tr key={grupo.id} aria-rowindex={1}>
                {grupo.headers.map((encabezado) => {
                  const titulo = String(encabezado.column.columnDef.header);
                  const orden = encabezado.column.getIsSorted();
                  return (
                    <th
                      key={encabezado.id}
                      scope="col"
                      aria-sort={orden === "asc" ? "ascending" : orden === "desc" ? "descending" : undefined}
                      className={estilos.encabezado}
                    >
                      {encabezado.column.getCanSort() ? (
                        <button
                          type="button"
                          className={estilos.ordenar}
                          onClick={encabezado.column.getToggleSortingHandler()}
                          aria-label={R.ordenarPor(titulo)}
                        >
                          <span className={estilos.textoOrden}>{titulo}</span>
                          <span aria-hidden="true" className={estilos.indicadorOrden} data-orden={orden || "ninguno"} />
                        </button>
                      ) : (
                        titulo
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {espacioSuperior > 0 ? (
              <tr aria-hidden="true" style={{ height: espacioSuperior }} />
            ) : null}
            {elementos.map((elemento) => {
              const fila = visibles[elemento.index];
              if (!fila) return null;
              return (
                <FilaPrivilegio
                  key={fila.id}
                  fila={fila.original}
                  indice={elemento.index + 2}
                  posicion={elemento.index}
                  medir={virtualiza ? virtualizador.measureElement : undefined}
                  bloqueado={bloqueado}
                  onAlternar={onAlternar}
                />
              );
            })}
            {espacioInferior > 0 ? (
              <tr aria-hidden="true" style={{ height: espacioInferior }} />
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function FilaPrivilegio({
  fila,
  indice,
  posicion,
  medir,
  bloqueado,
  onAlternar,
}: {
  fila: FilaGrid;
  indice: number;
  /** Posición en las filas visibles, para medirla al virtualizar. */
  posicion: number;
  medir: ((elemento: HTMLTableRowElement | null) => void) | undefined;
  bloqueado: boolean;
  onAlternar: (fila: FilaGrid) => void;
}) {
  const { entrada } = fila;
  const noRevocable = !entrada.revocable;
  const estadoVisible = fila.estado === "activa" ? null : R.estadosFila[fila.estado];
  const motivo = noRevocable ? entrada.motivo_no_revocable : fila.motivo;
  return (
    <tr ref={medir} data-index={posicion} aria-rowindex={indice} className={estilos.fila} data-estado={fila.estado}>
      <td>
        <div className={estilos.casilla}>
          <input
            type="checkbox"
            checked={MARCADA[fila.estado]}
            disabled={noRevocable || fila.estado === "en_curso" || fila.estado === "no_vigente"}
            aria-disabled={bloqueado || fila.estado === "revocada" ? true : undefined}
            aria-label={R.casilla(entrada.privilegio, textoObjeto(entrada.objeto), entrada.principal.etiqueta)}
            onChange={() => {
              if (!bloqueado) onAlternar(fila);
            }}
          />
          {estadoVisible ? <span className={estilos.estado}>{estadoVisible}</span> : null}
          {motivo ? <span className={estilos.motivo}>{motivo}</span> : null}
        </div>
      </td>
      <Celda etiqueta={R.columnas.principal}>
        <NombrePartible texto={entrada.principal.etiqueta} separadores={SEPARADORES.principal} />
      </Celda>
      <Celda etiqueta={R.columnas.objeto}>
        <CeldaObjeto objeto={entrada.objeto} />
      </Celda>
      <Celda etiqueta={R.columnas.privilegio}>
        <NombrePartible texto={entrada.privilegio} separadores={SEPARADORES.privilegio} />
      </Celda>
      <Celda etiqueta={R.columnas.origen} clase={estilos.origen}>
        {R.origenes[entrada.origen]}
      </Celda>
    </tr>
  );
}

/**
 * Celda de datos. En un teléfono la fila se presenta como tarjeta y cada valor
 * lleva delante el nombre de su columna; ese rótulo es solo visual
 * (`aria-hidden`): los lectores de pantalla siguen anunciando el encabezado.
 */
function Celda({ etiqueta, clase, children }: { etiqueta: string; clase?: string | undefined; children: ReactNode }) {
  return (
    <td className={clase}>
      <span className={estilos.etiquetaMovil} data-rol="etiqueta" aria-hidden="true">
        {etiqueta}
      </span>
      <div className={estilos.valor} data-rol="valor">
        {children}
      </div>
    </td>
  );
}

/** Objeto: con nombre legible, el nombre y debajo, en texto secundario, el identificador. */
function CeldaObjeto({ objeto }: { objeto: ObjetoRef }) {
  const nombre = nombreLegible(objeto);
  const identificador = <NombrePartible texto={objeto.identificador} separadores={SEPARADORES.objeto} />;
  if (!nombre) return identificador;
  return (
    <>
      <span className={estilos.nombreObjeto}>
        <NombrePartible texto={nombre} separadores={SEPARADORES.objeto} />
      </span>
      <span className={estilos.identificador} data-rol="identificador">
        {identificador}
      </span>
    </>
  );
}
