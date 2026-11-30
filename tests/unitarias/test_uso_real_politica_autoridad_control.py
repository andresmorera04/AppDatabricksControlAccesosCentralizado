"""Políticas de autoridad del plano de control (change `ui-uso-real`, tarea 2.3).

D1: coincidencia exacta (ruta CLI/lote) y autoridad de administración (App).
D2: nivel de administración directo o heredado, propietario o pertenencia al
grupo de administradores del workspace; ningún otro rol autoriza.
"""

from types import SimpleNamespace

import pytest

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import Plano, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio
from control_accesos.resolucion.politicas import (
    BaseAutoridad,
    PoliticaAdministracion,
    PoliticaCoincidenciaExacta,
)
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

USUARIO = "usuario@example.com"
ADMINISTRADORES = "admins"
NIVELES = ("CAN_MANAGE", "IS_OWNER")
WAREHOUSE = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)


class CanalConHerencia(CanalControlSimulado):
    """Canal de control cuyo listado de autoridad incluye heredados."""

    def __init__(self, otorgamientos=()):
        super().__init__()
        self.otorgamientos = list(otorgamientos)

    def ListarGrantsParaAutoridad(self, objeto):
        return list(self.otorgamientos)

    def ListarGrantsVigentes(self, objeto):
        """El listado vigente, como en el canal real, omite lo heredado."""
        return [
            o for o in self.otorgamientos
            if o.origen is not OrigenPrivilegio.HEREDADO
        ]


def _Otorgamiento(otorgatario, nivel, origen=OrigenPrivilegio.DIRECTO):
    return SimpleNamespace(
        principal=Principal(otorgatario, TipoPrincipal.GRUPO),
        privilegio=nivel,
        objeto=WAREHOUSE,
        origen=origen,
        heredado_de="/sql/warehouses/" if origen is OrigenPrivilegio.HEREDADO else None,
    )


def _Identidad(*grupos):
    return IdentidadLlamante(
        principal=Principal(USUARIO, TipoPrincipal.USUARIO),
        grupos=tuple(
            Grupo(identificador=f"id-{nombre}", nombre=nombre) for nombre in grupos
        ),
    )


def _Decidir(politica, identidad, otorgamientos=(), privilegio="CAN_USE"):
    resolutor = ResolutorPrivilegiosEfectivos(
        canal_datos=CanalDatosSimulado(),
        canal_control=CanalConHerencia(otorgamientos),
    )
    vista = politica.ResolverVista(resolutor, identidad, WAREHOUSE)
    return politica.Decidir(identidad, vista, privilegio)


def _Administracion():
    return PoliticaAdministracion(NIVELES, ADMINISTRADORES)


@pytest.mark.parametrize("nivel", NIVELES)
def TestNivelDeAdministracionDirectoAutoriza(nivel):
    decision = _Decidir(
        _Administracion(), _Identidad(), [_Otorgamiento(USUARIO, nivel)]
    )

    assert decision.autorizado
    assert decision.base is BaseAutoridad.ADMINISTRACION_DIRECTA
    assert decision.otorgatario == USUARIO


def TestNivelHeredadoPorUnGrupoAutoriza():
    decision = _Decidir(
        _Administracion(),
        _Identidad("equipo"),
        [_Otorgamiento("equipo", "CAN_MANAGE", OrigenPrivilegio.HEREDADO)],
    )

    assert decision.autorizado
    assert decision.base is BaseAutoridad.ADMINISTRACION_HEREDADA
    assert decision.otorgatario == "equipo"


def TestElOrigenDirectoPrevaleceSobreElHeredado():
    decision = _Decidir(
        _Administracion(),
        _Identidad(ADMINISTRADORES),
        [
            _Otorgamiento(USUARIO, "IS_OWNER"),
            _Otorgamiento(ADMINISTRADORES, "CAN_MANAGE", OrigenPrivilegio.HEREDADO),
        ],
    )

    assert decision.base is BaseAutoridad.ADMINISTRACION_DIRECTA


def TestAdministradorSinEntradaEnLaAclQuedaAutorizado():
    decision = _Decidir(_Administracion(), _Identidad(ADMINISTRADORES))

    assert decision.autorizado
    assert decision.base is BaseAutoridad.GRUPO_ADMINISTRADORES
    assert decision.otorgatario == ADMINISTRADORES


@pytest.mark.parametrize(
    "grupos", [(), ("account admins",), ("metastore admins",), ("equipo",)]
)
def TestSoloElPrivilegioSolicitadoNoAutoriza(grupos):
    """Ni el propio privilegio ni otros roles dan autoridad de administración."""
    decision = _Decidir(
        _Administracion(),
        _Identidad(*grupos),
        [_Otorgamiento(USUARIO, "CAN_USE")],
    )

    assert not decision.autorizado
    assert decision.privilegio_faltante == "CAN_MANAGE"
    assert "ni directo ni heredado" in decision.explicacion
    assert ADMINISTRADORES in decision.explicacion


def TestOtroRolAutorizaSoloSiAdministraElObjeto():
    decision = _Decidir(
        _Administracion(),
        _Identidad("metastore admins"),
        [_Otorgamiento("metastore admins", "CAN_MANAGE")],
    )

    assert decision.autorizado


def TestLecturaDenegadaNoAutorizaNiSiquieraAUnAdministrador():
    vista = SimpleNamespace(FueConsultaExitosa=False, otorgamientos=())

    decision = _Administracion().Decidir(
        _Identidad(ADMINISTRADORES), vista, "CAN_USE"
    )

    assert not decision.autorizado


def TestCoincidenciaExactaExigeElPrivilegioSolicitado():
    politica = PoliticaCoincidenciaExacta()

    con_privilegio = _Decidir(
        politica, _Identidad(), [_Otorgamiento(USUARIO, "CAN_USE")]
    )
    sin_privilegio = _Decidir(
        politica, _Identidad(ADMINISTRADORES), [_Otorgamiento(USUARIO, "CAN_MANAGE")]
    )

    assert con_privilegio.autorizado
    assert con_privilegio.base is BaseAutoridad.COINCIDENCIA_EXACTA
    assert not sin_privilegio.autorizado
    # La autoridad nombrada es la que realmente se comprobó.
    assert sin_privilegio.privilegio_faltante == "CAN_USE"
    assert sin_privilegio.explicacion is None


def TestElSelectorPorDefectoUsaCoincidenciaExactaEnAmbosPlanos():
    from control_accesos.resolucion.politicas import PoliticasAutoridad

    politicas = PoliticasAutoridad.PorDefecto()

    for plano in Plano:
        assert isinstance(politicas.ParaPlano(plano), PoliticaCoincidenciaExacta)
