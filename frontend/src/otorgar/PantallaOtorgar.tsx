/**
 * Pantalla Otorgar accesos (change fronted-mejorado-base, grupo 8).
 *
 * Paridad funcional con la interfaz anterior (spec `grant-management-ui`):
 * selección guiada en pasos (a quién, sobre qué, con qué privilegios),
 * previsualización de ítems ejecutables y bloqueados con su motivo,
 * confirmación de un solo uso y reporte por ítem con totales.
 */
import { useEffect, useMemo, useReducer, useState, type FormEvent } from "react";
import { SeleccionMultiple } from "../componentes/SeleccionMultiple";
import { SeleccionUnica } from "../componentes/SeleccionUnica";
import { ErrorApi } from "../datos/clienteApi";
import {
  useCatalogos,
  useConfirmar,
  useEsquemas,
  useObjetos,
  usePrevisualizar,
  usePrincipales,
  usePrivilegios,
  useTiposObjeto,
  useTiposPrincipal,
} from "../datos/otorgamiento";
import type { TipoObjeto, TipoPrincipal } from "../datos/tiposOtorgamiento";
import { useNavegacion } from "../navegacion/contexto";
import { TEXTOS } from "../textos/es";
import estilos from "./PantallaOtorgar.module.css";
import { Revision, type EstadoRevision } from "./Revision";
import {
  SELECCION_INICIAL,
  haySeleccionEnCurso,
  huellaSeleccion,
  reducirSeleccion,
  seleccionCompleta,
  seleccionParaApi,
} from "./seleccion";

// Códigos con los que el servidor rechaza una confirmación sin ejecutar nada:
// la previsualización deja de valer y hay que previsualizar de nuevo.
const CODIGOS_PREVISUALIZACION_INVALIDADA = new Set(["previsualizacion_no_vigente", "objeto_no_disponible"]);

const T = TEXTOS.otorgar;

function mensajeDeError(...errores: unknown[]): string | null {
  const error = errores.find((candidato) => candidato instanceof ErrorApi) as ErrorApi | undefined;
  return error ? error.message : null;
}

export function PantallaOtorgar() {
  const [seleccion, despachar] = useReducer(reducirSeleccion, SELECCION_INICIAL);
  const [revision, setRevision] = useState<EstadoRevision | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const { registrarTrabajoEnCurso } = useNavegacion();
  const previsualizar = usePrevisualizar();
  const confirmar = useConfirmar();

  const tiposPrincipal = useTiposPrincipal();
  const tiposObjeto = useTiposObjeto();
  const descripcionTipo = tiposObjeto.data?.find((tipo) => tipo.tipo === seleccion.tipoObjeto);
  const contenedores = descripcionTipo?.contenedores ?? [];
  const principales = usePrincipales(seleccion.tipoPrincipal);
  const privilegios = usePrivilegios(seleccion.tipoObjeto);
  const catalogos = useCatalogos(contenedores.includes("catalogo"));
  const esquemas = useEsquemas(contenedores.includes("esquema") ? seleccion.catalogo : null);
  const objetos = useObjetos(seleccion.tipoObjeto, seleccion.catalogo, seleccion.esquema, contenedores);

  const huella = huellaSeleccion(seleccion);
  // Una previsualización solo vale para la selección con la que se obtuvo.
  const revisionVigente = revision && (revision.fase === "reportada" || revision.huella === huella) ? revision : null;

  useEffect(() => {
    registrarTrabajoEnCurso(haySeleccionEnCurso(seleccion) || revisionVigente?.fase === "previsualizada");
  }, [seleccion, revisionVigente, registrarTrabajoEnCurso]);

  const errorDescubrimiento = mensajeDeError(principales.error, catalogos.error, esquemas.error, objetos.error);
  const errorCatalogos = tiposPrincipal.isError || tiposObjeto.isError || privilegios.isError ? T.errorCatalogos : null;
  const puedePrevisualizar = seleccionCompleta(seleccion) && !errorDescubrimiento && !errorCatalogos;

  const opcionesTiposPrincipal = useMemo(
    () => (tiposPrincipal.data ?? []).map((tipo) => ({ valor: tipo, etiqueta: TEXTOS.tiposPrincipal[tipo] })),
    [tiposPrincipal.data],
  );
  const opcionesTiposObjeto = useMemo(
    () => (tiposObjeto.data ?? []).map((tipo) => ({ valor: tipo.tipo, etiqueta: TEXTOS.tiposObjeto[tipo.tipo] })),
    [tiposObjeto.data],
  );

  const alEnviar = (evento: FormEvent) => {
    evento.preventDefault();
    if (!puedePrevisualizar) return;
    setAviso(null);
    previsualizar.mutate(seleccionParaApi(seleccion), {
      onSuccess: (datos) => setRevision({ fase: "previsualizada", huella, previsualizacion: datos }),
      onError: (error) => setAviso(error.message),
    });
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
  };

  return (
    <div className={estilos.pantalla}>
      <header className={estilos.titulo}>
        <h1>{TEXTOS.funciones.otorgar.nombre}</h1>
        <p>{T.introduccion}</p>
      </header>

      <form className={estilos.formulario} onSubmit={alEnviar}>
        <fieldset className={`tarjeta ${estilos.paso}`}>
          <legend className={estilos.leyenda}>{T.pasoPrincipales}</legend>
          <div className={estilos.campos}>
            <SeleccionUnica
              etiqueta={T.tipoPrincipal}
              opciones={opcionesTiposPrincipal}
              valor={seleccion.tipoPrincipal}
              onCambiar={(valor) => despachar({ tipo: "elegirTipoPrincipal", valor: valor as TipoPrincipal | null })}
              cargando={tiposPrincipal.isPending}
              textoVacio={T.sinPrincipales}
            />
            <SeleccionMultiple
              etiqueta={T.principales}
              opciones={(principales.data ?? []).map((opcion) => ({ valor: opcion.identificador, etiqueta: opcion.etiqueta }))}
              seleccionados={seleccion.principales}
              onCambiar={(valor) => despachar({ tipo: "elegirPrincipales", valor })}
              cargando={principales.isFetching && !principales.data}
              deshabilitado={!seleccion.tipoPrincipal}
              textoVacio={seleccion.tipoPrincipal ? T.sinPrincipales : T.eligeTipoPrincipal}
              {...(seleccion.tipoPrincipal ? { onActualizar: () => void principales.actualizar() } : {})}
            />
          </div>
        </fieldset>

        <fieldset className={`tarjeta ${estilos.paso}`}>
          <legend className={estilos.leyenda}>{T.pasoObjetos}</legend>
          <div className={estilos.campos}>
            <SeleccionUnica
              etiqueta={T.tipoObjeto}
              opciones={opcionesTiposObjeto}
              valor={seleccion.tipoObjeto}
              onCambiar={(valor) => despachar({ tipo: "elegirTipoObjeto", valor: valor as TipoObjeto | null })}
              cargando={tiposObjeto.isPending}
              textoVacio={T.sinObjetos}
            />
            {contenedores.includes("catalogo") ? (
              <SeleccionUnica
                etiqueta={T.catalogo}
                opciones={(catalogos.data ?? []).map((nombre) => ({ valor: nombre, etiqueta: nombre }))}
                valor={seleccion.catalogo}
                onCambiar={(valor) => despachar({ tipo: "elegirCatalogo", valor })}
                cargando={catalogos.isFetching && !catalogos.data}
                textoVacio={T.sinCatalogos}
              />
            ) : null}
            {contenedores.includes("esquema") && seleccion.catalogo ? (
              <SeleccionUnica
                etiqueta={T.esquema}
                opciones={(esquemas.data ?? []).map((nombre) => ({ valor: nombre, etiqueta: nombre }))}
                valor={seleccion.esquema}
                onCambiar={(valor) => despachar({ tipo: "elegirEsquema", valor })}
                cargando={esquemas.isFetching && !esquemas.data}
                textoVacio={T.sinEsquemas}
              />
            ) : null}
            <SeleccionMultiple
              etiqueta={T.objetos}
              opciones={(objetos.data ?? []).map((opcion) => ({ valor: opcion.identificador, etiqueta: opcion.etiqueta }))}
              seleccionados={seleccion.objetos}
              onCambiar={(valor) => despachar({ tipo: "elegirObjetos", valor })}
              cargando={objetos.isFetching && !objetos.data}
              deshabilitado={!seleccion.tipoObjeto || !objetos.data}
              textoVacio={seleccion.tipoObjeto ? T.sinObjetos : T.eligeTipoObjeto}
              {...(objetos.data ? { onActualizar: () => void objetos.actualizar() } : {})}
            />
          </div>
        </fieldset>

        <fieldset className={`tarjeta ${estilos.paso}`}>
          <legend className={estilos.leyenda}>{T.pasoPrivilegios}</legend>
          <SeleccionMultiple
            etiqueta={T.privilegios}
            opciones={(privilegios.data ?? []).map((privilegio) => ({ valor: privilegio, etiqueta: privilegio }))}
            seleccionados={seleccion.privilegios}
            onCambiar={(valor) => despachar({ tipo: "elegirPrivilegios", valor })}
            cargando={privilegios.isFetching && !privilegios.data}
            deshabilitado={!seleccion.tipoObjeto}
            textoVacio={seleccion.tipoObjeto ? T.sinPrivilegios : T.eligeTipoObjeto}
          />
        </fieldset>

        {errorDescubrimiento || errorCatalogos ? (
          <p role="alert" className={estilos.alerta}>
            {errorDescubrimiento ?? errorCatalogos}
          </p>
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
