"""Cableado de la política de autoridad (change `ui-uso-real`, tarea 2.4).

La composición de la App clasifica el plano de control por autoridad de
administración (observación 3 de H5); quien no inyecta políticas (CLI/lote)
conserva la coincidencia exacta.
"""

from types import SimpleNamespace

import pytest

import control_accesos.ui.composicion as composicion
from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.pipeline.pre_flight import PreFlight
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos
from control_accesos.ui.servicio_disponibilidad import (
    EstadoDisponibilidad,
    ServicioDisponibilidadOpciones,
)

DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
WAREHOUSE = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
ITEM = ItemGrant(DESTINO, "CAN_USE", WAREHOUSE)


def _Identidad(*grupos):
    return IdentidadLlamante(
        principal=Principal("caller@example.com", TipoPrincipal.USUARIO),
        grupos=tuple(Grupo(identificador=g, nombre=g) for g in grupos),
    )


def _Resolutor():
    return ResolutorPrivilegiosEfectivos(
        canal_datos=CanalDatosSimulado(), canal_control=CanalControlSimulado()
    )


def _Politicas():
    return CrearPoliticasAutoridad(ConfiguracionApp.Cargar())


def TestPreFlightDeLaAppAutorizaAlAdministradorEnControl():
    clasificacion = PreFlight(
        resolutor_privilegios=_Resolutor(), politicas=_Politicas()
    ).Clasificar([ITEM], _Identidad("admins"))

    assert clasificacion.items_ejecutables == (ITEM,)
    assert clasificacion.decisiones_por_item[ITEM].otorgatario == "admins"


def TestPreFlightDeLaAppNombraLaAutoridadEvaluada():
    clasificacion = PreFlight(
        resolutor_privilegios=_Resolutor(), politicas=_Politicas()
    ).Clasificar([ITEM], _Identidad("equipo"))

    mensaje = clasificacion.mensaje_de_bloqueo(ITEM)
    assert mensaje.privilegio_faltante == "CAN_MANAGE"
    texto = mensaje.ComoTexto()
    for fragmento in (
        "CAN_USE", "wh-1", "control", "ni directo ni heredado", "admins",
    ):
        assert fragmento in texto
    assert "le falta el privilegio" not in texto
    assert clasificacion.items_bloqueados[0].detalle == texto


def TestSinPoliticasSeConservaLaCoincidenciaExacta():
    clasificacion = PreFlight(resolutor_privilegios=_Resolutor()).Clasificar(
        [ITEM], _Identidad("admins")
    )

    assert not clasificacion.items_ejecutables
    # El mensaje nombra la autoridad comprobada: el propio privilegio.
    assert clasificacion.mensaje_de_bloqueo(ITEM).privilegio_faltante == "CAN_USE"


@pytest.mark.parametrize(
    "grupos, estado",
    [
        (("admins",), EstadoDisponibilidad.DISPONIBLE),
        (("equipo",), EstadoDisponibilidad.NO_DISPONIBLE),
    ],
)
def TestDisponibilidadUsaLaMismaRegla(grupos, estado):
    resultado = ServicioDisponibilidadOpciones(
        _Resolutor(), politicas=_Politicas()
    ).Evaluar([WAREHOUSE], ["CAN_USE"], _Identidad(*grupos))

    assert resultado[0].estado is estado


class _ClientePermisos:
    """Cliente SDK mínimo cuya ACL solo atribuye CAN_MANAGE heredado a admins."""

    def __init__(self):
        self.escrituras = []
        self.statement_execution = SimpleNamespace(
            execute_statement=lambda **k: None, get_statement=lambda *a: None
        )
        permiso = SimpleNamespace(
            permission_level=SimpleNamespace(value="CAN_MANAGE"),
            inherited=True,
            inherited_from_object=["/sql/warehouses/"],
        )
        entrada = SimpleNamespace(
            user_name=None, group_name="admins",
            service_principal_name=None, all_permissions=[permiso],
        )
        self.permissions = SimpleNamespace(
            get=lambda r, i: SimpleNamespace(access_control_list=[entrada])
        )
        self.api_client = SimpleNamespace(
            do=lambda *a, **k: self.escrituras.append(k.get("body"))
        )


def _ComponerVertical(monkeypatch, identidad):
    from control_accesos.canales.reales.canal_control_computo import (
        CanalControlComputo,
    )
    from control_accesos.canales.reales.cliente_permisos_sdk import (
        ClientePermisosSdk,
    )

    cliente = _ClientePermisos()
    llamante = SimpleNamespace(
        canal_datos=CanalDatosSimulado(), cliente_workspace=cliente,
        warehouse_id="wh-1", identidad=identidad, sesion_sql=None,
    )
    broker = SimpleNamespace(
        canal_control=CanalControlComputo(ClientePermisosSdk(cliente)),
        cliente_sp=cliente, descubridor_principales=SimpleNamespace(),
        limite_opciones=10,
    )
    for nombre, contexto in (
        ("FabricaContextoLlamante", llamante),
        ("FabricaContextoBroker", broker),
    ):
        monkeypatch.setattr(
            composicion, nombre,
            lambda contexto=contexto, **k: SimpleNamespace(
                CrearContexto=lambda: contexto
            ),
        )
    for nombre in (
        "BitacoraEventosRemota", "BitacoraErroresRemota",
        "DescubridorUc", "DescubridorControl", "ServicioDescubrimientoUi",
    ):
        monkeypatch.setattr(composicion, nombre, lambda *a, **k: None if
                            nombre.startswith("Bitacora") else SimpleNamespace())
    return composicion.CrearVerticalUi(ConfiguracionApp.Cargar())


def TestLaAppComponeLaPoliticaEnPrevisualizacion(monkeypatch):
    identidad = _Identidad("admins")
    controlador = _ComponerVertical(monkeypatch, identidad).controlador
    controlador.SeleccionarTipo(TipoObjeto.SQL_WAREHOUSE)
    controlador.SeleccionarObjetos([WAREHOUSE])
    controlador.SeleccionarPrivilegios(["CAN_USE"])
    controlador.SeleccionarPrincipales([DESTINO])

    filas = controlador.Previsualizar(identidad)

    assert [fila.estado for fila in filas] == ["ejecutable"]
