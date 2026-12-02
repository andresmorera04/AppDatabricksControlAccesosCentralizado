"""Pruebas unitarias del controlador con la selección por petición (tarea 6.2).

Change `fronted-mejorado-base`, design.md D3. Con el API, cada petición trae
la selección completa: el controlador ya no la acumula entre interacciones
(como hacía con Streamlit), sino que la recibe de una vez y conserva las
validaciones, la huella canónica y la presentación existentes.

- `AplicarSeleccion` reemplaza la selección entera (sin acumular);
- `Huella` devuelve la huella canónica, independiente del orden;
- `PrevisualizarClasificacion` devuelve la clasificación y sus filas, para
  que el API la guarde en el almacén de previsualizaciones;
- `EjecutarConfirmada` ejecuta la selección cuando el API ya consumió la
  confirmación, y devuelve las filas del reporte y los totales del lote.
"""

import pytest

from control_accesos.autenticacion.modelos import IdentidadLlamante
from control_accesos.dominio.enumeraciones import EstadoItem, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.pipeline.pre_flight import ClasificacionPreFlight
from control_accesos.pipeline.reporte_lote import ReporteLoteGrant
from control_accesos.pipeline.reportador import (
    TRAZABILIDAD_ITINERARIO_COMPLETO,
    LineaReporte,
    ReporteGrant,
)
from control_accesos.ui.controlador import ControladorGrantsUi
from control_accesos.ui.estado_sesion import EstadoSesionGrantsUi
from control_accesos.ui.presentador import PresentadorGrantsUi
from control_accesos.ui.servicio_solicitud import ErrorSolicitudUi, ServicioSolicitudGrantsUi

LLAMANTE = Principal("caller@example.com", TipoPrincipal.USUARIO)
ANA = Principal("ana@example.com", TipoPrincipal.USUARIO)
BETO = Principal("beto@example.com", TipoPrincipal.USUARIO)
VENTAS = ObjetoSecurable("ventas", TipoObjeto.CATALOGO)
FINANZAS = ObjetoSecurable("finanzas", TipoObjeto.CATALOGO)


class DescubrimientoVacio:
    def DescubrirPrincipales(self):
        return ()


class DisponibilidadPassthrough:
    def Evaluar(self, objetos, privilegios, identidad):
        return ()


class PrevisualizacionEspia:
    """Clasifica todo como ejecutable y guarda la solicitud recibida."""

    def __init__(self):
        self.solicitudes = []

    def Previsualizar(self, solicitud, identidad):
        self.solicitudes.append(solicitud)
        items = tuple(solicitud.NormalizarAItems()) if hasattr(solicitud, "NormalizarAItems") else tuple(
            ItemGrant(principal=solicitud.principal, privilegio=p, objeto=solicitud.objeto)
            for p in solicitud.privilegios
        )
        return ClasificacionPreFlight(items_ejecutables=items, items_bloqueados=(), mensajes_por_item={})


class EjecucionEspia:
    def __init__(self, reporte):
        self._reporte = reporte
        self.solicitudes = []

    def Ejecutar(self, solicitud, identidad_llamante=None):
        self.solicitudes.append(solicitud)
        return self._reporte


def _Linea(principal, objeto, privilegio="SELECT"):
    return LineaReporte(
        item=ItemGrant(principal=principal, privilegio=privilegio, objeto=objeto),
        estado=EstadoItem.OTORGADO,
        detalle=None,
        trazabilidad=TRAZABILIDAD_ITINERARIO_COMPLETO,
    )


def _Controlador(reporte=None):
    previsualizacion = PrevisualizacionEspia()
    ejecucion = EjecucionEspia(reporte or ReporteGrant(lineas=(_Linea(ANA, VENTAS),)))
    controlador = ControladorGrantsUi(
        servicio_descubrimiento=DescubrimientoVacio(),
        servicio_solicitud=ServicioSolicitudGrantsUi(),
        servicio_disponibilidad=DisponibilidadPassthrough(),
        servicio_previsualizacion=previsualizacion,
        servicio_ejecucion=ejecucion,
        presentador=PresentadorGrantsUi(),
        consultora=ConsultoraMatrizPrivilegios(),
    )
    return controlador, previsualizacion, ejecucion


IDENTIDAD = IdentidadLlamante(principal=LLAMANTE)


def TestAplicarSeleccionYHuellaCanonica():
    """La huella es la canónica del estado de sesión e independiente del orden."""
    controlador, _, _ = _Controlador()

    controlador.AplicarSeleccion([ANA], [VENTAS], ["SELECT", "MODIFY"])

    assert controlador.Huella() == EstadoSesionGrantsUi.Huella([ANA], [VENTAS], ["MODIFY", "SELECT"])


def TestAplicarSeleccionReemplazaSinAcumular():
    """Una segunda selección reemplaza por completo a la primera."""
    controlador, _, _ = _Controlador()
    controlador.AplicarSeleccion([ANA], [VENTAS], ["SELECT"])

    controlador.AplicarSeleccion([BETO], [FINANZAS], ["USE CATALOG"])

    assert controlador.Huella() == EstadoSesionGrantsUi.Huella([BETO], [FINANZAS], ["USE CATALOG"])


def TestPrevisualizarClasificacionDevuelveClasificacionYFilas():
    """La previsualización devuelve la clasificación del pre-flight y sus filas."""
    controlador, previsualizacion, _ = _Controlador()
    controlador.AplicarSeleccion([ANA], [VENTAS], ["SELECT"])

    clasificacion, filas = controlador.PrevisualizarClasificacion(IDENTIDAD)

    assert len(clasificacion.items_ejecutables) == 1
    assert [(f.principal_identificador, f.objeto_identificador, f.estado) for f in filas] == [
        ("ana@example.com", "ventas", "ejecutable")
    ]
    assert len(previsualizacion.solicitudes) == 1


def TestPrevisualizarSeleccionInvalidaLanzaErrorDeSolicitud():
    """Las validaciones del servicio de solicitud se conservan."""
    controlador, _, _ = _Controlador()
    controlador.AplicarSeleccion([ANA], [VENTAS], ["CAN_USE"])

    with pytest.raises(ErrorSolicitudUi):
        controlador.PrevisualizarClasificacion(IDENTIDAD)


def TestEjecutarConfirmadaUnoAUno():
    """La ejecución confirmada devuelve las filas del reporte, sin totales en 1 a 1."""
    controlador, _, ejecucion = _Controlador()
    controlador.AplicarSeleccion([ANA], [VENTAS], ["SELECT"])

    filas, totales = controlador.EjecutarConfirmada(IDENTIDAD)

    assert [f.estado for f in filas] == ["otorgado"]
    assert totales is None
    assert len(ejecucion.solicitudes) == 1


def TestEjecutarConfirmadaLoteDevuelveTotales():
    """En un lote, la ejecución confirmada devuelve también los totales por estado."""
    lineas = (_Linea(ANA, VENTAS), _Linea(ANA, FINANZAS))
    reporte = ReporteLoteGrant(
        lineas=lineas,
        total_items=2,
        totales_por_estado={EstadoItem.OTORGADO: 2, EstadoItem.FALLIDO: 0,
                            EstadoItem.PRIVILEGIOS_INSUFICIENTES: 0},
    )
    controlador, _, _ = _Controlador(reporte)
    controlador.AplicarSeleccion([ANA], [VENTAS, FINANZAS], ["SELECT"])

    filas, totales = controlador.EjecutarConfirmada(IDENTIDAD)

    assert len(filas) == 2
    assert totales["total_items"] == 2


def TestEjecutarConfirmadaNoDependeDelEstadoInterno():
    """La confirmación la consume el API: el controlador ejecuta sin estado previo."""
    controlador, _, ejecucion = _Controlador()
    controlador.AplicarSeleccion([ANA], [VENTAS], ["SELECT"])

    controlador.EjecutarConfirmada(IDENTIDAD)

    assert len(ejecucion.solicitudes) == 1
