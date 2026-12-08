/**
 * Servidor simulado para las pruebas de la pantalla Revocar accesos (change
 * fronted-mejorado-revocar, tarea 7.1).
 *
 * Reutiliza las respuestas de Otorgar accesos (principals, reglas de
 * selección, resolución) y añade las operaciones de revocación con estado:
 * lo revocado deja de aparecer en el inventario siguiente.
 *
 * Reglas del simulado:
 * - un ítem con privilegio `IS_OWNER` se clasifica como no revocable;
 * - un ítem cuyo principal es el llamante (`yo@empresa.com`) es de privilegio propio;
 * - la revocación de un `MODIFY` falla con `privilegios_insuficientes`;
 * - un ítem ya revocado se informa como «ya no vigente»;
 * - los objetos candidatos se sirven solo sin principal (con principal, la
 *   pantalla los deriva del inventario);
 * - como el servidor real, los objetos llevan `nombre`: el warehouse, su
 *   nombre legible; la App, `null` (su nombre es su identificador), y los del
 *   plano de datos, `null`. La clasificación y la confirmación no lo llevan.
 */
import { RESPUESTAS_POR_DEFECTO, type Manejador, type Respuesta } from "../../otorgar/pruebas/servidorSimulado";
import type {
  EntradaInventario,
  ItemClasificado,
  ItemRevocacion,
  LineaRevocacion,
  RespuestaInventario,
} from "../../datos/tiposRevocacion";
import { vi } from "vitest";

export const LLAMANTE = "yo@empresa.com";
const SP = "11111111-2222-3333-4444-555555555555";
export const NOMBRE_WAREHOUSE = "Warehouse de ventas";

/** Nombre legible de los objetos del plano de control conocidos. */
const NOMBRES_CONTROL: Record<string, string> = { abc123: NOMBRE_WAREHOUSE };
const nombreDe = (identificador: string) => NOMBRES_CONTROL[identificador] ?? null;

function Entrada(
  principal: string,
  tipoPrincipal: "usuario" | "grupo" | "service_principal",
  privilegio: string,
  tipoObjeto: string,
  objeto: string,
  origen: "app" | "externo" = "externo",
  etiqueta = principal,
): EntradaInventario {
  const plano = ["sql_warehouse", "databricks_app", "computo_clasico", "computo_serverless", "uso_token"].includes(tipoObjeto)
    ? "control"
    : "datos";
  const revocable = privilegio !== "IS_OWNER";
  return {
    principal: { tipo: tipoPrincipal, identificador: principal, etiqueta },
    privilegio,
    objeto: {
      tipo: tipoObjeto as EntradaInventario["objeto"]["tipo"],
      identificador: objeto,
      nombre: plano === "control" ? nombreDe(objeto) : null,
    },
    plano,
    origen,
    revocable,
    motivo_no_revocable: revocable ? null : "Es la propiedad del objeto: no se retira por esta vía.",
  };
}

export const ENTRADAS_DATOS: EntradaInventario[] = [
  Entrada("ana@empresa.com", "usuario", "SELECT", "tabla_delta", "ventas.core.clientes", "app"),
  Entrada("ana@empresa.com", "usuario", "MODIFY", "tabla_delta", "ventas.core.clientes"),
  Entrada("ana@empresa.com", "usuario", "USE CATALOG", "catalogo", "ventas", "app"),
  Entrada(SP, "service_principal", "SELECT", "tabla_delta", "ventas.core.pedidos", "externo", `${SP} (SP-Databricks-Jobs)`),
];

export const ENTRADAS_CONTROL: EntradaInventario[] = [
  Entrada("ana@empresa.com", "usuario", "CAN_USE", "sql_warehouse", "abc123", "app"),
  Entrada(LLAMANTE, "usuario", "CAN_MANAGE", "sql_warehouse", "abc123"),
  Entrada(LLAMANTE, "usuario", "IS_OWNER", "databricks_app", "securitymanager"),
];

function RespuestaInventarioSimulada(entradas: EntradaInventario[], plano: "datos" | "control"): RespuestaInventario {
  const conAvisos = plano === "datos";
  return {
    entradas,
    alcance_datos: "posee_o_administra",
    fuentes_fallidas: conAvisos ? [{ fuente: "volume_privileges", tipos: ["volumen"], motivo: "TEMPORARILY_UNAVAILABLE" }] : [],
    tipos_no_consultados: conAvisos ? ["volumen"] : [],
    rol_no_determinado: false,
    avisos_incompleto: [],
    origen_no_determinado: false,
    posiblemente_incompleto: conAvisos,
    vacio: entradas.length === 0 && !conAvisos,
  };
}

export const INVENTARIO_DATOS = RespuestaInventarioSimulada(ENTRADAS_DATOS, "datos");
export const REGLAS_REVOCACION = { umbral_confirmacion_reforzada: 3, maximo_items_por_lote: 5 };

const clave = (item: ItemRevocacion) =>
  `${item.principal.identificador.toLowerCase()}|${item.privilegio}|${item.objeto.tipo}|${item.objeto.identificador}`;

const cuerpoDe = <T,>(opciones?: RequestInit) => JSON.parse((opciones?.body as string | undefined) ?? "{}") as T;

/** Manejadores de las operaciones de revocación, con su propio estado. */
export function ManejadoresRevocar(): Record<string, Manejador> {
  const revocados = new Set<string>();
  let contador = 0;
  const vigente = (entrada: EntradaInventario) => !revocados.has(clave(entrada));

  const filtrar = (entradas: EntradaInventario[], criterio: { principal: ItemRevocacion["principal"] | null; objetos: ItemRevocacion["objeto"][] }) =>
    entradas
      .filter(vigente)
      .filter((e) => !criterio.principal || e.principal.identificador === criterio.principal.identificador)
      .filter((e) => criterio.objetos.length === 0 || criterio.objetos.some((o) => o.identificador === e.objeto.identificador));

  return {
    // Con principal, la pantalla deriva los candidatos de su inventario: aquí solo llegan sin principal.
    "api/inventarios/objetos-candidatos": (ruta): Respuesta =>
      ruta.includes("principal_")
        ? [400, { codigo: "solicitud_invalida", mensaje: "Los objetos candidatos se piden sin principal." }]
        : [
            200,
            {
              objetos: [
                { tipo: "tabla_delta", identificador: "ventas.core.clientes", nombre: null },
                { tipo: "catalogo", identificador: "ventas", nombre: null },
                { tipo: "sql_warehouse", identificador: "abc123", nombre: NOMBRE_WAREHOUSE },
                { tipo: "databricks_app", identificador: "securitymanager", nombre: null },
              ],
            },
          ],
    "api/inventarios": (_ruta, opciones): Respuesta => {
      const criterio = cuerpoDe<{ principal: ItemRevocacion["principal"] | null; objetos: ItemRevocacion["objeto"][]; planos: ("datos" | "control")[] }>(opciones);
      const plano = criterio.planos[0] ?? "datos";
      const fuente = plano === "datos" ? ENTRADAS_DATOS : ENTRADAS_CONTROL;
      return [200, RespuestaInventarioSimulada(filtrar(fuente, criterio), plano)];
    },
    "api/resoluciones/objetos-sin-tipo": (_ruta, opciones): Respuesta => {
      const { nombres } = cuerpoDe<{ nombres: string[] }>(opciones);
      return [
        200,
        {
          resultados: nombres.map((nombre) =>
            nombre.toLowerCase() === "ventas"
              ? {
                  nombre,
                  estado: "ambiguo",
                  elemento: null,
                  etiqueta: null,
                  candidatos: [
                    { tipo: "catalogo", identificador: "ventas", etiqueta: "ventas" },
                    { tipo: "sql_warehouse", identificador: "abc123", etiqueta: "ventas (abc123)" },
                  ],
                  motivo: "El nombre corresponde a 2 objetos de tipos distintos; elija uno.",
                }
              : nombre.toLowerCase() === "ventas.core.clientes"
                ? { nombre, estado: "valido", elemento: { tipo: "tabla_delta", identificador: "ventas.core.clientes" }, etiqueta: "ventas.core.clientes", candidatos: [], motivo: null }
                : { nombre, estado: "inexistente", elemento: null, etiqueta: null, candidatos: [], motivo: `No existe ${nombre}` },
          ),
        },
      ];
    },
    "api/revocaciones/reglas": () => [200, REGLAS_REVOCACION],
    "api/revocaciones/clasificaciones": (_ruta, opciones): Respuesta => {
      const { items } = cuerpoDe<{ items: ItemRevocacion[] }>(opciones);
      const clasificados: ItemClasificado[] = items.map((item) => {
        const noRevocable = item.privilegio === "IS_OWNER";
        return {
          ...item,
          ejecutable: !noRevocable,
          motivo: noRevocable ? "no_revocable" : null,
          detalle: noRevocable ? "Es la propiedad del objeto: no se retira por esta vía." : null,
          es_propio: item.principal.identificador === LLAMANTE,
        };
      });
      const ejecutables = clasificados.filter((c) => c.ejecutable).length;
      contador += 1;
      return [
        200,
        {
          id_confirmacion: ejecutables ? `confirmacion-${contador}` : null,
          items: clasificados,
          totales: { ejecutables, bloqueados: clasificados.length - ejecutables },
        },
      ];
    },
    "api/revocaciones/confirmaciones": (_ruta, opciones): Respuesta => {
      const { items } = cuerpoDe<{ items: ItemRevocacion[] }>(opciones);
      const lineas: LineaRevocacion[] = items.map((item) => {
        const yaRevocado = revocados.has(clave(item));
        const falla = item.privilegio === "MODIFY";
        if (!yaRevocado && !falla) revocados.add(clave(item));
        return {
          ...item,
          estado: yaRevocado || falla ? "privilegios_insuficientes" : "revocado",
          detalle: yaRevocado
            ? "El privilegio ya no estaba vigente."
            : falla
              ? `No se pudo revocar ${item.privilegio}: el llamante perdió la autoridad.`
              : null,
          motivo: yaRevocado ? "no_vigente" : null,
          es_propio: item.principal.identificador === LLAMANTE,
          origen: "externo",
          identidad_ejecucion: "llamante",
          ya_no_vigente: yaRevocado,
        };
      });
      const totales = { revocado: 0, fallido: 0, privilegios_insuficientes: 0 };
      for (const linea of lineas) totales[linea.estado] += 1;
      return [200, { lineas, totales, ya_no_vigentes: lineas.filter((l) => l.ya_no_vigente).length }];
    },
  };
}

/** Instala el servidor simulado de la pantalla (Otorgar + Revocar). */
export function InstalarServidorRevocar(sustituciones: Record<string, Manejador> = {}) {
  const manejadores = { ...RESPUESTAS_POR_DEFECTO, ...ManejadoresRevocar(), ...sustituciones };
  const simulado = vi.fn(async (ruta: string, opciones?: RequestInit) => {
    const coincidente = Object.keys(manejadores)
      .sort((a, b) => b.length - a.length)
      .find((candidata) => ruta.startsWith(candidata));
    const [estado, cuerpo] = coincidente
      ? await manejadores[coincidente]!(ruta, opciones)
      : [404, { codigo: "operacion_inexistente", mensaje: "" }];
    return new Response(JSON.stringify(cuerpo), { status: estado, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", simulado);
  return simulado;
}
