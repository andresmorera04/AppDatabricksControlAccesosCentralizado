"""Base de la autoridad en la bitácora del modo broker (change `ui-uso-real`, 2.6).

Spec `app-broker-grants`, "Trazabilidad de la base de autoridad en modo broker".
"""

import pytest

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.reales.entrada_acl import OtorgamientoParaAutoridad
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.pipeline.pipeline_grants import PipelineGrants
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

USUARIO = "caller@example.com"
DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
WAREHOUSE = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
OTRO_WAREHOUSE = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)


class CanalConHeredados(CanalControlSimulado):
    def ListarGrantsParaAutoridad(self, objeto):
        return [
            OtorgamientoParaAutoridad(
                principal=Principal("equipo", TipoPrincipal.GRUPO),
                privilegio="CAN_MANAGE",
                objeto=objeto,
                origen=OrigenPrivilegio.HEREDADO,
                heredado_de="/sql/warehouses/",
            )
        ]


class BitacoraFalsa:
    def __init__(self):
        self.eventos = []

    def Registrar(self, **evento):
        self.eventos.append(evento)


def _Procesar(canal, grupo, identidad_ejecucion="app", lote=False):
    bitacora = BitacoraFalsa()
    canal_datos = CanalDatosSimulado()
    politicas = CrearPoliticasAutoridad(ConfiguracionApp.Cargar())
    identidad = IdentidadLlamante(
        principal=Principal(USUARIO, TipoPrincipal.USUARIO),
        grupos=(Grupo(identificador=grupo, nombre=grupo),),
    )
    pipeline = PipelineGrants(
        canal_datos=canal_datos,
        canal_control=canal,
        identidad_llamante=identidad,
        resolutor_privilegios=ResolutorPrivilegiosEfectivos(
            canal_datos=canal_datos, canal_control=canal
        ),
        registrador_eventos=bitacora,
        identidad_ejecucion=identidad_ejecucion,
        politicas=politicas,
    )
    if lote:
        pipeline.ProcesarLoteDesdeEntradas(
            [DESTINO], ["CAN_USE"], [WAREHOUSE, OTRO_WAREHOUSE]
        )
    else:
        pipeline.ProcesarDesdeEntradas(DESTINO, ["CAN_USE"], WAREHOUSE)
    return bitacora.eventos


def TestAutoridadHeredadaRegistradaConSuOtorgatario():
    _evento_item, evento = _Procesar(CanalConHeredados(), "equipo")

    assert evento["usuario"] == USUARIO
    assert "nivel de administración heredado (equipo)" in evento["detalle"]
    assert "identidad de la App" in evento["detalle"]


def TestAutoridadPorPertenenciaAlGrupoDeAdministradores():
    _evento_item, evento = _Procesar(CanalControlSimulado(), "admins")

    assert (
        "pertenencia al grupo de administradores del workspace (admins)"
        in evento["detalle"]
    )


def TestCadaEventoPorItemDelLoteRegistraSuBase():
    eventos = _Procesar(CanalConHeredados(), "equipo", lote=True)

    assert len(eventos) == 3
    assert all(
        "nivel de administración heredado (equipo)" in e["detalle"]
        for e in eventos
    )


def TestUnItemBloqueadoNoDeclaraBaseDeAutoridad():
    _evento_item, evento = _Procesar(CanalControlSimulado(), "equipo")

    assert "autoridad:" not in evento["detalle"]


def TestFueraDelModoBrokerElDetalleNoCambia():
    _evento_item, evento = _Procesar(CanalConHeredados(), "equipo", identidad_ejecucion=None)

    assert "autoridad:" not in evento["detalle"]


def TestElDetalleNoContieneSecretos():
    _evento_item, evento = _Procesar(CanalConHeredados(), "equipo")

    assert not any(
        marca in evento["detalle"].lower()
        for marca in ("token", "bearer", "secret", "dapi")
    )
