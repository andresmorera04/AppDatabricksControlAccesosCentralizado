"""Operaciones de resolución de nombres (change `fronted-mejorado-seleccion`, tarea 5.2).

Design.md D11: resolver nombres de principals y de objetos. Usan POST por el
tamaño del cuerpo, pero son de **solo lectura**: no llevan la protección de
escritura de permisos y nunca ejecutan grants. Devuelven un resultado por
nombre, en el orden recibido. Una lista por encima del máximo por operación
se rechaza (422) sin consultar el workspace.
"""

from fastapi import Depends

from control_accesos.api.errores import ErrorSolicitudNoValida
from control_accesos.api.esquemas import (
    SolicitudResolucionObjetos,
    SolicitudResolucionObjetosSinTipo,
    SolicitudResolucionPrincipales,
)
from control_accesos.seleccion.errores import ErrorSeleccionNombres

MENSAJE_RESOLUCION_NO_DISPONIBLE = "La resolución de nombres no está disponible en esta sesión."


def _Resolucion(contexto):
    """Servicio de resolución de la vertical de la petición."""
    resolucion = getattr(contexto.vertical, "resolucion", None)
    if resolucion is None:
        raise ErrorSolicitudNoValida(MENSAJE_RESOLUCION_NO_DISPONIBLE)
    return resolucion


def RegistrarRutasResolucion(aplicacion, rutas_api):
    """Registra las operaciones de resolución de nombres.

    Args:
        aplicacion (FastAPI): con `state.dependencia_vertical` ya registrada.
        rutas_api (dict): atributo `api` de la configuración.
    """
    prefijo = rutas_api["prefijo"]
    vertical = aplicacion.state.dependencia_vertical

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_resolucion_principales']}")
    def ResolverPrincipales(solicitud: SolicitudResolucionPrincipales, contexto=Depends(vertical)):
        """Resuelve nombres de principals de tipos mixtos."""
        try:
            return {"resultados": _Resolucion(contexto).ResolverPrincipales(solicitud.nombres)}
        except ErrorSeleccionNombres as error:
            raise ErrorSolicitudNoValida(str(error)) from error

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_resolucion_objetos']}")
    def ResolverObjetos(solicitud: SolicitudResolucionObjetos, contexto=Depends(vertical)):
        """Resuelve nombres de objetos de un grupo de tipo."""
        try:
            return {"resultados": _Resolucion(contexto).ResolverObjetos(solicitud.nombres, solicitud.grupo)}
        except ErrorSeleccionNombres as error:
            raise ErrorSolicitudNoValida(str(error)) from error

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_resolucion_objetos_sin_tipo']}")
    def ResolverObjetosSinTipo(solicitud: SolicitudResolucionObjetosSinTipo, contexto=Depends(vertical)):
        """Resuelve nombres de objetos sin tipo (change `fronted-mejorado-revocar`)."""
        try:
            return {"resultados": _Resolucion(contexto).ResolverObjetosSinTipo(solicitud.nombres)}
        except ErrorSeleccionNombres as error:
            raise ErrorSolicitudNoValida(str(error)) from error
