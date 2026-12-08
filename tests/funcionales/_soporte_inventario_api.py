"""Inventario de pruebas para el API (change `fronted-mejorado-revocar`).

Compone por llamante un `ServicioInventarioPrivilegios` real con dobles sin
red: la sesión SQL de `system.information_schema` de las pruebas unitarias
(cada llamante con su propia sesión, que registra las sentencias), un canal
de listas de permisos en memoria para el plano de control y un índice de
bitácora y un detector configurables.
"""

import sys
import time
from pathlib import Path

# La sesión falsa de las vistas vive con las pruebas unitarias del inventario.
_UNITARIAS = str(Path(__file__).resolve().parents[1] / "unitarias")
if _UNITARIAS not in sys.path:
    sys.path.insert(0, _UNITARIAS)

from _soporte_inventario import FilaCatalogo, FilaEsquema, FilaTabla, SesionInventarioFalsa  # noqa: E402

from control_accesos.canales.reales.descubrimiento_control import ObjetoControlDescubierto  # noqa: E402
from control_accesos.canales.reales.entrada_acl import OtorgamientoParaAutoridad  # noqa: E402
from control_accesos.canales.simulados.canales_simulados import CanalDatosSimulado  # noqa: E402
from control_accesos.dominio.enumeraciones import TipoObjeto  # noqa: E402
from control_accesos.inventario.admin_metastore import DeterminacionAdminMetastore  # noqa: E402
from control_accesos.inventario.indice_bitacora import ErrorIndiceBitacora  # noqa: E402
from control_accesos.inventario.lector_control import LectorPermisosControl  # noqa: E402
from control_accesos.inventario.lector_uc import LectorPrivilegiosUc  # noqa: E402
from control_accesos.inventario.modelos import OrigenEntrada  # noqa: E402
from control_accesos.inventario.servicio import ServicioInventarioPrivilegios  # noqa: E402
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio  # noqa: E402
from control_accesos.resolucion.politicas import PoliticaAdministracion  # noqa: E402

__all__ = [
    "ComponerInventario",
    "DescubridorFijo",
    "DetectorFijo",
    "FilaCatalogo",
    "FilaEsquema",
    "FilaTabla",
    "IndiceFijo",
    "Permiso",
    "SesionInventarioFalsa",
]


def Permiso(principal, nivel, objeto, heredado=False):
    return OtorgamientoParaAutoridad(
        principal=principal,
        privilegio=nivel,
        objeto=objeto,
        origen=OrigenPrivilegio.HEREDADO if heredado else OrigenPrivilegio.DIRECTO,
    )


class DetectorFijo:
    def __init__(self, es_admin):
        self.es_admin = es_admin

    def Evaluar(self, identidad):
        return DeterminacionAdminMetastore(self.es_admin, True)


class IndiceFijo:
    def __init__(self, de_la_app=(), candidatos=None, fallar=False):
        self.de_la_app, self.candidatos, self.fallar = set(de_la_app), candidatos or {}, fallar

    def Origenes(self, grants):
        if self.fallar:
            raise ErrorIndiceBitacora("bitácora no consultable")
        return {g: OrigenEntrada.APP if g in self.de_la_app else OrigenEntrada.EXTERNO for g in grants}

    def ObjetosCandidatos(self, principal=None):
        if self.fallar:
            raise ErrorIndiceBitacora("bitácora no consultable")
        return tuple(self.candidatos.get(principal.identificador if principal else None, ()))


class CanalAclMemoria:
    """Listas de permisos en memoria; registra lecturas y prohíbe escrituras."""

    def __init__(self, acls):
        self.acls = acls
        self.lecturas = []

    def ListarGrantsParaAutoridad(self, objeto):
        self.lecturas.append(objeto)
        return list(self.acls.get(objeto, []))


class DescubridorFijo:
    def __init__(self, objetos, nombres=None):
        self.objetos = objetos
        self.nombres = nombres or {}

    def _De(self, tipo):
        return tuple(
            ObjetoControlDescubierto(o.tipo, o.identificador, self.nombres.get(o)) for o in self.objetos if o.tipo is tipo
        )

    def ListarClusters(self):
        return self._De(TipoObjeto.COMPUTO_CLASICO)

    def ListarServerless(self):
        return self._De(TipoObjeto.COMPUTO_SERVERLESS)

    def ListarWarehouses(self):
        return self._De(TipoObjeto.SQL_WAREHOUSE)

    def ListarApps(self):
        return self._De(TipoObjeto.DATABRICK_APP)

    def ListarUsoTokens(self):
        return self._De(TipoObjeto.USO_TOKEN)


def ComponerInventario(
    privilegios,
    propietarios,
    acls,
    es_admin=False,
    indice=None,
    grupos_del_llamante=(),
    vistas_con_error=(),
    visibles_uc=None,
    nombres_control=None,
):
    """Servicio de inventario de un llamante y sus dobles (para inspección).

    Returns:
        tuple: (servicio, sesion_sql, canal_acl)
    """
    sesion = SesionInventarioFalsa(
        privilegios=privilegios,
        propietarios=propietarios,
        grupos_del_llamante=grupos_del_llamante,
        vistas_con_error=vistas_con_error,
    )
    canal = CanalAclMemoria(acls)
    servicio = ServicioInventarioPrivilegios(
        lector_uc=LectorPrivilegiosUc(sesion=sesion, canal_datos=CanalDatosSimulado(), maximo_objetos_consulta_por_objeto=100),
        lector_control=LectorPermisosControl(
            canal_control=canal,
            descubridor=DescubridorFijo(list(acls), nombres_control),
            politica=PoliticaAdministracion(["CAN_MANAGE", "IS_OWNER"], "admins"),
            maximo_lecturas_concurrentes=2,
            segundos_vigencia_cache=60,
            reloj=time.monotonic,
        ),
        indice=indice or IndiceFijo(),
        detector=DetectorFijo(es_admin),
        visibles_uc=visibles_uc,
    )
    return servicio, sesion, canal
