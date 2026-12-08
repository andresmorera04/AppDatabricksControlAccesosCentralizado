/**
 * Contrato del API de Revocar accesos (change fronted-mejorado-revocar,
 * design.md D7). Campos en snake_case, tal como los emite Python.
 */
import type { TipoObjeto, TipoPrincipal } from "./tiposOtorgamiento";

export type Plano = "datos" | "control";
export type Origen = "app" | "externo" | "no_determinado";
export type AlcanceDatos = "todo" | "posee_o_administra";

export interface PrincipalRef {
  tipo: TipoPrincipal;
  identificador: string;
}

export interface ObjetoRef {
  tipo: TipoObjeto;
  identificador: string;
  /**
   * Nombre legible que informa el servidor para los objetos del plano de
   * control (por ejemplo, el de un SQL warehouse); `null` en el plano de datos
   * o si no se conoce. Solo se muestra: al servidor se envían tipo e
   * identificador.
   */
  nombre?: string | null;
}

export interface CriterioInventario {
  principal: PrincipalRef | null;
  objetos: readonly ObjetoRef[];
}

export interface EntradaInventario {
  principal: PrincipalRef & { etiqueta: string };
  privilegio: string;
  objeto: ObjetoRef;
  plano: Plano;
  origen: Origen;
  revocable: boolean;
  motivo_no_revocable: string | null;
}

export interface FuenteFallida {
  fuente: string;
  tipos: TipoObjeto[];
  motivo: string;
}

export interface RespuestaInventario {
  entradas: EntradaInventario[];
  alcance_datos: AlcanceDatos;
  fuentes_fallidas: FuenteFallida[];
  tipos_no_consultados: TipoObjeto[];
  rol_no_determinado: boolean;
  avisos_incompleto: string[];
  origen_no_determinado: boolean;
  posiblemente_incompleto: boolean;
  vacio: boolean;
}

export interface ItemRevocacion {
  principal: PrincipalRef;
  privilegio: string;
  objeto: ObjetoRef;
}

export type MotivoBloqueo =
  | "sin_autoridad"
  | "no_vigente"
  | "heredado_grupo"
  | "heredado_contenedor"
  | "no_revocable"
  | "error_consulta";

export interface ItemClasificado extends ItemRevocacion {
  ejecutable: boolean;
  motivo: MotivoBloqueo | null;
  detalle: string | null;
  es_propio: boolean;
}

export interface RespuestaClasificacion {
  id_confirmacion: string | null;
  items: ItemClasificado[];
  totales: { ejecutables: number; bloqueados: number };
}

export type EstadoRevocacion = "revocado" | "fallido" | "privilegios_insuficientes";

export interface LineaRevocacion extends ItemRevocacion {
  estado: EstadoRevocacion;
  detalle: string | null;
  motivo: MotivoBloqueo | null;
  es_propio: boolean;
  origen: "app" | "externo" | null;
  identidad_ejecucion: "llamante" | "app" | null;
  ya_no_vigente: boolean;
}

export interface RespuestaConfirmacionRevocacion {
  lineas: LineaRevocacion[];
  totales: Record<EstadoRevocacion, number>;
  ya_no_vigentes: number;
}

export interface ReglasRevocacion {
  umbral_confirmacion_reforzada: number;
  maximo_items_por_lote: number;
}
