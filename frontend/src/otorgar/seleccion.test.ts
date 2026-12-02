/**
 * Pruebas del estado de la selección de Otorgar accesos (tarea 8.2; spec
 * `grant-management-ui` «Selección de contenedores en cascada», «Selección de
 * privilegios guiada por la matriz» y «Filtro del principal por tipo»).
 */
import { describe, expect, it } from "vitest";
import { SELECCION_INICIAL, haySeleccionEnCurso, reducirSeleccion, seleccionParaApi, seleccionCompleta, huellaSeleccion } from "./seleccion";

const conTabla = () =>
  [
    { tipo: "elegirTipoPrincipal", valor: "usuario" },
    { tipo: "elegirPrincipales", valor: ["ana"] },
    { tipo: "elegirTipoObjeto", valor: "tabla_delta" },
    { tipo: "elegirCatalogo", valor: "ventas" },
    { tipo: "elegirEsquema", valor: "core" },
    { tipo: "elegirObjetos", valor: ["ventas.core.clientes"] },
    { tipo: "elegirPrivilegios", valor: ["SELECT"] },
  ].reduce(reducirSeleccion, SELECCION_INICIAL);

describe("estado de la selección", () => {
  it("empieza vacía y sin trabajo en curso", () => {
    expect(haySeleccionEnCurso(SELECCION_INICIAL)).toBe(false);
    expect(seleccionCompleta(SELECCION_INICIAL)).toBe(false);
  });

  it("una selección completa produce el contrato del API", () => {
    const estado = conTabla();

    expect(seleccionCompleta(estado)).toBe(true);
    expect(seleccionParaApi(estado)).toEqual({
      principales: [{ tipo: "usuario", identificador: "ana" }],
      objetos: [{ tipo: "tabla_delta", identificador: "ventas.core.clientes" }],
      privilegios: ["SELECT"],
    });
  });

  it("cambiar el tipo de objeto descarta contenedores, objetos y privilegios", () => {
    const estado = reducirSeleccion(conTabla(), { tipo: "elegirTipoObjeto", valor: "sql_warehouse" });

    expect(estado).toMatchObject({ tipoObjeto: "sql_warehouse", catalogo: null, esquema: null, objetos: [], privilegios: [] });
    expect(estado.principales).toEqual(["ana"]);
  });

  it("elegir el mismo tipo de objeto no descarta nada", () => {
    const antes = conTabla();
    expect(reducirSeleccion(antes, { tipo: "elegirTipoObjeto", valor: "tabla_delta" })).toEqual(antes);
  });

  it("cambiar el catálogo descarta el esquema y los objetos", () => {
    const estado = reducirSeleccion(conTabla(), { tipo: "elegirCatalogo", valor: "finanzas" });

    expect(estado).toMatchObject({ catalogo: "finanzas", esquema: null, objetos: [] });
    expect(estado.privilegios).toEqual(["SELECT"]);
  });

  it("cambiar el esquema descarta los objetos", () => {
    const estado = reducirSeleccion(conTabla(), { tipo: "elegirEsquema", valor: "staging" });

    expect(estado).toMatchObject({ esquema: "staging", objetos: [] });
  });

  it("cambiar el tipo de principal descarta los principals elegidos", () => {
    const estado = reducirSeleccion(conTabla(), { tipo: "elegirTipoPrincipal", valor: "grupo" });

    expect(estado).toMatchObject({ tipoPrincipal: "grupo", principales: [] });
  });

  it("hay trabajo en curso en cuanto se elige principal, objeto o privilegio", () => {
    const conPrincipal = reducirSeleccion(
      reducirSeleccion(SELECCION_INICIAL, { tipo: "elegirTipoPrincipal", valor: "usuario" }),
      { tipo: "elegirPrincipales", valor: ["ana"] },
    );

    expect(haySeleccionEnCurso(conPrincipal)).toBe(true);
  });

  it("limpiar vuelve al estado inicial", () => {
    expect(reducirSeleccion(conTabla(), { tipo: "limpiar" })).toEqual(SELECCION_INICIAL);
  });

  it("la huella no depende del orden de elección", () => {
    const uno = reducirSeleccion(conTabla(), { tipo: "elegirPrivilegios", valor: ["SELECT", "MODIFY"] });
    const dos = reducirSeleccion(conTabla(), { tipo: "elegirPrivilegios", valor: ["MODIFY", "SELECT"] });

    expect(huellaSeleccion(uno)).toBe(huellaSeleccion(dos));
    expect(huellaSeleccion(uno)).not.toBe(huellaSeleccion(conTabla()));
  });
});
