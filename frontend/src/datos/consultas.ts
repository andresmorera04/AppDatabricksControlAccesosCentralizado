/**
 * Consultas de datos de la interfaz con caché de sesión (change
 * fronted-mejorado-base, design.md D6; tareas 7.4 y 8.1).
 *
 * TanStack Query conserva las respuestas durante la sesión del navegador, de
 * modo que volver a un listado no espera de nuevo. La sesión y el tema se
 * piden una vez; un fallo de identidad no se reintenta automáticamente.
 */
import { QueryClient, useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { RUTAS_API } from "../configuracion/rutasApi";
import { aplicarTema } from "../tema/aplicarTema";
import type { TemaResuelto } from "../tema/tipos";
import { obtenerJson } from "./clienteApi";
import type { Sesion } from "./tipos";

const MILISEGUNDOS_POR_MINUTO = 60_000;
const MINUTOS_VIGENCIA_EN_NAVEGADOR = 30;

export function CrearClienteConsultas(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: MINUTOS_VIGENCIA_EN_NAVEGADOR * MILISEGUNDOS_POR_MINUTO,
        refetchOnWindowFocus: false,
        retry: false,
      },
    },
  });
}

export const CLAVES = {
  sesion: ["sesion"] as const,
  tema: ["tema"] as const,
};

export function useSesion() {
  return useQuery({ queryKey: CLAVES.sesion, queryFn: ({ signal }) => obtenerJson<Sesion>(RUTAS_API.sesion, undefined, signal) });
}

export function useTema() {
  const consulta = useQuery({
    queryKey: CLAVES.tema,
    queryFn: ({ signal }) => obtenerJson<TemaResuelto>(RUTAS_API.marca, undefined, signal),
  });
  useEffect(() => {
    if (consulta.data) aplicarTema(consulta.data);
  }, [consulta.data]);
  return consulta;
}
