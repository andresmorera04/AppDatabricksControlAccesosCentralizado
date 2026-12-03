/**
 * Pruebas de la lógica de las fichas del selector (change
 * fronted-mejorado-seleccion, tareas 6.3 y 6.4; spec `smart-selector`).
 */
import { describe, expect, it } from "vitest";
import {
  agregarNombres,
  alternarElemento,
  aplicarFalloDeValidacion,
  aplicarResultados,
  editarFicha,
  elegirCandidato,
  elementosValidos,
  fichaDeElemento,
  hayFichasBloqueantes,
  quitarConError,
  recuento,
  reintentarFicha,
  type Ficha,
  type ResultadoResolucionApi,
} from "./fichas";

const CLIENTES = { tipo: "tabla_delta", identificador: "ventas.core.clientes", etiqueta: "ventas.core.clientes" };
const PEDIDOS = { tipo: "tabla_delta", identificador: "ventas.core.pedidos", etiqueta: "ventas.core.pedidos" };

function valido(nombre: string, elemento = CLIENTES): ResultadoResolucionApi {
  return {
    nombre,
    estado: "valido",
    elemento: { tipo: elemento.tipo, identificador: elemento.identificador },
    etiqueta: elemento.etiqueta,
    candidatos: [],
    motivo: null,
  };
}

function inexistente(nombre: string): ResultadoResolucionApi {
  return { nombre, estado: "inexistente", elemento: null, etiqueta: null, candidatos: [], motivo: "No existe una tabla o vista" };
}

describe("selección por casillas", () => {
  it("alternar añade y quita un elemento válido", () => {
    const con = alternarElemento([], CLIENTES, "varios");
    expect(elementosValidos(con)).toEqual([CLIENTES]);
    expect(alternarElemento(con, CLIENTES, "varios")).toEqual([]);
  });

  it("en modo de un solo elemento el nuevo sustituye al anterior", () => {
    const fichas = alternarElemento(alternarElemento([], CLIENTES, "uno"), PEDIDOS, "uno");
    expect(elementosValidos(fichas)).toEqual([PEDIDOS]);
  });
});

describe("agregar nombres escritos o pegados", () => {
  it("crea una ficha validando por nombre, sin duplicar las existentes", () => {
    const existentes = [fichaDeElemento(CLIENTES)];
    const { fichas, nuevas } = agregarNombres(existentes, ["VENTAS.CORE.CLIENTES", "ventas.core.pedidos"], "varios");
    expect(nuevas.map((ficha) => ficha.texto)).toEqual(["ventas.core.pedidos"]);
    expect(fichas).toHaveLength(2);
    expect(fichas[1]?.estado).toBe("validando");
  });

  it("en modo de un solo elemento rechaza varios nombres sin cambiar la selección", () => {
    const existentes = [fichaDeElemento(CLIENTES)];
    const resultado = agregarNombres(existentes, ["a", "b", "c"], "uno");
    expect(resultado.soloUno).toBe(true);
    expect(resultado.fichas).toBe(existentes);
    expect(resultado.nuevas).toEqual([]);
  });

  it("en modo de un solo elemento un nombre sustituye la selección", () => {
    const { fichas } = agregarNombres([fichaDeElemento(CLIENTES)], ["ventas.core.pedidos"], "uno");
    expect(fichas.map((ficha) => ficha.texto)).toEqual(["ventas.core.pedidos"]);
  });
});

describe("resultados de la validación", () => {
  it("cada ficha termina en su propio estado", () => {
    const { fichas, nuevas } = agregarNombres([], ["ventas.core.clientes", "ventas.core.nada"], "varios");
    const resueltas = aplicarResultados(fichas, nuevas, [valido("ventas.core.clientes"), inexistente("ventas.core.nada")]);
    expect(resueltas.map((ficha) => ficha.estado)).toEqual(["valida", "error"]);
    expect(resueltas[0]?.elemento).toEqual(CLIENTES);
    expect(resueltas[1]?.motivo).toContain("No existe");
  });

  it("formato inválido es un error y ambiguo conserva sus candidatos", () => {
    const { fichas, nuevas } = agregarNombres([], ["clientes", "Robot ETL"], "varios");
    const resueltas = aplicarResultados(fichas, nuevas, [
      { ...inexistente("clientes"), estado: "formato_invalido", motivo: "catalogo.esquema.objeto" },
      {
        nombre: "Robot ETL",
        estado: "ambiguo",
        elemento: null,
        etiqueta: null,
        candidatos: [
          { tipo: "service_principal", identificador: "a", etiqueta: "a (Robot ETL)" },
          { tipo: "service_principal", identificador: "b", etiqueta: "b (Robot ETL)" },
        ],
        motivo: "elija uno",
      },
    ]);
    expect(resueltas.map((ficha) => ficha.estado)).toEqual(["error", "ambigua"]);
    expect(resueltas[1]?.candidatos).toHaveLength(2);
  });

  it("un válido que duplica un elemento ya elegido no crea otra ficha", () => {
    const { fichas, nuevas } = agregarNombres([fichaDeElemento(CLIENTES)], ["Ventas/Core/Clientes"], "varios");
    expect(aplicarResultados(fichas, nuevas, [valido("Ventas/Core/Clientes")])).toHaveLength(1);
  });

  it("no verificable es distinto de error", () => {
    const { fichas, nuevas } = agregarNombres([], ["inestable.core.t"], "varios");
    const resueltas = aplicarResultados(fichas, nuevas, [
      { ...inexistente("inestable.core.t"), estado: "no_verificable", motivo: "error del workspace" },
    ]);
    expect(resueltas[0]?.estado).toBe("no_verificable");
  });

  it("un fallo de comunicación deja las nuevas como no verificables", () => {
    const { fichas, nuevas } = agregarNombres([], ["a.b.c"], "varios");
    expect(aplicarFalloDeValidacion(fichas, nuevas, "sin red")[0]?.estado).toBe("no_verificable");
  });

  it("ignora los resultados de una ficha que ya no existe", () => {
    const { fichas, nuevas } = agregarNombres([], ["a.b.c"], "varios");
    expect(aplicarResultados([], nuevas, [valido("a.b.c")])).toEqual([]);
    expect(fichas).toHaveLength(1);
  });
});

describe("corrección y limpieza", () => {
  const conError = (): Ficha[] => {
    const { fichas, nuevas } = agregarNombres([fichaDeElemento(PEDIDOS)], ["ventas.core.clientez"], "varios");
    return aplicarResultados(fichas, nuevas, [inexistente("ventas.core.clientez")]);
  };

  it("editar una ficha con error la vuelve a validar con el nuevo texto", () => {
    const lista = conError();
    const { fichas, ficha } = editarFicha(lista, lista[1]!.id, "ventas.core.clientes");
    expect(ficha?.estado).toBe("validando");
    expect(fichas[1]?.texto).toBe("ventas.core.clientes");
  });

  it("reintentar una no verificable la pone de nuevo en validación", () => {
    const { fichas, nuevas } = agregarNombres([], ["a.b.c"], "varios");
    const fallida = aplicarFalloDeValidacion(fichas, nuevas, "sin red");
    expect(reintentarFicha(fallida, fallida[0]!.id).ficha?.estado).toBe("validando");
  });

  it("elegir un candidato deja la ficha válida", () => {
    const { fichas, nuevas } = agregarNombres([], ["Robot ETL"], "varios");
    const candidato = { tipo: "service_principal", identificador: "a", etiqueta: "a (Robot ETL)" };
    const ambigua = aplicarResultados(fichas, nuevas, [
      { nombre: "Robot ETL", estado: "ambiguo", elemento: null, etiqueta: null, candidatos: [candidato], motivo: null },
    ]);
    const elegida = elegirCandidato(ambigua, ambigua[0]!.id, candidato);
    expect(elegida[0]?.estado).toBe("valida");
    expect(elementosValidos(elegida)).toEqual([candidato]);
  });

  it("quitar las fichas con error conserva las válidas", () => {
    expect(quitarConError(conError()).map((ficha) => ficha.estado)).toEqual(["valida"]);
  });

  it("recuento de válidas y con error", () => {
    expect(recuento(conError())).toEqual({ validas: 1, conError: 1, pendientes: 0 });
  });

  it("las fichas no válidas bloquean la previsualización", () => {
    expect(hayFichasBloqueantes(conError())).toBe(true);
    expect(hayFichasBloqueantes([fichaDeElemento(CLIENTES)])).toBe(false);
  });
});
