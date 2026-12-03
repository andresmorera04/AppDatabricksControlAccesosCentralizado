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

export const GRUPOS_TIPO_OBJETO = [
  {
    grupo: "tablas_vistas",
    tipos: ["tabla_delta", "streaming_table", "vista_sql", "vista_materializada"],
    plano: "datos",
    contenedores: ["catalogo", "esquema"],
    formato: "catalogo.esquema.objeto",
    partes: 3,
  },
  { grupo: "catalogo", tipos: ["catalogo"], plano: "datos", contenedores: [], formato: "catalogo", partes: 1 },
  { grupo: "esquema", tipos: ["esquema"], plano: "datos", contenedores: ["catalogo"], formato: "catalogo.esquema", partes: 2 },
  { grupo: "sql_warehouse", tipos: ["sql_warehouse"], plano: "control", contenedores: [], formato: "id o nombre", partes: 1 },
];

export const REGLAS_SELECCION = {
  separadores_de_elementos: [",", ";", "|", "\n", "\t"],
  separadores_de_partes: [".", "/"],
  maximo_nombres_por_pegado: 500,
  limite_items_por_lote: 200,
  milisegundos_espera_busqueda: 0,
  longitud_minima_busqueda: 2,
  fichas_visibles_sin_desplazamiento: 10,
};

const SP_JOBS = "11111111-2222-3333-4444-555555555555";

export const PRINCIPALES_MIXTOS = [
  { tipo: "usuario", identificador: "ana@empresa.com", etiqueta: "ana@empresa.com" },
  { tipo: "usuario", identificador: "beto@empresa.com", etiqueta: "beto@empresa.com" },
  { tipo: "grupo", identificador: "analistas", etiqueta: "analistas" },
  { tipo: "service_principal", identificador: SP_JOBS, etiqueta: `${SP_JOBS} (SP-Databricks-Jobs)` },
];

const OBJETOS_POR_ESQUEMA: Record<string, { tipo: string; identificador: string; etiqueta: string }[]> = {
  core: [
    { tipo: "tabla_delta", identificador: "ventas.core.clientes", etiqueta: "ventas.core.clientes" },
    { tipo: "vista_materializada", identificador: "ventas.core.resumen", etiqueta: "ventas.core.resumen" },
  ],
  staging: [{ tipo: "tabla_delta", identificador: "ventas.staging.carga", etiqueta: "ventas.staging.carga" }],
};

// Nombres que el servidor simulado reconoce al resolver: nombre en minúsculas → elemento y etiqueta.
const NOMBRES_CONOCIDOS: Record<string, { tipo: string; identificador: string; etiqueta: string }> = Object.fromEntries(
  [...PRINCIPALES_MIXTOS, ...Object.values(OBJETOS_POR_ESQUEMA).flat(), { tipo: "tabla_delta", identificador: "ventas.core.pedidos", etiqueta: "ventas.core.pedidos" }].map(
    (elemento) => [elemento.identificador.toLowerCase(), elemento],
  ),
);

/** Resolución simulada: los nombres conocidos son válidos y el resto no existe. */
export function ResolverNombres(cuerpo: string | undefined): Respuesta {
  const { nombres } = JSON.parse(cuerpo ?? "{}") as { nombres: string[] };
  return [
    200,
    {
      resultados: nombres.map((nombre) => {
        const elemento = NOMBRES_CONOCIDOS[nombre.toLowerCase()];
        return elemento
          ? { nombre, estado: "valido", elemento: { tipo: elemento.tipo, identificador: elemento.identificador }, etiqueta: elemento.etiqueta, candidatos: [], motivo: null }
          : { nombre, estado: "inexistente", elemento: null, etiqueta: null, candidatos: [], motivo: `No existe ${nombre}` };
      }),
    },
  ];
}

const parametro = (ruta: string, nombre: string) => new URL(ruta, "http://x").searchParams.get(nombre);

export const RESPUESTAS_POR_DEFECTO: Record<string, Manejador> = {
  "api/grupos-tipo-objeto": () => [200, { grupos: GRUPOS_TIPO_OBJETO }],
  "api/privilegios-grupo": (ruta) => [
    200,
    { grupo: parametro(ruta, "grupo"), privilegios: parametro(ruta, "grupo") === "sql_warehouse" ? ["CAN_USE", "CAN_MONITOR"] : ["SELECT", "MODIFY"] },
  ],
  "api/reglas-seleccion": () => [200, REGLAS_SELECCION],
  "api/resoluciones/principales": (_ruta, opciones) => ResolverNombres(opciones?.body as string | undefined),
  "api/resoluciones/objetos": (_ruta, opciones) => ResolverNombres(opciones?.body as string | undefined),
  "api/busquedas/principales": () => [200, { opciones: [], truncado: false }],
  "api/busquedas/objetos": () => [200, { opciones: [], truncado: false }],
  "api/tipos-objeto": () => [200, { tipos: TIPOS_OBJETO }],
  "api/privilegios": (ruta) => [
    200,
    { tipo_objeto: new URL(ruta, "http://x").searchParams.get("tipo_objeto"), privilegios: ruta.includes("sql_warehouse") ? ["CAN_USE", "CAN_MONITOR"] : ["SELECT", "MODIFY"] },
  ],
  "api/principales": () => [200, { opciones: PRINCIPALES_MIXTOS, truncado: false, tipos_fallidos: [] }],
  "api/catalogos": () => [200, { opciones: ["ventas", "vacio"], truncado: false }],
  "api/esquemas": (ruta) => (ruta.includes("vacio") ? [200, { opciones: [], truncado: false }] : [200, { opciones: ["core", "staging"], truncado: false }]),
  "api/objetos": (ruta) =>
    parametro(ruta, "grupo") === "sql_warehouse"
      ? [200, { opciones: [{ tipo: "sql_warehouse", identificador: "abc123", etiqueta: "Warehouse de ventas (abc123)" }], truncado: false }]
      : parametro(ruta, "grupo") === "catalogo"
        ? [200, { opciones: [{ tipo: "catalogo", identificador: "ventas", etiqueta: "ventas" }], truncado: false }]
        : [200, { opciones: OBJETOS_POR_ESQUEMA[parametro(ruta, "esquema") ?? ""] ?? [], truncado: false }],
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
