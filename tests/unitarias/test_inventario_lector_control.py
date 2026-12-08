"""Lector de permisos del plano de control (change `fronted-mejorado-revocar`, tarea 5.3).

Spec `direct-grants-inventory` y design.md D4: con la identidad de la App se
lee la lista de permisos de cada objeto; solo se devuelven las entradas
directas de los objetos que el llamante administra (o todas si es
administrador del workspace), con los candidatos primero, lecturas
concurrentes acotadas y caché por objeto invalidable.
"""

import threading
import time

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.errores import ErrorCanal
from control_accesos.canales.reales.entrada_acl import OtorgamientoParaAutoridad
from control_accesos.canales.reales.descubrimiento_control import ObjetoControlDescubierto
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.inventario.lector_control import LectorPermisosControl
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio
from control_accesos.resolucion.politicas import PoliticaAdministracion

ANA = Principal("ana@empresa.com", TipoPrincipal.USUARIO)
LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
ADMINS = Principal("admins", TipoPrincipal.GRUPO)
EQUIPO = Principal("Equipo", TipoPrincipal.GRUPO)
WH1 = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
WH2 = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)
APP = ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP)


def Identidad(*grupos, principal=ANA):
    return IdentidadLlamante(principal=principal, grupos=tuple(Grupo(f"id-{g}", g) for g in grupos))


def Permiso(principal, nivel, objeto, heredado=False):
    return OtorgamientoParaAutoridad(
        principal=principal,
        privilegio=nivel,
        objeto=objeto,
        origen=OrigenPrivilegio.HEREDADO if heredado else OrigenPrivilegio.DIRECTO,
    )


class CanalAcl:
    """Canal de lectura del plano de control con ACLs en memoria."""

    def __init__(self, acls, fallos=(), demora=0.0):
        self.acls = acls
        self.fallos = set(fallos)
        self.demora = demora
        self.lecturas = []
        self._activas = 0
        self.maximo_simultaneas = 0
        self._cerrojo = threading.Lock()

    def ListarGrantsParaAutoridad(self, objeto):
        with self._cerrojo:
            self.lecturas.append(objeto)
            self._activas += 1
            self.maximo_simultaneas = max(self.maximo_simultaneas, self._activas)
        try:
            time.sleep(self.demora)
            if objeto in self.fallos:
                raise ErrorCanal(f"RESOURCE_DOES_NOT_EXIST: {objeto.identificador}")
            return list(self.acls.get(objeto, []))
        finally:
            with self._cerrojo:
                self._activas -= 1


class Descubridor:
    def __init__(self, warehouses=(), apps=(), fallar_apps=False, nombres=None, fallar_warehouses=False):
        self.warehouses, self.apps, self.fallar_apps = warehouses, apps, fallar_apps
        self.nombres = nombres or {}
        self.fallar_warehouses = fallar_warehouses
        self.listados = []

    def ListarClusters(self):
        return ()

    def ListarServerless(self):
        return ()

    def ListarWarehouses(self):
        self.listados.append("ListarWarehouses")
        if self.fallar_warehouses:
            raise RuntimeError("warehouses.list no disponible")
        return tuple(
            ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, o.identificador, self.nombres.get(o)) for o in self.warehouses
        )

    def ListarApps(self):
        self.listados.append("ListarApps")
        if self.fallar_apps:
            raise RuntimeError("apps.list no disponible")
        return tuple(ObjetoControlDescubierto(TipoObjeto.DATABRICK_APP, o.identificador, self.nombres.get(o)) for o in self.apps)

    def ListarUsoTokens(self):
        return ()


def _Lector(canal, descubridor=None, concurrencia=4, vigencia=60, reloj=None):
    return LectorPermisosControl(
        canal_control=canal,
        descubridor=descubridor or Descubridor(warehouses=(WH1, WH2), apps=(APP,)),
        politica=PoliticaAdministracion(["CAN_MANAGE", "IS_OWNER"], "admins"),
        maximo_lecturas_concurrentes=concurrencia,
        segundos_vigencia_cache=vigencia,
        reloj=reloj or time.monotonic,
    )


ACLS = {
    WH1: [Permiso(ANA, "CAN_MANAGE", WH1), Permiso(LUIS, "CAN_USE", WH1), Permiso(ADMINS, "CAN_MANAGE", WH1, heredado=True)],
    WH2: [Permiso(EQUIPO, "CAN_USE", WH2), Permiso(LUIS, "CAN_USE", WH2)],
    APP: [Permiso(LUIS, "IS_OWNER", APP)],
}


def TestEntradasDirectasDelPrincipalEnObjetosQueAdministra():
    lectura = _Lector(CanalAcl(ACLS)).Leer(Identidad(), principal=LUIS)
    assert lectura.grants == (ItemGrant(LUIS, "CAN_USE", WH1),)


def TestExcluyeLasEntradasHeredadas():
    lectura = _Lector(CanalAcl(ACLS)).Leer(Identidad(), objetos=[WH1])
    assert ItemGrant(ADMINS, "CAN_MANAGE", WH1) not in lectura.grants
    assert set(lectura.grants) == {ItemGrant(ANA, "CAN_MANAGE", WH1), ItemGrant(LUIS, "CAN_USE", WH1)}


def TestAdministracionHeredadaDelLlamanteCuenta():
    acls = {WH2: [Permiso(EQUIPO, "CAN_MANAGE", WH2, heredado=True), Permiso(LUIS, "CAN_USE", WH2)]}
    lectura = _Lector(CanalAcl(acls)).Leer(Identidad("Equipo"), objetos=[WH2])
    assert lectura.grants == (ItemGrant(LUIS, "CAN_USE", WH2),)


def TestAdministradorDelWorkspaceVeTodo():
    lectura = _Lector(CanalAcl(ACLS)).Leer(Identidad("admins"), principal=LUIS)
    assert set(lectura.grants) == {
        ItemGrant(LUIS, "CAN_USE", WH1),
        ItemGrant(LUIS, "CAN_USE", WH2),
        ItemGrant(LUIS, "IS_OWNER", APP),
    }


def TestSinAutoridadNoDevuelveNadaDelObjeto():
    lectura = _Lector(CanalAcl(ACLS)).Leer(Identidad(principal=LUIS), objetos=[WH2])
    assert lectura.grants == ()


def TestSinIdentidadNoDevuelveNada():
    assert _Lector(CanalAcl(ACLS)).Leer(None, principal=LUIS).grants == ()


def TestUnaSolaLecturaPorObjetoParaEntradasYAutoridad():
    canal = CanalAcl(ACLS)
    _Lector(canal).Leer(Identidad("admins"))
    assert sorted(o.identificador for o in canal.lecturas) == ["mi-app", "wh-1", "wh-2"]


def TestCandidatosPrimero():
    canal = CanalAcl(ACLS)
    _Lector(canal, concurrencia=1).Leer(Identidad("admins"), principal=LUIS, candidatos=[APP])
    assert canal.lecturas[0] == APP


def TestConcurrenciaAcotada():
    objetos = [ObjetoSecurable(f"wh-{n}", TipoObjeto.SQL_WAREHOUSE) for n in range(8)]
    canal = CanalAcl({o: [Permiso(LUIS, "CAN_USE", o)] for o in objetos}, demora=0.02)
    lectura = _Lector(canal, Descubridor(warehouses=objetos), concurrencia=3).Leer(Identidad("admins"))
    assert len(lectura.grants) == 8
    assert 1 < canal.maximo_simultaneas <= 3


def TestCacheEvitaRelecturasEInvalidacionPorObjeto():
    canal = CanalAcl(ACLS)
    lector = _Lector(canal)
    lector.Leer(Identidad("admins"), objetos=[WH1, WH2])
    lector.Leer(Identidad("admins"), objetos=[WH1, WH2])
    assert len(canal.lecturas) == 2
    lector.Invalidar(WH1)
    lector.Leer(Identidad("admins"), objetos=[WH1, WH2])
    assert canal.lecturas[-1] == WH1 and len(canal.lecturas) == 3


def TestCacheCaduca():
    instante = [0.0]
    canal = CanalAcl(ACLS)
    lector = _Lector(canal, vigencia=10, reloj=lambda: instante[0])
    lector.Leer(Identidad("admins"), objetos=[WH1])
    instante[0] = 11.0
    lector.Leer(Identidad("admins"), objetos=[WH1])
    assert len(canal.lecturas) == 2


def TestLaCacheNoSeComparteEntreDecisionesDeLlamantes():
    """La caché guarda la ACL, no la decisión: cada llamante se evalúa con la suya."""
    lector = _Lector(CanalAcl(ACLS))
    assert lector.Leer(Identidad("admins"), objetos=[WH2]).grants
    assert lector.Leer(Identidad(principal=LUIS), objetos=[WH2]).grants == ()


def TestFallosDeLecturaYDeListadoSeInforman():
    canal = CanalAcl(ACLS, fallos={WH2})
    lectura = _Lector(canal, Descubridor(warehouses=(WH1, WH2), fallar_apps=True)).Leer(Identidad("admins"))
    motivos = " ".join(f.motivo for f in lectura.fuentes_fallidas)
    assert "wh-2" in motivos and "apps.list" in motivos
    tipos = {t for f in lectura.fuentes_fallidas for t in f.tipos}
    assert tipos == {TipoObjeto.SQL_WAREHOUSE, TipoObjeto.DATABRICK_APP}
    assert ItemGrant(LUIS, "CAN_USE", WH1) in lectura.grants


def TestCanalSinOrigenSeTrataComoDirecto():
    """Los canales simulados devuelven `ItemGrant` sin origen: son directos."""
    canal = CanalAcl({WH1: [ItemGrant(LUIS, "CAN_USE", WH1)]})
    assert _Lector(canal).Leer(Identidad("admins"), objetos=[WH1]).grants == (ItemGrant(LUIS, "CAN_USE", WH1),)


def TestObjetosAdministradosPorElLlamante():
    lector = _Lector(CanalAcl(ACLS))
    assert lector.ObjetosAdministrados(Identidad(), [WH1, WH2, APP]) == (WH1,)
    assert lector.ObjetosAdministrados(Identidad("admins"), [WH1, WH2]) == (WH1, WH2)
    assert lector.ObjetosAdministrados(None, [WH1]) == ()


# --- Nombres legibles de los objetos del plano de control (tarea 7.11) ---

NOMBRES = {WH1: "Serverless Starter Warehouse", WH2: "Almacén de reportes", APP: "mi-app"}


def TestLaEnumeracionConservaLosNombresDeLosObjetosDeLasEntradas():
    descubridor = Descubridor(warehouses=(WH1, WH2), apps=(APP,), nombres=NOMBRES)
    lectura = _Lector(CanalAcl(ACLS), descubridor).Leer(Identidad(), principal=LUIS)
    assert lectura.nombres == {WH1: "Serverless Starter Warehouse"}


def TestUnNombreIgualAlIdentificadorNoSeInforma():
    """Las Apps se identifican por su nombre: repetirlo no aporta."""
    descubridor = Descubridor(warehouses=(WH1, WH2), apps=(APP,), nombres=NOMBRES)
    lectura = _Lector(CanalAcl(ACLS), descubridor).Leer(Identidad("admins"), principal=LUIS)
    assert APP not in lectura.nombres
    assert lectura.nombres[WH2] == "Almacén de reportes"


def TestConObjetosExplicitosSoloSeEnumeraElListadoDeSuTipo():
    descubridor = Descubridor(warehouses=(WH1, WH2), apps=(APP,), nombres=NOMBRES)
    lectura = _Lector(CanalAcl(ACLS), descubridor).Leer(Identidad("admins"), objetos=[WH1])
    assert lectura.nombres == {WH1: "Serverless Starter Warehouse"}
    assert descubridor.listados == ["ListarWarehouses"]


def TestLosNombresSeReutilizanDeLaCache():
    descubridor = Descubridor(warehouses=(WH1, WH2), apps=(APP,), nombres=NOMBRES)
    lector = _Lector(CanalAcl(ACLS), descubridor)
    lector.Leer(Identidad("admins"), principal=LUIS)
    enumerados = list(descubridor.listados)
    lectura = lector.Leer(Identidad("admins"), objetos=[WH1, WH2])
    assert descubridor.listados == enumerados
    assert lectura.nombres == {WH1: "Serverless Starter Warehouse", WH2: "Almacén de reportes"}


def TestSiFallaElListadoDeNombresLaLecturaNoFalla():
    descubridor = Descubridor(warehouses=(WH1,), nombres=NOMBRES, fallar_warehouses=True)
    lectura = _Lector(CanalAcl(ACLS), descubridor).Leer(Identidad("admins"), objetos=[WH1])
    assert lectura.nombres == {}
    assert lectura.fuentes_fallidas == ()
    assert ItemGrant(LUIS, "CAN_USE", WH1) in lectura.grants


def TestNombresDeObjetosIndicados():
    descubridor = Descubridor(warehouses=(WH1, WH2), apps=(APP,), nombres=NOMBRES)
    lector = _Lector(CanalAcl(ACLS), descubridor)
    assert lector.NombresDe([WH2, APP]) == {WH2: "Almacén de reportes"}
    assert lector.NombresDe([]) == {}
    assert _Lector(CanalAcl(ACLS), Descubridor(fallar_warehouses=True)).NombresDe([WH1]) == {}
