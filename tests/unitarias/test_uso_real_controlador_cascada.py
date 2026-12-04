"""Controlador: cascada de contenedores y principal elegido (`ui-uso-real`, 5.1).

Observaciones 1 y 4 de H5.
"""

import pytest

from control_accesos.autenticacion.modelos import IdentidadLlamante
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import (
    ItemGrant,
    ObjetoSecurable,
    Principal,
    SolicitudGrant,
    SolicitudLoteGrant,
)
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.pipeline.pre_flight import ClasificacionPreFlight
from control_accesos.ui.controlador import ControladorGrantsUi
from control_accesos.ui.estado_sesion import EstadoSesionGrantsUi
from control_accesos.ui.presentador import PresentadorGrantsUi
from control_accesos.ui.servicio_solicitud import (
    ErrorSolicitudUi,
    ServicioSolicitudGrantsUi,
)

LLAMANTE = IdentidadLlamante(
    principal=Principal("caller@example.com", TipoPrincipal.USUARIO)
)
PRIMERO = Principal("primero@example.com", TipoPrincipal.USUARIO)
SEGUNDO = Principal("segundo@example.com", TipoPrincipal.USUARIO)
GRUPO = Principal("equipo", TipoPrincipal.GRUPO)
SP = Principal("11111111-1111-1111-1111-111111111111", TipoPrincipal.SERVICE_PRINCIPAL)
TABLA = ObjetoSecurable("ventas.oro.t1", TipoObjeto.TABLA_DELTA)
OTRA_TABLA = ObjetoSecurable("ventas.oro.t2", TipoObjeto.TABLA_DELTA)


class Descubrimiento:
    def DescubrirUsuarios(self):
        return (PRIMERO, SEGUNDO)

    def DescubrirGrupos(self):
        return (GRUPO,)

    def DescubrirServicePrincipals(self):
        return (SP,)

    def DescubrirCatalogos(self):
        return tuple(
            ObjetoSecurable(n, TipoObjeto.CATALOGO) for n in ("ventas", "vacio")
        )

    def DescubrirEsquemas(self, catalogo):
        if catalogo == "vacio":
            return ()
        return (ObjetoSecurable(f"{catalogo}.oro", TipoObjeto.ESQUEMA),)

    def DescubrirTablas(self, catalogo, esquema):
        return (TABLA, OTRA_TABLA)


class Previsualizacion:
    def Previsualizar(self, solicitud, identidad):
        principales = getattr(solicitud, "principales", None) or (
            solicitud.principal,
        )
        return ClasificacionPreFlight(
            items_ejecutables=tuple(
                ItemGrant(p, "SELECT", TABLA) for p in principales
            ),
            items_bloqueados=(),
        )


def _Controlador(estado=None):
    consultora = ConsultoraMatrizPrivilegios()
    return ControladorGrantsUi(
        servicio_descubrimiento=Descubrimiento(),
        servicio_solicitud=ServicioSolicitudGrantsUi(consultora=consultora),
        servicio_disponibilidad=object(),
        servicio_previsualizacion=Previsualizacion(),
        servicio_ejecucion=object(),
        presentador=PresentadorGrantsUi(),
        consultora=consultora,
        estado=estado,
    )


def _Seleccionar(controlador, principales=(SEGUNDO,), objetos=(TABLA,)):
    controlador.SeleccionarTipo(TipoObjeto.TABLA_DELTA)
    controlador.SeleccionarCatalogo("ventas")
    controlador.SeleccionarEsquema("oro")
    controlador.SeleccionarObjetos(objetos)
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales(principales)


def TestCatalogosYEsquemasComoOpciones():
    controlador = _Controlador()

    assert controlador.ListarCatalogos() == ("ventas", "vacio")
    assert controlador.ListarEsquemas("ventas") == ("oro",)
    assert controlador.ListarEsquemas("vacio") == ()
    assert controlador.ListarEsquemas(None) == ()
    assert controlador.PuedeEjecutar()


@pytest.mark.parametrize(
    "tipo, esperados",
    [
        (TipoObjeto.CATALOGO, ()),
        (TipoObjeto.SQL_WAREHOUSE, ()),
        (TipoObjeto.ESQUEMA, ("catalogo",)),
        (TipoObjeto.TABLA_DELTA, ("catalogo", "esquema")),
        (TipoObjeto.VOLUMEN, ("catalogo", "esquema")),
        (TipoObjeto.MODELO_ML, ("catalogo", "esquema")),
    ],
)
def TestContenedoresRequeridosPorTipo(tipo, esperados):
    assert _Controlador().ContenedoresRequeridos(tipo) == esperados


@pytest.mark.parametrize(
    "tipo, esperados",
    [
        (TipoPrincipal.USUARIO, (PRIMERO, SEGUNDO)),
        (TipoPrincipal.GRUPO, (GRUPO,)),
        (TipoPrincipal.SERVICE_PRINCIPAL, (SP,)),
    ],
)
def TestPrincipalesFiltradosPorTipo(tipo, esperados):
    assert _Controlador().ListarPrincipales(tipo) == esperados


def TestLaSolicitudUsaElPrincipalElegido():
    controlador = _Controlador()
    _Seleccionar(controlador, principales=(SEGUNDO,))

    solicitud = controlador.ConstruirSolicitud()

    assert isinstance(solicitud, SolicitudGrant)
    assert solicitud.principal == SEGUNDO


def TestVariosPrincipalesSobreUnObjeto():
    controlador = _Controlador()
    _Seleccionar(controlador, principales=(PRIMERO, SEGUNDO))

    solicitud = controlador.ConstruirSolicitud()

    assert isinstance(solicitud, SolicitudLoteGrant)
    filas = controlador.Previsualizar(LLAMANTE)
    assert {f.principal_identificador for f in filas} == {
        PRIMERO.identificador, SEGUNDO.identificador,
    }


def TestNaMDeUnMismoTipoSeAcepta():
    """Change `fronted-mejorado-seleccion`: N a M de un mismo tipo construye un lote."""
    controlador = _Controlador()
    _Seleccionar(
        controlador, principales=(PRIMERO, SEGUNDO), objetos=(TABLA, OTRA_TABLA)
    )

    solicitud = controlador.ConstruirSolicitud()

    assert isinstance(solicitud, SolicitudLoteGrant)
    assert len(solicitud.NormalizarAItems()) == 4


@pytest.mark.parametrize(
    "cambio",
    [
        lambda c: c.SeleccionarCatalogo("vacio"),
        lambda c: c.SeleccionarEsquema("otro"),
        lambda c: c.SeleccionarTipo(TipoObjeto.VOLUMEN),
        lambda c: c.SeleccionarTipoPrincipal(TipoPrincipal.GRUPO),
    ],
)
def TestElCambioDeUnPadreDescartaDependientesEInvalida(cambio):
    estado = EstadoSesionGrantsUi()
    controlador = _Controlador(estado)
    controlador.SeleccionarTipoPrincipal(TipoPrincipal.USUARIO)
    _Seleccionar(controlador)
    controlador.Previsualizar(LLAMANTE)
    assert controlador.PrevisualizacionVigente(LLAMANTE)

    cambio(controlador)

    assert controlador.PrevisualizacionVigente(LLAMANTE) is None
    with pytest.raises(ErrorSolicitudUi):
        controlador.ConstruirSolicitud()


def TestReaplicarLaMismaSeleccionNoInvalida():
    """Cada interacción recompone el controlador y reaplica la selección."""
    estado = EstadoSesionGrantsUi()
    primero = _Controlador(estado)
    _Seleccionar(primero)
    primero.Previsualizar(LLAMANTE)

    segundo = _Controlador(estado)
    _Seleccionar(segundo)

    assert segundo.PrevisualizacionVigente(LLAMANTE)


def TestVolverALaSeleccionAnteriorExigeNuevaPrevisualizacion():
    estado = EstadoSesionGrantsUi()
    controlador = _Controlador(estado)
    _Seleccionar(controlador)
    controlador.Previsualizar(LLAMANTE)
    _Seleccionar(controlador, principales=(PRIMERO,))
    assert controlador.PrevisualizacionVigente(LLAMANTE) is None

    _Seleccionar(controlador)

    assert controlador.PrevisualizacionVigente(LLAMANTE) is None
