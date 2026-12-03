/**
 * Pruebas del selector inteligente (change fronted-mejorado-seleccion, tareas
 * 6.2 a 6.5; spec `smart-selector`).
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, onTestFinished, vi } from "vitest";
import { TEXTOS } from "../textos/es";
import type { ElementoSeleccionable, Ficha, ResultadoResolucionApi } from "./fichas";
import { SelectorInteligente, type PropiedadesSelectorInteligente } from "./SelectorInteligente";

const T = TEXTOS.selector;
const REGLAS = { separadores_de_elementos: [",", ";", "|", "\n", "\t"], maximo_nombres_por_pegado: 5 };

const OPCIONES: ElementoSeleccionable[] = [
  { tipo: "tabla_delta", identificador: "ventas.core.clientes", etiqueta: "ventas.core.clientes" },
  { tipo: "tabla_delta", identificador: "ventas.core.pedidos", etiqueta: "ventas.core.pedidos" },
  { tipo: "vista_sql", identificador: "ventas.core.resumen", etiqueta: "ventas.core.resumen" },
  { tipo: "tabla_delta", identificador: "ventas.core.facturas", etiqueta: "ventas.core.facturas" },
];

const EXISTENTES = new Set(OPCIONES.map((opcion) => opcion.identificador));

function ResolverPorDefecto(nombres: string[]): Promise<ResultadoResolucionApi[]> {
  return Promise.resolve(
    nombres.map((nombre) => {
      const identificador = nombre.toLowerCase();
      if (nombre === "inestable.core.t") {
        return { nombre, estado: "no_verificable", elemento: null, etiqueta: null, candidatos: [], motivo: "Error del workspace" };
      }
      if (nombre === "Robot ETL") {
        return {
          nombre,
          estado: "ambiguo",
          elemento: null,
          etiqueta: null,
          candidatos: [
            { tipo: "service_principal", identificador: "a-1", etiqueta: "a-1 (Robot ETL)" },
            { tipo: "service_principal", identificador: "b-2", etiqueta: "b-2 (Robot ETL)" },
          ],
          motivo: "Elija uno",
        };
      }
      return EXISTENTES.has(identificador)
        ? { nombre, estado: "valido", elemento: { tipo: "tabla_delta", identificador }, etiqueta: identificador, candidatos: [], motivo: null }
        : { nombre, estado: "inexistente", elemento: null, etiqueta: null, candidatos: [], motivo: "No existe una tabla o vista" };
    }) as ResultadoResolucionApi[],
  );
}

function Controlado(propiedades: Partial<PropiedadesSelectorInteligente> & { iniciales?: Ficha[] }) {
  const { iniciales = [], ...resto } = propiedades;
  const [fichas, setFichas] = useState<Ficha[]>(iniciales);
  return (
    <SelectorInteligente
      etiqueta="Objetos"
      opciones={OPCIONES}
      fichas={fichas}
      onCambiarFichas={(actualizar) => setFichas((anteriores) => actualizar(anteriores))}
      reglas={REGLAS}
      resolver={ResolverPorDefecto}
      textoVacio="No hay objetos"
      esperaBusqueda={0}
      longitudMinimaBusqueda={2}
      {...resto}
    />
  );
}

function Fichas() {
  return within(screen.getByRole("list", { name: TEXTOS.seleccion.elegidos }));
}

async function Pegar(texto: string) {
  const entrada = screen.getByRole("textbox", { name: T.escribirOPegar("Objetos") });
  await act(async () => {
    fireEvent.paste(entrada, { clipboardData: { getData: () => texto } });
  });
}

async function AbrirLista() {
  await userEvent.click(screen.getByRole("button", { name: /Objetos/ }));
}

describe("6.2 lista con casillas y búsqueda", () => {
  it("marca tres casillas sin cerrar la lista y las muestra como fichas", async () => {
    render(<Controlado />);
    await AbrirLista();
    for (const nombre of ["ventas.core.clientes", "ventas.core.pedidos", "ventas.core.resumen"]) {
      await userEvent.click(screen.getByRole("checkbox", { name: nombre }));
    }
    expect(screen.getByRole("group", { name: "Objetos" })).toBeInTheDocument();
    expect(Fichas().getAllByRole("listitem")).toHaveLength(3);
  });

  it("desmarcar quita la ficha", async () => {
    render(<Controlado />);
    await AbrirLista();
    await userEvent.click(screen.getByRole("checkbox", { name: "ventas.core.clientes" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "ventas.core.clientes" }));
    expect(screen.queryByRole("list", { name: TEXTOS.seleccion.elegidos })).not.toBeInTheDocument();
  });

  it("marca exactamente las opciones visibles tras filtrar y limpia la selección", async () => {
    render(<Controlado />);
    await AbrirLista();
    await userEvent.type(screen.getByRole("searchbox", { name: TEXTOS.seleccion.buscar }), "PED");
    await userEvent.click(screen.getByRole("button", { name: T.marcarVisibles }));
    expect(Fichas().getAllByRole("listitem")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: T.limpiar }));
    expect(screen.queryByRole("list", { name: TEXTOS.seleccion.elegidos })).not.toBeInTheDocument();
  });

  it("sin coincidencias lo indica sin opción ficticia", async () => {
    render(<Controlado />);
    await AbrirLista();
    await userEvent.type(screen.getByRole("searchbox", { name: TEXTOS.seleccion.buscar }), "zzz");
    expect(screen.getByText(TEXTOS.seleccion.sinCoincidencias)).toBeInTheDocument();
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
  });

  it("con el listado truncado busca en el servidor y ofrece lo encontrado", async () => {
    const buscarRemoto = vi.fn(async () => ({
      opciones: [{ tipo: "tabla_delta", identificador: "ventas.core.oculta", etiqueta: "ventas.core.oculta" }],
      truncado: true,
    }));
    render(<Controlado truncado buscarRemoto={buscarRemoto} />);
    expect(screen.getByText(T.listadoTruncado)).toBeInTheDocument();
    await AbrirLista();
    await userEvent.type(screen.getByRole("searchbox", { name: TEXTOS.seleccion.buscar }), "oculta");
    await userEvent.click(await screen.findByRole("checkbox", { name: "ventas.core.oculta" }));
    expect(buscarRemoto).toHaveBeenCalledWith("oculta", expect.anything());
    expect(screen.getByText(T.masResultados)).toBeInTheDocument();
    expect(Fichas().getByText("ventas.core.oculta")).toBeInTheDocument();
  });

  it("sin recorte filtra en el navegador sin consultar al servidor", async () => {
    const buscarRemoto = vi.fn();
    render(<Controlado buscarRemoto={buscarRemoto} />);
    await AbrirLista();
    await userEvent.type(screen.getByRole("searchbox", { name: TEXTOS.seleccion.buscar }), "pedidos");
    expect(buscarRemoto).not.toHaveBeenCalled();
  });
});

describe("6.3 entrada por texto, pegado y fichas con estado", () => {
  it("pegar cuatro nombres crea cuatro fichas validando y las valida en una sola consulta", async () => {
    let terminar: (valor: ResultadoResolucionApi[]) => void = () => undefined;
    const resolver = vi.fn((nombres: string[]) => {
      const pendiente = new Promise<ResultadoResolucionApi[]>((funcion) => {
        terminar = funcion;
      });
      return pendiente.then(() => ResolverPorDefecto(nombres));
    });
    render(<Controlado resolver={resolver} />);
    await Pegar("ventas.core.clientes, ventas.core.pedidos; ventas.core.nada | ventas.core.facturas");
    expect(Fichas().getAllByText(T.estados.validando)).toHaveLength(4);
    expect(resolver).toHaveBeenCalledTimes(1);
    await act(async () => terminar([]));
    await waitFor(() => expect(Fichas().getAllByText(T.estados.valida)).toHaveLength(3));
    expect(Fichas().getByText(T.estados.error)).toBeInTheDocument();
    expect(Fichas().getByText(/No existe/)).toBeInTheDocument();
  });

  it("escribir un nombre y confirmarlo con Intro crea su ficha", async () => {
    render(<Controlado />);
    const entrada = screen.getByRole("textbox", { name: T.escribirOPegar("Objetos") });
    await userEvent.type(entrada, "ventas.core.clientes{Enter}");
    await waitFor(() => expect(Fichas().getByText(T.estados.valida)).toBeInTheDocument());
    expect(entrada).toHaveValue("");
  });

  it("los repetidos con distinta escritura dan una sola ficha y no se duplica lo ya elegido", async () => {
    render(<Controlado />);
    await Pegar("ventas.core.clientes, VENTAS.CORE.CLIENTES");
    await waitFor(() => expect(Fichas().getAllByRole("listitem")).toHaveLength(1));
    await Pegar("Ventas.Core.Clientes");
    await waitFor(() => expect(Fichas().getAllByRole("listitem")).toHaveLength(1));
  });

  it("el estado se distingue por icono y texto, y la no verificable no dice «no existe»", async () => {
    render(<Controlado />);
    await Pegar("inestable.core.t");
    const ficha = await Fichas().findByText(T.estados.no_verificable);
    expect(ficha.closest("li")?.querySelector("svg")).not.toBeNull();
    expect(screen.queryByText(/No existe/)).not.toBeInTheDocument();
  });

  it("un pegado por encima del máximo no añade nada e indica máximo y cantidad", async () => {
    render(<Controlado />);
    await Pegar("a.b.c1, a.b.c2, a.b.c3, a.b.c4, a.b.c5, a.b.c6, a.b.c7");
    expect(screen.getByRole("alert")).toHaveTextContent(T.excedeMaximo(5, 7));
    expect(screen.queryByRole("list", { name: TEXTOS.seleccion.elegidos })).not.toBeInTheDocument();
  });

  it("un fallo de comunicación deja las fichas como no verificables", async () => {
    render(<Controlado resolver={() => Promise.reject(new Error("sin red"))} />);
    await Pegar("ventas.core.clientes");
    expect(await Fichas().findByText(T.estados.no_verificable)).toBeInTheDocument();
  });
});

describe("6.4 corrección y limpieza", () => {
  it("corregir una ficha con error la valida de nuevo", async () => {
    render(<Controlado />);
    await Pegar("ventas.core.clientez");
    await userEvent.click(await screen.findByRole("button", { name: T.editarNombre("ventas.core.clientez") }));
    const edicion = screen.getByRole("textbox", { name: T.editarNombre("ventas.core.clientez") });
    await userEvent.clear(edicion);
    await userEvent.type(edicion, "ventas.core.clientes{Enter}");
    await waitFor(() => expect(Fichas().getByText(T.estados.valida)).toBeInTheDocument());
  });

  it("muestra el recuento y quita de una vez las fichas con error", async () => {
    render(<Controlado />);
    await Pegar("ventas.core.clientes, ventas.core.nada");
    expect(await screen.findByText(T.recuentoValidos(1))).toBeInTheDocument();
    expect(screen.getByText(T.recuentoConError(1))).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: T.quitarInvalidos }));
    expect(Fichas().getAllByRole("listitem")).toHaveLength(1);
  });

  it("en una ficha ambigua se elige el candidato", async () => {
    render(<Controlado />);
    await Pegar("Robot ETL");
    await userEvent.click(await screen.findByRole("button", { name: T.elegirCandidato("b-2 (Robot ETL)") }));
    expect(Fichas().getByText("b-2 (Robot ETL)")).toBeInTheDocument();
    expect(Fichas().getByText(T.estados.valida)).toBeInTheDocument();
  });

  it("una ficha no verificable se reintenta", async () => {
    const resolver = vi
      .fn<(nombres: string[]) => Promise<ResultadoResolucionApi[]>>()
      .mockRejectedValueOnce(new Error("sin red"))
      .mockImplementation(ResolverPorDefecto);
    render(<Controlado resolver={resolver} />);
    await Pegar("ventas.core.clientes");
    await userEvent.click(await screen.findByRole("button", { name: T.reintentarNombre("ventas.core.clientes") }));
    await waitFor(() => expect(Fichas().getByText(T.estados.valida)).toBeInTheDocument());
    expect(resolver).toHaveBeenCalledTimes(2);
  });
});

describe("6.5 un solo elemento, teclado, anuncios y listas extensas", () => {
  it("en modo de un solo elemento elegir otro sustituye al anterior", async () => {
    render(<Controlado modo="uno" />);
    await AbrirLista();
    await userEvent.click(screen.getByRole("checkbox", { name: "ventas.core.clientes" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "ventas.core.pedidos" }));
    expect(Fichas().getAllByRole("listitem")).toHaveLength(1);
    expect(Fichas().getByText("ventas.core.pedidos")).toBeInTheDocument();
  });

  it("en modo de un solo elemento un pegado múltiple se rechaza", async () => {
    render(<Controlado modo="uno" />);
    await Pegar("a.b.c, d.e.f, g.h.i");
    expect(screen.getByRole("alert")).toHaveTextContent(T.soloUno);
    expect(screen.queryByRole("list", { name: TEXTOS.seleccion.elegidos })).not.toBeInTheDocument();
  });

  it("se elige una opción solo con el teclado", async () => {
    render(<Controlado />);
    screen.getByRole("button", { name: /Objetos/ }).focus();
    await userEvent.keyboard("{Enter}");
    const casilla = await screen.findByRole("checkbox", { name: "ventas.core.clientes" });
    casilla.focus();
    await userEvent.keyboard(" ");
    expect(Fichas().getByText("ventas.core.clientes")).toBeInTheDocument();
  });

  it("una ficha enfocada se quita con la tecla de borrado", async () => {
    render(<Controlado />);
    await Pegar("ventas.core.clientes");
    const ficha = (await Fichas().findByText("ventas.core.clientes")).closest("li")!;
    ficha.focus();
    await userEvent.keyboard("{Delete}");
    expect(screen.queryByRole("list", { name: TEXTOS.seleccion.elegidos })).not.toBeInTheDocument();
  });

  it("anuncia cuántas fichas son válidas y cuántas tienen error", async () => {
    render(<Controlado />);
    await Pegar("ventas.core.clientes, ventas.core.nada");
    expect(await screen.findByText(T.anuncioValidacion(1, 1))).toBeInTheDocument();
    expect(screen.getByText(T.anuncioValidacion(1, 1))).toHaveAttribute("aria-live", "polite");
  });

  it("virtualiza cientos de fichas", () => {
    const iniciales: Ficha[] = Array.from({ length: 300 }, (_, indice) => ({
      id: `f${indice}`,
      texto: `ventas.core.t${indice}`,
      estado: "valida",
      elemento: { tipo: "tabla_delta", identificador: `ventas.core.t${indice}`, etiqueta: `ventas.core.t${indice}` },
      motivo: null,
      candidatos: [],
    }));
    render(<Controlado iniciales={iniciales} />);
    expect(screen.getByText(T.recuentoValidos(300))).toBeInTheDocument();
    expect(Fichas().queryAllByRole("listitem").length).toBeLessThan(300);
  });
});

/** Fichas válidas de prueba con identificadores distintos. */
function FichasValidas(cantidad: number, conError = 0): Ficha[] {
  const validas: Ficha[] = Array.from({ length: cantidad }, (_, indice) => ({
    id: `v${indice}`,
    texto: `ventas.core.t${indice}`,
    estado: "valida",
    elemento: { tipo: "tabla_delta", identificador: `ventas.core.t${indice}`, etiqueta: `ventas.core.t${indice}` },
    motivo: null,
    candidatos: [],
  }));
  const erroneas: Ficha[] = Array.from({ length: conError }, (_, indice) => ({
    id: `e${indice}`,
    texto: `ventas.core.nada${indice}`,
    estado: "error",
    elemento: null,
    motivo: "No existe una tabla o vista",
    candidatos: [],
  }));
  return [...validas, ...erroneas];
}

// Geometría simulada (jsdom no calcula diseño): dos fichas por fila, filas de
// 40 px y fichas de 32 px de alto; la lista empieza en 0.
const FICHAS_POR_FILA = 2;
const ALTO_FILA = 40;
const ALTO_FICHA_SIMULADA = 32;

function SimularGeometria() {
  return vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    const vacio = { x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0, toJSON: () => ({}) };
    if (this.tagName !== "LI" || !this.parentElement) return vacio as DOMRect;
    const indice = Array.from(this.parentElement.children).indexOf(this);
    const top = Math.floor(indice / FICHAS_POR_FILA) * ALTO_FILA;
    return { ...vacio, top, y: top, bottom: top + ALTO_FICHA_SIMULADA, height: ALTO_FICHA_SIMULADA } as DOMRect;
  });
}

/** Borde inferior simulado de la ficha en la posición indicada (base 1). */
function BordeInferior(posicion: number) {
  return Math.floor((posicion - 1) / FICHAS_POR_FILA) * ALTO_FILA + ALTO_FICHA_SIMULADA;
}

function AreaDeFichas() {
  return screen.getByRole("list", { name: TEXTOS.seleccion.elegidos });
}

describe("6.12 área de fichas con desplazamiento propio", () => {
  afterEach(() => vi.restoreAllMocks());

  it("con el máximo de fichas o menos no fija altura ni se desplaza", () => {
    SimularGeometria();
    render(<Controlado iniciales={FichasValidas(10)} fichasVisibles={10} />);
    expect(AreaDeFichas()).not.toHaveAttribute("data-desplazable");
    expect(AreaDeFichas().style.maxHeight).toBe("");
  });

  it("por encima del máximo limita la altura a las primeras fichas y se desplaza", () => {
    SimularGeometria();
    render(<Controlado iniciales={FichasValidas(12)} fichasVisibles={10} />);
    expect(AreaDeFichas()).toHaveAttribute("data-desplazable", "true");
    expect(AreaDeFichas().style.maxHeight).toBe(`${BordeInferior(10)}px`);
  });

  it("el recuento y «Quitar inválidos» quedan fuera del área desplazable", () => {
    SimularGeometria();
    render(<Controlado iniciales={FichasValidas(11, 2)} fichasVisibles={10} />);
    const area = AreaDeFichas();
    const quitar = screen.getByRole("button", { name: T.quitarInvalidos });
    expect(area).toHaveAttribute("data-desplazable", "true");
    expect(area).not.toContainElement(quitar);
    expect(area).not.toContainElement(screen.getByText(T.recuentoConError(2)));
  });

  it("al enfocar una ficha oculta la desplaza hasta hacerla visible", () => {
    SimularGeometria();
    const desplazar = vi.fn();
    // jsdom no implementa `scrollIntoView`: se define solo para esta prueba.
    Element.prototype.scrollIntoView = desplazar;
    onTestFinished(() => {
      delete (Element.prototype as Partial<Element>).scrollIntoView;
    });
    render(<Controlado iniciales={FichasValidas(12)} fichasVisibles={10} />);
    const ultima = within(AreaDeFichas()).getAllByRole("listitem").at(-1)!;
    act(() => ultima.focus());
    expect(desplazar).toHaveBeenCalledWith({ block: "nearest" });
  });

  it("al volver al máximo o por debajo libera la altura", async () => {
    SimularGeometria();
    render(<Controlado iniciales={FichasValidas(11)} fichasVisibles={10} />);
    expect(AreaDeFichas()).toHaveAttribute("data-desplazable", "true");
    const ficha = within(AreaDeFichas()).getAllByRole("listitem")[0]!;
    ficha.focus();
    await userEvent.keyboard("{Delete}");
    expect(AreaDeFichas()).not.toHaveAttribute("data-desplazable");
    expect(AreaDeFichas().style.maxHeight).toBe("");
  });

  it("toma el máximo de la propiedad, que llega de las reglas servidas", () => {
    SimularGeometria();
    render(<Controlado iniciales={FichasValidas(6)} fichasVisibles={4} />);
    expect(AreaDeFichas().style.maxHeight).toBe(`${BordeInferior(4)}px`);
  });

  it("sin máximo conserva la altura natural", () => {
    SimularGeometria();
    render(<Controlado iniciales={FichasValidas(30)} />);
    expect(AreaDeFichas()).not.toHaveAttribute("data-desplazable");
  });

  it("con fichas virtualizadas el área tiene la altura del máximo de fichas", () => {
    render(<Controlado iniciales={FichasValidas(300)} fichasVisibles={10} />);
    expect(AreaDeFichas()).toHaveAttribute("data-desplazable", "true");
    expect(AreaDeFichas().style.maxHeight).not.toBe("");
  });
});
