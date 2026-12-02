/**
 * Servidor simulado para las pruebas de la pantalla Otorgar accesos.
 *
 * Responde a las operaciones del API con datos fijos; cada prueba puede
 * sustituir respuestas y demorar las que quiera para observar los estados de
 * carga.
 */
import { vi } from "vitest";

export type Respuesta = [number, unknown];
export type Manejador = (ruta: string, opciones?: RequestInit) => Respuesta | Promise<Respuesta>;

export const TIPOS_OBJETO = [
  { tipo: "catalogo", plano: "datos", contenedores: [] },
  { tipo: "esquema", plano: "datos", contenedores: ["catalogo"] },
  { tipo: "tabla_delta", plano: "datos", contenedores: ["catalogo", "esquema"] },
  { tipo: "sql_warehouse", plano: "control", contenedores: [] },
];

export const RESPUESTAS_POR_DEFECTO: Record<string, Manejador> = {
  "api/tipos-principal": () => [200, { tipos: ["usuario", "grupo", "service_principal"] }],
  "api/tipos-objeto": () => [200, { tipos: TIPOS_OBJETO }],
  "api/privilegios": (ruta) => [
    200,
    { tipo_objeto: new URL(ruta, "http://x").searchParams.get("tipo_objeto"), privilegios: ruta.includes("sql_warehouse") ? ["CAN_USE", "CAN_MONITOR"] : ["SELECT", "MODIFY"] },
  ],
  "api/principales": (ruta) =>
    ruta.includes("grupo")
      ? [200, { opciones: [{ tipo: "grupo", identificador: "analistas", etiqueta: "analistas" }] }]
      : ruta.includes("service_principal")
        ? [200, { opciones: [] }]
        : [200, { opciones: [{ tipo: "usuario", identificador: "ana@empresa.com", etiqueta: "ana@empresa.com" }, { tipo: "usuario", identificador: "beto@empresa.com", etiqueta: "beto@empresa.com" }] }],
  "api/catalogos": () => [200, { opciones: ["ventas", "vacio"] }],
  "api/esquemas": (ruta) => (ruta.includes("vacio") ? [200, { opciones: [] }] : [200, { opciones: ["core"] }]),
  "api/objetos": (ruta) =>
    ruta.includes("sql_warehouse")
      ? [200, { opciones: [{ tipo: "sql_warehouse", identificador: "abc123", etiqueta: "Warehouse de ventas (abc123)" }] }]
      : [200, { opciones: [{ tipo: "tabla_delta", identificador: "ventas.core.clientes", etiqueta: "ventas.core.clientes" }] }],
};

export function InstalarServidor(sustituciones: Record<string, Manejador> = {}) {
  const manejadores = { ...RESPUESTAS_POR_DEFECTO, ...sustituciones };
  const simulado = vi.fn(async (ruta: string, opciones?: RequestInit) => {
    const clave = Object.keys(manejadores)
      .sort((a, b) => b.length - a.length)
      .find((candidata) => ruta.startsWith(candidata));
    const [estado, cuerpo] = clave ? await manejadores[clave]!(ruta, opciones) : [404, { codigo: "operacion_inexistente", mensaje: "" }];
    return new Response(JSON.stringify(cuerpo), { status: estado, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", simulado);
  return simulado;
}

export function Pendiente(): { promesa: Promise<Respuesta>; resolver: (respuesta: Respuesta) => void } {
  let resolver: (respuesta: Respuesta) => void = () => undefined;
  const promesa = new Promise<Respuesta>((funcion) => {
    resolver = funcion;
  });
  return { promesa, resolver };
}
