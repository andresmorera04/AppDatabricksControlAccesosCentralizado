"""Servicio del inventario de privilegios directos (change `fronted-mejorado-revocar`, tarea 5.10).

Compone el detector del administrador del metastore, el índice de la
bitácora, el lector de Unity Catalog con el filtro de alcance y el lector del
plano de control, con los escenarios de la spec `direct-grants-inventory`.
"""

import time

import pytest
from _soporte_inventario import FilaCatalogo, FilaTabla, SesionInventarioFalsa

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.reales.entrada_acl import OtorgamientoParaAutoridad
from control_accesos.canales.reales.descubrimiento_control import ObjetoControlDescubierto
from control_accesos.canales.simulados.canales_simulados import CanalDatosSimulado
from control_accesos.dominio.enumeraciones import Plano, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.inventario.admin_metastore import DeterminacionAdminMetastore
from control_accesos.inventario.indice_bitacora import ErrorIndiceBitacora
from control_accesos.inventario.lector_control import LectorPermisosControl
from control_accesos.inventario.lector_uc import LectorPrivilegiosUc
from control_accesos.inventario.modelos import AlcanceDatos, OrigenEntrada
from control_accesos.inventario.servicio import ServicioInventarioPrivilegios
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio
from control_accesos.resolucion.politicas import PoliticaAdministracion

ANA = Principal("ana@empresa.com", TipoPrincipal.USUARIO)
LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
EQUIPO = Principal("Equipo", TipoPrincipal.GRUPO)
VENTAS = ObjetoSecurable("control.prod.ventas", TipoObjeto.TABLA_DELTA)
COSTOS = ObjetoSecurable("control.prod.costos", TipoObjeto.TABLA_DELTA)
AJENA = ObjetoSecurable("otro.prod.ajena", TipoObjeto.TABLA_DELTA)
WH = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
WH_AJENO = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)
APP = ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP)


def Llamante(*grupos):
    return IdentidadLlamante(principal=ANA, grupos=tuple(Grupo(f"id-{g}", g) for g in grupos))


def Permiso(principal, nivel, objeto, heredado=False):
    return OtorgamientoParaAutoridad(
        principal=principal,
        privilegio=nivel,
        objeto=objeto,
        origen=OrigenPrivilegio.HEREDADO if heredado else OrigenPrivilegio.DIRECTO,
    )


class Detector:
    def __init__(self, es_admin=False, determinado=True):
        self.resultado = DeterminacionAdminMetastore(es_admin, determinado)
        self.llamadas = 0

    def Evaluar(self, identidad):
        self.llamadas += 1
        return self.resultado


class Indice:
    def __init__(self, de_la_app=(), candidatos=None, fallar=False):
        self.de_la_app = set(de_la_app)
        self.candidatos = candidatos or {}
        self.fallar = fallar

    def Origenes(self, grants):
        if self.fallar:
            raise ErrorIndiceBitacora("bitácora no consultable")
        return {g: OrigenEntrada.APP if g in self.de_la_app else OrigenEntrada.EXTERNO for g in grants}

    def ObjetosCandidatos(self, principal=None):
        if self.fallar:
            raise ErrorIndiceBitacora("bitácora no consultable")
        clave = principal.identificador if principal is not None else None
        return tuple(self.candidatos.get(clave, ()))


class CanalAcl:
    def __init__(self, acls):
        self.acls = acls
        self.lecturas = []

    def ListarGrantsParaAutoridad(self, objeto):
        self.lecturas.append(objeto)
        return list(self.acls.get(objeto, []))


class Descubridor:
    def ListarClusters(self):
        return ()

    def ListarServerless(self):
        return ()

    def ListarWarehouses(self):
        return (
            ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, "wh-1", "Serverless Starter Warehouse"),
            ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, "wh-2", "Almacén ajeno"),
        )

    def ListarApps(self):
        return (ObjetoControlDescubierto(TipoObjeto.DATABRICK_APP, "mi-app"),)

    def ListarUsoTokens(self):
        return ()


PROPIETARIOS = {
    "tables": [
        {"table_catalog": "control", "table_schema": "prod", "table_name": "ventas", "table_owner": "ana@empresa.com"},
        {"table_catalog": "control", "table_schema": "prod", "table_name": "costos", "table_owner": "ana@empresa.com"},
        {"table_catalog": "otro", "table_schema": "prod", "table_name": "ajena", "table_owner": "otro@empresa.com"},
    ],
    "schemata": [],
    "catalogs": [],
}

ACLS = {
    WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH), Permiso(EQUIPO, "CAN_MANAGE", WH, heredado=True)],
    WH_AJENO: [Permiso(LUIS, "CAN_USE", WH_AJENO)],
    APP: [Permiso(ANA, "IS_OWNER", APP), Permiso(LUIS, "CAN_USE", APP)],
}


def Componer(privilegios=None, detector=None, indice=None, acls=None, canal_datos=None, tope=100, **sesion):
    sesion_uc = SesionInventarioFalsa(privilegios=privilegios or {}, propietarios=sesion.pop("propietarios", PROPIETARIOS), **sesion)
    canal_acl = CanalAcl(ACLS if acls is None else acls)
    servicio = ServicioInventarioPrivilegios(
        lector_uc=LectorPrivilegiosUc(sesion=sesion_uc, canal_datos=canal_datos or CanalDatosSimulado(), maximo_objetos_consulta_por_objeto=tope),
        lector_control=LectorPermisosControl(
            canal_control=canal_acl,
            descubridor=Descubridor(),
            politica=PoliticaAdministracion(["CAN_MANAGE", "IS_OWNER"], "admins"),
            maximo_lecturas_concurrentes=2,
            segundos_vigencia_cache=60,
            reloj=time.monotonic,
        ),
        indice=indice or Indice(),
        detector=detector or Detector(),
    )
    return servicio, sesion_uc, canal_acl


def _Ternas(resultado):
    return {(e.grant.principal.identificador, e.grant.privilegio, e.grant.objeto.identificador) for e in resultado.entradas}


class TestPrivilegiosDeUnPrincipal:
    def TestAmbosPlanosUnaEntradaPorPrivilegioYObjeto(self):
        servicio, _, _ = Componer(
            privilegios={
                "table_privileges": [
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.costos"),
                    FilaTabla("luis@empresa.com", "MODIFY", "control.prod.costos"),
                ]
            },
            detector=Detector(es_admin=True),
        )
        resultado = servicio.Consultar(Llamante("admins"), principal=LUIS)
        assert _Ternas(resultado) == {
            ("luis@empresa.com", "SELECT", "control.prod.ventas"),
            ("luis@empresa.com", "SELECT", "control.prod.costos"),
            ("luis@empresa.com", "MODIFY", "control.prod.costos"),
            ("luis@empresa.com", "CAN_USE", "wh-1"),
            ("luis@empresa.com", "CAN_USE", "wh-2"),
            ("luis@empresa.com", "CAN_USE", "mi-app"),
        }
        assert resultado.alcance_datos is AlcanceDatos.TODO
        assert not resultado.posiblemente_incompleto

    def TestSinPrivilegiosEsVacioDistintoDeUnFallo(self):
        servicio, _, _ = Componer(acls={})
        resultado = servicio.Consultar(Llamante(), principal=LUIS)
        assert resultado.vacio and resultado.fuentes_fallidas == ()

    def TestExcluyeHeredadosDeGrupoYDeContenedor(self):
        servicio, _, _ = Componer(
            privilegios={
                "table_privileges": [
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                    FilaTabla("luis@empresa.com", "MODIFY", "control.prod.ventas", heredado="CATALOG"),
                    FilaTabla("Equipo", "MODIFY", "control.prod.ventas"),
                ]
            },
            acls={},
        )
        assert _Ternas(servicio.Consultar(Llamante(), principal=LUIS)) == {("luis@empresa.com", "SELECT", "control.prod.ventas")}

    def TestOtorgadoPorLaAppYRetiradoPorFueraNoSeMuestra(self):
        retirado = ItemGrant(LUIS, "SELECT", COSTOS)
        servicio, _, _ = Componer(acls={}, indice=Indice(de_la_app={retirado}))
        assert servicio.Consultar(Llamante(), principal=LUIS).entradas == ()


class TestOrigen:
    def TestAppYExterno(self):
        de_la_app = ItemGrant(LUIS, "SELECT", VENTAS)
        servicio, _, _ = Componer(
            privilegios={
                "table_privileges": [
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.costos"),
                ]
            },
            acls={},
            indice=Indice(de_la_app={de_la_app}),
        )
        origenes = {e.grant.objeto.identificador: e.origen for e in servicio.Consultar(Llamante(), principal=LUIS).entradas}
        assert origenes == {"control.prod.ventas": OrigenEntrada.APP, "control.prod.costos": OrigenEntrada.EXTERNO}

    def TestBitacoraNoDisponibleOrigenNoDeterminado(self):
        servicio, _, _ = Componer(
            privilegios={"table_privileges": [FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas")]},
            acls={},
            indice=Indice(fallar=True),
        )
        resultado = servicio.Consultar(Llamante(), principal=LUIS)
        assert [e.origen for e in resultado.entradas] == [OrigenEntrada.NO_DETERMINADO]
        assert resultado.origen_no_determinado


class TestAlcance:
    def TestNoAdministradorVeSoloLoQuePoseeOAdministra(self):
        servicio, _, _ = Componer(
            privilegios={
                "table_privileges": [
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                    FilaTabla("luis@empresa.com", "SELECT", "otro.prod.ajena"),
                ]
            },
        )
        resultado = servicio.Consultar(Llamante(), principal=LUIS)
        assert _Ternas(resultado) == {
            ("luis@empresa.com", "SELECT", "control.prod.ventas"),
            ("luis@empresa.com", "CAN_USE", "wh-1"),
            ("luis@empresa.com", "CAN_USE", "mi-app"),
        }
        assert resultado.alcance_datos is AlcanceDatos.POSEE_O_ADMINISTRA

    def TestRolNoDeterminadoSeAdvierte(self):
        servicio, _, _ = Componer(acls={}, detector=Detector(es_admin=False, determinado=False))
        assert servicio.Consultar(Llamante(), principal=LUIS).rol_no_determinado

    def TestManageEnUnCatalogoConMasModelosQueElTopeAvisa(self):
        canal = CanalDatosSimulado()
        modelos = [ObjetoSecurable(f"control.ml.m{n}", TipoObjeto.MODELO_ML) for n in range(3)]
        for modelo in modelos:
            canal.ConfigurarGrantsVigentes(modelo, [ItemGrant(LUIS, "EXECUTE", modelo)])
        servicio, _, _ = Componer(
            privilegios={"catalog_privileges": [FilaCatalogo("ana@empresa.com", "MANAGE", "control")]},
            acls={},
            canal_datos=canal,
            tope=2,
        )
        resultado = servicio.Consultar(Llamante(), objetos=modelos)
        assert len(resultado.entradas) == 2
        assert resultado.avisos_incompleto and resultado.posiblemente_incompleto


class TestPlanoDeControl:
    def TestSoloObjetosAdministradosYPropiedadNoRevocable(self):
        servicio, _, _ = Componer()
        resultado = servicio.Consultar(Llamante(), objetos=[WH, WH_AJENO], planos=(Plano.CONTROL,))
        assert _Ternas(resultado) == {("ana@empresa.com", "CAN_MANAGE", "wh-1"), ("luis@empresa.com", "CAN_USE", "wh-1")}
        administrador = servicio.Consultar(Llamante("admins"), objetos=[APP], planos=(Plano.CONTROL,))
        propiedad = next(e for e in administrador.entradas if e.grant.privilegio == "IS_OWNER")
        assert not propiedad.revocable and "propiedad" in propiedad.motivo_no_revocable

    def TestCargaPorPlanoNoTocaElOtro(self):
        servicio, sesion, canal = Componer()
        servicio.Consultar(Llamante(), principal=LUIS, planos=(Plano.DATOS,))
        assert canal.lecturas == []
        servicio.Consultar(Llamante(), principal=LUIS, planos=(Plano.CONTROL,))
        consultas_datos = len(sesion.consultas)
        assert consultas_datos > 0 and canal.lecturas

    def TestInventarioActualizadoTrasRevocar(self):
        acls = {WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)]}
        servicio, _, _ = Componer(acls=acls)
        assert ("luis@empresa.com", "CAN_USE", "wh-1") in _Ternas(servicio.Consultar(Llamante(), principal=LUIS))
        acls[WH] = [Permiso(ANA, "CAN_MANAGE", WH)]
        servicio.InvalidarObjeto(WH)
        assert _Ternas(servicio.Consultar(Llamante(), principal=LUIS)) == set()


class TestObjetos:
    def TestPrincipalYObjetos(self):
        servicio, _, _ = Componer(
            privilegios={
                "table_privileges": [
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                    FilaTabla("Equipo", "SELECT", "control.prod.ventas"),
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.costos"),
                ]
            },
        )
        resultado = servicio.Consultar(Llamante(), principal=LUIS, objetos=[VENTAS, WH])
        assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "control.prod.ventas"), ("luis@empresa.com", "CAN_USE", "wh-1")}

    def TestSoloObjetosTodosLosPrincipals(self):
        servicio, _, _ = Componer(
            privilegios={
                "table_privileges": [
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                    FilaTabla("Equipo", "MODIFY", "control.prod.ventas"),
                ]
            },
        )
        resultado = servicio.Consultar(Llamante(), objetos=[VENTAS])
        assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "control.prod.ventas"), ("Equipo", "MODIFY", "control.prod.ventas")}

    def TestSinPrincipalNiObjetosSeRechaza(self):
        servicio, _, _ = Componer()
        with pytest.raises(ValueError):
            servicio.Consultar(Llamante())


class TestFuentes:
    def TestFalloParcialDistintoDeAusencia(self):
        servicio, _, _ = Componer(
            privilegios={"catalog_privileges": [FilaCatalogo("luis@empresa.com", "BROWSE", "control")]},
            acls={},
            vistas_con_error={"table_privileges"},
            detector=Detector(es_admin=True),
        )
        resultado = servicio.Consultar(Llamante(), principal=LUIS)
        assert _Ternas(resultado) == {("luis@empresa.com", "BROWSE", "control")}
        assert resultado.fuentes_fallidas and not resultado.vacio
        assert TipoObjeto.TABLA_DELTA in resultado.tipos_no_consultados

    def TestSystemNoDisponibleConsultaLosCandidatosYAvisa(self):
        canal = CanalDatosSimulado()
        canal.ConfigurarGrantsVigentes(VENTAS, [ItemGrant(LUIS, "SELECT", VENTAS)])
        vistas = {"catalog_privileges", "schema_privileges", "table_privileges", "volume_privileges", "external_location_privileges", "connection_privileges"}
        servicio, _, _ = Componer(
            acls={},
            canal_datos=canal,
            vistas_inexistentes=vistas,
            indice=Indice(candidatos={"luis@empresa.com": [VENTAS]}),
            detector=Detector(es_admin=True),
        )
        resultado = servicio.Consultar(Llamante(), principal=LUIS)
        assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "control.prod.ventas")}
        assert any("no conoce" in aviso for aviso in resultado.avisos_incompleto)

    def TestModelosDeMlPorCandidatosSinAviso(self):
        modelo = ObjetoSecurable("control.ml.churn", TipoObjeto.MODELO_ML)
        canal = CanalDatosSimulado()
        canal.ConfigurarGrantsVigentes(modelo, [ItemGrant(LUIS, "EXECUTE", modelo)])
        servicio, _, _ = Componer(acls={}, canal_datos=canal, indice=Indice(candidatos={"luis@empresa.com": [modelo]}), detector=Detector(es_admin=True))
        resultado = servicio.Consultar(Llamante(), principal=LUIS)
        assert _Ternas(resultado) == {("luis@empresa.com", "EXECUTE", "control.ml.churn")}
        assert not resultado.posiblemente_incompleto


class TestObjetosCandidatos:
    def TestDeUnPrincipalSonLosDeSusEntradasVisibles(self):
        servicio, _, _ = Componer(
            privilegios={
                "table_privileges": [
                    FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
                    FilaTabla("luis@empresa.com", "SELECT", "otro.prod.ajena"),
                ]
            },
        )
        assert set(servicio.ObjetosCandidatos(Llamante(), principal=LUIS)) == {VENTAS, WH, APP}

    def TestSinPrincipalFiltraLoQueNoVeONoAdministra(self):
        indice = Indice(candidatos={None: [VENTAS, AJENA, WH, WH_AJENO]})
        servicio, _, _ = Componer(indice=indice)
        visibles = servicio.ObjetosCandidatos(Llamante(), visibles_uc=lambda objetos: [o for o in objetos if o != AJENA])
        assert visibles == (VENTAS, WH)

    def TestSinPrincipalSinResolucionNoRevelaObjetosDeDatos(self):
        servicio, _, _ = Componer(indice=Indice(candidatos={None: [VENTAS, WH]}))
        assert servicio.ObjetosCandidatos(Llamante()) == (WH,)


class TestNombresDeObjetos:
    """Tarea 7.11: el nombre legible de los objetos del plano de control llega al resultado."""

    def TestPorPrincipalPropagaLosNombresDeLasEntradasDeControl(self):
        servicio, _, _ = Componer()
        resultado = servicio.Consultar(Llamante(), principal=LUIS)
        assert resultado.nombres_objetos == {WH: "Serverless Starter Warehouse"}

    def TestPorObjetosExplicitosTambienLlevaLosNombres(self):
        servicio, _, _ = Componer()
        resultado = servicio.Consultar(Llamante(), objetos=[VENTAS, WH], planos=(Plano.CONTROL,))
        assert resultado.nombres_objetos == {WH: "Serverless Starter Warehouse"}

    def TestSoloPlanoDeDatosNoTieneNombres(self):
        servicio, _, _ = Componer()
        assert servicio.Consultar(Llamante(), principal=LUIS, planos=(Plano.DATOS,)).nombres_objetos == {}

    def TestNombresDeObjetosIndicadosSoloDelPlanoDeControl(self):
        servicio, _, _ = Componer()
        assert servicio.NombresObjetos([VENTAS, WH, APP]) == {WH: "Serverless Starter Warehouse"}
        assert servicio.NombresObjetos([]) == {}
