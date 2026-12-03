/**
 * Pantalla Otorgar accesos (change fronted-mejorado-base, grupo 8; change
 * fronted-mejorado-seleccion, tareas 6.6 a 6.8).
 *
 * Selección guiada en pasos (a quién, sobre qué, con qué privilegios),
 * previsualización de ítems ejecutables y bloqueados con su motivo,
 * confirmación de un solo uso y reporte por ítem con totales.
 *
 * Principals y objetos se eligen con el selector inteligente: casillas,
 * búsqueda (en el servidor si el listado viene recortado) y nombres escritos
 * o pegados que se validan como fichas. Los principals mezclan los tres
 * tipos; los objetos se eligen por grupo de tipo («Tablas / Vistas» reúne sus
 * cuatro variantes) explorando por catálogo o escribiendo nombres completos,
 * y se acumulan entre contenedores. No se previsualiza con fichas por
 * corregir, en validación o por encima del límite de ítems.
 */
import { useEffect, useMemo, useReducer, useState, type FormEvent } from "react";
import { SeleccionMultiple } from "../componentes/SeleccionMultiple";
import { SeleccionUnica } from "../componentes/SeleccionUnica";
import { ErrorApi } from "../datos/clienteApi";
import {
  buscarObjetos,
  buscarPrincipales,
  resolverObjetos,
  resolverPrincipales,
  useCatalogos,
  useConfirmar,
  useEsquemas,
  useGruposTipoObjeto,
  useObjetosDelGrupo,
  usePrevisualizar,
  usePrincipalesMixtos,
  usePrivilegiosGrupo,
  useReglasSeleccion,
} from "../datos/otorgamiento";
import type { GrupoTipoObjeto } from "../datos/tiposOtorgamiento";
import { useNavegacion } from "../navegacion/contexto";
import type { ElementoSeleccionable } from "../seleccion/fichas";
import { SelectorInteligente } from "../seleccion/SelectorInteligente";
import { TEXTOS } from "../textos/es";
import estilos from "./PantallaOtorgar.module.css";
import { Revision, type EstadoRevision } from "./Revision";
import {
  SELECCION_INICIAL,
  bloqueoDePrevisualizacion,
  haySeleccionEnCurso,
  huellaSeleccion,
  reducirSeleccion,
  seleccionCompleta,
  seleccionParaApi,
  type ActualizadorFichas,
  type ModoObjetos,
} from "./seleccion";

// Códigos con los que el servidor rechaza una confirmación sin ejecutar nada:
// la previsualización deja de valer y hay que previsualizar de nuevo.
const CODIGOS_PREVISUALIZACION_INVALIDADA = new Set(["previsualizacion_no_vigente", "objeto_no_disponible"]);

const T = TEXTOS.otorgar;
const TIPOS_PRINCIPAL: Record<string, string | undefined> = TEXTOS.tiposPrincipal;
const TIPOS_OBJETO: Record<string, string | undefined> = TEXTOS.tiposObjeto;

function mensajeDeError(...errores: unknown[]): string | null {
  const error = errores.find((candidato) => candidato instanceof ErrorApi) as ErrorApi | undefined;
  return error ? error.message : null;
}

const tipoDePrincipal = (elemento: ElementoSeleccionable) => TIPOS_PRINCIPAL[elemento.tipo] ?? null;

export function PantallaOtorgar() {
  const [seleccion, despachar] = useReducer(reducirSeleccion, SELECCION_INICIAL);
  const [revision, setRevision] = useState<EstadoRevision | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [avisoModo, setAvisoModo] = useState(false);
  // El usuario pidió previsualizar: se decide al terminar la validación.
  const [solicitada, setSolicitada] = useState(false);
  const { registrarTrabajoEnCurso } = useNavegacion();
  const previsualizar = usePrevisualizar();
  const confirmar = useConfirmar();

  const reglas = useReglasSeleccion();
  const grupos = useGruposTipoObjeto();
  const descripcionGrupo = grupos.data?.find((grupo) => grupo.grupo === seleccion.grupo);
  const contenedores = descripcionGrupo?.contenedores ?? [];
  const conContenedores = contenedores.length > 0;
  const explorando = !conContenedores || seleccion.modoObjetos === "explorar";
  const principales = usePrincipalesMixtos();
  const privilegios = usePrivilegiosGrupo(seleccion.grupo);
  const catalogos = useCatalogos(explorando && contenedores.includes("catalogo"));
  const esquemas = useEsquemas(explorando && contenedores.includes("esquema") ? seleccion.catalogo : null);
  const objetos = useObjetosDelGrupo(explorando ? seleccion.grupo : null, seleccion.catalogo, seleccion.esquema, contenedores);

  const huella = huellaSeleccion(seleccion);
  // Una previsualización solo vale para la selección con la que se obtuvo.
  const revisionVigente = revision && (revision.fase === "reportada" || revision.huella === huella) ? revision : null;
  const limiteItems = reglas.data?.limite_items_por_lote ?? null;
  const bloqueo = bloqueoDePrevisualizacion(seleccion, limiteItems);

  useEffect(() => {
    registrarTrabajoEnCurso(haySeleccionEnCurso(seleccion) || revisionVigente?.fase === "previsualizada");
  }, [seleccion, revisionVigente, registrarTrabajoEnCurso]);

  const errorDescubrimiento = mensajeDeError(principales.error, catalogos.error, esquemas.error, objetos.error);
  const errorCatalogos = grupos.isError || privilegios.isError || reglas.isError ? T.errorCatalogos : null;
  const puedePrevisualizar = seleccionCompleta(seleccion) && !errorDescubrimiento && !errorCatalogos;

  // Sin cambios de estado síncronos: también se llama desde un efecto.
  const lanzarPrevisualizacion = () => {
    previsualizar.mutate(seleccionParaApi(seleccion), {
      onSuccess: (datos) => setRevision({ fase: "previsualizada", huella, previsualizacion: datos }),
      onError: (error) => setAviso(error.message),
      onSettled: () => setSolicitada(false),
    });
  };

  // Al terminar la validación pendiente se decide si se previsualiza (spec
  // `grant-management-ui` «Validación en curso»).
  const listaParaLanzar = solicitada && puedePrevisualizar && bloqueo.tipo === "ninguno" && !previsualizar.isPending;
  useEffect(() => {
    if (listaParaLanzar) lanzarPrevisualizacion();
    // Solo debe reaccionar al momento en que la solicitud queda lista.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listaParaLanzar]);

  const opcionesGrupos = useMemo(
    () => (grupos.data ?? []).map((grupo) => ({ valor: grupo.grupo, etiqueta: TEXTOS.gruposTipoObjeto[grupo.grupo] })),
    [grupos.data],
  );
  const reglasSeparacion = reglas.data
    ? { separadores_de_elementos: reglas.data.separadores_de_elementos, maximo_nombres_por_pegado: reglas.data.maximo_nombres_por_pegado }
    : undefined;
  const tiposFallidos = (principales.data?.tipos_fallidos ?? []).map((tipo) => TEXTOS.tiposPrincipal[tipo]).join(", ");
  const variantes = (descripcionGrupo?.tipos.length ?? 0) > 1;
  const varianteDe = (elemento: ElementoSeleccionable) => (variantes ? (TIPOS_OBJETO[elemento.tipo] ?? null) : null);

  const alEnviar = (evento: FormEvent) => {
    evento.preventDefault();
    if (!puedePrevisualizar) return;
    setAviso(null);
    if (bloqueo.tipo === "ninguno") {
      lanzarPrevisualizacion();
    } else {
      setSolicitada(true);
    }
  };

  const alConfirmar = (idPrevisualizacion: string) => {
    setAviso(null);
    confirmar.mutate(
      { id_previsualizacion: idPrevisualizacion, seleccion: seleccionParaApi(seleccion) },
      {
        onSuccess: (reporte) => setRevision({ fase: "reportada", reporte }),
        onError: (error) => {
          setAviso(error.message);
          if (error instanceof ErrorApi && CODIGOS_PREVISUALIZACION_INVALIDADA.has(error.codigo)) setRevision(null);
        },
      },
    );
  };

  const nuevaSolicitud = () => {
    despachar({ tipo: "limpiar" });
    setRevision(null);
    setAviso(null);
    setAvisoModo(false);
    setSolicitada(false);
  };

  const elegirModo = (modo: ModoObjetos) => {
    setAvisoModo(false);
    despachar({ tipo: "elegirModoObjetos", valor: modo });
  };

  // Escribir o pegar nombres explorando cambia al modo de nombres (spec
  // `smart-selector` «Cambio automático al pegar nombres completos»).
  const alAgregarNombresDeObjetos = () => {
    if (conContenedores && seleccion.modoObjetos === "explorar") {
      despachar({ tipo: "elegirModoObjetos", valor: "nombres" });
      setAvisoModo(true);
    }
  };

  const quitarFichasPorCorregir = () => {
    const conservar: ActualizadorFichas = (fichas) => fichas.filter((ficha) => ficha.estado === "valida" || ficha.estado === "validando");
    despachar({ tipo: "actualizarPrincipales", actualizar: conservar });
    despachar({ tipo: "actualizarObjetos", actualizar: conservar });
  };

  const grupo = seleccion.grupo;

  return (
    <div className={estilos.pantalla}>
      <header className={estilos.titulo}>
        <h1>{TEXTOS.funciones.otorgar.nombre}</h1>
        <p>{T.introduccion}</p>
      </header>

      <form className={estilos.formulario} onSubmit={alEnviar}>
        <fieldset className={`tarjeta ${estilos.paso}`}>
          <legend className={estilos.leyenda}>{T.pasoPrincipales}</legend>
          <SelectorInteligente
            etiqueta={T.principales}
            opciones={principales.data?.opciones ?? []}
            truncado={principales.data?.truncado ?? false}
            fichas={seleccion.principales}
            onCambiarFichas={(actualizar) => despachar({ tipo: "actualizarPrincipales", actualizar })}
            reglas={reglasSeparacion}
            resolver={resolverPrincipales}
            buscarRemoto={buscarPrincipales}
            esperaBusqueda={reglas.data?.milisegundos_espera_busqueda}
            longitudMinimaBusqueda={reglas.data?.longitud_minima_busqueda}
            fichasVisibles={reglas.data?.fichas_visibles_sin_desplazamiento}
            cargando={principales.isFetching && !principales.data}
            textoVacio={T.sinPrincipales}
            detalleDe={tipoDePrincipal}
            onActualizar={() => void principales.actualizar()}
          >
            {tiposFallidos ? <p className={estilos.advertencia}>{T.tiposNoListados(tiposFallidos)}</p> : null}
          </SelectorInteligente>
        </fieldset>

        <fieldset className={`tarjeta ${estilos.paso}`}>
          <legend className={estilos.leyenda}>{T.pasoObjetos}</legend>
          <div className={estilos.campos}>
            <SeleccionUnica
              etiqueta={T.tipoObjeto}
              opciones={opcionesGrupos}
              valor={grupo}
              onCambiar={(valor) => {
                setAvisoModo(false);
                despachar({ tipo: "elegirGrupo", valor: valor as GrupoTipoObjeto | null });
              }}
              cargando={grupos.isPending}
              textoVacio={T.sinObjetos}
            />
            {conContenedores ? (
              <div role="group" aria-label={T.conmutadorModo} className={estilos.conmutador}>
                {(["explorar", "nombres"] as const).map((modo) => (
                  <button
                    key={modo}
                    type="button"
                    className={estilos.opcionModo}
                    aria-pressed={seleccion.modoObjetos === modo}
                    onClick={() => elegirModo(modo)}
                  >
                    {modo === "explorar" ? T.modoExplorar : T.modoNombres}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
          {avisoModo ? (
            <p role="status" className={estilos.advertencia}>
              {T.avisoCambioModo}
            </p>
          ) : null}
          <div className={estilos.campos}>
            {explorando && contenedores.includes("catalogo") ? (
              <SeleccionUnica
                etiqueta={T.catalogo}
                opciones={(catalogos.data ?? []).map((nombre) => ({ valor: nombre, etiqueta: nombre }))}
                valor={seleccion.catalogo}
                onCambiar={(valor) => despachar({ tipo: "elegirCatalogo", valor })}
                cargando={catalogos.isFetching && !catalogos.data}
                textoVacio={T.sinCatalogos}
              />
            ) : null}
            {explorando && contenedores.includes("esquema") && seleccion.catalogo ? (
              <SeleccionUnica
                etiqueta={T.esquema}
                opciones={(esquemas.data ?? []).map((nombre) => ({ valor: nombre, etiqueta: nombre }))}
                valor={seleccion.esquema}
                onCambiar={(valor) => despachar({ tipo: "elegirEsquema", valor })}
                cargando={esquemas.isFetching && !esquemas.data}
                textoVacio={T.sinEsquemas}
              />
            ) : null}
          </div>
          <SelectorInteligente
            etiqueta={T.objetos}
            opciones={explorando ? (objetos.data?.opciones ?? []) : []}
            truncado={explorando && (objetos.data?.truncado ?? false)}
            fichas={seleccion.objetos}
            onCambiarFichas={(actualizar) => despachar({ tipo: "actualizarObjetos", actualizar })}
            reglas={grupo ? reglasSeparacion : undefined}
            resolver={grupo ? (nombres) => resolverObjetos(grupo, nombres) : undefined}
            buscarRemoto={
              grupo && explorando ? (texto, senal) => buscarObjetos(grupo, texto, seleccion.catalogo, seleccion.esquema, senal) : undefined
            }
            esperaBusqueda={reglas.data?.milisegundos_espera_busqueda}
            longitudMinimaBusqueda={reglas.data?.longitud_minima_busqueda}
            fichasVisibles={reglas.data?.fichas_visibles_sin_desplazamiento}
            cargando={explorando && objetos.isFetching && !objetos.data}
            deshabilitado={!grupo || !explorando || !objetos.data}
            textoVacio={
              !grupo ? T.eligeTipoObjeto : explorando ? T.sinObjetos : T.ayudaModoNombres(descripcionGrupo?.formato ?? "")
            }
            detalleDe={varianteDe}
            onNombresAgregados={alAgregarNombresDeObjetos}
            {...(explorando && objetos.data ? { onActualizar: () => void objetos.actualizar() } : {})}
          />
        </fieldset>

        <fieldset className={`tarjeta ${estilos.paso}`}>
          <legend className={estilos.leyenda}>{T.pasoPrivilegios}</legend>
          <SeleccionMultiple
            etiqueta={T.privilegios}
            opciones={(privilegios.data ?? []).map((privilegio) => ({ valor: privilegio, etiqueta: privilegio }))}
            seleccionados={seleccion.privilegios}
            onCambiar={(valor) => despachar({ tipo: "elegirPrivilegios", valor })}
            cargando={privilegios.isFetching && !privilegios.data}
            deshabilitado={!grupo}
            textoVacio={grupo ? T.sinPrivilegios : T.eligeTipoObjeto}
          />
        </fieldset>

        {errorDescubrimiento || errorCatalogos ? (
          <p role="alert" className={estilos.alerta}>
            {errorDescubrimiento ?? errorCatalogos}
          </p>
        ) : null}

        {bloqueo.tipo === "exceso" ? (
          <p role="alert" className={estilos.alerta}>
            {T.excesoItems(bloqueo.limite, bloqueo.cantidad)}
          </p>
        ) : null}
        {solicitada && bloqueo.tipo === "validando" ? (
          <p role="status" className={estilos.advertencia}>
            {T.esperandoValidacion}
          </p>
        ) : null}
        {solicitada && bloqueo.tipo === "fichas" ? (
          <div role="alert" className={estilos.alerta}>
            <p>{T.fichasPorCorregir(bloqueo.cantidad)}</p>
            <button type="button" className="boton-secundario" onClick={quitarFichasPorCorregir}>
              {T.quitarFichasInvalidas}
            </button>
          </div>
        ) : null}

        <div className={estilos.acciones}>
          <button type="button" className="boton-secundario" onClick={nuevaSolicitud} disabled={!haySeleccionEnCurso(seleccion)}>
            {T.limpiar}
          </button>
          <button type="submit" className="boton-principal" disabled={!puedePrevisualizar || previsualizar.isPending}>
            {previsualizar.isPending ? T.previsualizando : T.previsualizar}
          </button>
        </div>
      </form>

      {aviso ? (
        <p role="alert" className={estilos.alerta}>
          {aviso}
        </p>
      ) : null}

      <Revision
        revision={revisionVigente}
        confirmando={confirmar.isPending}
        onConfirmar={alConfirmar}
        onNuevaSolicitud={nuevaSolicitud}
      />
    </div>
  );
}
