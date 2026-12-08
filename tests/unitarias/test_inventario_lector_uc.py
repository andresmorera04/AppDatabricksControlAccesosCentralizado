"""Lector de privilegios de Unity Catalog (change `fronted-mejorado-revocar`, tarea 5.1).

Spec `direct-grants-inventory` y design.md D4: las vistas de privilegios de
`system.information_schema`, con la credencial OBO del llamante, filtradas
por beneficiario y por `inherited_from = 'NONE'`, con valores parametrizados;
propietarios y titulares de `MANAGE` para el alcance; consulta objeto por
objeto con tope para los tipos sin vista o con la vista no disponible.
"""

from _soporte_inventario import FilaCatalogo, FilaEsquema, FilaTabla, SesionInventarioFalsa

from control_accesos.canales.errores import ErrorCanal
from control_accesos.canales.simulados.canales_simulados import CanalDatosSimulado
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.inventario.lector_uc import LectorPrivilegiosUc, PrivilegioUcCanonico

LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
EQUIPO = Principal("Equipo Datos", TipoPrincipal.GRUPO)
SP = Principal("1738687d-4838-49ef-83fd-521f935a9ec2", TipoPrincipal.SERVICE_PRINCIPAL)
TABLA = ObjetoSecurable("control.prod.ventas", TipoObjeto.TABLA_DELTA)
VISTA = ObjetoSecurable("control.prod.resumen", TipoObjeto.VISTA_SQL)
MODELO = ObjetoSecurable("control.ml.churn", TipoObjeto.MODELO_ML)


def _Lector(sesion, canal=None, tope=100):
    return LectorPrivilegiosUc(sesion=sesion, canal_datos=canal or CanalDatosSimulado(), maximo_objetos_consulta_por_objeto=tope)


def TestLeePorPrincipalSoloLosDirectos():
    sesion = SesionInventarioFalsa(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                FilaTabla("luis@empresa.com", "MODIFY", "control.prod.ventas", heredado="SCHEMA"),
                FilaTabla("otro@empresa.com", "SELECT", "control.prod.ventas"),
            ],
            "catalog_privileges": [FilaCatalogo("luis@empresa.com", "USE_CATALOG", "control")],
        }
    )
    lectura = _Lector(sesion).LeerPorPrincipal(LUIS)
    assert set(lectura.grants) == {
        ItemGrant(LUIS, "SELECT", TABLA),
        ItemGrant(LUIS, "USE CATALOG", ObjetoSecurable("control", TipoObjeto.CATALOGO)),
    }
    assert lectura.fuentes_fallidas == ()


def TestConsultasParametrizadasUnaPorVista():
    sesion = SesionInventarioFalsa()
    _Lector(sesion).LeerPorPrincipal(LUIS)
    vistas = [sentencia for sentencia, _ in sesion.consultas]
    assert len(vistas) == 6
    for sentencia, parametros in sesion.consultas:
        assert "luis@empresa.com" not in sentencia
        assert parametros["beneficiario"] == "luis@empresa.com"
        assert "inherited_from = 'NONE'" in sentencia


def TestFormatosDeLosTresTiposDePrincipal():
    sesion = SesionInventarioFalsa(
        privilegios={
            "table_privileges": [
                FilaTabla("Equipo Datos", "SELECT", "control.prod.ventas"),
                FilaTabla("1738687d-4838-49ef-83fd-521f935a9ec2", "MODIFY", "control.prod.ventas"),
            ]
        }
    )
    assert _Lector(sesion).LeerPorPrincipal(EQUIPO).grants == (ItemGrant(EQUIPO, "SELECT", TABLA),)
    assert _Lector(sesion).LeerPorPrincipal(SP).grants == (ItemGrant(SP, "MODIFY", TABLA),)


def TestTipoRealDeTablasYVistas():
    sesion = SesionInventarioFalsa(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.resumen", tipo="VIEW"),
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.mv", tipo="MATERIALIZED_VIEW"),
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.st", tipo="STREAMING_TABLE"),
            ]
        }
    )
    tipos = {g.objeto.identificador: g.objeto.tipo for g in _Lector(sesion).LeerPorPrincipal(LUIS).grants}
    assert tipos == {
        "control.prod.resumen": TipoObjeto.VISTA_SQL,
        "control.prod.mv": TipoObjeto.VISTA_MATERIALIZADA,
        "control.prod.st": TipoObjeto.STREAMING_TABLE,
    }


def TestPrivilegioCanonicoDeUnityCatalog():
    assert PrivilegioUcCanonico("APPLY_TAG") == "APPLY TAG"
    assert PrivilegioUcCanonico("apply tag") == "APPLY TAG"
    assert PrivilegioUcCanonico("ALL_PRIVILEGES") == "ALL PRIVILEGES"


def TestVistaInexistenteEsTipoNoCubiertoYNoUnFallo():
    sesion = SesionInventarioFalsa(vistas_inexistentes={"volume_privileges"})
    lectura = _Lector(sesion).LeerPorPrincipal(LUIS)
    assert TipoObjeto.VOLUMEN in lectura.tipos_no_cubiertos
    assert lectura.fuentes_fallidas == ()


def TestModelosDeMlNoTienenVista():
    lectura = _Lector(SesionInventarioFalsa()).LeerPorPrincipal(LUIS)
    assert TipoObjeto.MODELO_ML in lectura.tipos_no_cubiertos


def TestFalloDeUnaVistaSeInformaSinPerderLasDemas():
    sesion = SesionInventarioFalsa(
        privilegios={"catalog_privileges": [FilaCatalogo("luis@empresa.com", "BROWSE", "control")]},
        vistas_con_error={"table_privileges"},
    )
    lectura = _Lector(sesion).LeerPorPrincipal(LUIS)
    assert len(lectura.grants) == 1
    (fallida,) = lectura.fuentes_fallidas
    assert TipoObjeto.TABLA_DELTA in fallida.tipos
    assert "TEMPORARILY_UNAVAILABLE" in fallida.motivo


def TestConsultaPorObjetosSinPrincipalDevuelveTodosLosBeneficiarios():
    sesion = SesionInventarioFalsa(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                FilaTabla("Equipo Datos", "MODIFY", "control.prod.ventas"),
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.otra"),
            ]
        }
    )
    lectura = _Lector(sesion).LeerPorObjetos([TABLA])
    assert set(lectura.grants) == {ItemGrant(LUIS, "SELECT", TABLA), ItemGrant(EQUIPO, "MODIFY", TABLA)}
    sentencia, parametros = sesion.consultas[0]
    assert "control" not in sentencia.split("WHERE")[1]
    assert {parametros["o0_0"], parametros["o0_1"], parametros["o0_2"]} == {"control", "prod", "ventas"}


def TestConsultaPorObjetosConPrincipal():
    sesion = SesionInventarioFalsa(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                FilaTabla("Equipo Datos", "MODIFY", "control.prod.ventas"),
            ]
        }
    )
    assert _Lector(sesion).LeerPorObjetos([TABLA], principal=LUIS).grants == (ItemGrant(LUIS, "SELECT", TABLA),)


def TestModeloDeMlSeConsultaObjetoPorObjeto():
    canal = CanalDatosSimulado()
    directo = ItemGrant(LUIS, "EXECUTE", MODELO)
    heredado = ItemGrant(LUIS, "EXECUTE", ObjetoSecurable("control.ml", TipoObjeto.ESQUEMA))
    canal.ConfigurarGrantsVigentes(MODELO, [directo, heredado])
    lectura = _Lector(SesionInventarioFalsa(), canal).LeerPorObjetos([MODELO])
    assert lectura.grants == (directo,)


def TestConsultaObjetoPorObjetoConTopeAvisa():
    canal = CanalDatosSimulado()
    modelos = [ObjetoSecurable(f"control.ml.m{n}", TipoObjeto.MODELO_ML) for n in range(3)]
    for modelo in modelos:
        canal.ConfigurarGrantsVigentes(modelo, [ItemGrant(LUIS, "EXECUTE", modelo)])
    lectura = _Lector(SesionInventarioFalsa(), canal, tope=2).LeerPorObjetos(modelos)
    assert len(lectura.grants) == 2
    (aviso,) = lectura.avisos_incompleto
    assert "2" in aviso and "3" in aviso
    assert "incompleto para el catálogo control" in aviso


def TestTieneVistaPorTipo():
    assert LectorPrivilegiosUc.TieneVista(TipoObjeto.TABLA_DELTA)
    assert not LectorPrivilegiosUc.TieneVista(TipoObjeto.MODELO_ML)


def TestVistaNoDisponibleRecurreALaConsultaPorObjeto():
    canal = CanalDatosSimulado()
    canal.ConfigurarGrantsVigentes(TABLA, [ItemGrant(LUIS, "SELECT", TABLA)])
    sesion = SesionInventarioFalsa(vistas_inexistentes={"table_privileges"})
    lectura = _Lector(sesion, canal).LeerPorObjetos([TABLA])
    assert lectura.grants == (ItemGrant(LUIS, "SELECT", TABLA),)


def TestFalloDeUnObjetoEnLaConsultaPorObjeto():
    class CanalQueFalla(CanalDatosSimulado):
        def ListarGrantsVigentes(self, objeto):
            raise ErrorCanal("PERMISSION_DENIED: no puede ver el modelo")

    lectura = _Lector(SesionInventarioFalsa(), CanalQueFalla()).LeerPorObjetos([MODELO])
    assert lectura.grants == ()
    (fallida,) = lectura.fuentes_fallidas
    assert "control.ml.churn" in fallida.motivo


def TestPropietariosDelObjetoYDeSusContenedores():
    sesion = SesionInventarioFalsa(
        propietarios={
            "tables": [{"table_catalog": "control", "table_schema": "prod", "table_name": "ventas", "table_owner": "luis@empresa.com"}],
            "schemata": [{"catalog_name": "control", "schema_name": "prod", "schema_owner": "Equipo Datos"}],
            "catalogs": [{"catalog_name": "control", "catalog_owner": "System user"}],
        }
    )
    propietarios = _Lector(sesion).LeerPropietarios([TABLA])
    assert propietarios == {
        TABLA: "luis@empresa.com",
        ObjetoSecurable("control.prod", TipoObjeto.ESQUEMA): "Equipo Datos",
        ObjetoSecurable("control", TipoObjeto.CATALOGO): "System user",
    }


def TestTitularesDeManageSobreElObjetoYSusContenedores():
    sesion = SesionInventarioFalsa(
        privilegios={
            "table_privileges": [
                FilaTabla("ana@empresa.com", "MANAGE", "control.prod.ventas"),
                FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
            ],
            "catalog_privileges": [FilaCatalogo("Equipo Datos", "MANAGE", "control")],
            "schema_privileges": [FilaEsquema("otro@empresa.com", "SELECT", "control.prod")],
        }
    )
    titulares = _Lector(sesion).LeerTitularesManage([TABLA])
    assert titulares == {
        TABLA: {"ana@empresa.com"},
        ObjetoSecurable("control", TipoObjeto.CATALOGO): {"Equipo Datos"},
    }
    for _, parametros in sesion.consultas:
        assert parametros.get("privilegio") == "MANAGE"


def TestPertenenciaConIsAccountGroupMember():
    sesion = SesionInventarioFalsa(grupos_del_llamante={"Equipo Datos"})
    miembro = _Lector(sesion).GruposDelLlamante(["Equipo Datos", "Otros"])
    assert miembro == {"Equipo Datos"}
    sentencia, parametros = sesion.consultas[0]
    assert "Equipo Datos" not in sentencia and set(parametros.values()) == {"Equipo Datos", "Otros"}


def TestPertenenciaNoDisponibleDevuelveNone():
    sesion = SesionInventarioFalsa(fallar_pertenencia=True)
    assert _Lector(sesion).GruposDelLlamante(["Equipo Datos"]) is None
