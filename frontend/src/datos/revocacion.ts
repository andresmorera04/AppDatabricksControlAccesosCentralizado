/**
 * Capa de datos de Revocar accesos (change fronted-mejorado-revocar, tarea
 * 7.1; design.md D7 y D8).
 *
 * - El inventario se pide **por plano** (ambos en paralelo); la pantalla los
 *   presenta juntos cuando ambos terminan. Sin principal ni objetos no se
 *   consulta nada.
 * - Los objetos candidatos se piden al servidor solo sin principal; con
 *   principal se derivan del inventario de ese principal (ambos planos), que
 *   comparte la clave de consulta con el de la pantalla y no se pide dos veces.
 * - Clasificar es de solo lectura; confirmar modifica permisos y viaja con la
 *   marca de la interfaz (`enviarJson`).
 * - Las reglas (umbral de confirmación reforzada y máximo de ítems) salen del
 *   servidor: la interfaz no embebe valores.
 */
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { RUTAS_API } from "../configuracion/rutasApi";
import type { ResultadoResolucionApi } from "../seleccion/fichas";
import { enviarJson, obtenerJson } from "./clienteApi";
import type { OpcionObjeto } from "./tiposOtorgamiento";
import type {
  CriterioInventario,
  EntradaInventario,
  ItemRevocacion,
  ObjetoRef,
  Plano,
  PrincipalRef,
  ReglasRevocacion,
  RespuestaClasificacion,
  RespuestaConfirmacionRevocacion,
  RespuestaInventario,
} from "./tiposRevocacion";

export const CLAVE_INVENTARIO = "inventario";

export function ClaveInventario(criterio: CriterioInventario, plano: Plano) {
  return [CLAVE_INVENTARIO, plano, criterio.principal, criterio.objetos] as const;
}

export function consultarInventario(criterio: CriterioInventario, plano: Plano): Promise<RespuestaInventario> {
  return enviarJson<RespuestaInventario>(RUTAS_API.inventario, {
    principal: criterio.principal,
    objetos: criterio.objetos,
    planos: [plano],
  });
}

/** Inventario de un plano; solo se pide con principal u objetos. */
export function useInventarioPorPlano(criterio: CriterioInventario, plano: Plano) {
  return useQuery({
    queryKey: ClaveInventario(criterio, plano),
    queryFn: () => consultarInventario(criterio, plano),
    enabled: criterio.principal !== null || criterio.objetos.length > 0,
    // El inventario cambia con cada revocación: siempre se pide de nuevo.
    staleTime: 0,
    gcTime: 0,
  });
}

const SIN_OBJETOS: readonly ObjetoRef[] = [];

/** Nombre para mostrar de un objeto: su nombre legible si lo tiene y difiere del identificador. */
export function nombreLegible(objeto: ObjetoRef): string | null {
  const nombre = objeto.nombre?.trim();
  return nombre && nombre !== objeto.identificador ? nombre : null;
}

// La etiqueta de la opción es el nombre legible; el identificador va en su detalle.
const opcionDe = (objeto: ObjetoRef): OpcionObjeto => ({
  tipo: objeto.tipo,
  identificador: objeto.identificador,
  etiqueta: nombreLegible(objeto) ?? objeto.identificador,
});

/** Objetos únicos de las entradas del inventario, en el orden en que aparecen. */
export function objetosDeEntradas(entradas: readonly EntradaInventario[]): OpcionObjeto[] {
  const vistos = new Map<string, OpcionObjeto>();
  for (const { objeto } of entradas) {
    const clave = `${objeto.tipo}|${objeto.identificador}`;
    if (!vistos.has(clave)) vistos.set(clave, opcionDe(objeto));
  }
  return [...vistos.values()];
}

/**
 * Objetos sugeridos para el filtro de objetos (dependen del principal).
 *
 * Sin principal, los registrados por la App (servidor). Con principal, los de
 * su inventario de ambos planos: la misma consulta que la pantalla hace al
 * buscar solo por principal, de modo que el inventario no se pide dos veces.
 */
export function useObjetosCandidatos(principal: PrincipalRef | null): { data: OpcionObjeto[] | undefined; cargando: boolean } {
  const sinPrincipal = useQuery({
    queryKey: ["objetos-candidatos"],
    queryFn: async ({ signal }) =>
      (await obtenerJson<{ objetos: ObjetoRef[] }>(RUTAS_API.objetosCandidatos, undefined, signal)).objetos.map(opcionDe),
    enabled: principal === null,
  });
  const criterio = useMemo<CriterioInventario>(() => ({ principal, objetos: SIN_OBJETOS }), [principal]);
  const datos = useInventarioPorPlano(criterio, "datos");
  const control = useInventarioPorPlano(criterio, "control");
  const delInventario = useMemo(
    () =>
      datos.data || control.data
        ? objetosDeEntradas([...(datos.data?.entradas ?? []), ...(control.data?.entradas ?? [])])
        : undefined,
    [datos.data, control.data],
  );
  if (principal === null) return { data: sinPrincipal.data, cargando: sinPrincipal.isFetching && !sinPrincipal.data };
  // Lista mientras falte algún plano por llegar; al actualizar conserva la lista anterior.
  return { data: delInventario, cargando: (datos.isFetching || control.isFetching) && !(datos.data && control.data) };
}

export function resolverObjetosSinTipo(nombres: readonly string[]): Promise<ResultadoResolucionApi[]> {
  return enviarJson<{ resultados: ResultadoResolucionApi[] }>(RUTAS_API.resolucionObjetosSinTipo, { nombres }).then(
    (cuerpo) => cuerpo.resultados,
  );
}

export function clasificarRevocacion(items: readonly ItemRevocacion[]): Promise<RespuestaClasificacion> {
  return enviarJson<RespuestaClasificacion>(RUTAS_API.clasificacionRevocacion, { items });
}

export function confirmarRevocacion(
  idConfirmacion: string,
  items: readonly ItemRevocacion[],
): Promise<RespuestaConfirmacionRevocacion> {
  return enviarJson<RespuestaConfirmacionRevocacion>(RUTAS_API.confirmacionRevocacion, {
    id_confirmacion: idConfirmacion,
    items,
  });
}

export function useReglasRevocacion() {
  return useQuery({
    queryKey: ["reglas-revocacion"],
    queryFn: ({ signal }) => obtenerJson<ReglasRevocacion>(RUTAS_API.reglasRevocacion, undefined, signal),
  });
}
