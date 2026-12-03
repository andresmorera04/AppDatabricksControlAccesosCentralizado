/**
 * Capa de datos de Otorgar accesos (change fronted-mejorado-base, tarea 8.1;
 * design.md D6).
 *
 * - Cada listado es una consulta con caché de sesión: volver a un tipo o a un
 *   contenedor ya listado no espera de nuevo.
 * - `actualizar()` pide el listado con `actualizar=true`, que también renueva
 *   la caché del servidor, y reemplaza lo guardado en el navegador.
 * - Los listados dependientes solo se piden cuando su contenedor está elegido.
 * - Previsualizar y confirmar son mutaciones; sus errores llegan como
 *   `ErrorApi` con el código y el mensaje uniformes del servidor.
 */
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import { RUTAS_API } from "../configuracion/rutasApi";
import { enviarJson, obtenerJson } from "./clienteApi";
import type { ResultadoResolucionApi } from "../seleccion/fichas";
import type {
  Contenedor,
  DescripcionGrupoTipoObjeto,
  DescripcionTipoObjeto,
  GrupoTipoObjeto,
  ListadoConRecorte,
  ReglasSeleccionApi,
  OpcionObjeto,
  OpcionPrincipal,
  RespuestaConfirmacion,
  RespuestaPrevisualizacion,
  SeleccionGrant,
  TipoObjeto,
  TipoPrincipal,
} from "./tiposOtorgamiento";

type Parametros = Record<string, string | null | undefined>;

function useListado<T>(clave: QueryKey, ruta: string, parametros: Parametros, extraer: (cuerpo: never) => T, habilitado: boolean) {
  const clienteConsultas = useQueryClient();
  const consulta = useQuery({
    queryKey: clave,
    queryFn: async ({ signal }) => extraer((await obtenerJson(ruta, parametros, signal)) as never),
    enabled: habilitado,
  });
  // La última clave, parámetros y extractor, para que `actualizar` sea estable.
  const vigentes = useRef({ clave, parametros, extraer });
  useEffect(() => {
    vigentes.current = { clave, parametros, extraer };
  });
  const actualizar = useCallback(async () => {
    const { clave: claveVigente, parametros: parametrosVigentes, extraer: extraerVigente } = vigentes.current;
    const cuerpo = await obtenerJson(ruta, { ...parametrosVigentes, actualizar: "true" });
    clienteConsultas.setQueryData(claveVigente, extraerVigente(cuerpo as never));
  }, [clienteConsultas, ruta]);
  return { ...consulta, actualizar };
}

const opciones = <T,>(cuerpo: { opciones: T[] }) => cuerpo.opciones;

export function useTiposObjeto() {
  return useQuery({
    queryKey: ["tipos-objeto"],
    queryFn: async ({ signal }) =>
      (await obtenerJson<{ tipos: DescripcionTipoObjeto[] }>(RUTAS_API.tiposObjeto, undefined, signal)).tipos,
  });
}

export function usePrivilegios(tipoObjeto: TipoObjeto | null) {
  return useQuery({
    queryKey: ["privilegios", tipoObjeto],
    queryFn: async ({ signal }) =>
      (await obtenerJson<{ privilegios: string[] }>(RUTAS_API.privilegios, { tipo_objeto: tipoObjeto }, signal)).privilegios,
    enabled: tipoObjeto !== null,
  });
}

export function usePrincipales(tipoPrincipal: TipoPrincipal | null) {
  return useListado<OpcionPrincipal[]>(
    ["principales", tipoPrincipal],
    RUTAS_API.principales,
    { tipo_principal: tipoPrincipal },
    opciones,
    tipoPrincipal !== null,
  );
}

export function useCatalogos(habilitado: boolean) {
  return useListado<string[]>(["catalogos"], RUTAS_API.catalogos, {}, opciones, habilitado);
}

export function useEsquemas(catalogo: string | null) {
  return useListado<string[]>(["esquemas", catalogo], RUTAS_API.esquemas, { catalogo }, opciones, Boolean(catalogo));
}

export function useObjetos(
  tipoObjeto: TipoObjeto | null,
  catalogo: string | null,
  esquema: string | null,
  contenedores: readonly Contenedor[],
) {
  const elegidos = { catalogo, esquema };
  const completos = tipoObjeto !== null && contenedores.every((contenedor) => Boolean(elegidos[contenedor]));
  return useListado<OpcionObjeto[]>(
    ["objetos", tipoObjeto, catalogo ?? "", esquema ?? ""],
    RUTAS_API.objetos,
    { tipo_objeto: tipoObjeto, catalogo: contenedores.includes("catalogo") ? catalogo : null, esquema: contenedores.includes("esquema") ? esquema : null },
    opciones,
    completos,
  );
}

export function usePrevisualizar() {
  return useMutation({
    mutationFn: (seleccion: SeleccionGrant) =>
      enviarJson<RespuestaPrevisualizacion>(RUTAS_API.previsualizacion, { seleccion }),
  });
}

export function useConfirmar() {
  return useMutation({
    mutationFn: (datos: { id_previsualizacion: string; seleccion: SeleccionGrant }) =>
      enviarJson<RespuestaConfirmacion>(RUTAS_API.confirmacion, datos),
  });
}

/* ------------------------------------------------------------------------
 * Selección por nombres (change fronted-mejorado-seleccion, design.md D6 y
 * D11): grupos de tipo, privilegios por grupo, reglas, listados con aviso de
 * recorte, resolución de nombres y búsqueda remota.
 * --------------------------------------------------------------------- */

export function useGruposTipoObjeto() {
  return useQuery({
    queryKey: ["grupos-tipo-objeto"],
    queryFn: async ({ signal }) =>
      (await obtenerJson<{ grupos: DescripcionGrupoTipoObjeto[] }>(RUTAS_API.gruposTipoObjeto, undefined, signal)).grupos,
  });
}

export function usePrivilegiosGrupo(grupo: GrupoTipoObjeto | null) {
  return useQuery({
    queryKey: ["privilegios-grupo", grupo],
    queryFn: async ({ signal }) =>
      (await obtenerJson<{ privilegios: string[] }>(RUTAS_API.privilegiosGrupo, { grupo }, signal)).privilegios,
    enabled: grupo !== null,
  });
}

export function useReglasSeleccion() {
  return useQuery({
    queryKey: ["reglas-seleccion"],
    queryFn: ({ signal }) => obtenerJson<ReglasSeleccionApi>(RUTAS_API.reglasSeleccion, undefined, signal),
  });
}

const conRecorte = <T,>(cuerpo: ListadoConRecorte<T>) => cuerpo;

/** Principals de los tres tipos a la vez, con recorte y fallos parciales por tipo. */
export function usePrincipalesMixtos() {
  return useListado<ListadoConRecorte<OpcionPrincipal>>(["principales-mixtos"], RUTAS_API.principales, {}, conRecorte, true);
}

/** Objetos de un grupo de tipo dentro de sus contenedores, con aviso de recorte. */
export function useObjetosDelGrupo(grupo: GrupoTipoObjeto | null, catalogo: string | null, esquema: string | null, contenedores: readonly Contenedor[]) {
  const elegidos = { catalogo, esquema };
  const completos = grupo !== null && contenedores.every((contenedor) => Boolean(elegidos[contenedor]));
  return useListado<ListadoConRecorte<OpcionObjeto>>(
    ["objetos-grupo", grupo, catalogo ?? "", esquema ?? ""],
    RUTAS_API.objetos,
    { grupo, catalogo: contenedores.includes("catalogo") ? catalogo : null, esquema: contenedores.includes("esquema") ? esquema : null },
    conRecorte,
    completos,
  );
}

export function resolverPrincipales(nombres: readonly string[]): Promise<ResultadoResolucionApi[]> {
  return enviarJson<{ resultados: ResultadoResolucionApi[] }>(RUTAS_API.resolucionPrincipales, { nombres }).then(
    (cuerpo) => cuerpo.resultados,
  );
}

export function resolverObjetos(grupo: GrupoTipoObjeto, nombres: readonly string[]): Promise<ResultadoResolucionApi[]> {
  return enviarJson<{ resultados: ResultadoResolucionApi[] }>(RUTAS_API.resolucionObjetos, { grupo, nombres }).then(
    (cuerpo) => cuerpo.resultados,
  );
}

export function buscarPrincipales(texto: string, senal?: AbortSignal): Promise<ListadoConRecorte<OpcionPrincipal>> {
  return obtenerJson(RUTAS_API.busquedaPrincipales, { texto }, senal);
}

export function buscarObjetos(
  grupo: GrupoTipoObjeto,
  texto: string,
  catalogo: string | null,
  esquema: string | null,
  senal?: AbortSignal,
): Promise<ListadoConRecorte<OpcionObjeto>> {
  return obtenerJson(RUTAS_API.busquedaObjetos, { grupo, texto, catalogo, esquema }, senal);
}
