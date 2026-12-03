/**
 * Prueba de contrato del separador de nombres del frontend (change
 * fronted-mejorado-seleccion, tareas 5.5 y 6.1, design.md D2).
 *
 * Evalúa el mismo archivo de casos versionado que `SeparadorNombres` en pytest
 * (`tests/contratos/casos_separacion_nombres.json`): ambos deben producir
 * exactamente los mismos elementos, en el mismo orden. Las reglas salen de la
 * misma configuración que sirve el API.
 */
import { describe, expect, it } from "vitest";
import contrato from "../../../tests/contratos/casos_separacion_nombres.json";
import { seleccion_por_nombres as seleccionConfigurada } from "../../../config/app_properties.json";
import { separarNombres, type ReglasSeparacion } from "./separador";

const REGLAS: ReglasSeparacion = {
  separadores_de_elementos: seleccionConfigurada.separadores_de_elementos,
  maximo_nombres_por_pegado: 200,
};

describe("separador de nombres: casos comunes del contrato", () => {
  it.each(contrato.casos.map((caso) => [caso.nombre, caso] as const))("%s", (_nombre, caso) => {
    const resultado = separarNombres(caso.texto, REGLAS);
    expect(resultado.excedeMaximo).toBe(false);
    expect(resultado.nombres).toEqual(caso.esperado);
  });
});

describe("separador de nombres: límites", () => {
  const reglasCortas: ReglasSeparacion = { ...REGLAS, maximo_nombres_por_pegado: 5 };

  it("acepta un pegado igual al máximo", () => {
    const texto = Array.from({ length: 5 }, (_, i) => `ventas.core.t${i}`).join(",");
    expect(separarNombres(texto, reglasCortas).nombres).toHaveLength(5);
  });

  it("informa el exceso con la cantidad recibida y sin fichas", () => {
    const texto = Array.from({ length: 7 }, (_, i) => `ventas.core.t${i}`).join(",");
    const resultado = separarNombres(texto, reglasCortas);
    expect(resultado.excedeMaximo).toBe(true);
    expect(resultado.cantidad).toBe(7);
    expect(resultado.nombres).toEqual([]);
  });

  it("los repetidos no cuentan para el máximo", () => {
    const resultado = separarNombres(Array(10).fill("ventas.core.t1").join(","), reglasCortas);
    expect(resultado.nombres).toEqual(["ventas.core.t1"]);
  });

  it("usa los separadores de las reglas recibidas", () => {
    const soloComa: ReglasSeparacion = { ...REGLAS, separadores_de_elementos: [","] };
    expect(separarNombres("a;b,c", soloComa).nombres).toEqual(["a;b", "c"]);
  });

  it("un acento grave sin cerrar protege hasta el final sin perder texto", () => {
    expect(separarNombres("`ventas.core.a, b", REGLAS).nombres).toEqual(["`ventas.core.a, b"]);
  });
});
