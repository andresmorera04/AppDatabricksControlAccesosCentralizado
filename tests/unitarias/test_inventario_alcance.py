"""Filtro de alcance del plano de datos (change `fronted-mejorado-revocar`, tarea 5.9).

Spec `direct-grants-inventory` («Alcance de visibilidad en el plano de
datos», «Condiciones de alcance obtenidas por grupo o por contenedor») y
design.md D4: el administrador del metastore ve todo; cualquier otro llamante
ve los privilegios directos de un objeto solo si es propietario del objeto o
de su contenedor, o titular de `MANAGE` (directo o heredado), también por
grupo. Haber otorgado no basta, y ser administrador del workspace o de la
cuenta no amplía nada. La App aplica el filtro fila a fila.
"""

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.inventario.alcance import FiltroAlcanceDatos

ANA = IdentidadLlamante(principal=Principal("ana@empresa.com", TipoPrincipal.USUARIO))
ADMIN_WS = IdentidadLlamante(
    principal=Principal("ana@empresa.com", TipoPrincipal.USUARIO),
    grupos=(Grupo("id-a", "admins"), Grupo("id-c", "account admins")),
)
LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
CATALOGO = ObjetoSecurable("control", TipoObjeto.CATALOGO)
ESQUEMA = ObjetoSecurable("control.prod", TipoObjeto.ESQUEMA)
TABLA = ObjetoSecurable("control.prod.ventas", TipoObjeto.TABLA_DELTA)
OTRA = ObjetoSecurable("otro.prod.costos", TipoObjeto.TABLA_DELTA)
GRANT_TABLA = ItemGrant(LUIS, "SELECT", TABLA)
GRANT_OTRA = ItemGrant(LUIS, "SELECT", OTRA)


def _Filtro(identidad=ANA, admin=False, propietarios=None, manage=None, grupos=None, pertenencia_falla=False):
    consultas = []

    def Pertenencia(nombres):
        consultas.append(sorted(nombres))
        if pertenencia_falla:
            return None
        return {n for n in nombres if n in (grupos or set())}

    filtro = FiltroAlcanceDatos(
        identidad_llamante=identidad,
        es_admin_metastore=admin,
        propietarios=propietarios or {},
        titulares_manage=manage or {},
        grupos_del_llamante=Pertenencia,
    )
    return filtro, consultas


def TestAdministradorDelMetastoreVeTodo():
    filtro, _ = _Filtro(admin=True)
    assert filtro.Filtrar([GRANT_TABLA, GRANT_OTRA]) == (GRANT_TABLA, GRANT_OTRA)


def TestPropietarioDelObjeto():
    filtro, _ = _Filtro(propietarios={TABLA: "ana@empresa.com", OTRA: "otro@empresa.com"})
    assert filtro.Filtrar([GRANT_TABLA, GRANT_OTRA]) == (GRANT_TABLA,)


def TestPropietarioDelEsquemaODelCatalogo():
    assert _Filtro(propietarios={ESQUEMA: "ana@empresa.com"})[0].PermiteObjeto(TABLA)
    assert _Filtro(propietarios={CATALOGO: "ana@empresa.com"})[0].PermiteObjeto(TABLA)


def TestManageDirectoOHeredadoDelContenedor():
    assert _Filtro(manage={TABLA: {"ana@empresa.com"}})[0].PermiteObjeto(TABLA)
    assert _Filtro(manage={CATALOGO: {"ana@empresa.com"}})[0].PermiteObjeto(TABLA)
    assert not _Filtro(manage={CATALOGO: {"otro@empresa.com"}})[0].PermiteObjeto(TABLA)


def TestCondicionesPorGrupoDelLlamante():
    filtro, consultas = _Filtro(propietarios={TABLA: "Equipo Datos"}, manage={OTRA: {"Plataforma"}}, grupos={"Equipo Datos", "Plataforma"})
    assert filtro.Filtrar([GRANT_TABLA, GRANT_OTRA]) == (GRANT_TABLA, GRANT_OTRA)
    assert consultas == [["Equipo Datos", "Plataforma"]], "La pertenencia se evalúa una sola vez."


def TestGrupoDelLlamanteSinCondicionSobreElObjeto():
    filtro, _ = _Filtro(propietarios={TABLA: "Otros"}, grupos={"Equipo Datos"})
    assert not filtro.PermiteObjeto(TABLA)


def TestPertenenciaNoDisponibleUsaLosGruposDirectos():
    identidad = IdentidadLlamante(principal=ANA.principal, grupos=(Grupo("id-e", "Equipo Datos"),))
    filtro, _ = _Filtro(identidad=identidad, propietarios={TABLA: "Equipo Datos"}, pertenencia_falla=True)
    assert filtro.PermiteObjeto(TABLA)


def TestHaberOtorgadoNoBasta():
    """Ninguna condición sobre la tabla: la fila se descarta aunque la fuente la devuelva."""
    filtro, _ = _Filtro(propietarios={TABLA: "otro@empresa.com"})
    assert filtro.Filtrar([GRANT_TABLA]) == ()


def TestAdministradorDelWorkspaceYDeLaCuentaSinAmpliacion():
    filtro, _ = _Filtro(identidad=ADMIN_WS, propietarios={OTRA: "ana@empresa.com"})
    assert filtro.Filtrar([GRANT_TABLA, GRANT_OTRA]) == (GRANT_OTRA,)


def TestSinIdentidadNoSeVeNada():
    filtro, _ = _Filtro(identidad=None, propietarios={TABLA: "ana@empresa.com"})
    assert filtro.Filtrar([GRANT_TABLA]) == ()


def TestObjetosDelPlanoDeControlNoSonDeEsteFiltro():
    warehouse = ItemGrant(LUIS, "CAN_USE", ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE))
    filtro, _ = _Filtro(admin=True)
    assert filtro.Filtrar([warehouse]) == ()


def TestVisibleSoloPorManage():
    """Hallazgo aprobado el 2026-12-04: lo visible solo por MANAGE se completa consultando el objeto."""
    assert _Filtro(manage={TABLA: {"ana@empresa.com"}})[0].VisiblePorManage(TABLA)
    assert _Filtro(manage={CATALOGO: {"ana@empresa.com"}})[0].VisiblePorManage(TABLA)
    con_propiedad = _Filtro(manage={TABLA: {"ana@empresa.com"}}, propietarios={ESQUEMA: "ana@empresa.com"})[0]
    assert not con_propiedad.VisiblePorManage(TABLA)
    assert not _Filtro(admin=True, manage={TABLA: {"ana@empresa.com"}})[0].VisiblePorManage(TABLA)
    assert not _Filtro()[0].VisiblePorManage(TABLA)
