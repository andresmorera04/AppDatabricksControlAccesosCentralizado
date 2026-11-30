"""Política delegada del plano de datos (change `ui-uso-real`, tarea 3.1, D5).

Ningún ítem se bloquea por falta del privilegio: decide Unity Catalog. Los
otorgamientos consultados solo producen una indicación orientativa.
"""

import json
from pathlib import Path

import pytest

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import (
    EstadoItem,
    Plano,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.pipeline.pre_flight import PreFlight
from control_accesos.resolucion.errores import ErrorConfiguracionPoliticaAutoridad
from control_accesos.resolucion.politicas import (
    BaseAutoridad,
    CrearPoliticasAutoridad,
    IndicacionAutoridad,
    PoliticaDecisionDelegada,
)
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

RAIZ = Path(__file__).resolve().parents[2]
USUARIO = "caller@example.com"
TABLA = ObjetoSecurable("c.e.t", TipoObjeto.TABLA_DELTA)
DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
ITEM = ItemGrant(DESTINO, "SELECT", TABLA)


class CanalQueFalla(CanalDatosSimulado):
    def ListarGrantsVigentes(self, objeto):
        raise RuntimeError("TABLE_OR_VIEW_NOT_FOUND")


class RegistroErrores:
    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, **datos):
        self.registros.append((str(excepcion), datos))


def _Identidad(*grupos):
    return IdentidadLlamante(
        principal=Principal(USUARIO, TipoPrincipal.USUARIO),
        grupos=tuple(Grupo(identificador=g, nombre=g) for g in grupos),
    )


def _Clasificar(canal_datos, items=(ITEM,), identidad=None, errores=None):
    resolutor = ResolutorPrivilegiosEfectivos(
        canal_datos=canal_datos,
        canal_control=CanalControlSimulado(),
        registrador_errores=errores,
    )
    return PreFlight(
        resolutor_privilegios=resolutor,
        politicas=CrearPoliticasAutoridad(ConfiguracionApp.Cargar()),
    ).Clasificar(list(items), identidad or _Identidad())


def _CanalCon(otorgatario, privilegio):
    canal = CanalDatosSimulado()
    canal.ConfigurarGrantsVigentes(
        TABLA,
        [ItemGrant(Principal(otorgatario, TipoPrincipal.GRUPO), privilegio, TABLA)],
    )
    return canal


def TestLaAppDelegaElPlanoDeDatos():
    politicas = CrearPoliticasAutoridad(ConfiguracionApp.Cargar())

    assert isinstance(politicas.ParaPlano(Plano.DATOS), PoliticaDecisionDelegada)


def TestSinOtorgamientoVisibleElItemSigueEjecutable():
    clasificacion = _Clasificar(CanalDatosSimulado())

    assert clasificacion.items_ejecutables == (ITEM,)
    decision = clasificacion.decisiones_por_item[ITEM]
    assert decision.base is BaseAutoridad.DECIDE_UNITY_CATALOG
    assert decision.indicacion is IndicacionAutoridad.NO_DETERMINADA


@pytest.mark.parametrize("otorgatario", [USUARIO, "equipo"])
def TestOtorgamientoDeAutoridadConfirmaLaIndicacion(otorgatario):
    clasificacion = _Clasificar(
        _CanalCon(otorgatario, "MANAGE"), identidad=_Identidad("equipo")
    )

    assert clasificacion.decisiones_por_item[ITEM].indicacion is (
        IndicacionAutoridad.CONFIRMADA
    )


@pytest.mark.parametrize(
    "grupo", ["admins", "metastore admins", "account admins"]
)
def TestNingunRolAdministrativoSeDetectaNiSeAtribuye(grupo):
    """Observación D2b: la autoridad de esos roles la decide Unity Catalog."""
    clasificacion = _Clasificar(CanalDatosSimulado(), identidad=_Identidad(grupo))

    assert clasificacion.decisiones_por_item[ITEM].indicacion is (
        IndicacionAutoridad.NO_DETERMINADA
    )
    assert clasificacion.items_ejecutables == (ITEM,)


def TestElBloqueoPorLaMatrizSeConserva():
    invalido = ItemGrant(DESTINO, "CAN_USE", TABLA)

    clasificacion = _Clasificar(CanalDatosSimulado(), items=[invalido, ITEM])

    assert clasificacion.items_ejecutables == (ITEM,)
    assert clasificacion.items_bloqueados[0].estado is EstadoItem.FALLIDO


def TestConsultaFallidaSeRegistraYNoBloquea():
    errores = RegistroErrores()

    clasificacion = _Clasificar(CanalQueFalla(), errores=errores)

    assert clasificacion.items_ejecutables == (ITEM,)
    assert clasificacion.decisiones_por_item[ITEM].indicacion is (
        IndicacionAutoridad.NO_DETERMINADA
    )
    assert errores.registros


def TestSinIdentidadNadaEsEjecutable():
    resolutor = ResolutorPrivilegiosEfectivos(
        canal_datos=CanalDatosSimulado(), canal_control=CanalControlSimulado()
    )
    clasificacion = PreFlight(
        resolutor_privilegios=resolutor,
        politicas=CrearPoliticasAutoridad(ConfiguracionApp.Cargar()),
    ).Clasificar([ITEM], None)

    assert not clasificacion.items_ejecutables


@pytest.mark.parametrize("valor", [None, [], "MANAGE"])
def TestLaConfirmacionSinPrivilegiosConfiguradosEsError(tmp_path, valor):
    atributos = json.loads(
        (RAIZ / "config" / "app_properties.json").read_text(encoding="utf-8")
    )
    if valor is None:
        del atributos["privilegios_confirmacion_autoridad_datos"]
    else:
        atributos["privilegios_confirmacion_autoridad_datos"] = valor
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps(atributos), encoding="utf-8")

    with pytest.raises(ErrorConfiguracionPoliticaAutoridad):
        CrearPoliticasAutoridad(ConfiguracionApp.Cargar(ruta))
