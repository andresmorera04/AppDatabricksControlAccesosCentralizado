/**
 * Grid de la pantalla Revocar accesos (change fronted-mejorado-revocar,
 * tarea 7.4; spec `revocation-ui` «Grid de privilegios según los filtros»,
 * «Columnas y detalle del grid», «Alcance de lo mostrado explicado al
 * usuario» y «Carga, fallos parciales y actualización»).
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { EntradaInventario, RespuestaInventario } from "../datos/tiposRevocacion";
import { Pendiente, type Manejador } from "../otorgar/pruebas/servidorSimulado";
import { TEXTOS } from "../textos/es";
import { Casilla, ElegirEnLista, ElegirPrincipal, EsperarFilas, FilasDelGrid, Tabla } from "./pruebas/acciones";
import { RenderizarRevocar } from "./pruebas/renderizar";
import { ENTRADAS_CONTROL, ENTRADAS_DATOS, InstalarServidorRevocar, NOMBRE_WAREHOUSE } from "./pruebas/servidorSimulado";

const R = TEXTOS.revocar;
const SP = "11111111-2222-3333-4444-555555555555";
const ETIQUETA_SP = `${SP} (SP-Databricks-Jobs)`;
const DE_ANA = (entradas: EntradaInventario[]) => entradas.filter((e) => e.principal.identificador === "ana@empresa.com");
const FILAS_ANA = DE_ANA(ENTRADAS_DATOS).length + DE_ANA(ENTRADAS_CONTROL).length;

function Inventario(entradas: EntradaInventario[], extra: Partial<RespuestaInventario> = {}): RespuestaInventario {
  return {
    entradas,
    alcance_datos: "posee_o_administra",
    fuentes_fallidas: [],
    tipos_no_consultados: [],
    rol_no_determinado: false,
    avisos_incompleto: [],
    origen_no_determinado: false,
    posiblemente_incompleto: false,
    vacio: entradas.length === 0,
    ...extra,
  };
}

/** Inventario fijo por plano. */
function InventarioPorPlano(datos: RespuestaInventario | Manejador, control: RespuestaInventario | Manejador): Record<string, Manejador> {
  return {
    "api/inventarios": (ruta, opciones) => {
      const plano = (JSON.parse(String(opciones?.body)) as { planos: string[] }).planos[0];
      const respuesta = plano === "datos" ? datos : control;
      return typeof respuesta === "function" ? respuesta(ruta, opciones) : [200, respuesta];
    },
  };
}

// Texto de cada celda sin el rótulo visual de las tarjetas de teléfono (oculto a los lectores de pantalla).
const textoCelda = (celda: HTMLElement) => (celda.querySelector("[data-rol=valor]") ?? celda).textContent;
const textoCeldas = (fila: HTMLElement) => within(fila).getAllByRole("cell").map(textoCelda);

describe("PantallaRevocar: grid", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("ambos filtros vacíos: no muestra entradas e indica cómo buscar", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    expect(await screen.findByText(R.indicacionBuscar)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: R.tabla })).not.toBeInTheDocument();
  });

  it("solo el filtro de principal: muestra todos sus privilegios directos de ambos planos", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(FILAS_ANA);
    expect(screen.getByText(R.recuento(FILAS_ANA, FILAS_ANA))).toBeInTheDocument();
  });

  it("solo el filtro de objetos: muestra los privilegios de todos los principals sobre esos objetos", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirEnLista(R.objetos, "ventas.core.clientes");
    await EsperarFilas(ENTRADAS_DATOS.filter((e) => e.objeto.identificador === "ventas.core.clientes").length);
  });

  it("ambos filtros: solo los privilegios del principal sobre esos objetos", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await ElegirEnLista(R.objetos, "ventas", NOMBRE_WAREHOUSE);
    await EsperarFilas(2);
    expect(Tabla().getByText("USE CATALOG")).toBeInTheDocument();
    expect(Tabla().getByText("CAN_USE")).toBeInTheDocument();
  });

  it("fila de un privilegio: columnas en orden con la casilla «Privilegio Activo» marcada y sin casilla de encabezado", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(FILAS_ANA);
    const encabezados = Tabla().getAllByRole("columnheader");
    expect(encabezados.map((celda) => celda.textContent)).toEqual(Object.values(R.columnas));
    expect(within(encabezados[0]!).queryByRole("checkbox")).not.toBeInTheDocument();
    const casilla = Casilla("SELECT", "ventas.core.clientes", "ana@empresa.com");
    expect(casilla).toBeChecked();
    const fila = casilla.closest("tr")!;
    expect(textoCeldas(fila).slice(1)).toEqual(["ana@empresa.com", "ventas.core.clientes", "SELECT", R.origenes.app]);
  });

  it("muestra el nombre completo del objeto (catalogo.esquema.tabla)", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirEnLista(R.objetos, "ventas.core.clientes");
    await EsperarFilas(2);
    for (const fila of FilasDelGrid()) expect(textoCeldas(fila)[2]).toBe("ventas.core.clientes");
  });

  it("objeto del plano de control: muestra el nombre con el identificador debajo", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(FILAS_ANA);
    // La casilla nombra el objeto por su nombre legible, con su identificador.
    const casilla = Tabla().getByRole("checkbox", { name: R.casilla("CAN_USE", R.objetoConNombre(NOMBRE_WAREHOUSE, "abc123"), "ana@empresa.com") });
    const celda = within(casilla.closest("tr")!).getAllByRole("cell")[2]!;
    const nombre = within(celda).getByText(NOMBRE_WAREHOUSE);
    const identificador = within(celda).getByText("abc123");
    // Primero el nombre y debajo, en texto secundario, el identificador.
    expect(nombre.compareDocumentPosition(identificador) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(identificador).toHaveAttribute("data-rol", "identificador");
    expect(nombre).not.toHaveAttribute("data-rol", "identificador");

    // Sin nombre (plano de datos) o con el mismo nombre que el identificador: solo el identificador.
    const deDatos = Casilla("SELECT", "ventas.core.clientes", "ana@empresa.com").closest("tr")!;
    expect(textoCelda(within(deDatos).getAllByRole("cell")[2]!)).toBe("ventas.core.clientes");
    expect(within(deDatos).queryByText((_, elemento) => elemento?.getAttribute("data-rol") === "identificador")).toBeNull();

    // El filtro por texto busca en el nombre y en el identificador.
    const filtro = screen.getByRole("searchbox", { name: R.filtroTexto });
    await userEvent.type(filtro, "warehouse");
    await EsperarFilas(1);
    await userEvent.clear(filtro);
    await userEvent.type(filtro, "abc123");
    await EsperarFilas(1);
  });

  it("objeto del plano de control: ordena por su nombre", async () => {
    const entradas = [
      { ...ENTRADAS_CONTROL[0]!, objeto: { tipo: "sql_warehouse" as const, identificador: "aaa111", nombre: "Zeta warehouse" } },
      { ...ENTRADAS_CONTROL[0]!, objeto: { tipo: "sql_warehouse" as const, identificador: "zzz999", nombre: "Alfa warehouse" } },
    ];
    InstalarServidorRevocar(InventarioPorPlano(Inventario([]), Inventario(entradas)));
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(2);
    await userEvent.click(Tabla().getByRole("button", { name: R.ordenarPor(R.columnas.objeto) }));
    expect(FilasDelGrid().map((fila) => within(fila).getAllByRole("cell")[2]!.querySelector("[data-rol=valor]")?.firstElementChild?.textContent)).toEqual([
      "Alfa warehouse",
      "Zeta warehouse",
    ]);
  });

  it("tarjeta de teléfono: cada valor lleva el rótulo de su columna, oculto a los lectores de pantalla", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(FILAS_ANA);
    const celdas = within(Casilla("SELECT", "ventas.core.clientes", "ana@empresa.com").closest("tr")!).getAllByRole("cell").slice(1);
    const rotulos = celdas.map((celda) => celda.querySelector("[data-rol=etiqueta]"));
    expect(rotulos.map((rotulo) => rotulo?.textContent)).toEqual([R.columnas.principal, R.columnas.objeto, R.columnas.privilegio, R.columnas.origen]);
    for (const rotulo of rotulos) expect(rotulo).toHaveAttribute("aria-hidden", "true");
    // La semántica de tabla se conserva: encabezados de columna y celdas.
    expect(Tabla().getAllByRole("columnheader")).toHaveLength(5);
  });

  it("muestra los service principals como Client Id (Display Name)", async () => {
    InstalarServidorRevocar(InventarioPorPlano(Inventario(ENTRADAS_DATOS.filter((e) => e.principal.tipo === "service_principal")), Inventario([])));
    RenderizarRevocar();
    await ElegirPrincipal(ETIQUETA_SP);
    await EsperarFilas(1);
    expect(textoCeldas(FilasDelGrid()[0]!)[1]).toBe(ETIQUETA_SP);
    expect(textoCeldas(FilasDelGrid()[0]!)[2]).toBe("ventas.core.pedidos");
  });

  it("ordena por la columna de objeto", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(FILAS_ANA);
    const objetos = () => FilasDelGrid().map((fila) => textoCeldas(fila)[2]);
    await userEvent.click(Tabla().getByRole("button", { name: R.ordenarPor(R.columnas.objeto) }));
    // Sin distinguir mayúsculas; un objeto con nombre legible se ordena por él.
    const ordenados = () => [...objetos()].sort((a, b) => a!.toLowerCase().localeCompare(b!.toLowerCase()));
    expect(objetos()).toEqual(ordenados());
    await userEvent.click(Tabla().getByRole("button", { name: R.ordenarPor(R.columnas.objeto) }));
    expect(objetos()).toEqual(ordenados().reverse());
  });

  it("filtra por texto y el recuento lo refleja", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(FILAS_ANA);
    await userEvent.type(screen.getByRole("searchbox", { name: R.filtroTexto }), "MODIFY");
    await EsperarFilas(1);
    expect(screen.getByText(R.recuento(1, FILAS_ANA))).toBeInTheDocument();
  });

  it("cientos de filas: el grid se virtualiza y se ordena", async () => {
    const muchas = Array.from({ length: 400 }, (_, indice) => ({
      ...ENTRADAS_DATOS[0]!,
      objeto: { tipo: "tabla_delta" as const, identificador: `ventas.core.t${String(indice).padStart(3, "0")}` },
    }));
    InstalarServidorRevocar(InventarioPorPlano(Inventario(muchas), Inventario([])));
    // Geometría simulada (jsdom no calcula diseño): contenedor de 480 px de alto.
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(480);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(800);
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.recuento(400, 400))).toBeInTheDocument();
    expect(FilasDelGrid().length).toBeLessThan(400);
    await userEvent.click(Tabla().getByRole("button", { name: R.ordenarPor(R.columnas.objeto) }));
    await userEvent.click(Tabla().getByRole("button", { name: R.ordenarPor(R.columnas.objeto) }));
    expect(textoCeldas(FilasDelGrid()[0]!)[2]).toBe("ventas.core.t399");
  });

  it("sin resultados: lo indica, distinto de un error", async () => {
    InstalarServidorRevocar(InventarioPorPlano(Inventario([]), Inventario([])));
    RenderizarRevocar();
    await ElegirPrincipal("beto@empresa.com");
    expect(await screen.findByText(R.sinResultados)).toBeInTheDocument();
    expect(screen.queryByText(R.errorPlano(R.planos.datos))).not.toBeInTheDocument();
  });

  it("un plano que falla no se presenta como ausencia de privilegios", async () => {
    InstalarServidorRevocar(
      InventarioPorPlano(() => [503, { codigo: "servicio_no_disponible", mensaje: "" }], Inventario([])),
    );
    RenderizarRevocar();
    await ElegirPrincipal("beto@empresa.com");
    expect(await screen.findByText(R.errorPlano(R.planos.datos))).toBeInTheDocument();
    expect(screen.queryByText(R.sinResultados)).not.toBeInTheDocument();
  });

  it("fallo parcial: muestra lo obtenido y qué tipo de objeto no pudo consultarse", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await EsperarFilas(FILAS_ANA);
    expect(screen.getByText(R.tiposNoConsultados(TEXTOS.tiposObjeto.volumen))).toBeInTheDocument();
  });

  it("resultado posiblemente incompleto: muestra el aviso con el motivo", async () => {
    const motivo = "Se consultaron uno por uno 100 de 140 modelos de ML.";
    InstalarServidorRevocar(
      InventarioPorPlano(Inventario(DE_ANA(ENTRADAS_DATOS), { avisos_incompleto: [motivo], posiblemente_incompleto: true }), Inventario([])),
    );
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.posiblementeIncompleto)).toBeInTheDocument();
    expect(screen.getByText(motivo)).toBeInTheDocument();
  });

  it("carga conjunta: no muestra ningún plano hasta que ambos terminan", async () => {
    const control = Pendiente();
    const datosEntregados = Pendiente();
    InstalarServidorRevocar(
      InventarioPorPlano(() => {
        datosEntregados.resolver([200, null]);
        return [200, Inventario(DE_ANA(ENTRADAS_DATOS))];
      }, () => control.promesa),
    );
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    await datosEntregados.promesa;
    expect(await screen.findByText(R.buscando)).toBeInTheDocument();
    // El plano de datos ya llegó, pero no se muestra mientras el de control sigue buscando.
    await new Promise((resolver) => setTimeout(resolver, 50));
    expect(screen.getByText(R.buscando)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: R.tabla })).not.toBeInTheDocument();
    expect(screen.queryByText(R.alcance.posee_o_administra)).not.toBeInTheDocument();
    control.resolver([200, Inventario(DE_ANA(ENTRADAS_CONTROL))]);
    await EsperarFilas(FILAS_ANA);
    expect(screen.getByText(R.recuento(FILAS_ANA, FILAS_ANA))).toBeInTheDocument();
    expect(screen.queryByText(R.buscando)).not.toBeInTheDocument();
  });

  it("un plano que falla no oculta las filas del otro", async () => {
    InstalarServidorRevocar(
      InventarioPorPlano(Inventario(DE_ANA(ENTRADAS_DATOS)), () => [503, { codigo: "servicio_no_disponible", mensaje: "" }]),
    );
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.errorPlano(R.planos.control))).toBeInTheDocument();
    await EsperarFilas(DE_ANA(ENTRADAS_DATOS).length);
    expect(screen.queryByText(R.buscando)).not.toBeInTheDocument();
  });

  it("búsqueda en curso: indica que busca y los filtros siguen respondiendo", async () => {
    const datos = Pendiente();
    InstalarServidorRevocar(InventarioPorPlano(() => datos.promesa, Inventario([])));
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.buscando)).toBeInTheDocument();
    // La lista de objetos sale del inventario: mientras llega, indica que lista
    // y los nombres de objetos pueden escribirse o pegarse; el principal puede cambiarse.
    const objetos = within(screen.getByRole("group", { name: R.objetos }));
    expect(objetos.getByText(TEXTOS.seleccion.listando)).toBeInTheDocument();
    expect(objetos.getByRole("textbox", { name: TEXTOS.selector.escribirOPegar(R.objetos) })).toBeEnabled();
    expect(screen.getByRole("button", { name: new RegExp(`^${R.principal}`) })).toBeEnabled();
    datos.resolver([200, Inventario([])]);
  });

  it("alcance de un administrador del metastore: ve todos los privilegios directos", async () => {
    InstalarServidorRevocar(InventarioPorPlano(Inventario(DE_ANA(ENTRADAS_DATOS), { alcance_datos: "todo" }), Inventario([])));
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.alcance.todo)).toBeInTheDocument();
    expect(screen.getByText(R.alcance.control)).toBeInTheDocument();
  });

  it("alcance de otro llamante: ve los objetos que posee o administra", async () => {
    InstalarServidorRevocar();
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.alcance.posee_o_administra)).toBeInTheDocument();
  });

  it("rol no determinado: lo advierte y muestra el alcance reducido", async () => {
    InstalarServidorRevocar(InventarioPorPlano(Inventario(DE_ANA(ENTRADAS_DATOS), { rol_no_determinado: true }), Inventario([])));
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.rolNoDeterminado)).toBeInTheDocument();
    expect(screen.getByText(R.alcance.posee_o_administra)).toBeInTheDocument();
  });

  it("origen no determinado: lo advierte", async () => {
    InstalarServidorRevocar(
      InventarioPorPlano(
        Inventario(DE_ANA(ENTRADAS_DATOS).map((e) => ({ ...e, origen: "no_determinado" as const })), { origen_no_determinado: true }),
        Inventario([]),
      ),
    );
    RenderizarRevocar();
    await ElegirPrincipal("ana@empresa.com");
    expect(await screen.findByText(R.origenNoDeterminado)).toBeInTheDocument();
    await waitFor(() => expect(Tabla().getAllByText(R.origenes.no_determinado).length).toBeGreaterThan(0));
  });
});
