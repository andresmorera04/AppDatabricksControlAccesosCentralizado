"""Lecturas concurrentes del inventario (change `fronted-mejorado-revocar`, design.md D4).

Prueba real de uso en Databricks Free: el inventario de un grupo tardaba 26 s
en el plano de datos porque cada lectura de `system.information_schema` se
emitía en serie. Las lecturas independientes se hacen en paralelo, acotadas
por `maximo_lecturas_concurrentes_inventario`, sin cambiar resultados, orden
ni semántica de fallos:

- el auxiliar `LimitadorLecturas` conserva el orden y acota la concurrencia;
- el lector de Unity Catalog solapa las lecturas por vista, por objeto y por
  fuente de propietarios y de `MANAGE`;
- el servicio solapa la detección del administrador, los candidatos y la
  lectura de datos, y los propietarios con los titulares de `MANAGE`;
- una fuente que falla se sigue informando igual.
"""

import threading
import time

import pytest
from _soporte_inventario import (
    CanalDatosLento,
    FilaCatalogo,
    FilaEsquema,
    FilaTabla,
    MedidorConcurrencia,
    SesionInventarioLenta,
)

from control_accesos.autenticacion.modelos import IdentidadLlamante
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import Plano, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.inventario.admin_metastore import DeterminacionAdminMetastore
from control_accesos.inventario.composicion import ATRIBUTO_MAXIMO_LECTURAS_CONCURRENTES, CrearServicioInventario
from control_accesos.inventario.concurrencia import LimitadorLecturas, SesionAcotada
from control_accesos.inventario.lector_control import LectorPermisosControl
from control_accesos.inventario.lector_uc import LectorPrivilegiosUc
from control_accesos.inventario.servicio import ServicioInventarioPrivilegios
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad, PoliticaAdministracion

ANA = Principal("ana@empresa.com", TipoPrincipal.USUARIO)
EQUIPO = Principal("Equipo", TipoPrincipal.GRUPO)
VENTAS = ObjetoSecurable("control.prod.ventas", TipoObjeto.TABLA_DELTA)
COSTOS = ObjetoSecurable("control.prod.costos", TipoObjeto.TABLA_DELTA)
AJENA = ObjetoSecurable("otro.prod.ajena", TipoObjeto.TABLA_DELTA)
ESQUEMA = ObjetoSecurable("control.prod", TipoObjeto.ESQUEMA)
MODELO = ObjetoSecurable("control.ml.churn", TipoObjeto.MODELO_ML)

PRIVILEGIOS = {
    "catalog_privileges": [FilaCatalogo("Equipo", "USE_CATALOG", "control"), FilaCatalogo("Equipo", "MANAGE", "otro")],
    "schema_privileges": [FilaEsquema("Equipo", "USE_SCHEMA", "control.prod")],
    "table_privileges": [
        FilaTabla("Equipo", "SELECT", "control.prod.ventas"),
        FilaTabla("Equipo", "MODIFY", "control.prod.costos"),
        FilaTabla("Equipo", "SELECT", "otro.prod.ajena"),
        FilaTabla("luis@empresa.com", "SELECT", "control.prod.ventas"),
    ],
}
PROPIETARIOS = {
    "tables": [
        {"table_catalog": "control", "table_schema": "prod", "table_name": "ventas", "table_owner": "ana@empresa.com"},
        {"table_catalog": "control", "table_schema": "prod", "table_name": "costos", "table_owner": "ana@empresa.com"},
        {"table_catalog": "otro", "table_schema": "prod", "table_name": "ajena", "table_owner": "otro@empresa.com"},
    ],
    "schemata": [{"catalog_name": "control", "schema_name": "prod", "schema_owner": "ana@empresa.com"}],
    "catalogs": [
        {"catalog_name": "control", "catalog_owner": "ana@empresa.com"},
        {"catalog_name": "otro", "catalog_owner": "otro@empresa.com"},
    ],
}


class Registrador:
    def __init__(self):
        self.errores = []
        self._cerrojo = threading.Lock()

    def Registrar(self, excepcion, modulo=None, contexto=None):
        with self._cerrojo:
            self.errores.append((modulo, contexto, str(excepcion)))


class DetectorLento:
    def __init__(self, medidor, es_admin=False):
        self.medidor, self.es_admin = medidor, es_admin

    def Evaluar(self, identidad):
        return self.medidor.Medir(lambda: DeterminacionAdminMetastore(self.es_admin, True))


class IndiceLento:
    def __init__(self, medidor, candidatos=()):
        self.medidor, self.candidatos = medidor, tuple(candidatos)

    def ObjetosCandidatos(self, principal=None):
        return self.medidor.Medir(lambda: self.candidatos)

    def Origenes(self, grants):
        return {}


class CanalAclVacio:
    def ListarGrantsParaAutoridad(self, objeto):
        return []


class DescubridorVacio:
    def __getattr__(self, nombre):
        return lambda: ()


def _Lector(medidor, maximo, canal=None, tope=100, registrador=None, **sesion):
    sesion_uc = SesionInventarioLenta(medidor, **sesion)
    lector = LectorPrivilegiosUc(
        sesion=sesion_uc,
        canal_datos=canal or CanalDatosLento(medidor),
        maximo_objetos_consulta_por_objeto=tope,
        registrador_errores=registrador,
        limitador=LimitadorLecturas(maximo),
    )
    return lector, sesion_uc


def _Servicio(medidor, maximo, candidatos=(), canal=None, registrador=None, es_admin=False, **sesion):
    limitador = LimitadorLecturas(maximo)
    sesion_uc = SesionInventarioLenta(medidor, **sesion)
    servicio = ServicioInventarioPrivilegios(
        lector_uc=LectorPrivilegiosUc(
            sesion=sesion_uc,
            canal_datos=canal or CanalDatosLento(medidor),
            maximo_objetos_consulta_por_objeto=100,
            registrador_errores=registrador,
            limitador=limitador,
        ),
        lector_control=LectorPermisosControl(
            canal_control=CanalAclVacio(),
            descubridor=DescubridorVacio(),
            politica=PoliticaAdministracion(["CAN_MANAGE"], "admins"),
            maximo_lecturas_concurrentes=2,
            segundos_vigencia_cache=60,
        ),
        indice=IndiceLento(medidor, candidatos),
        detector=DetectorLento(medidor, es_admin),
        registrador_errores=registrador,
        limitador=limitador,
    )
    return servicio, sesion_uc


# --------------------------------------------------------------------- #
# Auxiliar compartido.
# --------------------------------------------------------------------- #


class TestLimitadorLecturas:
    def TestConservaElOrdenYAcotaLaConcurrencia(self):
        medidor = MedidorConcurrencia(0.03)
        limitador = LimitadorLecturas(3)
        tareas = [lambda i=i: limitador.Ejecutar(medidor.Medir, lambda: i * 10) for i in range(9)]
        assert limitador.EnParalelo(tareas) == [i * 10 for i in range(9)]
        assert medidor.maximo == 3

    def TestUnoEsSecuencialEnElHiloQueLlama(self):
        hilos = []
        limitador = LimitadorLecturas(1)
        limitador.EnParalelo([lambda: hilos.append(threading.get_ident()) for _ in range(3)])
        assert set(hilos) == {threading.get_ident()}

    def TestLaExcepcionDeUnaTareaSePropagaEnOrden(self):
        def Falla(texto):
            raise RuntimeError(texto)

        with pytest.raises(RuntimeError, match="primera"):
            LimitadorLecturas(4).EnParalelo([lambda: 1, lambda: Falla("primera"), lambda: Falla("segunda")])

    @pytest.mark.parametrize("maximo", [0, -1, "8", None, 2.5])
    def TestMaximoInvalido(self, maximo):
        with pytest.raises(ValueError, match="maximo_lecturas_concurrentes_inventario"):
            LimitadorLecturas(maximo)

    def TestSesionAcotadaComparteElCupo(self):
        medidor = MedidorConcurrencia(0.03)
        limitador = LimitadorLecturas(2)

        class Sesion:
            def EjecutarParametrizado(self, sentencia, parametros):
                return medidor.Medir(lambda: [[sentencia]])

            def sql(self, sentencia):
                return medidor.Medir(lambda: [[sentencia]])

        acotada = SesionAcotada(Sesion(), limitador)
        tareas = [lambda i=i: acotada.EjecutarParametrizado(f"s{i}", {}) for i in range(4)]
        tareas += [lambda i=i: acotada.sql(f"q{i}") for i in range(4)]
        resultado = LimitadorLecturas(8).EnParalelo(tareas)
        assert resultado == [[[f"s{i}"]] for i in range(4)] + [[[f"q{i}"]] for i in range(4)]
        assert medidor.maximo == 2


# --------------------------------------------------------------------- #
# Lector de Unity Catalog.
# --------------------------------------------------------------------- #


class TestLectorUcConcurrente:
    def TestLasLecturasPorVistaSeSolapanSinSuperarElMaximo(self):
        medidor = MedidorConcurrencia()
        lector, sesion = _Lector(medidor, 3, privilegios=PRIVILEGIOS)
        inicio = time.perf_counter()
        lector.LeerPorPrincipal(EQUIPO)
        transcurrido = time.perf_counter() - inicio
        assert len(sesion.consultas) == 6
        assert medidor.maximo == 3
        assert transcurrido < 6 * medidor.segundos

    def TestMismoResultadoYOrdenQueEnSerie(self):
        en_serie, _ = _Lector(MedidorConcurrencia(0.01), 1, privilegios=PRIVILEGIOS, vistas_inexistentes={"volume_privileges"})
        paralelo, _ = _Lector(MedidorConcurrencia(0.01), 8, privilegios=PRIVILEGIOS, vistas_inexistentes={"volume_privileges"})
        assert paralelo.LeerPorPrincipal(EQUIPO) == en_serie.LeerPorPrincipal(EQUIPO)
        objetos = [VENTAS, ESQUEMA, MODELO, AJENA, ObjetoSecurable("control", TipoObjeto.CATALOGO)]
        assert paralelo.LeerPorObjetos(objetos) == en_serie.LeerPorObjetos(objetos)
        assert paralelo.LeerPropietarios(objetos) == en_serie.LeerPropietarios(objetos)
        assert paralelo.LeerTitularesManage(objetos) == en_serie.LeerTitularesManage(objetos)

    def TestUnaVistaQueFallaSeSigueInformando(self):
        registrador = Registrador()
        lector, _ = _Lector(MedidorConcurrencia(), 8, registrador=registrador, privilegios=PRIVILEGIOS, vistas_con_error={"schema_privileges", "connection_privileges"})
        lectura = lector.LeerPorPrincipal(EQUIPO)
        assert [f.fuente for f in lectura.fuentes_fallidas] == ["schema_privileges", "connection_privileges"]
        assert ItemGrant(EQUIPO, "SELECT", VENTAS) in lectura.grants
        assert sorted(contexto for _, contexto, _ in registrador.errores) == [
            "lectura de system.information_schema.connection_privileges",
            "lectura de system.information_schema.schema_privileges",
        ]

    def TestFallosDePropietariosYManageEnElOrdenDeLasFuentes(self):
        registrador = Registrador()
        lector, _ = _Lector(
            MedidorConcurrencia(), 8, registrador=registrador, propietarios=PROPIETARIOS,
            vistas_con_error={"tables", "schemata", "table_privileges", "catalog_privileges"},
        )
        fallos_propietarios, fallos_manage = [], []
        propietarios = lector.LeerPropietarios([VENTAS], fallos=fallos_propietarios)
        lector.LeerTitularesManage([VENTAS], fallos=fallos_manage)
        assert propietarios == {ObjetoSecurable("control", TipoObjeto.CATALOGO): "ana@empresa.com"}
        assert [f.fuente for f in fallos_propietarios] == ["tables", "schemata"]
        assert [f.fuente for f in fallos_manage] == ["table_privileges", "catalog_privileges"]
        assert len(registrador.errores) == 4

    def TestConsultaPorObjetoEnParaleloRespetaElTope(self):
        medidor = MedidorConcurrencia()
        objetos = [ObjetoSecurable(f"control.ml.m{i}", TipoObjeto.MODELO_ML) for i in range(6)]
        directos = {o: [ItemGrant(EQUIPO, "EXECUTE", o)] for o in objetos}
        canal = CanalDatosLento(medidor, directos=directos, fallar={objetos[2]})
        lector, _ = _Lector(medidor, 3, canal=canal, tope=4)
        lectura = lector.ConsultarPorObjeto(objetos)
        assert sorted(canal.consultados, key=objetos.index) == objetos[:4]
        assert medidor.maximo == 3
        assert lectura.grants == tuple(ItemGrant(EQUIPO, "EXECUTE", o) for o in (objetos[0], objetos[1], objetos[3]))
        assert [f.motivo.split(":")[0] for f in lectura.fuentes_fallidas] == ["modelo_ml 'control.ml.m2'"]
        assert len(lectura.avisos_incompleto) == 1

    def TestConsultaPorObjetoIgualQueEnSerie(self):
        objetos = [ObjetoSecurable(f"control.ml.m{i}", TipoObjeto.MODELO_ML) for i in range(5)]
        directos = {o: [ItemGrant(EQUIPO, "EXECUTE", o), ItemGrant(ANA, "MANAGE", o)] for o in objetos}
        lecturas = []
        for maximo in (1, 8):
            medidor = MedidorConcurrencia(0.01)
            lector, _ = _Lector(medidor, maximo, canal=CanalDatosLento(medidor, directos=directos, fallar={objetos[1]}), tope=3)
            lecturas.append(lector.ConsultarPorObjeto(objetos))
        assert lecturas[0] == lecturas[1]


# --------------------------------------------------------------------- #
# Servicio.
# --------------------------------------------------------------------- #


class TestServicioConcurrente:
    def TestDetectorCandidatosYLecturaSeSolapan(self):
        medidor = MedidorConcurrencia(0.1)
        servicio, _ = _Servicio(medidor, 8, privilegios=PRIVILEGIOS, propietarios=PROPIETARIOS)
        inicio = time.perf_counter()
        resultado = servicio.Consultar(IdentidadLlamante(principal=ANA), principal=EQUIPO, planos=(Plano.DATOS,))
        transcurrido = time.perf_counter() - inicio
        assert medidor.maximo >= 8
        # En serie: detector + candidatos + 6 vistas + 3 propietarios + 3 MANAGE = 14 lecturas.
        assert transcurrido < 6 * medidor.segundos
        assert ItemGrant(EQUIPO, "SELECT", VENTAS) in {e.grant for e in resultado.entradas}

    def TestMismoResultadoQueEnSerieConRespaldos(self):
        candidatos = (ESQUEMA, MODELO)
        directos = {ESQUEMA: [ItemGrant(EQUIPO, "USE SCHEMA", ESQUEMA)], MODELO: [ItemGrant(EQUIPO, "EXECUTE", MODELO)]}
        resultados, errores = [], []
        for maximo in (1, 8):
            medidor = MedidorConcurrencia(0.01)
            registrador = Registrador()
            servicio, _ = _Servicio(
                medidor, maximo, candidatos=candidatos, registrador=registrador,
                canal=CanalDatosLento(medidor, directos=directos),
                privilegios=PRIVILEGIOS, propietarios=PROPIETARIOS,
                vistas_con_error={"schema_privileges", "volume_privileges"},
            )
            identidad = IdentidadLlamante(principal=ANA)
            resultados.append(
                (
                    servicio.Consultar(identidad, principal=EQUIPO, planos=(Plano.DATOS,)),
                    servicio.Consultar(identidad, objetos=[VENTAS, COSTOS, AJENA, ESQUEMA], planos=(Plano.DATOS,)),
                )
            )
            errores.append(sorted(registrador.errores))
        assert resultados[0] == resultados[1]
        assert errores[0] == errores[1]
        por_principal = resultados[1][0]
        # Primero el fallo de la lectura de MANAGE (filtro) y después los de las vistas, como en serie.
        assert [f.fuente for f in por_principal.fuentes_fallidas] == ["schema_privileges", "schema_privileges", "volume_privileges"]
        assert ItemGrant(EQUIPO, "USE SCHEMA", ESQUEMA) in {e.grant for e in por_principal.entradas}

    def TestPropietariosYManageSeSolapan(self):
        medidor = MedidorConcurrencia(0.05)
        servicio, sesion = _Servicio(medidor, 8, privilegios=PRIVILEGIOS, propietarios=PROPIETARIOS)
        filtro = servicio._Filtro(IdentidadLlamante(principal=ANA), False, [VENTAS, AJENA], [])
        assert filtro is not None
        # tables/schemata/catalogs y table/schema/catalog_privileges a la vez.
        assert medidor.maximo == 6


# --------------------------------------------------------------------- #
# Composición.
# --------------------------------------------------------------------- #


def TestComposicionAcotaConElMaximoConfigurado():
    configuracion = ConfiguracionApp.Cargar()

    class Sesion:
        def EjecutarParametrizado(self, sentencia, parametros):
            return []

    servicio = CrearServicioInventario(
        configuracion,
        sesion_sql_llamante=Sesion(),
        canal_datos_llamante=object(),
        canal_control_app=object(),
        descubridor_control=object(),
        sesion_sql_app=Sesion(),
        politicas=CrearPoliticasAutoridad(configuracion),
    )
    maximo = configuracion.ObtenerAtributo(ATRIBUTO_MAXIMO_LECTURAS_CONCURRENTES)
    assert servicio._limitador.maximo == maximo
    assert servicio._lector_uc._limitador is servicio._limitador
    assert isinstance(servicio._detector._sesion, SesionAcotada)
