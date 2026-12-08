/**
 * Composición de la interfaz (change fronted-mejorado-base, grupo 7).
 *
 * - Pide la sesión (identidad del llamante) y el tema de la marca.
 * - Sin identidad válida, explica la situación y no ofrece funciones.
 * - Con identidad, presenta el encabezado y la pantalla de la ruta actual.
 */
import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { useMemo } from "react";
import estilos from "./App.module.css";
import { Encabezado } from "./componentes/Encabezado";
import { EstadoSinIdentidad } from "./componentes/EstadoSinIdentidad";
import { MenuPrincipal } from "./componentes/MenuPrincipal";
import { PantallaNoEncontrada } from "./componentes/PantallaNoEncontrada";
import { PantallaOtorgar } from "./otorgar/PantallaOtorgar";
import { PantallaRevocar } from "./revocar/PantallaRevocar";
import { RUTAS_API } from "./configuracion/rutasApi";
import { CrearClienteConsultas, useSesion, useTema } from "./datos/consultas";
import type { EstadoIdentidad } from "./datos/tipos";
import { FUNCIONES, RUTA_INICIO, rutaDeFuncion } from "./navegacion/funciones";
import { ProveedorNavegacion, useNavegacion } from "./navegacion/navegacion";
import { TEXTOS } from "./textos/es";

function Armazon() {
  const tema = useTema();
  const sesion = useSesion();
  const { rutaActual, navegar } = useNavegacion();

  const identidad: EstadoIdentidad = sesion.isPending
    ? { estado: "verificando" }
    : sesion.isError
      ? { estado: "invalida" }
      : { estado: "valida", sesion: sesion.data };

  const nombreAplicacion = tema.data?.nombre_aplicacion ?? TEXTOS.aplicacion.nombrePorDefecto;

  let contenido;
  if (identidad.estado === "verificando") {
    contenido = <p className={estilos.cargando}>{TEXTOS.aplicacion.cargando}</p>;
  } else if (identidad.estado === "invalida") {
    contenido = (
      <EstadoSinIdentidad
        onReintentar={() => {
          void sesion.refetch();
          void tema.refetch();
        }}
      />
    );
  } else if (rutaActual === RUTA_INICIO) {
    contenido = (
      <MenuPrincipal
        nombreAplicacion={nombreAplicacion}
        descripcion={tema.data?.descripcion_aplicacion}
        logo={tema.data?.logo}
        rutaLogoApi={RUTAS_API.logo}
        funciones={FUNCIONES}
        onNavegar={navegar}
      />
    );
  } else if (rutaActual === rutaDeFuncion("otorgar")) {
    contenido = <PantallaOtorgar />;
  } else if (rutaActual === rutaDeFuncion("revocar")) {
    contenido = <PantallaRevocar />;
  } else {
    contenido = <PantallaNoEncontrada onNavegar={navegar} />;
  }

  return (
    <div className={estilos.aplicacion}>
      <Encabezado
        nombreAplicacion={nombreAplicacion}
        logo={tema.data?.logo}
        rutaLogoApi={RUTAS_API.logo}
        funciones={FUNCIONES}
        rutaActual={rutaActual}
        identidad={identidad}
        onNavegar={navegar}
      />
      <main className={estilos.contenido}>{contenido}</main>
    </div>
  );
}

export function App({ clienteConsultas }: { clienteConsultas?: QueryClient }) {
  const cliente = useMemo(() => clienteConsultas ?? CrearClienteConsultas(), [clienteConsultas]);
  return (
    <QueryClientProvider client={cliente}>
      <ProveedorNavegacion>
        <Armazon />
      </ProveedorNavegacion>
    </QueryClientProvider>
  );
}
