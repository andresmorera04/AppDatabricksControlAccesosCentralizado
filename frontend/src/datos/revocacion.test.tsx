/**
 * Capa de datos de Revocar accesos (change fronted-mejorado-revocar, tarea 7.1).
 *
 * Inventario por plano, objetos candidatos (sin principal, del servidor; con
 * principal, derivados del inventario ya pedido), resolución sin tipo,
 * clasificar y confirmar un lote, y reglas de revocación: cada operación usa
 * la ruta configurada y el contrato del API.
 */
import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { marca_peticion_interfaz as marca } from "../../../config/app_properties.json";
import { RUTAS_API } from "../configuracion/rutasApi";
import { ENTRADAS_DATOS, InstalarServidorRevocar, NOMBRE_WAREHOUSE } from "../revocar/pruebas/servidorSimulado";
import { CrearClienteConsultas } from "./consultas";
import {
  clasificarRevocacion,
  confirmarRevocacion,
  resolverObjetosSinTipo,
  useInventarioPorPlano,
  useObjetosCandidatos,
  useReglasRevocacion,
} from "./revocacion";

function Envoltorio({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={CrearClienteConsultas()}>{children}</QueryClientProvider>;
}

const ANA = { tipo: "usuario", identificador: "ana@empresa.com" } as const;

describe("capa de datos de Revocar accesos", () => {
  it("pide el inventario de cada plano por separado", async () => {
    const servidor = InstalarServidorRevocar();
    const { result } = renderHook(() => useInventarioPorPlano({ principal: ANA, objetos: [] }, "datos"), { wrapper: Envoltorio });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.entradas).toEqual(ENTRADAS_DATOS.filter((e) => e.principal.identificador === ANA.identificador));
    const [ruta, opciones] = servidor.mock.calls[0]!;
    expect(ruta).toBe(RUTAS_API.inventario);
    expect(JSON.parse(opciones!.body as string)).toEqual({ principal: ANA, objetos: [], planos: ["datos"] });
  });

  it("no pide el inventario sin principal ni objetos", () => {
    const servidor = InstalarServidorRevocar();
    renderHook(() => useInventarioPorPlano({ principal: null, objetos: [] }, "control"), { wrapper: Envoltorio });
    expect(servidor).not.toHaveBeenCalled();
  });

  it("sin principal: pide los objetos candidatos al servidor", async () => {
    const servidor = InstalarServidorRevocar();
    const { result } = renderHook(() => useObjetosCandidatos(null), { wrapper: Envoltorio });
    await waitFor(() => expect(result.current.data?.length).toBeGreaterThan(0));
    expect(servidor.mock.calls.map(([ruta]) => ruta)).toEqual([RUTAS_API.objetosCandidatos]);
    expect(result.current.data).toContainEqual({ tipo: "sql_warehouse", identificador: "abc123", etiqueta: NOMBRE_WAREHOUSE });
  });

  it("con principal: deriva los objetos candidatos del inventario de ambos planos sin pedirlo otra vez", async () => {
    const servidor = InstalarServidorRevocar();
    const { result } = renderHook(
      () => {
        const criterio = { principal: ANA, objetos: [] };
        // La pantalla pide el mismo inventario: los candidatos lo comparten.
        useInventarioPorPlano(criterio, "datos");
        useInventarioPorPlano(criterio, "control");
        return useObjetosCandidatos(ANA);
      },
      { wrapper: Envoltorio },
    );
    await waitFor(() => expect(result.current.cargando).toBe(false));
    expect(result.current.data).toEqual([
      { tipo: "tabla_delta", identificador: "ventas.core.clientes", etiqueta: "ventas.core.clientes" },
      { tipo: "catalogo", identificador: "ventas", etiqueta: "ventas" },
      { tipo: "sql_warehouse", identificador: "abc123", etiqueta: NOMBRE_WAREHOUSE },
    ]);
    const rutas = servidor.mock.calls.map(([ruta]) => ruta);
    expect(rutas.filter((ruta) => ruta === RUTAS_API.inventario)).toHaveLength(2);
    expect(rutas.some((ruta) => ruta.startsWith(RUTAS_API.objetosCandidatos))).toBe(false);
  });

  it("resuelve nombres de objetos sin tipo", async () => {
    InstalarServidorRevocar();
    const resultados = await resolverObjetosSinTipo(["ventas"]);
    expect(resultados[0]!.estado).toBe("ambiguo");
  });

  it("clasifica con lectura y confirma con la marca de la interfaz", async () => {
    const servidor = InstalarServidorRevocar();
    const item = { principal: ANA, privilegio: "SELECT", objeto: { tipo: "tabla_delta", identificador: "ventas.core.clientes" } } as const;
    const clasificacion = await clasificarRevocacion([item]);
    expect(clasificacion.id_confirmacion).toBeTruthy();
    await confirmarRevocacion(clasificacion.id_confirmacion!, [item]);
    const confirmacion = servidor.mock.calls.find(([r]) => r === RUTAS_API.confirmacionRevocacion)!;
    expect((confirmacion[1]!.headers as Record<string, string>)[marca.encabezado]).toBe(marca.valor);
    expect(JSON.parse(confirmacion[1]!.body as string)).toEqual({ id_confirmacion: clasificacion.id_confirmacion, items: [item] });
  });

  it("lee las reglas de revocación del servidor", async () => {
    InstalarServidorRevocar();
    const { result } = renderHook(() => useReglasRevocacion(), { wrapper: Envoltorio });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual({ umbral_confirmacion_reforzada: 3, maximo_items_por_lote: 5 });
  });
});
