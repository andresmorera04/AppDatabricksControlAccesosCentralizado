/**
 * Pantalla Revocar accesos (change fronted-mejorado-revocar, grupo 7;
 * design.md D8).
 *
 * - Dos filtros con el selector inteligente: un principal (modo «uno») y uno
 *   o varios objetos (modo «varios», sin elegir antes un tipo). La lista de
 *   objetos depende del principal: con él, los objetos sobre los que tiene
 *   privilegios directos; sin él, los registrados por la App que el llamante
 *   ve o administra. Los nombres escritos se validan con la resolución sin
 *   tipo, que puede dejar fichas ambiguas entre tipos.
 * - Solo las fichas válidas forman el criterio de búsqueda; el inventario se
 *   pide por plano (en paralelo) pero se presenta junto: mientras algún plano
 *   busca, solo se indica que busca, para no sugerir que faltan privilegios
 *   del plano que aún no llegó. Con principal, la lista de objetos sale de su
 *   inventario.
 * - Desmarcar una casilla es un cambio local: la fila queda «Pendiente de
 *   retirar» sin llamar al servidor. «Retirar N privilegios» clasifica el
 *   lote y abre un único mensaje; «Sí» revoca exactamente los ejecutables y
 *   cada fila refleja su resultado (revocada y no reactivable, restaurada con
 *   su motivo o ya no vigente), con los totales del lote. Cambiar la búsqueda o actualizarla con
 *   pendientes pide confirmación porque las descarta; ordenar o filtrar por
 *   texto no. Salir con pendientes lo avisa la navegación.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import {
  buscarPrincipales,
  resolverPrincipales,
  usePrincipalesMixtos,
  useReglasSeleccion,
} from "../datos/otorgamiento";
import { ErrorApi } from "../datos/clienteApi";
import {
  clasificarRevocacion,
  confirmarRevocacion,
  resolverObjetosSinTipo,
  useInventarioPorPlano,
  useObjetosCandidatos,
  useReglasRevocacion,
} from "../datos/revocacion";
import { useNavegacion } from "../navegacion/contexto";
import type { ElementoSeleccionable, Ficha } from "../seleccion/fichas";
import { SelectorInteligente, type ActualizadorFichas } from "../seleccion/SelectorInteligente";
import { TEXTOS } from "../textos/es";
import {
  claveItem,
  criterioDeFichas,
  hayCriterio,
  huellaCriterio,
  itemDe,
  textoObjeto,
  type EstadoFila,
  type FilaGrid,
} from "./estado";
import { DialogoConfirmacion } from "./DialogoConfirmacion";
import { DialogoDescarte } from "./DialogoDescarte";
import { GridPrivilegios } from "./GridPrivilegios";
import type {
  ItemClasificado,
  LineaRevocacion,
  Plano,
  RespuestaClasificacion,
  RespuestaConfirmacionRevocacion,
  RespuestaInventario,
} from "../datos/tiposRevocacion";

/** Resultado de una fila tras un lote: revocada, ya no vigente o restaurada con su motivo. */
interface ResultadoFila {
  estado: Extract<EstadoFila, "revocada" | "no_vigente"> | "restaurada";
  motivo: string | null;
}

const motivoDe = (item: { motivo: ItemClasificado["motivo"]; detalle: string | null }) =>
  [item.motivo ? R.motivos[item.motivo] : null, item.detalle].filter(Boolean).join(" ") || null;

function resultadoDeLinea(linea: LineaRevocacion): ResultadoFila {
  if (linea.ya_no_vigente) return { estado: "no_vigente", motivo: null };
  if (linea.estado === "revocado") return { estado: "revocada", motivo: null };
  return { estado: "restaurada", motivo: motivoDe(linea) ?? R.estadosResultado[linea.estado] };
}

function textoTotales(respuesta: RespuestaConfirmacionRevocacion): string {
  const partes = (Object.keys(R.estadosResultado) as (keyof typeof R.estadosResultado)[])
    .filter((estado) => (respuesta.totales[estado] ?? 0) > 0)
    .map((estado) => `${R.estadosResultado[estado]}: ${respuesta.totales[estado]}`);
  return R.totales(partes.join(", "));
}
import estilos from "./PantallaRevocar.module.css";

const R = TEXTOS.revocar;
const TIPOS_PRINCIPAL: Record<string, string | undefined> = TEXTOS.tiposPrincipal;
const TIPOS_OBJETO: Record<string, string | undefined> = TEXTOS.tiposObjeto;
const tipoDePrincipal = (elemento: ElementoSeleccionable) => TIPOS_PRINCIPAL[elemento.tipo] ?? null;
// Un objeto con nombre legible (etiqueta distinta del identificador) muestra también su identificador.
const tipoDeObjeto = (elemento: ElementoSeleccionable) => {
  const tipo = TIPOS_OBJETO[elemento.tipo] ?? null;
  return tipo && elemento.etiqueta !== elemento.identificador ? R.detalleObjeto(tipo, elemento.identificador) : tipo;
};

export function PantallaRevocar() {
  const [fichasPrincipal, setFichasPrincipal] = useState<Ficha[]>([]);
  const [fichasObjetos, setFichasObjetos] = useState<Ficha[]>([]);
  const [pendientes, setPendientes] = useState<string[]>([]);
  const [accionDescartable, setAccionDescartable] = useState<(() => void) | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [clasificacion, setClasificacion] = useState<RespuestaClasificacion | null>(null);
  const [comprobando, setComprobando] = useState(false);
  const [enCurso, setEnCurso] = useState<string[]>([]);
  const [resultados, setResultados] = useState<Record<string, ResultadoFila>>({});
  const [resumen, setResumen] = useState<string[]>([]);
  const botonRetirar = useRef<HTMLButtonElement>(null);
  const criterio = useMemo(() => criterioDeFichas(fichasPrincipal, fichasObjetos), [fichasPrincipal, fichasObjetos]);
  const { registrarTrabajoEnCurso } = useNavegacion();
  const reglasRevocacion = useReglasRevocacion();

  // Lo vigente para los cambios que llegan tarde (validaciones asíncronas de fichas).
  const vigente = useRef({ fichasPrincipal, fichasObjetos, pendientes });
  useEffect(() => {
    vigente.current = { fichasPrincipal, fichasObjetos, pendientes };
  });
  useEffect(() => {
    registrarTrabajoEnCurso(pendientes.length > 0);
  }, [pendientes, registrarTrabajoEnCurso]);

  const reglas = useReglasSeleccion();
  const principales = usePrincipalesMixtos();
  const candidatos = useObjetosCandidatos(criterio.principal);
  const datos = useInventarioPorPlano(criterio, "datos");
  const control = useInventarioPorPlano(criterio, "control");
  const planos = { datos, control };
  // Los planos se presentan juntos: nada hasta que ambos terminan (con éxito o error).
  const buscando = datos.isFetching || control.isFetching;

  const filas = useMemo<FilaGrid[]>(
    () =>
      (buscando ? [] : [...(datos.data?.entradas ?? []), ...(control.data?.entradas ?? [])]).map((entrada) => {
        const clave = claveItem(entrada);
        const resultado = resultados[clave];
        const estado: EstadoFila = enCurso.includes(clave)
          ? "en_curso"
          : resultado && resultado.estado !== "restaurada"
            ? resultado.estado
            : pendientes.includes(clave)
              ? "pendiente"
              : "activa";
        return { clave, entrada, estado, motivo: resultado?.motivo ?? null };
      }),
    [buscando, datos.data, control.data, pendientes, enCurso, resultados],
  );
  const respuestas = [datos.data, control.data].filter((respuesta): respuesta is RespuestaInventario => Boolean(respuesta));
  const sinResultados =
    !buscando && datos.isSuccess && control.isSuccess && filas.length === 0 && respuestas.every((respuesta) => respuesta.vacio);

  const reglasSeparacion = reglas.data
    ? { separadores_de_elementos: reglas.data.separadores_de_elementos, maximo_nombres_por_pegado: reglas.data.maximo_nombres_por_pegado }
    : undefined;

  /** Ejecuta la acción; con pendientes, solo tras aceptar el aviso de descarte. */
  const conDescarte = (accion: () => void) => {
    if (vigente.current.pendientes.length) setAccionDescartable(() => accion);
    else accion();
  };

  /** Al cambiar o actualizar la búsqueda: sin pendientes ni resultados del lote anterior. */
  const descartarPendientes = () => {
    setPendientes([]);
    setAviso(null);
    setResultados({});
    setResumen([]);
  };

  /** Cambio de un filtro: si altera la búsqueda con pendientes, pide confirmación. */
  const cambiarFiltro = (filtro: "principal" | "objetos", actualizar: ActualizadorFichas) => {
    const aplicar = filtro === "principal" ? () => setFichasPrincipal(actualizar) : () => setFichasObjetos(actualizar);
    const { fichasPrincipal: principalActual, fichasObjetos: objetosActuales } = vigente.current;
    const antes = huellaCriterio(criterioDeFichas(principalActual, objetosActuales));
    const despues = huellaCriterio(
      filtro === "principal"
        ? criterioDeFichas(actualizar(principalActual), objetosActuales)
        : criterioDeFichas(principalActual, actualizar(objetosActuales)),
    );
    if (antes === despues) aplicar();
    else if (!vigente.current.pendientes.length) {
      descartarPendientes();
      aplicar();
    } else
      conDescarte(() => {
        descartarPendientes();
        aplicar();
      });
  };

  const actualizarBusqueda = () =>
    conDescarte(() => {
      descartarPendientes();
      void datos.refetch();
      void control.refetch();
    });

  const loteEnCurso = enCurso.length > 0;

  const alternar = (fila: FilaGrid) => {
    if (!fila.entrada.revocable || loteEnCurso) return;
    if (fila.estado === "revocada") {
      setAviso(R.revocadaNoReactivable);
      return;
    }
    if (fila.estado !== "activa" && fila.estado !== "pendiente") return;
    setAviso(null);
    setPendientes((anteriores) =>
      anteriores.includes(fila.clave) ? anteriores.filter((clave) => clave !== fila.clave) : [...anteriores, fila.clave],
    );
  };

  const filaPorClave = useMemo(() => new Map(filas.map((fila) => [fila.clave, fila])), [filas]);

  const retirar = () => {
    const maximo = reglasRevocacion.data?.maximo_items_por_lote;
    if (maximo !== undefined && pendientes.length > maximo) {
      setAviso(R.excesoPendientes(maximo, pendientes.length));
      return;
    }
    const items = pendientes.flatMap((clave) => {
      const fila = filaPorClave.get(clave);
      return fila ? [itemDe(fila.entrada)] : [];
    });
    setAviso(null);
    setComprobando(true);
    clasificarRevocacion(items)
      .then(setClasificacion)
      .catch((error: unknown) => setAviso(error instanceof ErrorApi ? error.message : R.errorRetirar))
      .finally(() => setComprobando(false));
  };

  /** «No», escape o pulsar fuera: no se revoca nada y las pendientes vuelven a quedar activas. */
  const responderNo = () => {
    setClasificacion(null);
    setPendientes([]);
  };

  const responderSi = (ejecutables: ItemClasificado[]) => {
    const identificador = clasificacion?.id_confirmacion;
    const bloqueadas = clasificacion?.items.filter((item) => !item.ejecutable) ?? [];
    setClasificacion(null);
    setPendientes([]);
    setResumen([]);
    // Las bloqueadas no se revocan: vuelven a quedar activas con su motivo.
    setResultados((anteriores) => ({
      ...anteriores,
      ...Object.fromEntries(bloqueadas.map((item) => [claveItem(item), { estado: "restaurada", motivo: motivoDe(item) }])),
    }));
    if (!identificador) return;
    setEnCurso(ejecutables.map(claveItem));
    confirmarRevocacion(identificador, ejecutables.map(itemDe))
      .then((respuesta) => {
        setResultados((anteriores) => ({
          ...anteriores,
          ...Object.fromEntries(respuesta.lineas.map((linea) => [claveItem(linea), resultadoDeLinea(linea)])),
        }));
        setResumen([textoTotales(respuesta), ...(respuesta.ya_no_vigentes ? [R.yaNoVigentes(respuesta.ya_no_vigentes)] : [])]);
      })
      .catch((error: unknown) => setAviso(error instanceof ErrorApi ? error.message : R.errorRetirar))
      .finally(() => setEnCurso([]));
  };

  const etiquetaDe = (item: ItemClasificado) => filaPorClave.get(claveItem(item))?.entrada.principal.etiqueta ?? item.principal.identificador;
  // La clasificación devuelve tipo e identificador: el nombre legible sale de la fila del grid (inventario).
  const objetoDe = (item: ItemClasificado) => textoObjeto(filaPorClave.get(claveItem(item))?.entrada.objeto ?? item.objeto);

  return (
    <section className={estilos.pantalla}>
      <header className={estilos.titulo}>
        <h1>{TEXTOS.funciones.revocar.nombre}</h1>
        <p>{R.introduccion}</p>
      </header>

      <fieldset className={`tarjeta ${estilos.filtros}`}>
        <legend className={estilos.leyenda}>{R.filtros}</legend>
        <div className={estilos.campos}>
          <div role="group" aria-label={R.principal}>
            <SelectorInteligente
              etiqueta={R.principal}
              modo="uno"
              opciones={principales.data?.opciones ?? []}
              truncado={principales.data?.truncado ?? false}
              fichas={fichasPrincipal}
              onCambiarFichas={(actualizar) => cambiarFiltro("principal", actualizar)}
              reglas={reglasSeparacion}
              resolver={resolverPrincipales}
              buscarRemoto={buscarPrincipales}
              esperaBusqueda={reglas.data?.milisegundos_espera_busqueda}
              longitudMinimaBusqueda={reglas.data?.longitud_minima_busqueda}
              cargando={principales.isFetching && !principales.data}
              textoVacio={R.sinPrincipales}
              detalleDe={tipoDePrincipal}
              onActualizar={() => void principales.actualizar()}
            />
          </div>
          <div role="group" aria-label={R.objetos}>
            <SelectorInteligente
              etiqueta={R.objetos}
              opciones={candidatos.data ?? []}
              fichas={fichasObjetos}
              onCambiarFichas={(actualizar) => cambiarFiltro("objetos", actualizar)}
              reglas={reglasSeparacion}
              resolver={resolverObjetosSinTipo}
              fichasVisibles={reglas.data?.fichas_visibles_sin_desplazamiento}
              cargando={candidatos.cargando}
              textoVacio={R.sinObjetosCandidatos}
              detalleDe={tipoDeObjeto}
            />
          </div>
        </div>
      </fieldset>

      {hayCriterio(criterio) ? (
        <section className={`tarjeta ${estilos.resultado}`} aria-label={R.tabla}>
          {buscando ? (
            <p role="status" className={estilos.indicacion}>
              {R.buscando}
            </p>
          ) : (
            <>
              <AvisosInventario datos={datos.data} control={control.data} />
              {(["datos", "control"] as Plano[]).map((plano) =>
                planos[plano].isError ? (
                  <p key={plano} role="alert" className={estilos.alerta}>
                    {R.errorPlano(R.planos[plano])}
                  </p>
                ) : null,
              )}
            </>
          )}
          {sinResultados ? <p className={estilos.indicacion}>{R.sinResultados}</p> : null}
          <div className={estilos.acciones}>
            <button type="button" className="boton-secundario" onClick={actualizarBusqueda}>
              {R.actualizar}
            </button>
            <button
              ref={botonRetirar}
              type="button"
              className="boton-principal"
              // aria-disabled y no disabled: el foco puede volver aquí al cerrar el mensaje.
              aria-disabled={pendientes.length === 0 || comprobando || loteEnCurso}
              onClick={() => {
                if (pendientes.length && !comprobando && !loteEnCurso) retirar();
              }}
            >
              {R.retirar(pendientes.length)}
            </button>
          </div>
          {comprobando ? (
            <p role="status" className={estilos.indicacion}>
              {R.comprobando}
            </p>
          ) : null}
          {resumen.length ? (
            <div role="status" className={estilos.resumen}>
              {resumen.map((linea) => (
                <p key={linea}>{linea}</p>
              ))}
            </div>
          ) : null}
          {aviso ? (
            <p role="alert" className={estilos.alerta}>
              {aviso}
            </p>
          ) : null}
          {filas.length ? (
            <GridPrivilegios filas={filas} onAlternar={alternar} bloqueado={loteEnCurso}>
              {({ mostradas, total }) => <p className={estilos.recuento}>{R.recuento(mostradas, total)}</p>}
            </GridPrivilegios>
          ) : null}
        </section>
      ) : (
        <p className={estilos.indicacion}>{R.indicacionBuscar}</p>
      )}

      <DialogoConfirmacion
        clasificacion={clasificacion}
        umbral={reglasRevocacion.data?.umbral_confirmacion_reforzada ?? Number.POSITIVE_INFINITY}
        etiquetaDe={etiquetaDe}
        objetoDe={objetoDe}
        onNo={responderNo}
        onSi={responderSi}
        retorno={botonRetirar}
      />

      <DialogoDescarte
        abierto={accionDescartable !== null}
        onCancelar={() => setAccionDescartable(null)}
        onAceptar={() => {
          const accion = accionDescartable;
          setAccionDescartable(null);
          accion?.();
        }}
      />
    </section>
  );
}

const TIPOS_NO_CONSULTADOS: Record<string, string | undefined> = TEXTOS.tiposObjeto;

/** Franja de alcance y avisos del inventario (fallos parciales, rol, incompleto, origen). */
function AvisosInventario({ datos, control }: { datos: RespuestaInventario | undefined; control: RespuestaInventario | undefined }) {
  const respuestas = [datos, control].filter((respuesta): respuesta is RespuestaInventario => Boolean(respuesta));
  const tipos = [...new Set(respuestas.flatMap((respuesta) => respuesta.tipos_no_consultados))].map(
    (tipo) => TIPOS_NO_CONSULTADOS[tipo] ?? tipo,
  );
  const avisos = respuestas.flatMap((respuesta) => respuesta.avisos_incompleto);
  const incompleto = respuestas.some((respuesta) => respuesta.posiblemente_incompleto);
  const origenNoDeterminado = respuestas.some((respuesta) => respuesta.origen_no_determinado);
  return (
    <>
      {datos || control ? (
        <ul className={estilos.alcance}>
          {datos ? <li>{R.alcance[datos.alcance_datos]}</li> : null}
          {control ? <li>{R.alcance.control}</li> : null}
        </ul>
      ) : null}
      {datos?.rol_no_determinado || tipos.length || incompleto || origenNoDeterminado ? (
        <div role="alert" className={estilos.advertencia}>
          {datos?.rol_no_determinado ? <p>{R.rolNoDeterminado}</p> : null}
          {incompleto ? <p className={estilos.destacado}>{R.posiblementeIncompleto}</p> : null}
          {tipos.length ? <p>{R.tiposNoConsultados(tipos.join(", "))}</p> : null}
          {avisos.map((aviso) => (
            <p key={aviso}>{aviso}</p>
          ))}
          {origenNoDeterminado ? <p>{R.origenNoDeterminado}</p> : null}
        </div>
      ) : null}
    </>
  );
}
