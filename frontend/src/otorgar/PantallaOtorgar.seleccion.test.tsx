/**
 * Pruebas de la selección en la pantalla Otorgar accesos (change
 * fronted-mejorado-base, tarea 8.2; change fronted-mejorado-seleccion,
 * tareas 6.6 a 6.8).
 *
 * Cubren los casos migrados desde Streamlit (cascada visible, indicador de
 * listado, privilegios sin esperar al listado, objetos encima de los
 * privilegios, avisos de listas vacías y fallo de descubrimiento) y los de la
 * selección por nombres: principals de tipos mixtos sin elegir antes un tipo,
 * grupos de tipo con «Tablas / Vistas», modos de selección de objetos,
 * objetos de varios contenedores y bloqueos de la previsualización.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TEXTOS } from "../textos/es";
import { InstalarServidor, Pendiente, REGLAS_SELECCION, ResolverNombres } from "./pruebas/servidorSimulado";
import { RenderizarPantalla } from "./pruebas/renderizar";

const T = TEXTOS.otorgar;
const S = TEXTOS.selector;
const SP = "11111111-2222-3333-4444-555555555555";
const ETIQUETA_SP = `${SP} (SP-Databricks-Jobs)`;

/** Elige un valor en una lista desplegable cuando su opción ya está cargada. */
async function elegir(etiqueta: string, valor: string) {
  const lista = await screen.findByRole("combobox", { name: etiqueta });
  await waitFor(() => expect(lista.querySelector(`option[value="${valor}"]`)).not.toBeNull());
  await waitFor(() => expect(lista).toBeEnabled());
  await userEvent.selectOptions(lista, valor);
}

async function elegirGrupo(valor: string) {
  await elegir(T.tipoObjeto, valor);
}

async function elegirEnLista(etiqueta: string, ...opciones: string[]) {
  const boton = await screen.findByRole("button", { name: new RegExp(`^${etiqueta}`) });
  await waitFor(() => expect(boton).toBeEnabled());
  await userEvent.click(boton);
  for (const opcion of opciones) {
    await userEvent.click(await screen.findByRole("checkbox", { name: new RegExp(`^${opcion.replace(/[.()]/g, "\\$&")}`) }));
  }
  await userEvent.keyboard("{Escape}");
}

async function pegar(etiqueta: string, texto: string) {
  const entrada = await screen.findByRole("textbox", { name: S.escribirOPegar(etiqueta) });
  await waitFor(() => expect(entrada).toBeEnabled());
  await act(async () => {
    fireEvent.paste(entrada, { clipboardData: { getData: () => texto } });
  });
}

function fichasDe(paso: string) {
  return within(within(screen.getByRole("group", { name: paso })).getByRole("list", { name: TEXTOS.seleccion.elegidos }));
}

function cuerposEnviados(simulado: ReturnType<typeof InstalarServidor>, ruta: string) {
  return simulado.mock.calls.filter(([url]) => String(url).startsWith(ruta)).map(([, opciones]) => JSON.parse(String(opciones?.body)));
}

async function completarConWarehouse(principales: string[] = ["ana@empresa.com"]) {
  await elegirEnLista(T.principales, ...principales);
  await elegirGrupo("sql_warehouse");
  await elegirEnLista(T.objetos, "Warehouse de ventas (abc123)");
  await elegirEnLista(T.privilegios, "CAN_USE");
}

describe("PantallaOtorgar: selección", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("presenta los pasos con su título", async () => {
    InstalarServidor();
    RenderizarPantalla();

    expect(screen.getByRole("heading", { level: 1, name: TEXTOS.funciones.otorgar.nombre })).toBeInTheDocument();
    for (const paso of [T.pasoPrincipales, T.pasoObjetos, T.pasoPrivilegios]) {
      expect(screen.getByRole("group", { name: paso })).toBeInTheDocument();
    }
  });

  it("los objetos siguen encima de los privilegios", () => {
    InstalarServidor();
    RenderizarPantalla();

    const objetos = screen.getByRole("group", { name: T.pasoObjetos });
    const privilegios = screen.getByRole("group", { name: T.pasoPrivilegios });

    expect(objetos.compareDocumentPosition(privilegios) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("registra el trabajo en curso para el aviso de descarte", async () => {
    InstalarServidor();
    const registrar = vi.fn();
    RenderizarPantalla({ registrarTrabajoEnCurso: registrar });

    await elegirEnLista(T.principales, "ana@empresa.com");

    await waitFor(() => expect(registrar).toHaveBeenLastCalledWith(true));
  });

  it("previsualizar está deshabilitado hasta completar la selección", async () => {
    InstalarServidor();
    RenderizarPantalla();
    const boton = await screen.findByRole("button", { name: T.previsualizar });
    expect(boton).toBeDisabled();

    await completarConWarehouse();

    await waitFor(() => expect(boton).toBeEnabled());
  });
});

describe("6.6 principals de tipos mixtos", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("no pide el tipo de principal y la lista ofrece los tres tipos identificados", async () => {
    InstalarServidor();
    RenderizarPantalla();

    expect(screen.queryByRole("combobox", { name: /principal/i })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${T.principales}`) }));
    const lista = screen.getByRole("group", { name: T.principales });
    expect(within(lista).getAllByRole("checkbox")).toHaveLength(4);
    for (const tipo of Object.values(TEXTOS.tiposPrincipal)) {
      expect(within(lista).getAllByText(tipo).length).toBeGreaterThan(0);
    }
    expect(within(lista).getByText(ETIQUETA_SP)).toBeInTheDocument();
  });

  it("una selección mixta envía el tipo real de cada principal", async () => {
    const simulado = InstalarServidor({
      "api/previsualizaciones": () => [200, { id_previsualizacion: "p1", filas: [], totales: { ejecutables: 0, bloqueados: 0 } }],
    });
    RenderizarPantalla();

    await completarConWarehouse(["beto@empresa.com", "analistas", SP]);
    await userEvent.click(screen.getByRole("button", { name: T.previsualizar }));

    await waitFor(() => expect(cuerposEnviados(simulado, "api/previsualizaciones")).toHaveLength(1));
    expect(cuerposEnviados(simulado, "api/previsualizaciones")[0].seleccion.principales).toEqual([
      { tipo: "usuario", identificador: "beto@empresa.com" },
      { tipo: "grupo", identificador: "analistas" },
      { tipo: "service_principal", identificador: SP },
    ]);
  });

  it("los principals pegados de tipos distintos se validan en una consulta y quedan con su tipo", async () => {
    const simulado = InstalarServidor();
    RenderizarPantalla();

    await pegar(T.principales, `ana@empresa.com, analistas; ${SP}`);

    await waitFor(() => expect(fichasDe(T.pasoPrincipales).getAllByText(S.estados.valida)).toHaveLength(3));
    expect(fichasDe(T.pasoPrincipales).getByText(ETIQUETA_SP)).toBeInTheDocument();
    expect(fichasDe(T.pasoPrincipales).getByText(TEXTOS.tiposPrincipal.grupo)).toBeInTheDocument();
    expect(cuerposEnviados(simulado, "api/resoluciones/principales")).toEqual([{ nombres: ["ana@empresa.com", "analistas", SP] }]);
  });

  it("un workspace sin principals lo indica y no permite previsualizar", async () => {
    InstalarServidor({ "api/principales": () => [200, { opciones: [], truncado: false, tipos_fallidos: [] }] });
    RenderizarPantalla();

    expect(await screen.findByText(T.sinPrincipales)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: T.previsualizar })).toBeDisabled();
  });

  it("un tipo que no se pudo listar se avisa sin ocultar los demás", async () => {
    InstalarServidor({
      "api/principales": () => [200, { opciones: [{ tipo: "grupo", identificador: "analistas", etiqueta: "analistas" }], truncado: false, tipos_fallidos: ["usuario"] }],
    });
    RenderizarPantalla();

    expect(await screen.findByText(T.tiposNoListados(TEXTOS.tiposPrincipal.usuario))).toBeInTheDocument();
  });

  it("un fallo de descubrimiento se muestra y deshabilita la previsualización", async () => {
    InstalarServidor({
      "api/principales": () => [503, { codigo: "descubrimiento_fallido", mensaje: "No se pudieron listar las opciones: listado denegado" }],
    });
    RenderizarPantalla();

    const alerta = await screen.findByRole("alert");
    expect(alerta).toHaveTextContent("listado denegado");
    expect(screen.getByRole("button", { name: T.previsualizar })).toBeDisabled();
  });

  it("con el listado truncado busca en el servidor", async () => {
    const simulado = InstalarServidor({
      "api/principales": () => [200, { opciones: [], truncado: true, tipos_fallidos: [] }],
      "api/busquedas/principales": () => [200, { opciones: [{ tipo: "usuario", identificador: "dario.paz@empresa.com", etiqueta: "dario.paz@empresa.com" }], truncado: false }],
    });
    RenderizarPantalla();

    expect(await screen.findByText(S.listadoTruncado)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${T.principales}`) }));
    await userEvent.type(screen.getByRole("searchbox", { name: TEXTOS.seleccion.buscar }), "dario");
    expect(await screen.findByRole("checkbox", { name: /^dario\.paz@empresa\.com/ })).toBeInTheDocument();
    expect(simulado.mock.calls.some(([url]) => String(url).startsWith("api/busquedas/principales?texto=dario"))).toBe(true);
  });
});

describe("6.7 grupos de tipo, modos y objetos entre contenedores", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("ofrece «Tablas / Vistas» y no las cuatro variantes por separado", async () => {
    InstalarServidor();
    RenderizarPantalla();

    const tipos = await screen.findByRole("combobox", { name: T.tipoObjeto });
    await waitFor(() => expect(within(tipos).getByRole("option", { name: TEXTOS.gruposTipoObjeto.tablas_vistas })).toBeInTheDocument());
    for (const variante of ["tabla_delta", "streaming_table", "vista_sql", "vista_materializada"] as const) {
      expect(within(tipos).queryByRole("option", { name: TEXTOS.tiposObjeto[variante] })).not.toBeInTheDocument();
    }
  });

  it("empieza en «Explorar por catálogo» con la cascada y lista las variantes con su indicación", async () => {
    InstalarServidor();
    RenderizarPantalla();

    expect(screen.queryByRole("combobox", { name: T.catalogo })).not.toBeInTheDocument();
    await elegirGrupo("tablas_vistas");
    expect(screen.getByRole("button", { name: T.modoExplorar })).toHaveAttribute("aria-pressed", "true");
    await elegir(T.catalogo, "ventas");
    await elegir(T.esquema, "core");
    await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${T.objetos}`) }));

    const lista = screen.getByRole("group", { name: T.objetos });
    expect(within(lista).getByText(TEXTOS.tiposObjeto.tabla_delta)).toBeInTheDocument();
    expect(within(lista).getByText(TEXTOS.tiposObjeto.vista_materializada)).toBeInTheDocument();
  });

  it("los privilegios del grupo elegido no esperan al listado de objetos", async () => {
    const objetosPendientes = Pendiente();
    InstalarServidor({ "api/objetos": () => objetosPendientes.promesa });
    RenderizarPantalla();

    await elegirGrupo("sql_warehouse");

    expect(await screen.findByText(TEXTOS.seleccion.listando)).toBeInTheDocument();
    await elegirEnLista(T.privilegios, "CAN_USE");
    objetosPendientes.resolver([200, { opciones: [], truncado: false }]);
  });

  it("un contenedor vacío lo avisa sin opción ficticia", async () => {
    InstalarServidor();
    RenderizarPantalla();

    await elegirGrupo("tablas_vistas");
    await elegir(T.catalogo, "vacio");

    expect(await screen.findByText(T.sinEsquemas)).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: T.esquema })).toBeDisabled();
  });

  it("conserva objetos de varios esquemas y al cambiar de catálogo", async () => {
    InstalarServidor();
    RenderizarPantalla();
    await elegirGrupo("tablas_vistas");
    await elegir(T.catalogo, "ventas");
    await elegir(T.esquema, "core");
    await elegirEnLista(T.objetos, "ventas.core.clientes");
    await elegir(T.esquema, "staging");
    await elegirEnLista(T.objetos, "ventas.staging.carga");

    await elegir(T.catalogo, "vacio");

    expect(fichasDe(T.pasoObjetos).getAllByRole("listitem")).toHaveLength(2);
  });

  it("pegar nombres completos cambia al modo de nombres, lo avisa y combina con lo explorado", async () => {
    InstalarServidor();
    RenderizarPantalla();
    await elegirGrupo("tablas_vistas");
    await elegir(T.catalogo, "ventas");
    await elegir(T.esquema, "core");
    await elegirEnLista(T.objetos, "ventas.core.clientes", "ventas.core.resumen");

    await pegar(T.objetos, "ventas.staging.carga\nventas.core.pedidos");

    expect(await screen.findByText(T.avisoCambioModo)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: T.modoNombres })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByRole("combobox", { name: T.catalogo })).not.toBeInTheDocument();
    await waitFor(() => expect(fichasDe(T.pasoObjetos).getAllByText(S.estados.valida)).toHaveLength(4));

    await userEvent.click(screen.getByRole("button", { name: T.modoExplorar }));
    expect(screen.getByRole("combobox", { name: T.catalogo })).toBeInTheDocument();
    expect(fichasDe(T.pasoObjetos).getAllByRole("listitem")).toHaveLength(4);
  });

  it("un tipo sin contenedor no muestra el conmutador y lista directamente", async () => {
    InstalarServidor();
    RenderizarPantalla();

    await elegirGrupo("sql_warehouse");
    await elegirEnLista(T.objetos, "Warehouse de ventas (abc123)");

    expect(screen.queryByRole("button", { name: T.modoExplorar })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: T.catalogo })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: S.escribirOPegar(T.objetos) })).toBeInTheDocument();
  });

  it("cambiar el grupo descarta objetos y privilegios", async () => {
    InstalarServidor();
    RenderizarPantalla();
    await elegirGrupo("sql_warehouse");
    await elegirEnLista(T.objetos, "Warehouse de ventas (abc123)");
    await elegirEnLista(T.privilegios, "CAN_USE");

    await elegirGrupo("catalogo");

    expect(within(screen.getByRole("group", { name: T.pasoObjetos })).queryByRole("list")).not.toBeInTheDocument();
    expect(within(screen.getByRole("group", { name: T.pasoPrivilegios })).queryByRole("list")).not.toBeInTheDocument();
  });
});

describe("6.8 bloqueos de la previsualización", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("con fichas con error no previsualiza, indica cuántas y ofrece quitarlas", async () => {
    const simulado = InstalarServidor();
    RenderizarPantalla();
    await completarConWarehouse();
    await pegar(T.principales, "nadie@empresa.com");
    await fichasDe(T.pasoPrincipales).findByText(S.estados.error);

    await userEvent.click(screen.getByRole("button", { name: T.previsualizar }));

    expect(await screen.findByText(T.fichasPorCorregir(1))).toBeInTheDocument();
    expect(cuerposEnviados(simulado, "api/previsualizaciones")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: T.quitarFichasInvalidas }));
    expect(fichasDe(T.pasoPrincipales).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByText(T.fichasPorCorregir(1))).not.toBeInTheDocument();
  });

  it("espera a que termine la validación antes de previsualizar", async () => {
    const resolucion = Pendiente();
    const simulado = InstalarServidor({
      "api/resoluciones/principales": () => resolucion.promesa,
      "api/previsualizaciones": () => [200, { id_previsualizacion: "p1", filas: [], totales: { ejecutables: 0, bloqueados: 0 } }],
    });
    RenderizarPantalla();
    await completarConWarehouse();
    await pegar(T.principales, "beto@empresa.com");

    await userEvent.click(screen.getByRole("button", { name: T.previsualizar }));

    expect(await screen.findByText(T.esperandoValidacion)).toBeInTheDocument();
    expect(cuerposEnviados(simulado, "api/previsualizaciones")).toHaveLength(0);
    await act(async () => resolucion.resolver(ResolverNombres(JSON.stringify({ nombres: ["beto@empresa.com"] }))));
    await waitFor(() => expect(cuerposEnviados(simulado, "api/previsualizaciones")).toHaveLength(1));
    expect(cuerposEnviados(simulado, "api/previsualizaciones")[0].seleccion.principales).toHaveLength(2);
  });

  it("avisa del exceso de ítems con el límite y la cantidad, y no previsualiza", async () => {
    const simulado = InstalarServidor({ "api/reglas-seleccion": () => [200, { ...REGLAS_SELECCION, limite_items_por_lote: 1 }] });
    RenderizarPantalla();
    await completarConWarehouse(["ana@empresa.com", "beto@empresa.com"]);

    expect(await screen.findByText(T.excesoItems(1, 2))).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: T.previsualizar }));
    expect(cuerposEnviados(simulado, "api/previsualizaciones")).toHaveLength(0);
  });

  it("el máximo de fichas visibles llega desde las reglas servidas a principals y objetos", async () => {
    // jsdom no calcula diseño: cada ficha ocupa su propia fila de 40 px.
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      const indice = this.tagName === "LI" && this.parentElement ? Array.from(this.parentElement.children).indexOf(this) : -1;
      const top = Math.max(indice, 0) * 40;
      return { x: 0, y: top, top, left: 0, right: 0, bottom: indice < 0 ? 0 : top + 32, width: 0, height: 32, toJSON: () => ({}) } as DOMRect;
    });
    InstalarServidor({ "api/reglas-seleccion": () => [200, { ...REGLAS_SELECCION, fichas_visibles_sin_desplazamiento: 1 }] });
    RenderizarPantalla();

    await elegirEnLista(T.principales, "ana@empresa.com");
    const areaPrincipales = within(screen.getByRole("group", { name: T.pasoPrincipales })).getByRole("list", { name: TEXTOS.seleccion.elegidos });
    expect(areaPrincipales).not.toHaveAttribute("data-desplazable");

    await elegirEnLista(T.principales, ETIQUETA_SP);
    await waitFor(() => expect(areaPrincipales).toHaveAttribute("data-desplazable", "true"));
    expect(areaPrincipales.style.maxHeight).toBe("32px");

    await elegirGrupo("tablas_vistas");
    await pegar(T.objetos, "ventas.core.clientes");
    const areaObjetos = () => fichasDe(T.pasoObjetos).getAllByRole("listitem")[0]!.parentElement!;
    await waitFor(() => expect(fichasDe(T.pasoObjetos).getAllByText(S.estados.valida)).toHaveLength(1));
    expect(areaObjetos()).not.toHaveAttribute("data-desplazable");
    await pegar(T.objetos, "ventas.core.pedidos");
    await waitFor(() => expect(areaObjetos()).toHaveAttribute("data-desplazable", "true"));
    expect(areaObjetos().style.maxHeight).toBe("32px");
    vi.restoreAllMocks();
  });
});
