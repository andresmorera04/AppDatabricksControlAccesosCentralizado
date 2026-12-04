/**
 * Pruebas del estado de la selección de Otorgar accesos (change
 * fronted-mejorado-base, tarea 8.2; change fronted-mejorado-seleccion,
 * tareas 6.6 a 6.8; spec `grant-management-ui` «Selección de principals de
 * tipos mixtos», «Tipo de objeto unificado Tablas / Vistas», «Selección de
 * contenedores en cascada» y «Validación de la solicitud antes de
 * previsualizar»; spec `smart-selector` «Modos de selección de objetos»).
 */
import { describe, expect, it } from "vitest";
import { agregarNombres, alternarElemento, aplicarResultados, type ElementoSeleccionable } from "../seleccion/fichas";
import {
  SELECCION_INICIAL,
  bloqueoDePrevisualizacion,
  cantidadDeItems,
  haySeleccionEnCurso,
  huellaSeleccion,
  reducirSeleccion,
  seleccionCompleta,
  seleccionParaApi,
  type AccionSeleccion,
  type EstadoSeleccion,
} from "./seleccion";

const ANA: ElementoSeleccionable = { tipo: "usuario", identificador: "ana@empresa.com", etiqueta: "ana@empresa.com" };
const ANALISTAS: ElementoSeleccionable = { tipo: "grupo", identificador: "analistas", etiqueta: "analistas" };
const SP: ElementoSeleccionable = {
  tipo: "service_principal",
  identificador: "11111111-2222-3333-4444-555555555555",
  etiqueta: "11111111-2222-3333-4444-555555555555 (SP-Databricks-Jobs)",
};
const CLIENTES: ElementoSeleccionable = { tipo: "tabla_delta", identificador: "ventas.core.clientes", etiqueta: "ventas.core.clientes" };
const RESUMEN: ElementoSeleccionable = { tipo: "vista_materializada", identificador: "ventas.core.resumen", etiqueta: "ventas.core.resumen" };
const STAGING: ElementoSeleccionable = { tipo: "tabla_delta", identificador: "ventas.staging.carga", etiqueta: "ventas.staging.carga" };

const marcarPrincipal = (elemento: ElementoSeleccionable): AccionSeleccion => ({
  tipo: "actualizarPrincipales",
  actualizar: (fichas) => alternarElemento(fichas, elemento, "varios"),
});
const marcarObjeto = (elemento: ElementoSeleccionable): AccionSeleccion => ({
  tipo: "actualizarObjetos",
  actualizar: (fichas) => alternarElemento(fichas, elemento, "varios"),
});

const aplicar = (acciones: AccionSeleccion[], inicial: EstadoSeleccion = SELECCION_INICIAL) => acciones.reduce(reducirSeleccion, inicial);

const conTablas = () =>
  aplicar([
    marcarPrincipal(ANA),
    marcarPrincipal(ANALISTAS),
    marcarPrincipal(SP),
    { tipo: "elegirGrupo", valor: "tablas_vistas" },
    { tipo: "elegirCatalogo", valor: "ventas" },
    { tipo: "elegirEsquema", valor: "core" },
    marcarObjeto(CLIENTES),
    marcarObjeto(RESUMEN),
    { tipo: "elegirPrivilegios", valor: ["SELECT"] },
  ]);

describe("estado de la selección", () => {
  it("empieza vacía, sin trabajo en curso y en el modo de exploración", () => {
    expect(haySeleccionEnCurso(SELECCION_INICIAL)).toBe(false);
    expect(seleccionCompleta(SELECCION_INICIAL)).toBe(false);
    expect(SELECCION_INICIAL.modoObjetos).toBe("explorar");
    expect("tipoPrincipal" in SELECCION_INICIAL).toBe(false);
  });

  it("envía al API el tipo real de cada principal y de cada objeto", () => {
    const estado = conTablas();

    expect(seleccionCompleta(estado)).toBe(true);
    expect(seleccionParaApi(estado)).toEqual({
      principales: [
        { tipo: "usuario", identificador: "ana@empresa.com" },
        { tipo: "grupo", identificador: "analistas" },
        { tipo: "service_principal", identificador: "11111111-2222-3333-4444-555555555555" },
      ],
      objetos: [
        { tipo: "tabla_delta", identificador: "ventas.core.clientes" },
        { tipo: "vista_materializada", identificador: "ventas.core.resumen" },
      ],
      privilegios: ["SELECT"],
    });
  });

  it("las fichas que no son válidas no se envían", () => {
    const { nuevas } = agregarNombres([], ["ventas.core.nada"], "varios");
    const estado = reducirSeleccion(conTablas(), { tipo: "actualizarObjetos", actualizar: (fichas) => [...fichas, ...nuevas] });
    expect(seleccionParaApi(estado).objetos).toHaveLength(2);
  });

  it("cambiar el grupo de tipo descarta contenedores, objetos, privilegios y vuelve a explorar", () => {
    const enNombres = reducirSeleccion(conTablas(), { tipo: "elegirModoObjetos", valor: "nombres" });
    const estado = reducirSeleccion(enNombres, { tipo: "elegirGrupo", valor: "sql_warehouse" });

    expect(estado).toMatchObject({ grupo: "sql_warehouse", catalogo: null, esquema: null, objetos: [], privilegios: [], modoObjetos: "explorar" });
    expect(estado.principales).toHaveLength(3);
  });

  it("elegir el mismo grupo no descarta nada", () => {
    const antes = conTablas();
    expect(reducirSeleccion(antes, { tipo: "elegirGrupo", valor: "tablas_vistas" })).toBe(antes);
  });

  it("cambiar el catálogo descarta el esquema pero conserva los objetos de otros contenedores", () => {
    const estado = reducirSeleccion(conTablas(), { tipo: "elegirCatalogo", valor: "finanzas" });

    expect(estado).toMatchObject({ catalogo: "finanzas", esquema: null });
    expect(estado.objetos).toHaveLength(2);
  });

  it("los objetos de varios esquemas se acumulan con su nombre completo", () => {
    const estado = aplicar([{ tipo: "elegirEsquema", valor: "staging" }, marcarObjeto(STAGING)], conTablas());

    expect(seleccionParaApi(estado).objetos.map((objeto) => objeto.identificador)).toEqual([
      "ventas.core.clientes",
      "ventas.core.resumen",
      "ventas.staging.carga",
    ]);
  });

  it("cambiar de modo conserva los objetos ya elegidos", () => {
    const enNombres = reducirSeleccion(conTablas(), { tipo: "elegirModoObjetos", valor: "nombres" });
    const deVuelta = reducirSeleccion(enNombres, { tipo: "elegirModoObjetos", valor: "explorar" });

    expect(enNombres.objetos).toHaveLength(2);
    expect(deVuelta).toMatchObject({ modoObjetos: "explorar", catalogo: "ventas", esquema: "core" });
    expect(deVuelta.objetos).toHaveLength(2);
  });

  it("hay trabajo en curso en cuanto hay una ficha de principal", () => {
    expect(haySeleccionEnCurso(reducirSeleccion(SELECCION_INICIAL, marcarPrincipal(ANA)))).toBe(true);
  });

  it("limpiar vuelve al estado inicial", () => {
    expect(reducirSeleccion(conTablas(), { tipo: "limpiar" })).toEqual(SELECCION_INICIAL);
  });

  it("la huella no depende del orden de elección", () => {
    const uno = reducirSeleccion(conTablas(), { tipo: "elegirPrivilegios", valor: ["SELECT", "MODIFY"] });
    const dos = reducirSeleccion(conTablas(), { tipo: "elegirPrivilegios", valor: ["MODIFY", "SELECT"] });

    expect(huellaSeleccion(uno)).toBe(huellaSeleccion(dos));
    expect(huellaSeleccion(uno)).not.toBe(huellaSeleccion(conTablas()));
  });
});

describe("bloqueos de la previsualización", () => {
  it("calcula los ítems como principals × objetos × privilegios distintos", () => {
    expect(cantidadDeItems(conTablas())).toBe(6);
    expect(cantidadDeItems(reducirSeleccion(conTablas(), { tipo: "elegirPrivilegios", valor: ["SELECT", "MODIFY"] }))).toBe(12);
  });

  it("sin bloqueos cuando todas las fichas son válidas y no se supera el límite", () => {
    expect(bloqueoDePrevisualizacion(conTablas(), 200)).toEqual({ tipo: "ninguno" });
  });

  it("las fichas con error o ambiguas bloquean e informan cuántas", () => {
    const { nuevas } = agregarNombres([], ["ventas.core.nada", "Robot ETL"], "varios");
    const resueltas = aplicarResultados(nuevas, nuevas, [
      { nombre: "ventas.core.nada", estado: "inexistente", elemento: null, etiqueta: null, candidatos: [], motivo: "No existe" },
      { nombre: "Robot ETL", estado: "ambiguo", elemento: null, etiqueta: null, candidatos: [], motivo: null },
    ]);
    const estado = reducirSeleccion(conTablas(), { tipo: "actualizarObjetos", actualizar: (fichas) => [...fichas, ...resueltas] });
    expect(bloqueoDePrevisualizacion(estado, 200)).toEqual({ tipo: "fichas", cantidad: 2 });
  });

  it("las fichas en validación piden esperar", () => {
    const { nuevas } = agregarNombres([], ["ventas.core.otra"], "varios");
    const estado = reducirSeleccion(conTablas(), { tipo: "actualizarPrincipales", actualizar: (fichas) => [...fichas, ...nuevas] });
    expect(bloqueoDePrevisualizacion(estado, 200)).toEqual({ tipo: "validando" });
  });

  it("superar el límite de ítems bloquea con el límite y la cantidad", () => {
    expect(bloqueoDePrevisualizacion(conTablas(), 5)).toEqual({ tipo: "exceso", limite: 5, cantidad: 6 });
  });
});
