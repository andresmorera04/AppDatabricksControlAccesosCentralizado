/**
 * Navegación por fragmento de dirección y aviso de descarte (change
 * fronted-mejorado-base, design.md D9; spec `ui-navigation` «Navegación sin
 * pérdida de trabajo no advertida»).
 *
 * - La ruta vive en el fragmento (`#/inicio`, `#/otorgar`): abrir o recargar
 *   una dirección directa funciona sin soporte del servidor.
 * - Una pantalla con trabajo en curso (selección o previsualización sin
 *   confirmar) lo registra; navegar desde el menú pide entonces confirmar el
 *   descarte y solo continúa si el usuario lo acepta.
 */
import * as Dialogo from "@radix-ui/react-dialog";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { TEXTOS } from "../textos/es";
import { ContextoNavegacion, rutaNormalizada } from "./contexto";
import estilos from "./navegacion.module.css";

export function ProveedorNavegacion({ children }: { children: ReactNode }) {
  const [rutaActual, setRutaActual] = useState(() => rutaNormalizada(window.location.hash));
  const [destinoPendiente, setDestinoPendiente] = useState<string | null>(null);
  const hayTrabajoEnCurso = useRef(false);

  useEffect(() => {
    const alCambiarFragmento = () => setRutaActual(rutaNormalizada(window.location.hash));
    window.addEventListener("hashchange", alCambiarFragmento);
    return () => window.removeEventListener("hashchange", alCambiarFragmento);
  }, []);

  const irA = useCallback((destino: string) => {
    hayTrabajoEnCurso.current = false;
    if (window.location.hash !== destino) window.location.hash = destino;
    setRutaActual(rutaNormalizada(destino));
  }, []);

  const navegar = useCallback(
    (destino: string) => {
      if (rutaNormalizada(destino) === rutaActual) return;
      if (hayTrabajoEnCurso.current) {
        setDestinoPendiente(destino);
      } else {
        irA(destino);
      }
    },
    [rutaActual, irA],
  );

  const registrarTrabajoEnCurso = useCallback((hayTrabajo: boolean) => {
    hayTrabajoEnCurso.current = hayTrabajo;
  }, []);

  const valor = useMemo(
    () => ({ rutaActual, navegar, registrarTrabajoEnCurso }),
    [rutaActual, navegar, registrarTrabajoEnCurso],
  );

  return (
    <ContextoNavegacion.Provider value={valor}>
      {children}
      <Dialogo.Root open={destinoPendiente !== null} onOpenChange={(abierto) => !abierto && setDestinoPendiente(null)}>
        <Dialogo.Portal>
          <Dialogo.Overlay className={estilos.velo} />
          <Dialogo.Content role="alertdialog" className={estilos.dialogo}>
            <Dialogo.Title className={estilos.titulo}>{TEXTOS.descarte.titulo}</Dialogo.Title>
            <Dialogo.Description className={estilos.mensaje}>{TEXTOS.descarte.mensaje}</Dialogo.Description>
            <div className={estilos.acciones}>
              <Dialogo.Close asChild>
                <button type="button" className="boton-secundario">
                  {TEXTOS.descarte.cancelar}
                </button>
              </Dialogo.Close>
              <button
                type="button"
                className="boton-principal"
                onClick={() => {
                  const destino = destinoPendiente;
                  setDestinoPendiente(null);
                  if (destino) irA(destino);
                }}
              >
                {TEXTOS.descarte.confirmar}
              </button>
            </div>
          </Dialogo.Content>
        </Dialogo.Portal>
      </Dialogo.Root>
    </ContextoNavegacion.Provider>
  );
}
