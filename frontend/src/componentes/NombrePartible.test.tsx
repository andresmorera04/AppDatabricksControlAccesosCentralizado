/**
 * Nombres partidos solo por sus separadores (change fronted-mejorado-revocar,
 * design.md D8 «Ajustes de la prueba de uso real», H2; spec `revocation-ui`
 * «Columnas y detalle del grid», escenario «Pantalla estrecha»).
 */
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NombrePartible } from "./NombrePartible";
import { SEPARADORES, segmentosPartibles } from "./nombresPartibles";

describe("nombres partibles por sus separadores", () => {
  it("objeto: parte tras cada punto", () => {
    expect(segmentosPartibles("control.prueba_revocar.t1", SEPARADORES.objeto)).toEqual(["control.", "prueba_revocar.", "t1"]);
  });

  it("principal: parte tras la arroba y tras cada punto", () => {
    expect(segmentosPartibles("ana.mora@empresa.com", SEPARADORES.principal)).toEqual(["ana.", "mora@", "empresa.", "com"]);
  });

  it("privilegio: parte tras cada guion bajo", () => {
    expect(segmentosPartibles("CAN_ATTACH_TO", SEPARADORES.privilegio)).toEqual(["CAN_", "ATTACH_", "TO"]);
  });

  it("sin separadores o vacío: un único segmento", () => {
    expect(segmentosPartibles("SELECT", SEPARADORES.privilegio)).toEqual(["SELECT"]);
    expect(segmentosPartibles("", SEPARADORES.objeto)).toEqual([""]);
  });

  it("separador al final: no deja un segmento vacío", () => {
    expect(segmentosPartibles("ventas.", SEPARADORES.objeto)).toEqual(["ventas."]);
  });

  it("dibuja una oportunidad de corte <wbr> tras cada separador sin alterar el texto", () => {
    const { container } = render(<NombrePartible texto="control.prueba_revocar.t1" separadores={SEPARADORES.objeto} />);
    expect(container.textContent).toBe("control.prueba_revocar.t1");
    expect(container.querySelectorAll("wbr")).toHaveLength(2);
  });
});
