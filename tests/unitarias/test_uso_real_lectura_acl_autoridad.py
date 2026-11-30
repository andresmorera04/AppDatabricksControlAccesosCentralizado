"""Lectura de ACL para evaluar autoridad (change `ui-uso-real`, tarea 2.1, D3).

La lectura para autoridad incluye las entradas heredadas con su marca y el
objeto del que heredan; `LeerAcl` (la que alimenta la escritura por PUT) sigue
omitiéndolas y el PUT nunca contiene entradas heredadas.
"""

from types import SimpleNamespace

from control_accesos.canales.reales.canal_control_computo import CanalControlComputo
from control_accesos.canales.reales.cliente_permisos_sdk import ClientePermisosSdk
from control_accesos.canales.reales.transporte_permisos_mixto import (
    TransportePermisosMixto,
)
from control_accesos.canales.simulados.canales_simulados import CanalControlSimulado
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio

USUARIO = "usuario@example.com"
GRUPO = "admins"
PADRE = "/sql/warehouses/"
WAREHOUSE = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)


def _Permiso(nivel, heredado=False, padres=None):
    return SimpleNamespace(
        permission_level=SimpleNamespace(value=nivel),
        inherited=heredado,
        inherited_from_object=padres,
    )


def _Entrada(permisos, usuario=None, grupo=None):
    return SimpleNamespace(
        user_name=usuario,
        group_name=grupo,
        service_principal_name=None,
        all_permissions=permisos,
    )


class ClienteFalso:
    """Cliente SDK mínimo: ACL con una entrada heredada y una directa."""

    def __init__(self):
        self.escrituras = []
        self.permissions = SimpleNamespace(get=self._Leer)
        self.api_client = SimpleNamespace(do=self._Escribir)

    def _Leer(self, recurso, identificador):
        return SimpleNamespace(
            access_control_list=[
                _Entrada([_Permiso("CAN_MANAGE", True, [PADRE])], grupo=GRUPO),
                _Entrada([_Permiso("IS_OWNER")], usuario=USUARIO),
            ]
        )

    def _Escribir(self, metodo, ruta, body=None, headers=None):
        self.escrituras.append(body)


def TestLecturaParaAutoridadIncluyeHeredadasConSuOrigen():
    entradas = ClientePermisosSdk(ClienteFalso()).LeerAclParaAutoridad(
        "sql/warehouses", "wh-1"
    )

    heredada = next(e for e in entradas if e.principal.identificador == GRUPO)
    directa = next(e for e in entradas if e.principal.identificador == USUARIO)
    assert (heredada.nivel, heredada.heredado, heredada.heredado_de) == (
        "CAN_MANAGE", True, PADRE,
    )
    assert (directa.nivel, directa.heredado, directa.heredado_de) == (
        "IS_OWNER", False, None,
    )


def TestLecturaParaEscribirSigueOmitiendoHeredadas():
    entradas = ClientePermisosSdk(ClienteFalso()).LeerAcl("sql/warehouses", "wh-1")

    assert [e.principal.identificador for e in entradas] == [USUARIO]


def TestLaEscrituraNuncaContieneEntradasHeredadas():
    cliente = ClienteFalso()
    canal = CanalControlComputo(transporte=ClientePermisosSdk(cliente))

    canal.EjecutarOtorgamiento(
        ItemGrant(Principal("equipo", TipoPrincipal.GRUPO), "CAN_USE", WAREHOUSE)
    )

    otorgatarios = [
        e.get("group_name") or e.get("user_name")
        for e in cliente.escrituras[0]["access_control_list"]
    ]
    assert GRUPO not in otorgatarios
    assert set(otorgatarios) == {USUARIO, "equipo"}


def TestElCanalExponeOtorgamientosParaAutoridadConDirectosPrimero():
    canal = CanalControlComputo(transporte=ClientePermisosSdk(ClienteFalso()))

    otorgamientos = canal.ListarGrantsParaAutoridad(WAREHOUSE)

    assert [(o.principal.identificador, o.origen) for o in otorgamientos] == [
        (USUARIO, OrigenPrivilegio.DIRECTO),
        (GRUPO, OrigenPrivilegio.HEREDADO),
    ]
    assert otorgamientos[1].heredado_de == PADRE
    assert otorgamientos[1].privilegio == "CAN_MANAGE"
    assert otorgamientos[1].objeto == WAREHOUSE


def TestElTransporteMixtoLeeAutoridadConElTransporteDelRecurso():
    llamadas = []

    class Transporte:
        def __init__(self, nombre):
            self.nombre = nombre

        def LeerAclParaAutoridad(self, recurso, identificador):
            llamadas.append((self.nombre, recurso))
            return ()

    mixto = TransportePermisosMixto(Transporte("obo"), Transporte("sp"))
    mixto.LeerAclParaAutoridad("apps", "mi-app")
    mixto.LeerAclParaAutoridad("sql/warehouses", "wh-1")

    assert llamadas == [("obo", "apps"), ("sp", "sql/warehouses")]


def TestUnCanalSinHerenciaUsaSusGrantsVigentes():
    canal = CanalControlSimulado()
    grant = ItemGrant(Principal("equipo", TipoPrincipal.GRUPO), "CAN_MANAGE", WAREHOUSE)
    canal.ConfigurarGrantsVigentes(WAREHOUSE, [grant])

    assert canal.ListarGrantsParaAutoridad(WAREHOUSE) == [grant]
