/**
 * Contrato de datos de la sesión del llamante (operación `sesion` del API).
 * Campos en snake_case, tal como los emite Python (design.md D11).
 */
export interface Sesion {
  identificador: string;
  nombre_mostrable: string;
  tipo: "usuario" | "grupo" | "service_principal";
}

export type EstadoIdentidad =
  | { estado: "verificando" }
  | { estado: "invalida" }
  | { estado: "valida"; sesion: Sesion };
