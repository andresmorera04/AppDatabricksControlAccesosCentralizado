/**
 * Selector inteligente de principals y objetos (change
 * fronted-mejorado-seleccion, tareas 6.2 a 6.5; design.md D7; spec
 * `smart-selector`).
 *
 * Reúne en un solo control las tres formas de elegir:
 *
 * - una lista desplegable (Radix Popover) con casillas, «Marcar visibles»,
 *   «Limpiar», búsqueda en el navegador y, cuando el listado viene recortado,
 *   búsqueda en el servidor con una espera breve tras la última pulsación;
 * - un campo para escribir un nombre (Intro) o pegar varios (atajo de teclado
 *   o menú contextual: ambos producen el evento `paste`), separados con las
 *   reglas que sirve el API;
 * - fichas con su estado (validando, válida, con error, ambigua, no
 *   verificable), distinguible por icono y texto además del color, con
 *   corrección en línea, elección de candidato, reintento, recuento y
 *   «Quitar inválidos». Los nombres de un mismo pegado se validan en una sola
 *   consulta, sin bloquear la pantalla, y el resultado se anuncia.
 *
 * Es un componente controlado: las fichas viven en el estado de la pantalla y
 * se actualizan con funciones, de modo que una validación que termina tarde
 * no pisa cambios hechos mientras tanto.
 */
import * as Popover from "@radix-ui/react-popover";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ClipboardEvent,
  type FocusEvent,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import {
  IconoActualizar,
  IconoAmbiguo,
  IconoCerrar,
  IconoEditar,
  IconoError,
  IconoNoVerificable,
  IconoValidando,
  IconoValido,
} from "../componentes/Iconos";
import { NombrePartible } from "../componentes/NombrePartible";
import { SEPARADORES } from "../componentes/nombresPartibles";
import { TEXTOS } from "../textos/es";
import {
  agregarNombres,
  alternarElemento,
  aplicarFalloDeValidacion,
  aplicarResultados,
  claveElemento,
  editarFicha,
  elegirCandidato,
  quitarConError,
  quitarFicha,
  recuento,
  reintentarFicha,
  type ElementoSeleccionable,
  type EstadoFicha,
  type Ficha,
  type ModoSelector,
  type ResultadoResolucionApi,
} from "./fichas";
import { separarNombres, type ReglasSeparacion } from "./separador";
import estilos from "./SelectorInteligente.module.css";

const T = TEXTOS.selector;

export type ActualizadorFichas = (anteriores: Ficha[]) => Ficha[];

export interface PropiedadesSelectorInteligente {
  etiqueta: string;
  opciones: readonly ElementoSeleccionable[];
  fichas: readonly Ficha[];
  onCambiarFichas: (actualizar: ActualizadorFichas) => void;
  textoVacio: string;
  /** Reglas de separación del API; sin ellas no se admite texto. */
  reglas?: ReglasSeparacion | undefined;
  /** Validación en lote de los nombres escritos o pegados. */
  resolver?: ((nombres: string[]) => Promise<ResultadoResolucionApi[]>) | undefined;
  /** Búsqueda en el servidor para listados recortados. */
  buscarRemoto?:
    | ((texto: string, senal: AbortSignal) => Promise<{ opciones: ElementoSeleccionable[]; truncado: boolean }>)
    | undefined;
  truncado?: boolean;
  esperaBusqueda?: number | undefined;
  longitudMinimaBusqueda?: number | undefined;
  modo?: ModoSelector;
  cargando?: boolean;
  /** Deshabilita la lista; el campo de texto sigue disponible. */
  deshabilitado?: boolean;
  /** Deshabilita también el campo de texto. */
  sinEntrada?: boolean;
  onActualizar?: (() => void) | undefined;
  /** Texto adicional de un elemento (por ejemplo, la variante de una tabla). */
  detalleDe?: ((elemento: ElementoSeleccionable) => string | null) | undefined;
  /** Avisa de los nombres añadidos por texto (cambio automático de modo). */
  onNombresAgregados?: ((nombres: string[]) => void) | undefined;
  /**
   * Fichas que el área muestra completas antes de ofrecer su propia barra de
   * desplazamiento (design.md D13). Llega de las reglas servidas por el API;
   * sin valor, el área conserva su altura natural.
   */
  fichasVisibles?: number | undefined;
  /** Contenido adicional bajo la etiqueta (por ejemplo, avisos de la pantalla). */
  children?: ReactNode;
}

// A partir de estas cantidades se virtualizan las opciones y las fichas.
const UMBRAL_VIRTUALIZACION = 60;
const ALTO_FILA = 40;
const ALTO_FICHA = 48;
const FILAS_ADICIONALES = 8;
const ESPERA_BUSQUEDA_POR_DEFECTO = 300;
const LONGITUD_MINIMA_POR_DEFECTO = 2;

const ICONO_POR_ESTADO: Record<EstadoFicha, () => ReactNode> = {
  validando: IconoValidando,
  valida: IconoValido,
  error: IconoError,
  ambigua: IconoAmbiguo,
  no_verificable: IconoNoVerificable,
};

export function SelectorInteligente({
  etiqueta,
  opciones,
  fichas,
  onCambiarFichas,
  textoVacio,
  reglas,
  resolver,
  buscarRemoto,
  truncado = false,
  esperaBusqueda = ESPERA_BUSQUEDA_POR_DEFECTO,
  longitudMinimaBusqueda = LONGITUD_MINIMA_POR_DEFECTO,
  modo = "varios",
  cargando = false,
  deshabilitado = false,
  sinEntrada = false,
  onActualizar,
  detalleDe,
  onNombresAgregados,
  fichasVisibles,
  children,
}: PropiedadesSelectorInteligente) {
  const id = useId();
  const [busqueda, setBusqueda] = useState("");
  const [entrada, setEntrada] = useState("");
  const [aviso, setAviso] = useState<string | null>(null);
  const [anuncio, setAnuncio] = useState("");
  const [remotas, setRemotas] = useState<{ texto: string; opciones: ElementoSeleccionable[]; truncado: boolean } | null>(null);
  const [buscando, setBuscando] = useState(false);
  const [errorBusqueda, setErrorBusqueda] = useState(false);
  const [editando, setEditando] = useState<string | null>(null);

  const elegidas = useMemo(
    () => new Set(fichas.flatMap((ficha) => (ficha.estado === "valida" && ficha.elemento ? [claveElemento(ficha.elemento)] : []))),
    [fichas],
  );
  const textoBusqueda = busqueda.trim();
  const buscaEnServidor = truncado && Boolean(buscarRemoto) && textoBusqueda.length >= longitudMinimaBusqueda;

  const visibles = useMemo(() => {
    const texto = textoBusqueda.toLowerCase();
    // Coincide por la etiqueta o por el identificador (un objeto con nombre legible se busca por ambos).
    const coincide = (opcion: ElementoSeleccionable) =>
      opcion.etiqueta.toLowerCase().includes(texto) || opcion.identificador.toLowerCase().includes(texto);
    const locales = texto ? opciones.filter(coincide) : [...opciones];
    if (!remotas || remotas.texto !== textoBusqueda) return locales;
    const presentes = new Set(locales.map(claveElemento));
    return [...locales, ...remotas.opciones.filter((opcion) => !presentes.has(claveElemento(opcion)))];
  }, [opciones, textoBusqueda, remotas]);

  // Búsqueda en el servidor con espera tras la última pulsación (design.md D6).
  useEffect(() => {
    if (!buscaEnServidor || !buscarRemoto) return undefined;
    const control = new AbortController();
    const temporizador = setTimeout(() => {
      setBuscando(true);
      setErrorBusqueda(false);
      buscarRemoto(textoBusqueda, control.signal)
        .then((resultado) => setRemotas({ texto: textoBusqueda, ...resultado }))
        .catch(() => {
          if (!control.signal.aborted) setErrorBusqueda(true);
        })
        .finally(() => {
          if (!control.signal.aborted) setBuscando(false);
        });
    }, esperaBusqueda);
    return () => {
      clearTimeout(temporizador);
      control.abort();
    };
  }, [buscaEnServidor, buscarRemoto, textoBusqueda, esperaBusqueda]);

  const validar = (nuevas: Ficha[]) => {
    if (!nuevas.length || !resolver) return;
    resolver(nuevas.map((ficha) => ficha.texto))
      .then((resultados) => {
        onCambiarFichas((anteriores) => aplicarResultados(anteriores, nuevas, resultados));
        const validos = resultados.filter((resultado) => resultado.estado === "valido").length;
        setAnuncio(T.anuncioValidacion(validos, resultados.length - validos));
      })
      .catch(() => onCambiarFichas((anteriores) => aplicarFalloDeValidacion(anteriores, nuevas, T.errorValidacion)));
  };

  /** Convierte un texto en fichas; devuelve false si se rechazó. */
  const agregarTexto = (texto: string): boolean => {
    if (!reglas) return false;
    const separacion = separarNombres(texto, reglas);
    if (separacion.excedeMaximo) {
      setAviso(T.excedeMaximo(reglas.maximo_nombres_por_pegado, separacion.cantidad));
      return false;
    }
    if (!separacion.nombres.length) return true;
    const { nuevas, soloUno } = agregarNombres(fichas, separacion.nombres, modo);
    if (soloUno) {
      setAviso(T.soloUno);
      return false;
    }
    setAviso(null);
    if (nuevas.length) {
      onCambiarFichas((anteriores) => (modo === "uno" ? nuevas : [...anteriores, ...nuevas]));
      validar(nuevas);
    }
    onNombresAgregados?.(separacion.nombres);
    return true;
  };

  const alPegar = (evento: ClipboardEvent<HTMLInputElement>) => {
    evento.preventDefault();
    agregarTexto(evento.clipboardData.getData("text"));
  };

  const alPulsarEnEntrada = (evento: KeyboardEvent<HTMLInputElement>) => {
    if (evento.key !== "Enter") return;
    evento.preventDefault();
    if (agregarTexto(entrada)) setEntrada("");
  };

  const alternar = (elemento: ElementoSeleccionable) => onCambiarFichas((anteriores) => alternarElemento(anteriores, elemento, modo));

  const marcarVisibles = () =>
    onCambiarFichas((anteriores) => {
      const presentes = new Set(anteriores.flatMap((ficha) => (ficha.elemento ? [claveElemento(ficha.elemento)] : [])));
      return visibles.reduce(
        (acumuladas, opcion) => (presentes.has(claveElemento(opcion)) ? acumuladas : alternarElemento(acumuladas, opcion, modo)),
        anteriores,
      );
    });

  const editar = (idFicha: string, texto: string) => {
    setEditando(null);
    const { ficha } = editarFicha(fichas, idFicha, texto);
    if (!ficha) return;
    onCambiarFichas((anteriores) => editarFicha(anteriores, idFicha, texto).fichas);
    validar([ficha]);
  };

  const reintentar = (idFicha: string) => {
    const { ficha } = reintentarFicha(fichas, idFicha);
    if (!ficha) return;
    onCambiarFichas((anteriores) => reintentarFicha(anteriores, idFicha).fichas);
    validar([ficha]);
  };

  const conteo = recuento(fichas);
  const sinOpciones = !cargando && opciones.length === 0;
  const resumen = conteo.validas ? TEXTOS.seleccion.cantidadElegida(conteo.validas) : TEXTOS.seleccion.ningunoElegido;
  const masResultados = Boolean(remotas && remotas.texto === textoBusqueda && remotas.truncado);

  return (
    <div className={estilos.campo}>
      <div className={estilos.cabecera}>
        <span id={`${id}-etiqueta`} className={estilos.etiqueta}>
          {etiqueta}
        </span>
        {onActualizar ? (
          <button
            type="button"
            className={estilos.icono}
            onClick={onActualizar}
            aria-label={`${TEXTOS.seleccion.actualizar} ${etiqueta}`}
            disabled={cargando}
          >
            <IconoActualizar />
          </button>
        ) : null}
      </div>
      {children}

      <Popover.Root onOpenChange={(abierto) => !abierto && setBusqueda("")}>
        <Popover.Trigger
          className={estilos.disparador}
          disabled={cargando || deshabilitado || (sinOpciones && !truncado)}
          aria-labelledby={`${id}-etiqueta ${id}-resumen`}
        >
          <span id={`${id}-resumen`}>{resumen}</span>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content className={estilos.panel} align="start" sideOffset={6}>
            <input
              type="search"
              className={estilos.buscador}
              value={busqueda}
              onChange={(evento) => setBusqueda(evento.target.value)}
              aria-label={TEXTOS.seleccion.buscar}
              placeholder={TEXTOS.seleccion.buscar}
              autoFocus
            />
            <div className={estilos.accionesLista}>
              <button type="button" className="boton-secundario" onClick={marcarVisibles} disabled={modo === "uno" || !visibles.length}>
                {T.marcarVisibles}
              </button>
              <button type="button" className="boton-secundario" onClick={() => onCambiarFichas(() => [])} disabled={!fichas.length}>
                {T.limpiar}
              </button>
            </div>
            {buscando ? (
              <p className={estilos.estado} aria-live="polite">
                {T.buscandoEnWorkspace}
              </p>
            ) : null}
            {errorBusqueda ? (
              <p className={estilos.estadoError} role="alert">
                {T.errorBusqueda}
              </p>
            ) : null}
            <ListaOpciones etiqueta={etiqueta} opciones={visibles} elegidas={elegidas} onAlternar={alternar} detalleDe={detalleDe} />
            {masResultados ? <p className={estilos.estado}>{T.masResultados}</p> : null}
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>

      {cargando ? (
        <p className={estilos.estado} aria-live="polite">
          {TEXTOS.seleccion.listando}
        </p>
      ) : sinOpciones ? (
        <p className={estilos.estado}>{textoVacio}</p>
      ) : null}
      {truncado ? <p className={estilos.estado}>{T.listadoTruncado}</p> : null}

      <input
        type="text"
        className={estilos.entrada}
        value={entrada}
        onChange={(evento) => setEntrada(evento.target.value)}
        onPaste={alPegar}
        onKeyDown={alPulsarEnEntrada}
        aria-label={T.escribirOPegar(etiqueta)}
        aria-describedby={`${id}-ayuda`}
        placeholder={T.escribirOPegar(etiqueta)}
        disabled={!reglas || sinEntrada}
      />
      <p id={`${id}-ayuda`} className={estilos.ayuda}>
        {T.ayudaEntrada}
      </p>

      {aviso ? (
        <p role="alert" className={estilos.estadoError}>
          {aviso}
        </p>
      ) : null}

      {fichas.length ? (
        <div className={estilos.recuento}>
          <span>{T.recuentoValidos(conteo.validas)}</span>
          <span>{T.recuentoConError(conteo.conError)}</span>
          {conteo.conError ? (
            <button type="button" className="boton-secundario" onClick={() => onCambiarFichas(quitarConError)}>
              {T.quitarInvalidos}
            </button>
          ) : null}
        </div>
      ) : null}

      {fichas.length ? (
        <ListaFichas
          fichas={fichas}
          fichasVisibles={fichasVisibles}
          editando={editando}
          detalleDe={detalleDe}
          onQuitar={(idFicha) => onCambiarFichas((anteriores) => quitarFicha(anteriores, idFicha))}
          onEditar={setEditando}
          onGuardarEdicion={editar}
          onCancelarEdicion={() => setEditando(null)}
          onReintentar={reintentar}
          onElegir={(idFicha, candidato) => onCambiarFichas((anteriores) => elegirCandidato(anteriores, idFicha, candidato))}
        />
      ) : null}

      <p className={estilos.soloLectores} aria-live="polite">
        {anuncio}
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------------
 * Opciones de la lista.
 * --------------------------------------------------------------------- */

interface PropiedadesListaOpciones {
  etiqueta: string;
  opciones: readonly ElementoSeleccionable[];
  elegidas: ReadonlySet<string>;
  onAlternar: (elemento: ElementoSeleccionable) => void;
  detalleDe?: ((elemento: ElementoSeleccionable) => string | null) | undefined;
}

function Opcion({
  opcion,
  elegida,
  onAlternar,
  detalle,
}: {
  opcion: ElementoSeleccionable;
  elegida: boolean;
  onAlternar: (elemento: ElementoSeleccionable) => void;
  detalle: string | null;
}) {
  const idDetalle = useId();
  // El nombre accesible es la etiqueta; el tipo o la variante, su descripción.
  return (
    <label className={estilos.opcion}>
      <input
        type="checkbox"
        checked={elegida}
        onChange={() => onAlternar(opcion)}
        aria-label={opcion.etiqueta}
        aria-describedby={detalle ? idDetalle : undefined}
      />
      <span>{opcion.etiqueta}</span>
      {detalle ? (
        <span id={idDetalle} className={estilos.detalle}>
          {detalle}
        </span>
      ) : null}
    </label>
  );
}

function ListaOpciones({ etiqueta, opciones, elegidas, onAlternar, detalleDe }: PropiedadesListaOpciones) {
  if (!opciones.length) {
    return <p className={estilos.estado}>{TEXTOS.seleccion.sinCoincidencias}</p>;
  }
  const fila = (opcion: ElementoSeleccionable) => (
    <Opcion
      key={claveElemento(opcion)}
      opcion={opcion}
      elegida={elegidas.has(claveElemento(opcion))}
      onAlternar={onAlternar}
      detalle={detalleDe ? detalleDe(opcion) : null}
    />
  );
  if (opciones.length < UMBRAL_VIRTUALIZACION) {
    return (
      <div role="group" aria-label={etiqueta} className={estilos.lista}>
        {opciones.map(fila)}
      </div>
    );
  }
  return <OpcionesVirtuales etiqueta={etiqueta} opciones={opciones} fila={fila} />;
}

function OpcionesVirtuales({
  etiqueta,
  opciones,
  fila,
}: {
  etiqueta: string;
  opciones: readonly ElementoSeleccionable[];
  fila: (opcion: ElementoSeleccionable) => ReactNode;
}) {
  const contenedor = useRef<HTMLDivElement>(null);
  // eslint-disable-next-line react-hooks/incompatible-library -- el virtualizador devuelve funciones no memoizables; es el uso documentado.
  const virtualizador = useVirtualizer({
    count: opciones.length,
    getScrollElement: () => contenedor.current,
    estimateSize: () => ALTO_FILA,
    overscan: FILAS_ADICIONALES,
  });
  return (
    <div ref={contenedor} role="group" aria-label={etiqueta} className={estilos.lista}>
      <div className={estilos.espacioVirtual} style={{ height: virtualizador.getTotalSize() }}>
        {virtualizador.getVirtualItems().map((elemento) => {
          const opcion = opciones[elemento.index];
          if (!opcion) return null;
          return (
            <div key={claveElemento(opcion)} className={estilos.filaVirtual} style={{ transform: `translateY(${elemento.start}px)` }}>
              {fila(opcion)}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------------
 * Fichas.
 * --------------------------------------------------------------------- */

interface PropiedadesFichas {
  fichas: readonly Ficha[];
  fichasVisibles?: number | undefined;
  editando: string | null;
  detalleDe?: ((elemento: ElementoSeleccionable) => string | null) | undefined;
  onQuitar: (id: string) => void;
  onEditar: (id: string) => void;
  onGuardarEdicion: (id: string, texto: string) => void;
  onCancelarEdicion: () => void;
  onReintentar: (id: string) => void;
  onElegir: (id: string, candidato: ElementoSeleccionable) => void;
}

/** Indica si el área supera el máximo de fichas visibles y debe desplazarse. */
function esDesplazable(cantidad: number, fichasVisibles: number | undefined): boolean {
  return fichasVisibles !== undefined && cantidad > fichasVisibles;
}

function ListaFichas(propiedades: PropiedadesFichas) {
  const { fichas } = propiedades;
  if (fichas.length < UMBRAL_VIRTUALIZACION) return <FichasEnFilas {...propiedades} />;
  return <FichasVirtuales {...propiedades} />;
}

/**
 * Fichas repartidas en filas (`flex-wrap`). Por encima del máximo visible, el
 * área limita su altura al borde inferior de la última ficha visible y se
 * desplaza por sí sola (design.md D13). Como las fichas tienen anchos
 * distintos, la altura se mide en el navegador y se vuelve a medir cuando
 * cambia el ancho del área. La altura se escribe directamente en el elemento
 * para no provocar un segundo renderizado.
 */
function FichasEnFilas(propiedades: PropiedadesFichas) {
  const { fichas, fichasVisibles } = propiedades;
  const contenedor = useRef<HTMLUListElement>(null);
  const desplazable = esDesplazable(fichas.length, fichasVisibles);

  useLayoutEffect(() => {
    const area = contenedor.current;
    if (!area) return undefined;
    if (!desplazable || fichasVisibles === undefined) {
      area.style.maxHeight = "";
      return undefined;
    }
    const medir = () => {
      const ultimaVisible = area.children[fichasVisibles - 1];
      if (!(ultimaVisible instanceof HTMLElement)) return;
      const rellenoInferior = Number.parseFloat(getComputedStyle(area).paddingBottom) || 0;
      const alto = ultimaVisible.getBoundingClientRect().bottom - area.getBoundingClientRect().top + area.scrollTop + rellenoInferior;
      // Sin diseño calculado (alto nulo) no se limita para no ocultar fichas.
      area.style.maxHeight = alto > 0 ? `${alto}px` : "";
    };
    medir();
    if (typeof ResizeObserver === "undefined") return undefined;
    const observador = new ResizeObserver(medir);
    observador.observe(area);
    return () => observador.disconnect();
  }, [desplazable, fichasVisibles, fichas]);

  return (
    <ul
      ref={contenedor}
      className={`${estilos.fichas}${desplazable ? ` ${estilos.fichasDesplazables}` : ""}`}
      aria-label={TEXTOS.seleccion.elegidos}
      data-desplazable={desplazable ? "true" : undefined}
    >
      {fichas.map((ficha) => (
        <FichaSeleccion key={ficha.id} ficha={ficha} {...propiedades} />
      ))}
    </ul>
  );
}

function FichasVirtuales(propiedades: PropiedadesFichas) {
  const { fichas, fichasVisibles } = propiedades;
  const contenedor = useRef<HTMLUListElement>(null);
  // eslint-disable-next-line react-hooks/incompatible-library -- el virtualizador devuelve funciones no memoizables; es el uso documentado.
  const virtualizador = useVirtualizer({
    count: fichas.length,
    getScrollElement: () => contenedor.current,
    estimateSize: () => ALTO_FICHA,
    overscan: FILAS_ADICIONALES,
  });
  const desplazable = esDesplazable(fichas.length, fichasVisibles);
  // Una ficha por fila: el máximo visible equivale a esa cantidad de filas,
  // de modo que el área no cambia de tamaño al cruzar el umbral.
  const altoMaximo = fichasVisibles === undefined ? undefined : { maxHeight: `${fichasVisibles * ALTO_FICHA}px` };
  return (
    <ul
      ref={contenedor}
      className={`${estilos.fichas} ${estilos.fichasVirtuales}`}
      aria-label={TEXTOS.seleccion.elegidos}
      data-desplazable={desplazable ? "true" : undefined}
      style={altoMaximo}
    >
      <div className={estilos.espacioVirtual} style={{ height: virtualizador.getTotalSize() }}>
        {virtualizador.getVirtualItems().map((elemento) => {
          const ficha = fichas[elemento.index];
          if (!ficha) return null;
          return (
            <FichaSeleccion
              key={ficha.id}
              ficha={ficha}
              {...propiedades}
              estilo={{ transform: `translateY(${elemento.start}px)` }}
            />
          );
        })}
      </div>
    </ul>
  );
}

function FichaSeleccion({
  ficha,
  editando,
  detalleDe,
  onQuitar,
  onEditar,
  onGuardarEdicion,
  onCancelarEdicion,
  onReintentar,
  onElegir,
  estilo,
}: PropiedadesFichas & { ficha: Ficha; estilo?: { transform: string } }) {
  const Icono = ICONO_POR_ESTADO[ficha.estado];
  const texto = ficha.elemento?.etiqueta ?? ficha.texto;
  const detalle = ficha.elemento && detalleDe ? detalleDe(ficha.elemento) : null;

  const alPulsar = (evento: KeyboardEvent<HTMLLIElement>) => {
    if (evento.target !== evento.currentTarget) return;
    if (evento.key === "Delete" || evento.key === "Backspace") {
      evento.preventDefault();
      onQuitar(ficha.id);
    }
  };

  // Una ficha enfocada con el teclado queda visible dentro del área desplazable.
  const alEnfocar = (evento: FocusEvent<HTMLLIElement>) => {
    if (evento.target !== evento.currentTarget) return;
    // jsdom no implementa `scrollIntoView`; en el navegador siempre existe.
    if (typeof evento.currentTarget.scrollIntoView === "function") evento.currentTarget.scrollIntoView({ block: "nearest" });
  };

  const alPulsarEnEdicion = (evento: KeyboardEvent<HTMLInputElement>) => {
    if (evento.key === "Enter") {
      evento.preventDefault();
      onGuardarEdicion(ficha.id, evento.currentTarget.value);
    } else if (evento.key === "Escape") {
      evento.preventDefault();
      onCancelarEdicion();
    }
  };

  return (
    <li
      tabIndex={0}
      className={`${estilos.ficha} ${estilos[ficha.estado]}${estilo ? ` ${estilos.fichaVirtual}` : ""}`}
      onKeyDown={alPulsar}
      onFocus={alEnfocar}
      style={estilo}
    >
      {/* Texto a la izquierda (puede ocupar varias líneas); la × fija a la derecha. */}
      <span className={estilos.contenidoFicha}>
        <span className={estilos.iconoEstado}>
          <Icono />
        </span>
        <span className={estilos.textoEstado}>{T.estados[ficha.estado]}</span>
        {editando === ficha.id ? (
          <input
            type="text"
            className={estilos.edicion}
            defaultValue={ficha.texto}
            aria-label={T.editarNombre(ficha.texto)}
            onKeyDown={alPulsarEnEdicion}
            autoFocus
          />
        ) : (
          <span className={estilos.textoFicha}>
            <NombrePartible texto={texto} separadores={SEPARADORES.ficha} />
          </span>
        )}
        {detalle ? <span className={estilos.detalle}>{detalle}</span> : null}
        {ficha.motivo && ficha.estado !== "valida" ? (
          <span className={estilos.motivo}>
            <NombrePartible texto={ficha.motivo} separadores={SEPARADORES.ficha} />
          </span>
        ) : null}
        {ficha.estado === "error" && editando !== ficha.id ? (
          <button type="button" className={estilos.icono} onClick={() => onEditar(ficha.id)} aria-label={T.editarNombre(ficha.texto)}>
            <IconoEditar />
          </button>
        ) : null}
        {ficha.estado === "no_verificable" ? (
          <button type="button" className="boton-secundario" onClick={() => onReintentar(ficha.id)} aria-label={T.reintentarNombre(ficha.texto)}>
            {T.reintentar}
          </button>
        ) : null}
        {ficha.estado === "ambigua"
          ? ficha.candidatos.map((candidato) => (
              <button
                key={claveElemento(candidato)}
                type="button"
                className="boton-secundario"
                onClick={() => onElegir(ficha.id, candidato)}
                aria-label={T.elegirCandidato(candidato.etiqueta)}
              >
                {candidato.etiqueta}
              </button>
            ))
          : null}
      </span>
      <button type="button" className={estilos.icono} onClick={() => onQuitar(ficha.id)} aria-label={`${TEXTOS.seleccion.quitar} ${texto}`}>
        <IconoCerrar />
      </button>
    </li>
  );
}
