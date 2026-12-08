/**
 * Aviso de descarte de las filas pendientes (change fronted-mejorado-revocar,
 * tarea 7.5; design.md D8). Antes de cambiar o actualizar la búsqueda con
 * filas pendientes, pide confirmación porque las descarta; cancelar conserva
 * la búsqueda y las pendientes. Reutiliza el diseño del aviso de
 * `ui-navigation`.
 */
import * as Dialogo from "@radix-ui/react-dialog";
import estilos from "../navegacion/navegacion.module.css";
import { TEXTOS } from "../textos/es";

const D = TEXTOS.revocar.descarte;

export function DialogoDescarte({ abierto, onAceptar, onCancelar }: { abierto: boolean; onAceptar: () => void; onCancelar: () => void }) {
  return (
    <Dialogo.Root open={abierto} onOpenChange={(siguiente) => !siguiente && onCancelar()}>
      <Dialogo.Portal>
        <Dialogo.Overlay className={estilos.velo} />
        <Dialogo.Content role="alertdialog" className={estilos.dialogo}>
          <Dialogo.Title className={estilos.titulo}>{D.titulo}</Dialogo.Title>
          <Dialogo.Description className={estilos.mensaje}>{D.mensaje}</Dialogo.Description>
          <div className={estilos.acciones}>
            <Dialogo.Close asChild>
              <button type="button" className="boton-secundario">
                {D.cancelar}
              </button>
            </Dialogo.Close>
            <button type="button" className="boton-principal" onClick={onAceptar}>
              {D.confirmar}
            </button>
          </div>
        </Dialogo.Content>
      </Dialogo.Portal>
    </Dialogo.Root>
  );
}
