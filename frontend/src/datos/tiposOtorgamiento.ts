/**
 * Contrato del API de otorgamiento (change fronted-mejorado-base, tarea 6.1).
 * Campos en snake_case, tal como los emite Python (design.md D11).
 */
export type TipoPrincipal = "usuario" | "grupo" | "service_principal";

export type TipoObjeto =
  | "catalogo"
  | "esquema"
  | "tabla_delta"
  | "streaming_table"
  | "vista_materializada"
  | "vista_sql"
  | "volumen"
  | "modelo_ml"
  | "external_location"
  | "connection"
  | "computo_clasico"
  | "computo_serverless"
  | "sql_warehouse"
  | "databricks_app"
  | "uso_token";

export type Contenedor = "catalogo" | "esquema";

export interface DescripcionTipoObjeto {
  tipo: TipoObjeto;
  plano: "datos" | "control";
  contenedores: Contenedor[];
}

export interface OpcionPrincipal {
  tipo: TipoPrincipal;
  identificador: string;
  etiqueta: string;
}

export interface OpcionObjeto {
  tipo: TipoObjeto;
  identificador: string;
  etiqueta: string;
}

export interface SeleccionGrant {
  principales: ReadonlyArray<{ tipo: TipoPrincipal; identificador: string }>;
  objetos: ReadonlyArray<{ tipo: TipoObjeto; identificador: string }>;
  privilegios: readonly string[];
}

export interface FilaResultado {
  principal_identificador: string;
  principal_tipo: string;
  /** Etiqueta para mostrar (service principals: `Client Id (Display Name)`). */
  principal_etiqueta?: string | null;
  privilegio: string;
  objeto_identificador: string;
  objeto_tipo: string;
  estado: string;
  detalle: string | null;
  trazabilidad: string[];
  privilegio_requerido: string | null;
  privilegio_faltante: string | null;
  indicacion: string | null;
  motivo: string | null;
}

export interface RespuestaPrevisualizacion {
  id_previsualizacion: string | null;
  filas: FilaResultado[];
  totales: { ejecutables: number; bloqueados: number };
}

export interface RespuestaConfirmacion {
  filas: FilaResultado[];
  totales: { total_items: number; totales_por_estado: Record<string, number> } | null;
}

/* ------------------------------------------------------------------------
 * Selección por nombres (change fronted-mejorado-seleccion, design.md D11).
 * --------------------------------------------------------------------- */

export type GrupoTipoObjeto =
  | "tablas_vistas"
  | "catalogo"
  | "esquema"
  | "volumen"
  | "modelo_ml"
  | "external_location"
  | "connection"
  | "computo_clasico"
  | "computo_serverless"
  | "sql_warehouse"
  | "databricks_app"
  | "uso_token";

export interface DescripcionGrupoTipoObjeto {
  grupo: GrupoTipoObjeto;
  tipos: TipoObjeto[];
  plano: "datos" | "control";
  contenedores: Contenedor[];
  formato: string;
  partes: number;
}

export interface ReglasSeleccionApi {
  separadores_de_elementos: string[];
  separadores_de_partes: string[];
  maximo_nombres_por_pegado: number;
  limite_items_por_lote: number;
  milisegundos_espera_busqueda: number;
  longitud_minima_busqueda: number;
  fichas_visibles_sin_desplazamiento: number;
}

export interface ListadoConRecorte<T> {
  opciones: T[];
  truncado: boolean;
  tipos_fallidos?: TipoPrincipal[];
}
