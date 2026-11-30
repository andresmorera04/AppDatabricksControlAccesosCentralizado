"""El broker aplica la misma regla que el pre-flight (change `ui-uso-real`, 2.5).

Spec `app-broker-grants`: autoridad de administración (directa, heredada o por
pertenencia a `admins`), revalidación en cada escritura, sin estado entre
llamantes y nunca en el plano de datos.
"""

import pytest

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.errores import ErrorPrivilegiosInsuficientes
from control_accesos.canales.reales.entrada_acl import OtorgamientoParaAutoridad
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.pipeline.pre_flight import PreFlight
from control_accesos.resolucion.autorizador_broker import AutorizadorBroker
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

WAREHOUSE = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
TABLA = ObjetoSecurable("c.e.t", TipoObjeto.TABLA_DELTA)
DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
ITEM = ItemGrant(DESTINO, "CAN_USE", WAREHOUSE)


class CanalConHeredados(CanalControlSimulado):
    """Canal del SP cuya autoridad solo llega como entrada heredada."""

    def __init__(self, grupo="admins"):
        super().__init__()
        self.grupo = grupo

    def ListarGrantsParaAutoridad(self, objeto):
        return [
            OtorgamientoParaAutoridad(
                principal=Principal(self.grupo, TipoPrincipal.GRUPO),
                privilegio="CAN_MANAGE",
                objeto=objeto,
                origen=OrigenPrivilegio.HEREDADO,
                heredado_de="/sql/warehouses/",
            )
        ]


def _Identidad(*grupos, usuario="caller@example.com"):
    return IdentidadLlamante(
        principal=Principal(usuario, TipoPrincipal.USUARIO),
        grupos=tuple(Grupo(identificador=g, nombre=g) for g in grupos),
    )


def _Componer(canal):
    resolutor = ResolutorPrivilegiosEfectivos(
        canal_datos=CanalDatosSimulado(), canal_control=canal
    )
    politicas = CrearPoliticasAutoridad(ConfiguracionApp.Cargar())
    autorizador = AutorizadorBroker(canal, resolutor, politicas=politicas)
    return autorizador, PreFlight(resolutor_privilegios=resolutor, politicas=politicas)


def _Operaciones(canal):
    return [operacion.operacion for operacion in canal.operaciones_ejecutadas]


def TestAdministradorConAutoridadHeredadaEscribe():
    canal = CanalConHeredados()
    autorizador, _ = _Componer(canal)

    autorizador.EjecutarOtorgamiento(ITEM, _Identidad("admins"))

    assert _Operaciones(canal) == ["otorgar"]


def TestAdministradorSinEntradaEnLaAclEscribe():
    canal = CanalControlSimulado()
    autorizador, _ = _Componer(canal)

    autorizador.EjecutarOtorgamiento(ITEM, _Identidad("admins"))

    assert _Operaciones(canal) == ["otorgar"]


@pytest.mark.parametrize("grupos", [(), ("equipo",), ("metastore admins",)])
def TestSinAutoridadNoLlegaAlCanalDelSp(grupos):
    canal = CanalConHeredados()
    autorizador, _ = _Componer(canal)

    with pytest.raises(ErrorPrivilegiosInsuficientes, match="ni directo ni heredado"):
        autorizador.EjecutarOtorgamiento(ITEM, _Identidad(*grupos))

    assert _Operaciones(canal) == []


def TestPerderLaPertenenciaBloqueaLaSiguienteEscritura():
    canal = CanalControlSimulado()
    autorizador, _ = _Componer(canal)
    autorizador.EjecutarOtorgamiento(ITEM, _Identidad("admins"))

    with pytest.raises(ErrorPrivilegiosInsuficientes):
        autorizador.EjecutarOtorgamiento(ITEM, _Identidad())

    assert _Operaciones(canal) == ["otorgar"]


def TestSinEstadoCompartidoEntreLlamantes():
    canal = CanalControlSimulado()
    autorizador, _ = _Componer(canal)
    autorizador.EjecutarOtorgamiento(ITEM, _Identidad("admins"))

    with pytest.raises(ErrorPrivilegiosInsuficientes):
        autorizador.EjecutarRevocacion(
            ITEM, _Identidad("equipo", usuario="otro@example.com")
        )

    assert _Operaciones(canal) == ["otorgar"]


def TestElPlanoDeDatosNuncaSeEjecutaPorElBroker():
    canal = CanalControlSimulado()
    autorizador, _ = _Componer(canal)

    with pytest.raises(ErrorPrivilegiosInsuficientes):
        autorizador.EjecutarOtorgamiento(
            ItemGrant(DESTINO, "SELECT", TABLA), _Identidad("admins")
        )

    assert _Operaciones(canal) == []


@pytest.mark.parametrize("grupos", [("admins",), ("equipo",), ()])
@pytest.mark.parametrize("canal", [CanalConHeredados, CanalControlSimulado])
def TestMismaDecisionQueElPreFlight(grupos, canal):
    autorizador, pre_flight = _Componer(canal())
    identidad = _Identidad(*grupos)

    previsualizado = bool(pre_flight.Clasificar([ITEM], identidad).items_ejecutables)

    assert autorizador.ValidarAutoridad(identidad, WAREHOUSE) is previsualizado
