/**
 * Inventario con nombres largos para las pruebas de geometría del grid de
 * Revocar accesos (change fronted-mejorado-revocar, design.md D8 «Ajustes de
 * la prueba de uso real», H2 y H3): correos y objetos largos, un service
 * principal, privilegios con guiones bajos y objetos del plano de control con
 * y sin nombre legible. Se sirve interceptando el inventario en el navegador.
 */
import type { Page } from "@playwright/test";

export const PRINCIPAL_LARGO = "ana.mora.gonzalez@empresa-de-ejemplo.com";
export const NOMBRE_WAREHOUSE_LARGO = "Serverless Starter Warehouse";
export const ID_WAREHOUSE_LARGO = "4b9b9c1f2e3d4a5b";
const SP = "11111111-2222-3333-4444-555555555555";

type Objeto = { tipo: string; identificador: string; nombre: string | null };

function entrada(principal: string, privilegio: string, objeto: Objeto, origen: "app" | "externo", etiqueta = principal) {
  const control = ["sql_warehouse", "databricks_app", "computo_clasico"].includes(objeto.tipo);
  return {
    principal: { tipo: principal === SP ? "service_principal" : "usuario", identificador: principal, etiqueta },
    privilegio,
    objeto,
    plano: control ? "control" : "datos",
    origen,
    revocable: privilegio !== "IS_OWNER",
    motivo_no_revocable: privilegio === "IS_OWNER" ? "Es la propiedad del objeto: no se retira por esta vía." : null,
  };
}

const tabla = (identificador: string): Objeto => ({ tipo: "tabla_delta", identificador, nombre: null });

export const ENTRADAS_DATOS_LARGAS = [
  entrada(PRINCIPAL_LARGO, "SELECT", tabla("control.prueba_revocar.t1"), "app"),
  entrada(PRINCIPAL_LARGO, "MODIFY", tabla("ventas_corporativas.historico_clientes.pedidos_consolidados_2026"), "externo"),
  entrada(PRINCIPAL_LARGO, "USE CATALOG", { tipo: "catalogo", identificador: "ventas_corporativas", nombre: null }, "app"),
  entrada(SP, "SELECT", tabla("ventas.core.pedidos"), "externo", `${SP} (SP-Databricks-Jobs)`),
];

export const ENTRADAS_CONTROL_LARGAS = [
  entrada(PRINCIPAL_LARGO, "CAN_USE", { tipo: "sql_warehouse", identificador: ID_WAREHOUSE_LARGO, nombre: NOMBRE_WAREHOUSE_LARGO }, "app"),
  entrada(PRINCIPAL_LARGO, "CAN_ATTACH_TO", { tipo: "computo_clasico", identificador: "0123-456789-demo", nombre: "Cluster compartido de analítica" }, "externo"),
  entrada(PRINCIPAL_LARGO, "IS_OWNER", { tipo: "databricks_app", identificador: "securitymanager", nombre: null }, "externo"),
];

function respuesta(entradas: unknown[]) {
  return {
    entradas,
    alcance_datos: "todo",
    fuentes_fallidas: [],
    tipos_no_consultados: [],
    rol_no_determinado: false,
    avisos_incompleto: [],
    origen_no_determinado: false,
    posiblemente_incompleto: false,
    vacio: entradas.length === 0,
  };
}

/** Sirve el inventario largo por plano, sea cual sea el criterio. */
export async function servirInventarioLargo(pagina: Page) {
  await pagina.route("**/api/inventarios", (ruta) => {
    const { planos } = ruta.request().postDataJSON() as { planos: string[] };
    return ruta.fulfill({ json: respuesta(planos[0] === "control" ? ENTRADAS_CONTROL_LARGAS : ENTRADAS_DATOS_LARGAS) });
  });
}

export const FILAS_LARGAS = ENTRADAS_DATOS_LARGAS.length + ENTRADAS_CONTROL_LARGAS.length;
