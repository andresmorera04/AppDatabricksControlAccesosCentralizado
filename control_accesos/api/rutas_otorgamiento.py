"""Previsualizar y confirmar otorgamientos (change `fronted-mejorado-base`, tarea 6.6).

Requisito modificado de `grant-management-ui`, «Confirmación explícita y
revalidación al ejecutar»; «Aviso de un objeto previsualizado que deja de
estar disponible»; design.md D3 y D5.

- **Previsualizar** (solo lectura sobre permisos): valida la selección,
  la clasifica con el pre-flight y, si hay ítems ejecutables, guarda la
  clasificación en el almacén con un identificador opaco.
- **Confirmar** (modifica permisos; exige la protección de escritura):
  consume la previsualización una sola vez para el mismo llamante y la misma
  huella; comprueba que los objetos previsualizados y sus contenedores siguen
  existiendo (con listados recién consultados, nunca de la caché); y ejecuta
  la selección, que el pipeline vuelve a clasificar con la autorización
  vigente. Si un listado de la comprobación falla, no se ejecuta nada y se
  responde `descubrimiento_fallido`, sin afirmar que el objeto desapareció
  (paridad con la interfaz anterior, D16 de `ui-uso-real`).
"""

from fastapi import Depends

from control_accesos.api.errores import (
    ErrorConflicto,
    ErrorDescubrimientoFallido,
    ErrorEntradaNoValida,
    ErrorSolicitudNoValida,
)
from control_accesos.api.rutas_inventario import InvalidarInventario
from control_accesos.api.esquemas import (
    LimitesEntrada,
    SolicitudConfirmacion,
    SolicitudPrevisualizacion,
    ValidarLimites,
)
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import ValidarLimiteItems
from control_accesos.ui.controlador import PLANTILLA_AVISO_NO_DISPONIBLE, TIPOS_CONTENIDOS_EN_ESQUEMA
from control_accesos.ui.servicio_solicitud import ErrorSolicitudUi

CODIGO_PREVISUALIZACION_NO_VIGENTE = "previsualizacion_no_vigente"
MENSAJE_PREVISUALIZACION_NO_VIGENTE = (
    "La previsualización ya no está vigente: se confirmó, caducó, cambió la "
    "selección o la aplicación se reinició. Previsualiza de nuevo antes de confirmar."
)
CODIGO_OBJETO_NO_DISPONIBLE = "objeto_no_disponible"


def _FilasComoDiccionarios(filas):
    """Convierte las `FilaPresentacion` al contrato de salida."""
    return [{**vars(fila), "trazabilidad": list(fila.trazabilidad)} for fila in filas]


def _AplicarSeleccion(controlador, seleccion, limites):
    """Valida límites y fija la selección en el controlador de la petición."""
    errores = ValidarLimites(seleccion, limites)
    if errores:
        raise ErrorEntradaNoValida(errores)
    try:
        principales, objetos, privilegios = seleccion.ADominio()
        # Change `fronted-mejorado-seleccion` (D9): el tope de ítems se aplica
        # antes de previsualizar, sobre los elementos distintos.
        if limites.limite_items_por_lote is not None:
            ValidarLimiteItems(
                len(set(principales)) * len(set(objetos)) * len(set(privilegios)),
                limites.limite_items_por_lote,
            )
        controlador.AplicarSeleccion(principales, objetos, privilegios)
    except ErrorDominio as excepcion:
        raise ErrorSolicitudNoValida(str(excepcion)) from excepcion


def _Listado(controlador, obtener):
    """Identificadores en minúsculas de un listado recién consultado.

    Raises:
        ErrorDescubrimientoFallido: si el listado falla (no puede afirmarse
            entonces que algo desapareció).
    """
    listado = obtener()
    error = controlador.ErrorDescubrimiento()
    if error is not None:
        raise ErrorDescubrimientoFallido(error)
    return {identificador.lower() for identificador in listado}


def _ObjetoDisponible(controlador, objeto):
    """Indica si el objeto y sus contenedores siguen figurando en sus listados."""
    partes = objeto.identificador.split(".")
    if objeto.tipo is TipoObjeto.CATALOGO:
        return objeto.identificador.lower() in _Listado(controlador, controlador.ListarCatalogos)
    if objeto.tipo is TipoObjeto.ESQUEMA or (objeto.tipo in TIPOS_CONTENIDOS_EN_ESQUEMA and len(partes) >= 3):
        catalogo, esquema = partes[0], partes[1]
        if catalogo.lower() not in _Listado(controlador, controlador.ListarCatalogos):
            return False
        if esquema.lower() not in _Listado(controlador, lambda: controlador.ListarEsquemas(catalogo)):
            return False
        if objeto.tipo is TipoObjeto.ESQUEMA:
            return True
        controlador.SeleccionarTipo(objeto.tipo)
        controlador.SeleccionarCatalogo(catalogo)
        controlador.SeleccionarEsquema(esquema)
    else:
        controlador.SeleccionarTipo(objeto.tipo)
    identificadores = _Listado(
        controlador, lambda: [o.identificador for o in controlador.ListarObjetos(objeto.tipo)]
    )
    return objeto.identificador.lower() in identificadores


def ObjetosNoDisponibles(controlador, objetos):
    """Objetos previsualizados que los listados actuales ya no ofrecen.

    Args:
        controlador (ControladorGrantsUi): controlador de la petición.
        objetos (Iterable[ObjetoSecurable]): objetos de la selección.

    Returns:
        list[str]: identificadores cuyo objeto o contenedor ya no figura.

    Raises:
        ErrorDescubrimientoFallido: si algún listado de la comprobación falla.
    """
    return [objeto.identificador for objeto in objetos if not _ObjetoDisponible(controlador, objeto)]


def RegistrarRutasOtorgamiento(aplicacion, rutas_api, almacen, limites):
    """Registra previsualizar y confirmar.

    Args:
        aplicacion (FastAPI): aplicación con las dependencias en `state`.
        rutas_api (dict): atributo `api` de la configuración.
        almacen (AlmacenPrevisualizaciones): previsualizaciones vigentes.
        limites (LimitesEntrada): límites de entrada configurados.
    """
    prefijo = rutas_api["prefijo"]
    contexto_peticion = aplicacion.state.dependencia_vertical
    proteccion = aplicacion.state.dependencia_proteccion_escritura

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_previsualizacion']}")
    def Previsualizar(solicitud: SolicitudPrevisualizacion, contexto=Depends(contexto_peticion)):
        """Clasifica la selección y guarda la previsualización si es confirmable."""
        controlador = contexto.controlador
        _AplicarSeleccion(controlador, solicitud.seleccion, limites)
        try:
            clasificacion, filas = controlador.PrevisualizarClasificacion(contexto.identidad)
        except ErrorSolicitudUi as excepcion:
            raise ErrorSolicitudNoValida(str(excepcion)) from excepcion
        identificador = None
        if clasificacion.items_ejecutables:
            identificador = almacen.Guardar(
                contexto.identidad.principal.identificador, controlador.Huella(), clasificacion
            )
        return {
            "id_previsualizacion": identificador,
            "filas": _FilasComoDiccionarios(filas),
            "totales": {
                "ejecutables": len(clasificacion.items_ejecutables),
                "bloqueados": len(clasificacion.items_bloqueados),
            },
        }

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_confirmacion']}", dependencies=[Depends(proteccion)])
    def Confirmar(solicitud: SolicitudConfirmacion, contexto=Depends(contexto_peticion)):
        """Consume la previsualización vigente y ejecuta la selección una sola vez."""
        controlador = contexto.controlador
        _AplicarSeleccion(controlador, solicitud.seleccion, limites)
        clasificacion = almacen.Confirmar(
            contexto.identidad.principal.identificador, solicitud.id_previsualizacion, controlador.Huella()
        )
        if clasificacion is None:
            raise ErrorConflicto(CODIGO_PREVISUALIZACION_NO_VIGENTE, MENSAJE_PREVISUALIZACION_NO_VIGENTE)

        _, objetos, _ = solicitud.seleccion.ADominio()
        faltantes = ObjetosNoDisponibles(controlador, objetos)
        if faltantes:
            # La previsualización ya se consumió: queda invalidada.
            raise ErrorConflicto(
                CODIGO_OBJETO_NO_DISPONIBLE,
                PLANTILLA_AVISO_NO_DISPONIBLE.format(objetos=", ".join(faltantes)),
            )

        # La selección se reconstruye porque los listados de la comprobación
        # usan los selectores de contenedor del controlador.
        controlador.AplicarSeleccion(*solicitud.seleccion.ADominio())
        try:
            filas, totales = controlador.EjecutarConfirmada(contexto.identidad)
        except ErrorSolicitudUi as excepcion:
            raise ErrorSolicitudNoValida(str(excepcion)) from excepcion
        # Change `fronted-mejorado-revocar` (tarea 6.4): el inventario de los
        # objetos afectados deja de servirse de la caché.
        InvalidarInventario(contexto, objetos)
        return {"filas": _FilasComoDiccionarios(filas), "totales": totales}
