"""Clasificar y confirmar un lote de revocación (change `fronted-mejorado-revocar`, tarea 6.3).

Design.md D6 y D7.

- **Clasificar** (solo lectura sobre permisos): valida el lote, lo clasifica
  con el pre-flight de revocación y, si hay ítems ejecutables, guarda la
  clasificación en el **mismo** almacén de confirmaciones que el
  otorgamiento (aislado por llamante, con caducidad, uso único y el tope
  `maximo_previsualizaciones_por_llamante` compartido), con la huella de
  revocación de los ítems ejecutables.
- **Confirmar** (modifica permisos; exige la protección de escritura):
  consume la confirmación una sola vez para el mismo llamante y el mismo
  conjunto de ítems; comprueba que la clasificación guardada es de
  revocación (una de otorgamiento nunca sirve aquí, ni al revés: las huellas
  llevan el prefijo de la operación); ejecuta el lote, que el pipeline
  vuelve a clasificar con la autoridad vigente; e invalida el inventario de
  los objetos afectados.
"""

from fastapi import Depends

from control_accesos.api.errores import ErrorConflicto, ErrorEntradaNoValida, ErrorSolicitudNoValida
from control_accesos.api.rutas_inventario import InvalidarInventario
from control_accesos.api.esquemas import (
    SolicitudClasificacionRevocacion,
    SolicitudConfirmacionRevocacion,
    ValidarLimitesItems,
)
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.pipeline.pre_flight_revocacion import ClasificacionRevocacion, HuellaRevocacion

CODIGO_CONFIRMACION_NO_VIGENTE = "confirmacion_no_vigente"
MENSAJE_CONFIRMACION_NO_VIGENTE = (
    "La confirmación ya no está vigente: se usó, caducó, cambió el conjunto de "
    "privilegios o la aplicación se reinició. Vuelva a retirar los privilegios."
)
MENSAJE_REVOCACION_NO_DISPONIBLE = "La revocación no está disponible en esta sesión."

ATRIBUTO_UMBRAL_CONFIRMACION_REFORZADA = "umbral_confirmacion_reforzada_revocacion"


def UmbralConfirmacionReforzada(configuracion):
    """Umbral configurado de filas ejecutables con confirmación reforzada.

    Raises:
        ValueError: si no es un entero positivo (la App no arranca).
    """
    valor = configuracion.ObtenerAtributo(ATRIBUTO_UMBRAL_CONFIRMACION_REFORZADA)
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise ValueError(f"'{ATRIBUTO_UMBRAL_CONFIRMACION_REFORZADA}' debe ser un entero positivo; se recibió {valor!r}.")
    return valor


def _Pipeline(contexto):
    pipeline = getattr(contexto.vertical, "revocacion", None)
    if pipeline is None:
        raise ErrorSolicitudNoValida(MENSAJE_REVOCACION_NO_DISPONIBLE)
    return pipeline


def _ItemsDeDominio(items, limites):
    errores = ValidarLimitesItems(items, limites)
    if errores:
        raise ErrorEntradaNoValida(errores)
    try:
        return [item.ADominio() for item in items]
    except ErrorDominio as excepcion:
        raise ErrorSolicitudNoValida(str(excepcion)) from excepcion


def _Terna(item):
    return {
        "principal": {"tipo": item.principal.tipo.value, "identificador": item.principal.identificador},
        "privilegio": item.privilegio,
        "objeto": {"tipo": item.objeto.tipo.value, "identificador": item.objeto.identificador},
    }


def RegistrarRutasRevocacion(aplicacion, rutas_api, almacen, limites, configuracion):
    """Registra clasificar y confirmar un lote de revocación.

    Args:
        aplicacion (FastAPI): con las dependencias en `state`.
        rutas_api (dict): atributo `api` de la configuración.
        almacen (AlmacenPrevisualizaciones): la instancia compartida con el otorgamiento.
        limites (LimitesEntrada): límites de entrada configurados.
        configuracion (ConfiguracionApp): para las reglas de revocación.

    Raises:
        ValueError: si el umbral configurado no es válido.
    """
    prefijo = rutas_api["prefijo"]
    vertical = aplicacion.state.dependencia_vertical
    proteccion = aplicacion.state.dependencia_proteccion_escritura
    identidad = [Depends(aplicacion.state.dependencia_identidad)]
    reglas = {
        "umbral_confirmacion_reforzada": UmbralConfirmacionReforzada(configuracion),
        "maximo_items_por_lote": limites.limite_items_por_lote,
    }

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_reglas_revocacion']}", dependencies=identidad)
    def ReglasDeRevocacion():
        """Umbral de confirmación reforzada y máximo de ítems por lote."""
        return dict(reglas)

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_clasificacion_revocacion']}")
    def ClasificarRevocacion(solicitud: SolicitudClasificacionRevocacion, contexto=Depends(vertical)):
        """Clasifica el lote y guarda la confirmación si hay ejecutables."""
        items = _ItemsDeDominio(solicitud.items, limites)
        try:
            clasificacion = _Pipeline(contexto).ClasificarLote(items, contexto.identidad)
        except ErrorDominio as excepcion:
            raise ErrorSolicitudNoValida(str(excepcion)) from excepcion
        identificador = None
        if clasificacion.HayEjecutables:
            identificador = almacen.Guardar(
                contexto.identidad.principal.identificador, HuellaRevocacion(clasificacion.ejecutables), clasificacion
            )
        return {
            "id_confirmacion": identificador,
            "items": [
                {
                    **_Terna(clasificado.item),
                    "ejecutable": clasificado.ejecutable,
                    "motivo": clasificado.motivo.value if clasificado.motivo is not None else None,
                    "detalle": clasificado.detalle,
                    "es_propio": clasificado.es_propio,
                }
                for clasificado in clasificacion.items
            ],
            "totales": {"ejecutables": len(clasificacion.ejecutables), "bloqueados": len(clasificacion.bloqueados)},
        }

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_confirmacion_revocacion']}", dependencies=[Depends(proteccion)])
    def ConfirmarRevocacion(solicitud: SolicitudConfirmacionRevocacion, contexto=Depends(vertical)):
        """Consume la confirmación vigente y revoca el lote una sola vez."""
        items = _ItemsDeDominio(solicitud.items, limites)
        clasificacion = almacen.Confirmar(
            contexto.identidad.principal.identificador, solicitud.id_confirmacion, HuellaRevocacion(items)
        )
        if not isinstance(clasificacion, ClasificacionRevocacion):
            raise ErrorConflicto(CODIGO_CONFIRMACION_NO_VIGENTE, MENSAJE_CONFIRMACION_NO_VIGENTE)
        try:
            reporte = _Pipeline(contexto).ProcesarLote(items, contexto.identidad)
        except ErrorDominio as excepcion:
            raise ErrorSolicitudNoValida(str(excepcion)) from excepcion
        InvalidarInventario(contexto, [linea.item.objeto for linea in reporte.lineas if linea.se_intento])
        return {
            "lineas": [
                {
                    **_Terna(linea.item),
                    "estado": linea.estado.value,
                    "detalle": linea.detalle,
                    "motivo": linea.motivo.value if linea.motivo is not None else None,
                    "es_propio": linea.es_propio,
                    "origen": linea.origen,
                    "identidad_ejecucion": linea.identidad_ejecucion,
                    "ya_no_vigente": linea.ya_no_vigente,
                }
                for linea in reporte.lineas
            ],
            "totales": {estado.value: cantidad for estado, cantidad in reporte.totales_por_estado.items()},
            "ya_no_vigentes": len(reporte.ya_no_vigentes),
        }
