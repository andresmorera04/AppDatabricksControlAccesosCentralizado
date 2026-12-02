/**
 * Cliente del API de la aplicación (change fronted-mejorado-base, design.md
 * D3 y D4; tareas 7.4 y 8.1).
 *
 * - Lecturas: `GET` con `Accept: application/json` y parámetros de consulta.
 * - Escrituras: `POST` con cuerpo JSON y la marca propia de la interfaz
 *   (encabezado y valor de `marca_peticion_interfaz` en el archivo de
 *   propiedades), que el servidor exige en las operaciones que modifican
 *   permisos.
 * - Errores: toda respuesta no satisfactoria, un fallo de red o una respuesta
 *   que no es JSON se convierten en `ErrorApi`, con el código y el mensaje
 *   uniformes del servidor cuando los hay.
 */
import { marca_peticion_interfaz as marcaInterfaz } from "../../../config/app_properties.json";

export interface ErrorDeCampo {
  campo: string;
  motivo: string;
}

const CODIGO_ERROR_RED = "error_de_red";
const CODIGO_RESPUESTA_NO_VALIDA = "respuesta_no_valida";

export class ErrorApi extends Error {
  readonly estado: number;
  readonly codigo: string;
  readonly errores: ErrorDeCampo[];

  constructor(estado: number, codigo: string, mensaje: string, errores: ErrorDeCampo[] = []) {
    super(mensaje);
    this.name = "ErrorApi";
    this.estado = estado;
    this.codigo = codigo;
    this.errores = errores;
  }
}

type ParametrosConsulta = Record<string, string | number | boolean | null | undefined>;

function rutaConParametros(ruta: string, parametros?: ParametrosConsulta): string {
  if (!parametros) return ruta;
  const consulta = new URLSearchParams();
  for (const [clave, valor] of Object.entries(parametros)) {
    if (valor !== undefined && valor !== null && valor !== "") consulta.append(clave, String(valor));
  }
  const texto = consulta.toString();
  return texto ? `${ruta}?${texto}` : ruta;
}

async function solicitar<T>(ruta: string, opciones: RequestInit): Promise<T> {
  let respuesta: Response;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch (excepcion) {
    throw new ErrorApi(0, CODIGO_ERROR_RED, excepcion instanceof Error ? excepcion.message : String(excepcion));
  }

  let cuerpo: unknown;
  try {
    cuerpo = await respuesta.json();
  } catch {
    throw new ErrorApi(respuesta.status, CODIGO_RESPUESTA_NO_VALIDA, respuesta.statusText);
  }

  if (!respuesta.ok) {
    const datos = (cuerpo ?? {}) as { codigo?: string; mensaje?: string; errores?: ErrorDeCampo[] };
    throw new ErrorApi(
      respuesta.status,
      datos.codigo ?? CODIGO_RESPUESTA_NO_VALIDA,
      datos.mensaje ?? respuesta.statusText,
      datos.errores ?? [],
    );
  }
  return cuerpo as T;
}

export function obtenerJson<T>(ruta: string, parametros?: ParametrosConsulta, senal?: AbortSignal): Promise<T> {
  return solicitar<T>(rutaConParametros(ruta, parametros), {
    method: "GET",
    headers: { Accept: "application/json" },
    ...(senal ? { signal: senal } : {}),
  });
}

export function enviarJson<T>(ruta: string, cuerpo: unknown): Promise<T> {
  return solicitar<T>(ruta, {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      [marcaInterfaz.encabezado]: marcaInterfaz.valor,
    },
    body: JSON.stringify(cuerpo),
  });
}
