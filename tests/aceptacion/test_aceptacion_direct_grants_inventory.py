"""Pruebas de aceptación de la spec `direct-grants-inventory` (change `fronted-mejorado-revocar`, tarea 8.1).

Una prueba por escenario, con el mismo nombre y en el orden de la spec.
Ejercitan la lógica real del inventario de privilegios directos:

- `ServicioInventarioPrivilegios` con sus piezas reales: `LectorPrivilegiosUc`
  (vistas de `system.information_schema` y consulta objeto por objeto),
  `FiltroAlcanceDatos`, `DetectorAdminMetastore`, `LectorPermisosControl`
  (con la política de administración configurada en `app_properties.json`) e
  `IndiceBitacora` (origen y objetos candidatos);
- la composición real (`CrearServicioInventario`, `FiltroVisiblesUc`) y la
  resolución de nombres (`ResolutorObjetos`);
- las operaciones del API (`rutas_inventario`, `rutas_revocacion`) a través de
  `TestClient` de FastAPI, con el pipeline real de revocación.

Los dobles son en memoria, sin red ni Databricks: la sesión SQL OBO sobre las
vistas de `system` (`SesionInventarioFalsa`, ampliada aquí con la vista de
metastores y un rechazo `PERMISSION_DENIED`), el canal de datos simulado
(`SHOW GRANTS`), las listas de permisos del plano de control
(`CanalAclMemoria`), la tabla `bitacora_eventos` y el cliente de Unity Catalog
y la sesión de la resolución de nombres. Los escenarios que describen hechos
del workspace real (qué devuelven las vistas de `system`) se comprueban sobre
esos dobles, demostrando el contrato del que depende el código.
"""

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
for _carpeta in ("unitarias", "funcionales"):
    if str(RAIZ / "tests" / _carpeta) not in sys.path:
        sys.path.insert(0, str(RAIZ / "tests" / _carpeta))

from _soporte_api import TOKEN_ANA, MontarApi  # noqa: E402
from _soporte_inventario import FilaCatalogo, FilaEsquema, FilaTabla, SesionInventarioFalsa  # noqa: E402
from _soporte_inventario_api import CanalAclMemoria, DescubridorFijo, Permiso  # noqa: E402
from _soporte_resolucion import ClienteUcFalso, Reglas, SesionSqlFalsa  # noqa: E402
from _soporte_revocacion import Canales, CrearPreFlight, RegistradorEventos  # noqa: E402

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante  # noqa: E402
from control_accesos.canales.simulados.canales_simulados import CanalDatosSimulado  # noqa: E402
from control_accesos.configuracion import ConfiguracionApp  # noqa: E402
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, Plano, TipoObjeto, TipoPrincipal  # noqa: E402
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal  # noqa: E402
from control_accesos.inventario.admin_metastore import DetectorAdminMetastore  # noqa: E402
from control_accesos.inventario.composicion import CrearServicioInventario, FiltroVisiblesUc  # noqa: E402
from control_accesos.inventario.indice_bitacora import IndiceBitacora  # noqa: E402
from control_accesos.inventario.lector_control import LectorPermisosControl  # noqa: E402
from control_accesos.inventario.lector_uc import FUENTES_VISTA_UC, LectorPrivilegiosUc  # noqa: E402
from control_accesos.inventario.modelos import AlcanceDatos, OrigenEntrada  # noqa: E402
from control_accesos.inventario.servicio import ServicioInventarioPrivilegios  # noqa: E402
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion  # noqa: E402
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad  # noqa: E402
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos  # noqa: E402
from control_accesos.seleccion.resultados import EstadoResolucion  # noqa: E402

CONFIGURACION = ConfiguracionApp.Cargar()
CATALOGO_APP = "control"

ANA = Principal("ana@empresa.com", TipoPrincipal.USUARIO)
BETO = Principal("beto@empresa.com", TipoPrincipal.USUARIO)
LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
EQUIPO = Principal("Equipo", TipoPrincipal.GRUPO)

CLIENTES = ObjetoSecurable("ventas.core.clientes", TipoObjeto.TABLA_DELTA)
FACTURAS = ObjetoSecurable("ventas.core.facturas", TipoObjeto.TABLA_DELTA)
GASTOS = ObjetoSecurable("costos.core.gastos", TipoObjeto.TABLA_DELTA)
AJENA = ObjetoSecurable("otro.core.ajena", TipoObjeto.TABLA_DELTA)
CATALOGO_VENTAS = ObjetoSecurable("ventas", TipoObjeto.CATALOGO)
MODELO = ObjetoSecurable("ventas.ml.churn", TipoObjeto.MODELO_ML)

WH = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
WH_AJENO = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)
CLUSTER = ObjetoSecurable("0101-abc", TipoObjeto.COMPUTO_CLASICO)
APP = ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP)
TOKENS = ObjetoSecurable(CONFIGURACION.ObtenerAtributo("identificador_logico_uso_token"), TipoObjeto.USO_TOKEN)

GRUPO_ADMIN_WORKSPACE = CONFIGURACION.ObtenerAtributo("grupo_administradores_workspace")

VISTAS_PRIVILEGIOS = tuple(fuente.vista for fuente in FUENTES_VISTA_UC)


def _Propietario(tabla, propietario):
    catalogo, esquema, nombre = tabla.split(".")
    return {"table_catalog": catalogo, "table_schema": esquema, "table_name": nombre, "table_owner": propietario}


PROPIETARIOS = {
    "tables": [
        _Propietario("ventas.core.clientes", "ana@empresa.com"),
        _Propietario("ventas.core.facturas", "otro@empresa.com"),
        _Propietario("costos.core.gastos", "otro@empresa.com"),
        _Propietario("otro.core.ajena", "otro@empresa.com"),
    ],
    "schemata": [],
    "catalogs": [],
}


# ===================================================================== #
# Dobles propios de la aceptación
# ===================================================================== #


class SesionLlamante(SesionInventarioFalsa):
    """Sesión OBO del llamante: vistas de privilegios, propietarios, metastore y pertenencia.

    Añade a `SesionInventarioFalsa` la vista de metastores (propietario del
    metastore) y vistas que rechazan al llamante con `PERMISSION_DENIED`.
    """

    def __init__(self, propietario_metastore="System user", fallar_metastore=False, vistas_denegadas=(), **opciones):
        super().__init__(**opciones)
        self.propietario_metastore = propietario_metastore
        self.fallar_metastore = fallar_metastore
        self.vistas_denegadas = set(vistas_denegadas)

    def EjecutarParametrizado(self, sentencia, parametros):
        if "information_schema.metastores" in sentencia:
            self.consultas.append((sentencia, dict(parametros)))
            if self.fallar_metastore:
                raise RuntimeError("PERMISSION_DENIED: system.information_schema.metastores")
            return [[self.propietario_metastore]]
        vista = re.search(r"FROM\s+system\.information_schema\.(\w+)", sentencia, re.IGNORECASE)
        if vista is not None and vista.group(1).lower() in self.vistas_denegadas:
            self.consultas.append((sentencia, dict(parametros)))
            raise RuntimeError(f"PERMISSION_DENIED: User does not have USE SCHEMA on system.information_schema.{vista.group(1)}")
        return super().EjecutarParametrizado(sentencia, parametros)


def Evento(momento, operacion, resultado, principal, privilegio, objeto, usuario="ana@empresa.com"):
    """Evento estructurado de `bitacora_eventos`."""
    return {
        "marca_tiempo": f"2026-12-04T10:{momento:02d}:00",
        "operacion": operacion,
        "resultado": resultado,
        "usuario": usuario,
        "principal": principal.identificador,
        "objeto": objeto.identificador,
        "tipo_objeto": objeto.tipo.value,
        "privilegio": privilegio,
    }


def Otorgado(momento, principal, privilegio, objeto, usuario="ana@empresa.com"):
    return Evento(momento, "otorgar", "otorgado", principal, privilegio, objeto, usuario)


def Revocado(momento, principal, privilegio, objeto, usuario="ana@empresa.com"):
    return Evento(momento, "revocar", "revocado", principal, privilegio, objeto, usuario)


class SesionBitacora:
    """Sesión SQL con la identidad de la App sobre `bitacora_eventos` en memoria."""

    def __init__(self, eventos=(), fallar=False):
        self.eventos = list(eventos)
        self.fallar = fallar
        self.consultas = []

    def EjecutarParametrizado(self, sentencia, parametros):
        self.consultas.append((sentencia, dict(parametros)))
        if self.fallar:
            raise RuntimeError("PERMISSION_DENIED: User does not have SELECT on bitacora_eventos")
        principales = {v.casefold() for k, v in parametros.items() if re.fullmatch(r"p\d+", k)}
        objetos = {v for k, v in parametros.items() if re.fullmatch(r"o\d+", k)}
        filas = [
            e
            for e in self.eventos
            if e["operacion"] in (parametros["op_otorgar"], parametros["op_revocar"])
            and (not principales or e["principal"].casefold() in principales)
            and (not objetos or e["objeto"] in objetos)
        ]
        filas.sort(key=lambda e: e["marca_tiempo"])
        return [
            [e["principal"], e["objeto"], e["tipo_objeto"], e["privilegio"], e["operacion"], e["resultado"], e["marca_tiempo"]]
            for e in filas
        ]


class RegistradorErrores:
    """Bitácora de errores espía."""

    def __init__(self):
        self.errores = []

    def Registrar(self, excepcion, modulo=None, contexto=None, usuario=None):
        self.errores.append({"excepcion": excepcion, "modulo": modulo, "contexto": contexto})


class Inventario:
    """Servicio real del inventario y sus dobles, para inspeccionarlos."""

    def __init__(self, servicio, sesion, canal_acl, bitacora, canal_datos, registrador):
        self.servicio = servicio
        self.sesion = sesion
        self.canal_acl = canal_acl
        self.bitacora = bitacora
        self.canal_datos = canal_datos
        self.registrador = registrador

    def Consultar(self, llamante, **opciones):
        return self.servicio.Consultar(llamante, **opciones)


def _Componer(
    privilegios=None,
    propietarios=None,
    acls=None,
    eventos=(),
    bitacora_caida=False,
    canal_datos=None,
    tope=100,
    visibles_uc=None,
    canal_acl=None,
    **sesion,
):
    """Compone el `ServicioInventarioPrivilegios` real con dobles en memoria."""
    sesion_uc = SesionLlamante(
        privilegios=privilegios or {},
        propietarios=PROPIETARIOS if propietarios is None else propietarios,
        **sesion,
    )
    acls = {} if acls is None else acls
    canal_acl = canal_acl or CanalAclMemoria(acls)
    bitacora = SesionBitacora(eventos, fallar=bitacora_caida)
    canal_datos = canal_datos or CanalDatosSimulado()
    registrador = RegistradorErrores()
    servicio = ServicioInventarioPrivilegios(
        lector_uc=LectorPrivilegiosUc(
            sesion=sesion_uc,
            canal_datos=canal_datos,
            maximo_objetos_consulta_por_objeto=tope,
            registrador_errores=registrador,
        ),
        lector_control=LectorPermisosControl(
            canal_control=canal_acl,
            descubridor=DescubridorFijo(list(acls)),
            politica=CrearPoliticasAutoridad(CONFIGURACION).ParaPlano(Plano.CONTROL),
            maximo_lecturas_concurrentes=2,
            segundos_vigencia_cache=60,
            registrador_errores=registrador,
        ),
        indice=IndiceBitacora(sesion=bitacora, catalogo=CATALOGO_APP),
        detector=DetectorAdminMetastore(sesion=sesion_uc, registrador_errores=registrador),
        visibles_uc=visibles_uc,
    )
    return Inventario(servicio, sesion_uc, canal_acl, bitacora, canal_datos, registrador)


def Llamante(principal=ANA, *grupos):
    return IdentidadLlamante(principal=principal, grupos=tuple(Grupo(f"id-{g}", g) for g in grupos))


def _Ternas(resultado):
    return {(e.grant.principal.identificador, e.grant.privilegio, e.grant.objeto.identificador) for e in resultado.entradas}


def _Api(inventario_por_token, revocacion_por_token=None):
    """App de pruebas con el inventario (y la revocación) de cada token."""
    return MontarApi(fabrica_inventario=inventario_por_token, fabrica_revocacion=revocacion_por_token)


def _ConsultarApi(entorno, cuerpo, token=TOKEN_ANA):
    return entorno.cliente.post(entorno.Ruta("ruta_inventario"), json=cuerpo, headers=entorno.Encabezados(token))


def _TernasApi(respuesta):
    return {
        (e["principal"]["identificador"], e["privilegio"], e["objeto"]["identificador"]) for e in respuesta.json()["entradas"]
    }


def _PrincipalApi(principal):
    return {"tipo": principal.tipo.value, "identificador": principal.identificador}


def _ItemApi(principal, privilegio, objeto):
    return {
        "principal": _PrincipalApi(principal),
        "privilegio": privilegio,
        "objeto": {"tipo": objeto.tipo.value, "identificador": objeto.identificador},
    }


class CanalAclDesdeSimulado:
    """Lectura de listas de permisos (identidad de la App) sobre el canal de control simulado.

    El inventario y el pipeline de revocación comparten así el mismo estado
    vigente del plano de control.
    """

    def __init__(self, canal_control):
        self._canal = canal_control

    def ListarGrantsParaAutoridad(self, objeto):
        return [Permiso(g.principal, g.privilegio, objeto) for g in self._canal.ListarGrantsVigentes(objeto)]


def _MundoRevocacion():
    """Inventario y revocación sobre el mismo plano de control simulado."""
    canal_datos, canal_control = Canales(control={WH: [ItemGrant(ANA, "CAN_MANAGE", WH), ItemGrant(LUIS, "CAN_USE", WH)]})
    inventario = _Componer(acls={WH: []}, canal_acl=CanalAclDesdeSimulado(canal_control))
    eventos = RegistradorEventos()

    def Pipeline(token):
        return PipelineRevocacion(
            canal_datos=canal_datos,
            canal_control=canal_control,
            pre_flight=CrearPreFlight(canal_datos, canal_control),
            registrador_eventos=eventos,
            limite_items_por_lote=3,
        )

    # Un único servicio de inventario para todas las peticiones: su caché de
    # listas de permisos sobrevive entre consultas, como la caché del proceso.
    entorno = _Api(lambda token: inventario.servicio, Pipeline)
    return entorno, canal_control, eventos


def _ResolutorNombres():
    """Resolución de nombres real con la visibilidad OBO simulada de Ana."""
    return ResolutorObjetos(
        reglas=Reglas(),
        cliente_obo=ClienteUcFalso(catalogos=("ventas", "costos")),
        sesion_sql=SesionSqlFalsa(
            tablas={("ventas", "core", "clientes"): "MANAGED", ("ventas", "core", "facturas"): "MANAGED"},
            esquemas={("ventas", "core")},
        ),
        descubridor_control=DescubridorFijo([]),
        usuario=ANA.identificador,
    )


# ===================================================================== #
# Privilegios directos vigentes de un principal
# ===================================================================== #


def TestEscenarioPrincipalConPrivilegiosEnAmbosPlanos():
    """Scenario: Principal con privilegios en ambos planos.

    WHEN un llamante con alcance sobre todos esos objetos consulta un usuario que tiene `SELECT` sobre dos tablas y `CAN_USE` sobre un SQL warehouse
    THEN el resultado contiene tres entradas, una por cada privilegio sobre cada objeto, con el nombre completo de cada objeto
    """
    propietarios = {**PROPIETARIOS, "tables": [_Propietario(t, "ana@empresa.com") for t in ("ventas.core.clientes", "ventas.core.facturas")]}
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas"),
            ]
        },
        propietarios=propietarios,
        acls={WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)]},
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert len(resultado.entradas) == 3
    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        ("luis@empresa.com", "SELECT", "ventas.core.facturas"),
        ("luis@empresa.com", "CAN_USE", "wh-1"),
    }
    tipos = {e.grant.objeto.identificador: e.grant.objeto.tipo for e in resultado.entradas}
    assert tipos == {"ventas.core.clientes": TipoObjeto.TABLA_DELTA, "ventas.core.facturas": TipoObjeto.TABLA_DELTA, "wh-1": TipoObjeto.SQL_WAREHOUSE}


def TestEscenarioVariosPrivilegiosSobreUnMismoObjeto():
    """Scenario: Varios privilegios sobre un mismo objeto.

    WHEN un principal tiene `SELECT` y `MODIFY` sobre una misma tabla que está dentro del alcance del llamante
    THEN el resultado contiene dos entradas para esa tabla, una por privilegio
    """
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
                FilaTabla("luis@empresa.com", "MODIFY", "ventas.core.clientes"),
            ]
        }
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert sorted(e.grant.privilegio for e in resultado.entradas if e.grant.objeto == CLIENTES) == ["MODIFY", "SELECT"]
    assert len(resultado.entradas) == 2


def TestEscenarioPrincipalSinPrivilegiosDirectos():
    """Scenario: Principal sin privilegios directos.

    WHEN se consulta un principal que no tiene privilegios directos dentro del alcance del llamante
    THEN el resultado está vacío y lo indica como tal, distinto de un fallo de consulta
    """
    sano = _Componer(acls={WH: [Permiso(ANA, "CAN_MANAGE", WH)]})
    con_fallo = _Componer(vistas_con_error={"table_privileges"})
    entorno = _Api(lambda token: sano.servicio)

    resultado = sano.Consultar(Llamante(), principal=LUIS)
    cuerpo = _ConsultarApi(entorno, {"principal": _PrincipalApi(LUIS)}).json()
    fallido = con_fallo.Consultar(Llamante(), principal=LUIS)

    assert resultado.entradas == () and resultado.vacio and not resultado.posiblemente_incompleto
    assert cuerpo["entradas"] == [] and cuerpo["vacio"] is True and cuerpo["fuentes_fallidas"] == []
    assert fallido.entradas == () and not fallido.vacio and fallido.fuentes_fallidas


# ===================================================================== #
# Exclusión de los privilegios heredados
# ===================================================================== #

PRIVILEGIOS_GRUPO = {
    "table_privileges": [
        FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        FilaTabla("Equipo", "MODIFY", "ventas.core.clientes"),
    ]
}


def TestEscenarioUsuarioConPrivilegiosPropiosYDeGrupo():
    """Scenario: Usuario con privilegios propios y de grupo.

    WHEN se consulta un usuario que tiene `SELECT` directo sobre una tabla y pertenece a un grupo con `MODIFY` sobre la misma tabla
    THEN el resultado incluye `SELECT` y no incluye `MODIFY`
    """
    inventario = _Componer(privilegios=PRIVILEGIOS_GRUPO)

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "ventas.core.clientes")}


def TestEscenarioConsultaDelGrupo():
    """Scenario: Consulta del grupo.

    WHEN se consulta ese grupo
    THEN el resultado incluye `MODIFY` sobre la tabla y no incluye los privilegios directos de sus miembros
    """
    inventario = _Componer(privilegios=PRIVILEGIOS_GRUPO)

    resultado = inventario.Consultar(Llamante(), principal=EQUIPO)

    assert _Ternas(resultado) == {("Equipo", "MODIFY", "ventas.core.clientes")}


def TestEscenarioOtorgamientoEnElCatalogo():
    """Scenario: Otorgamiento en el catálogo.

    WHEN un principal tiene `SELECT` otorgado en un catálogo
    THEN el resultado muestra una entrada sobre el catálogo y ninguna sobre las tablas que lo heredan
    """
    inventario = _Componer(
        privilegios={
            "catalog_privileges": [FilaCatalogo("luis@empresa.com", "SELECT", "ventas")],
            "schema_privileges": [FilaEsquema("luis@empresa.com", "SELECT", "ventas.core", heredado="CATALOG")],
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes", heredado="CATALOG"),
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas", heredado="CATALOG"),
            ],
        },
        propietario_metastore="ana@empresa.com",
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert [(e.grant.objeto, e.grant.privilegio) for e in resultado.entradas] == [(CATALOGO_VENTAS, "SELECT")]


def TestEscenarioPermisoHeredadoEnElPlanoDeControl():
    """Scenario: Permiso heredado en el plano de control.

    WHEN un principal figura en los permisos de un SQL warehouse solo por herencia
    THEN el resultado no incluye esa entrada
    """
    inventario = _Componer(acls={WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH, heredado=True)]})

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert inventario.canal_acl.lecturas == [WH]
    assert resultado.entradas == ()


# ===================================================================== #
# Estado vigente leído del sistema real
# ===================================================================== #


def TestEscenarioPrivilegioOtorgadoPorLaAppYRetiradoPorFuera():
    """Scenario: Privilegio otorgado por la App y retirado por fuera.

    WHEN la bitácora registra que la App otorgó un privilegio y ese privilegio fue retirado después por otro medio
    THEN el inventario no lo muestra
    """
    inventario = _Componer(privilegios={"table_privileges": []}, eventos=[Otorgado(1, LUIS, "SELECT", CLIENTES)])

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert resultado.entradas == ()
    assert inventario.servicio.ObjetosCandidatos(Llamante(), principal=LUIS) == ()


def TestEscenarioPrivilegioOtorgadoPorFueraDeLaApp():
    """Scenario: Privilegio otorgado por fuera de la App.

    WHEN un privilegio vigente fue otorgado por un medio distinto de la App y está dentro del alcance del llamante
    THEN el inventario lo muestra
    """
    inventario = _Componer(privilegios={"table_privileges": [FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes")]})

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "ventas.core.clientes")}
    assert inventario.bitacora.eventos == []


def TestEscenarioObjetoDelPlanoDeControl():
    """Scenario: Objeto del plano de control.

    WHEN se consulta un principal con permisos directos sobre un cómputo, un SQL warehouse, una Databricks App o el uso de tokens que el llamante administra
    THEN el inventario los obtiene del REST API de permisos y los muestra
    """
    acls = {
        CLUSTER: [Permiso(ANA, "CAN_MANAGE", CLUSTER), Permiso(LUIS, "CAN_ATTACH_TO", CLUSTER)],
        WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)],
        APP: [Permiso(ANA, "CAN_MANAGE", APP), Permiso(LUIS, "CAN_USE", APP)],
        TOKENS: [Permiso(ANA, "CAN_MANAGE", TOKENS), Permiso(LUIS, "CAN_USE", TOKENS)],
    }
    inventario = _Componer(acls=acls)

    resultado = inventario.Consultar(Llamante(), principal=LUIS, planos=(Plano.CONTROL,))

    assert set(inventario.canal_acl.lecturas) == set(acls)
    assert _Ternas(resultado) == {
        ("luis@empresa.com", "CAN_ATTACH_TO", CLUSTER.identificador),
        ("luis@empresa.com", "CAN_USE", "wh-1"),
        ("luis@empresa.com", "CAN_USE", "mi-app"),
        ("luis@empresa.com", "CAN_USE", TOKENS.identificador),
    }


# ===================================================================== #
# Respaldo entre fuentes
# ===================================================================== #


def TestEscenarioTablasDeSystemNoDisponiblesParaElLlamante():
    """Scenario: Tablas de system no disponibles para el llamante.

    WHEN las tablas de privilegios de `system` no pueden consultarse
    THEN el inventario consulta objeto por objeto los objetos candidatos y advierte que el resultado puede no incluir objetos que la App no conoce
    """
    canal = CanalDatosSimulado()
    canal.ConfigurarGrantsVigentes(CLIENTES, [ItemGrant(LUIS, "SELECT", CLIENTES)])
    inventario = _Componer(
        canal_datos=canal,
        vistas_denegadas=VISTAS_PRIVILEGIOS,
        eventos=[Otorgado(1, LUIS, "SELECT", CLIENTES)],
        propietario_metastore="ana@empresa.com",
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "ventas.core.clientes")}
    assert resultado.posiblemente_incompleto
    assert any("App" in aviso for aviso in resultado.avisos_incompleto)


def TestEscenarioTipoSinCoberturaEnLasTablasDeSystem():
    """Scenario: Tipo sin cobertura en las tablas de system.

    WHEN un tipo de objeto de Unity Catalog no tiene tabla de privilegios en `system`
    THEN el inventario obtiene sus privilegios objeto por objeto sobre los objetos candidatos
    """
    canal = CanalDatosSimulado()
    canal.ConfigurarGrantsVigentes(MODELO, [ItemGrant(LUIS, "EXECUTE", MODELO)])
    inventario = _Componer(
        canal_datos=canal,
        eventos=[Otorgado(1, LUIS, "EXECUTE", MODELO)],
        propietario_metastore="ana@empresa.com",
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert not any("model" in sentencia for sentencia, _ in inventario.sesion.consultas)
    assert _Ternas(resultado) == {("luis@empresa.com", "EXECUTE", "ventas.ml.churn")}
    assert resultado.entradas[0].grant.objeto.tipo is TipoObjeto.MODELO_ML


def TestEscenarioFilasQueLaFuentePrincipalNoDevuelveAlLlamante():
    """Scenario: Filas que la fuente principal no devuelve al llamante.

    WHEN el llamante tiene `MANAGE` sobre un objeto y las tablas de privilegios de `system` no le devuelven los privilegios que otros otorgaron sobre él
    THEN el inventario los obtiene consultando ese objeto directamente
    """
    canal = CanalDatosSimulado()
    canal.ConfigurarGrantsVigentes(FACTURAS, [ItemGrant(ANA, "MANAGE", FACTURAS), ItemGrant(LUIS, "SELECT", FACTURAS)])
    inventario = _Componer(
        # La vista solo devuelve al llamante su propia fila de MANAGE.
        privilegios={"table_privileges": [FilaTabla("ana@empresa.com", "MANAGE", "ventas.core.facturas")]},
        canal_datos=canal,
    )

    resultado = inventario.Consultar(Llamante(), objetos=[FACTURAS])

    assert ("luis@empresa.com", "SELECT", "ventas.core.facturas") in _Ternas(resultado)


def TestEscenarioFalloParcialDeUnaFuente():
    """Scenario: Fallo parcial de una fuente.

    WHEN falla la consulta de un tipo de objeto y las demás se completan
    THEN el inventario devuelve lo obtenido, indica qué tipo no pudo consultarse y registra el error, sin presentar el fallo como ausencia de privilegios
    """
    inventario = _Componer(
        privilegios={"catalog_privileges": [FilaCatalogo("luis@empresa.com", "BROWSE", "ventas")]},
        vistas_con_error={"table_privileges"},
        propietario_metastore="ana@empresa.com",
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert _Ternas(resultado) == {("luis@empresa.com", "BROWSE", "ventas")}
    assert TipoObjeto.TABLA_DELTA in resultado.tipos_no_consultados
    assert [f.fuente for f in resultado.fuentes_fallidas] == ["table_privileges"]
    assert not resultado.vacio and resultado.posiblemente_incompleto
    assert any("table_privileges" in e["contexto"] for e in inventario.registrador.errores)


# ===================================================================== #
# Origen de cada privilegio
# ===================================================================== #


def TestEscenarioPrivilegioOtorgadoPorLaApp():
    """Scenario: Privilegio otorgado por la App.

    WHEN la bitácora registra el otorgamiento de un privilegio vigente
    THEN la entrada tiene origen «App»
    """
    inventario = _Componer(
        privilegios={"table_privileges": [FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes")]},
        eventos=[Otorgado(1, LUIS, "SELECT", CLIENTES)],
    )

    (entrada,) = inventario.Consultar(Llamante(), principal=LUIS).entradas

    assert entrada.origen is OrigenEntrada.APP


def TestEscenarioPrivilegioSinRegistroEnLaBitacora():
    """Scenario: Privilegio sin registro en la bitácora.

    WHEN un privilegio vigente no figura en la bitácora
    THEN la entrada tiene origen «Externo»
    """
    inventario = _Componer(privilegios={"table_privileges": [FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes")]})

    (entrada,) = inventario.Consultar(Llamante(), principal=LUIS).entradas

    assert entrada.origen is OrigenEntrada.EXTERNO
    assert entrada.revocable


def TestEscenarioOtorgadoPorLaAppRevocadoPorLaAppYVueltoAOtorgarPorFuera():
    """Scenario: Otorgado por la App, revocado por la App y vuelto a otorgar por fuera.

    WHEN la bitácora registra un otorgamiento y una revocación posterior del mismo privilegio, y el privilegio está vigente
    THEN la entrada tiene origen «Externo»
    """
    inventario = _Componer(
        privilegios={"table_privileges": [FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes")]},
        eventos=[Otorgado(1, LUIS, "SELECT", CLIENTES), Revocado(2, LUIS, "SELECT", CLIENTES)],
    )

    (entrada,) = inventario.Consultar(Llamante(), principal=LUIS).entradas

    assert entrada.origen is OrigenEntrada.EXTERNO


def TestEscenarioBitacoraNoDisponible():
    """Scenario: Bitácora no disponible.

    WHEN la bitácora no puede consultarse
    THEN el inventario se devuelve igualmente, con el origen indicado como no determinado, y el fallo queda registrado
    """
    sesion = SesionLlamante(
        privilegios={"table_privileges": [FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes")]},
        propietarios=PROPIETARIOS,
    )
    registrador = RegistradorErrores()
    servicio = CrearServicioInventario(
        CONFIGURACION,
        sesion_sql_llamante=sesion,
        canal_datos_llamante=CanalDatosSimulado(),
        canal_control_app=CanalAclMemoria({}),
        descubridor_control=DescubridorFijo([]),
        sesion_sql_app=SesionBitacora(fallar=True),
        politicas=CrearPoliticasAutoridad(CONFIGURACION),
        registrador_errores=registrador,
    )

    resultado = servicio.Consultar(Llamante(), principal=LUIS, planos=(Plano.DATOS,))

    assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "ventas.core.clientes")}
    assert resultado.origen_no_determinado
    assert [e.origen for e in resultado.entradas] == [OrigenEntrada.NO_DETERMINADO]
    assert any("bitacora_eventos" in str(e["excepcion"]) for e in registrador.errores)


# ===================================================================== #
# Privilegios directos sobre un conjunto de objetos
# ===================================================================== #

PRIVILEGIOS_OBJETOS = {
    "table_privileges": [
        FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        FilaTabla("Equipo", "MODIFY", "ventas.core.clientes"),
        FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas"),
        FilaTabla("Equipo", "SELECT", "ventas.core.facturas"),
        FilaTabla("luis@empresa.com", "SELECT", "costos.core.gastos"),
    ]
}
PROPIETARIOS_OBJETOS = {**PROPIETARIOS, "schemata": [{"catalog_name": "ventas", "schema_name": "core", "schema_owner": "ana@empresa.com"}]}


def TestEscenarioPrincipalYObjetos():
    """Scenario: Principal y objetos.

    WHEN se consulta un principal y dos objetos
    THEN el resultado contiene únicamente los privilegios directos de ese principal sobre esos dos objetos que el llamante puede ver
    """
    inventario = _Componer(
        privilegios=PRIVILEGIOS_OBJETOS,
        propietarios=PROPIETARIOS_OBJETOS,
        acls={WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)]},
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS, objetos=[CLIENTES, FACTURAS])

    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        ("luis@empresa.com", "SELECT", "ventas.core.facturas"),
    }
    assert inventario.canal_acl.lecturas == []


def TestEscenarioSoloObjetos():
    """Scenario: Solo objetos.

    WHEN un llamante con alcance completo sobre dos objetos los consulta sin indicar principal
    THEN el resultado contiene los privilegios directos de todos los principals sobre esos dos objetos
    """
    inventario = _Componer(privilegios=PRIVILEGIOS_OBJETOS, propietarios=PROPIETARIOS_OBJETOS)

    resultado = inventario.Consultar(Llamante(), objetos=[CLIENTES, FACTURAS])

    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        ("Equipo", "MODIFY", "ventas.core.clientes"),
        ("luis@empresa.com", "SELECT", "ventas.core.facturas"),
        ("Equipo", "SELECT", "ventas.core.facturas"),
    }


def TestEscenarioObjetoSinPrivilegiosDirectos():
    """Scenario: Objeto sin privilegios directos.

    WHEN se consulta un objeto sobre el que ningún principal tiene privilegios directos
    THEN el resultado no contiene entradas para ese objeto
    """
    vacia = ObjetoSecurable("ventas.core.vacia", TipoObjeto.TABLA_DELTA)
    inventario = _Componer(privilegios=PRIVILEGIOS_OBJETOS, propietarios=PROPIETARIOS_OBJETOS)

    resultado = inventario.Consultar(Llamante(), objetos=[CLIENTES, vacia])

    assert all(e.grant.objeto != vacia for e in resultado.entradas)
    assert {e.grant.objeto for e in resultado.entradas} == {CLIENTES}


# ===================================================================== #
# Objetos candidatos para el filtro
# ===================================================================== #

EVENTOS_CANDIDATOS = [
    Otorgado(1, LUIS, "SELECT", CLIENTES),
    Otorgado(2, LUIS, "SELECT", AJENA),
    Otorgado(3, LUIS, "CAN_USE", WH),
    Otorgado(4, LUIS, "CAN_USE", WH_AJENO),
]
ACLS_CANDIDATOS = {
    WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)],
    WH_AJENO: [Permiso(LUIS, "CAN_USE", WH_AJENO)],
}


def TestEscenarioObjetosDeUnPrincipal():
    """Scenario: Objetos de un principal.

    WHEN se piden los objetos candidatos para un principal
    THEN la lista contiene exactamente los objetos de las entradas que el inventario muestra al llamante para ese principal
    """
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
                FilaTabla("luis@empresa.com", "MODIFY", "ventas.core.clientes"),
                FilaTabla("luis@empresa.com", "SELECT", "otro.core.ajena"),
            ]
        },
        acls=ACLS_CANDIDATOS,
    )

    candidatos = inventario.servicio.ObjetosCandidatos(Llamante(), principal=LUIS)
    entradas = inventario.Consultar(Llamante(), principal=LUIS).entradas

    assert len(candidatos) == len(set(candidatos))
    assert set(candidatos) == {e.grant.objeto for e in entradas} == {CLIENTES, WH}


def TestEscenarioObjetosSinPrincipal():
    """Scenario: Objetos sin principal.

    WHEN se piden los objetos candidatos sin indicar principal
    THEN la lista contiene los objetos con accesos registrados por la App que el llamante puede ver o administra
    """
    inventario = _Componer(acls=ACLS_CANDIDATOS, eventos=EVENTOS_CANDIDATOS, visibles_uc=FiltroVisiblesUc(_ResolutorNombres()))

    candidatos = inventario.servicio.ObjetosCandidatos(Llamante())

    assert candidatos == (CLIENTES, WH)


def TestEscenarioObjetoRegistradoPorLaAppQueElLlamanteNoPuedeVer():
    """Scenario: Objeto registrado por la App que el llamante no puede ver.

    WHEN la bitácora registra accesos sobre una tabla que el llamante no puede ver
    THEN la lista no incluye esa tabla ni revela que existe
    """
    inventario = _Componer(acls=ACLS_CANDIDATOS, eventos=EVENTOS_CANDIDATOS, visibles_uc=FiltroVisiblesUc(_ResolutorNombres()))
    entorno = _Api(lambda token: inventario.servicio)

    respuesta = entorno.cliente.get(entorno.Ruta("ruta_objetos_candidatos"), headers=entorno.Encabezados())

    assert respuesta.status_code == 200
    assert AJENA.identificador not in respuesta.text and "otro" not in respuesta.text
    assert [o["identificador"] for o in respuesta.json()["objetos"]] == ["ventas.core.clientes", "wh-1"]


def TestEscenarioObjetoNoRegistradoPorLaApp():
    """Scenario: Objeto no registrado por la App.

    WHEN se escribe el nombre de un objeto existente y visible que la App nunca gestionó
    THEN el objeto se resuelve como válido y puede usarse como filtro
    """
    inventario = _Componer(
        privilegios={"table_privileges": [FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas")]},
        propietarios=PROPIETARIOS_OBJETOS,
        visibles_uc=FiltroVisiblesUc(_ResolutorNombres()),
    )

    (resolucion,) = _ResolutorNombres().Resolver(["ventas.core.facturas"], GrupoTipoObjeto.TABLAS_VISTAS)
    resultado = inventario.Consultar(Llamante(), objetos=[resolucion.elemento])

    assert inventario.servicio.ObjetosCandidatos(Llamante()) == ()
    assert resolucion.estado is EstadoResolucion.VALIDO and resolucion.elemento == FACTURAS
    assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "ventas.core.facturas")}


# ===================================================================== #
# Alcance de visibilidad en el plano de datos
# ===================================================================== #

PRIVILEGIOS_ALCANCE = {
    "table_privileges": [
        FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        FilaTabla("luis@empresa.com", "SELECT", "otro.core.ajena"),
        FilaTabla("luis@empresa.com", "MODIFY", "costos.core.gastos"),
    ]
}


def TestEscenarioAdministradorDelMetastore():
    """Scenario: Administrador del metastore.

    WHEN un administrador del metastore consulta un principal
    THEN el inventario muestra todos los privilegios directos de ese principal en el plano de datos, los haya otorgado quien los haya otorgado
    """
    inventario = _Componer(
        privilegios=PRIVILEGIOS_ALCANCE,
        propietario_metastore="ana@empresa.com",
        eventos=[Otorgado(1, LUIS, "SELECT", CLIENTES, usuario="beto@empresa.com")],
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert resultado.alcance_datos is AlcanceDatos.TODO
    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        ("luis@empresa.com", "SELECT", "otro.core.ajena"),
        ("luis@empresa.com", "MODIFY", "costos.core.gastos"),
    }


def TestEscenarioPrivilegioOtorgadoPorElLlamanteSobreUnObjetoQueYaNoAdministra():
    """Scenario: Privilegio otorgado por el llamante sobre un objeto que ya no administra.

    WHEN un llamante que no es administrador del metastore consulta un principal al que él mismo otorgó `SELECT` sobre una tabla de la que no es propietario ni tiene `MANAGE`
    THEN el inventario no muestra esa entrada
    """
    inventario = _Componer(
        privilegios=PRIVILEGIOS_ALCANCE,
        eventos=[Otorgado(1, LUIS, "SELECT", AJENA, usuario="ana@empresa.com")],
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert resultado.alcance_datos is AlcanceDatos.POSEE_O_ADMINISTRA
    assert ("luis@empresa.com", "SELECT", "otro.core.ajena") not in _Ternas(resultado)


def TestEscenarioPrivilegioOtorgadoPorOtroUsuarioSobreUnObjetoAjeno():
    """Scenario: Privilegio otorgado por otro usuario sobre un objeto ajeno.

    WHEN ese llamante consulta un principal al que otro usuario otorgó `SELECT` sobre una tabla de la que el llamante no es propietario ni tiene `MANAGE`
    THEN el inventario no muestra esa entrada
    """
    inventario = _Componer(
        privilegios=PRIVILEGIOS_ALCANCE,
        eventos=[Otorgado(1, LUIS, "SELECT", AJENA, usuario="beto@empresa.com")],
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert ("luis@empresa.com", "SELECT", "otro.core.ajena") not in _Ternas(resultado)


def TestEscenarioPropietarioDelObjeto():
    """Scenario: Propietario del objeto.

    WHEN el llamante es propietario de una tabla sobre la que otro usuario otorgó privilegios
    THEN el inventario muestra todos los privilegios directos sobre esa tabla
    """
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
                FilaTabla("Equipo", "MODIFY", "ventas.core.clientes"),
                FilaTabla("beto@empresa.com", "SELECT", "ventas.core.clientes"),
            ]
        },
        eventos=[Otorgado(1, LUIS, "SELECT", CLIENTES, usuario="beto@empresa.com")],
    )

    resultado = inventario.Consultar(Llamante(), objetos=[CLIENTES])

    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        ("Equipo", "MODIFY", "ventas.core.clientes"),
        ("beto@empresa.com", "SELECT", "ventas.core.clientes"),
    }


def TestEscenarioPropietarioDelCatalogoODelEsquemaContenedor():
    """Scenario: Propietario del catálogo o del esquema contenedor.

    WHEN el llamante es propietario del catálogo o del esquema que contiene una tabla
    THEN el inventario muestra todos los privilegios directos sobre esa tabla
    """
    propietarios = {
        **PROPIETARIOS,
        "schemata": [{"catalog_name": "ventas", "schema_name": "core", "schema_owner": "ana@empresa.com"}],
        "catalogs": [{"catalog_name": "costos", "catalog_owner": "ana@empresa.com"}],
    }
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas"),
                FilaTabla("Equipo", "SELECT", "ventas.core.facturas"),
                FilaTabla("luis@empresa.com", "MODIFY", "costos.core.gastos"),
                FilaTabla("Equipo", "SELECT", "costos.core.gastos"),
            ]
        },
        propietarios=propietarios,
    )

    resultado = inventario.Consultar(Llamante(), objetos=[FACTURAS, GASTOS])

    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.facturas"),
        ("Equipo", "SELECT", "ventas.core.facturas"),
        ("luis@empresa.com", "MODIFY", "costos.core.gastos"),
        ("Equipo", "SELECT", "costos.core.gastos"),
    }


def TestEscenarioLlamanteConManage():
    """Scenario: Llamante con MANAGE.

    WHEN el llamante tiene `MANAGE` sobre una tabla sobre la que otro usuario otorgó privilegios
    THEN el inventario muestra todos los privilegios directos sobre esa tabla
    """
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("ana@empresa.com", "MANAGE", "ventas.core.facturas"),
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas"),
                FilaTabla("Equipo", "MODIFY", "ventas.core.facturas"),
            ]
        }
    )

    resultado = inventario.Consultar(Llamante(), objetos=[FACTURAS])

    assert _Ternas(resultado) == {
        ("ana@empresa.com", "MANAGE", "ventas.core.facturas"),
        ("luis@empresa.com", "SELECT", "ventas.core.facturas"),
        ("Equipo", "MODIFY", "ventas.core.facturas"),
    }


def TestEscenarioAdministradorDelWorkspaceSinOtraCondicion():
    """Scenario: Administrador del workspace sin otra condición.

    WHEN un administrador del workspace que no es administrador del metastore consulta un principal
    THEN en el plano de datos ve únicamente los privilegios de los objetos que posee, directamente o por su catálogo o esquema, o sobre los que tiene `MANAGE`
    """
    privilegios = {
        **PRIVILEGIOS_ALCANCE,
        "catalog_privileges": [FilaCatalogo("ana@empresa.com", "MANAGE", "costos")],
    }
    inventario = _Componer(privilegios=privilegios)

    resultado = inventario.Consultar(Llamante(ANA, GRUPO_ADMIN_WORKSPACE), principal=LUIS, planos=(Plano.DATOS,))

    assert resultado.alcance_datos is AlcanceDatos.POSEE_O_ADMINISTRA
    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
        ("luis@empresa.com", "MODIFY", "costos.core.gastos"),
    }


def TestEscenarioAdministradorDeLaCuentaQueNoAdministraElMetastore():
    """Scenario: Administrador de la cuenta que no administra el metastore.

    WHEN un administrador de la cuenta que no es administrador del metastore consulta un principal
    THEN su alcance en el plano de datos es el de cualquier otro llamante, sin ampliación por ese rol
    """
    inventario = _Componer(privilegios=PRIVILEGIOS_ALCANCE, propietario_metastore="metastore-admins")
    administrador_cuenta = Llamante(ANA, "account admins")

    de_cuenta = inventario.Consultar(administrador_cuenta, principal=LUIS)
    comun = inventario.Consultar(Llamante(), principal=LUIS)

    assert de_cuenta.alcance_datos is AlcanceDatos.POSEE_O_ADMINISTRA
    assert _Ternas(de_cuenta) == _Ternas(comun) == {("luis@empresa.com", "SELECT", "ventas.core.clientes")}


# ===================================================================== #
# Condiciones de alcance obtenidas por grupo o por contenedor
# ===================================================================== #


def TestEscenarioPropietarioQueEsUnGrupoDelLlamante():
    """Scenario: Propietario que es un grupo del llamante.

    WHEN el propietario de una tabla es un grupo al que pertenece el llamante
    THEN el inventario muestra todos los privilegios directos sobre esa tabla
    """
    propietarios = {**PROPIETARIOS, "tables": [_Propietario("ventas.core.facturas", "Ingenieria")]}
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas"),
                FilaTabla("Equipo", "MODIFY", "ventas.core.facturas"),
            ]
        },
        propietarios=propietarios,
        # Pertenencia anidada resuelta por `is_account_group_member`.
        grupos_del_llamante={"Ingenieria"},
    )

    resultado = inventario.Consultar(Llamante(), objetos=[FACTURAS])

    assert _Ternas(resultado) == {
        ("luis@empresa.com", "SELECT", "ventas.core.facturas"),
        ("Equipo", "MODIFY", "ventas.core.facturas"),
    }


def TestEscenarioManageOtorgadoEnElCatalogo():
    """Scenario: MANAGE otorgado en el catálogo.

    WHEN el llamante tiene `MANAGE` otorgado en un catálogo
    THEN el inventario muestra los privilegios directos sobre los objetos de ese catálogo
    """
    inventario = _Componer(
        privilegios={
            "catalog_privileges": [FilaCatalogo("ana@empresa.com", "MANAGE", "costos")],
            "table_privileges": [
                FilaTabla("luis@empresa.com", "MODIFY", "costos.core.gastos"),
                FilaTabla("Equipo", "SELECT", "costos.core.gastos"),
            ],
        }
    )

    resultado = inventario.Consultar(Llamante(), objetos=[GASTOS])

    assert _Ternas(resultado) == {
        ("luis@empresa.com", "MODIFY", "costos.core.gastos"),
        ("Equipo", "SELECT", "costos.core.gastos"),
    }


def TestEscenarioGrupoDelLlamanteSinCondicionSobreElObjeto():
    """Scenario: Grupo del llamante sin condición sobre el objeto.

    WHEN el llamante pertenece a un grupo que no es propietario del objeto ni de su contenedor y no tiene `MANAGE` sobre él
    THEN el inventario no muestra los privilegios directos de ese objeto
    """
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("Lectores", "SELECT", "otro.core.ajena"),
                FilaTabla("luis@empresa.com", "SELECT", "otro.core.ajena"),
            ]
        },
        grupos_del_llamante={"Lectores"},
    )

    resultado = inventario.Consultar(Llamante(ANA, "Lectores"), objetos=[AJENA])

    assert resultado.entradas == ()


# ===================================================================== #
# Determinación del administrador del metastore
# ===================================================================== #


def TestEscenarioElPropietarioDelMetastoreEsElLlamante():
    """Scenario: El propietario del metastore es el llamante.

    WHEN el propietario del metastore es el propio llamante
    THEN el llamante se trata como administrador del metastore
    """
    inventario = _Componer(privilegios=PRIVILEGIOS_ALCANCE, propietario_metastore="Ana@Empresa.com")

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert resultado.alcance_datos is AlcanceDatos.TODO and not resultado.rol_no_determinado
    assert ("luis@empresa.com", "SELECT", "otro.core.ajena") in _Ternas(resultado)


def TestEscenarioElPropietarioDelMetastoreEsUnGrupoDelLlamante():
    """Scenario: El propietario del metastore es un grupo del llamante.

    WHEN el propietario del metastore es un grupo al que el llamante pertenece
    THEN el llamante se trata como administrador del metastore
    """
    inventario = _Componer(
        privilegios=PRIVILEGIOS_ALCANCE,
        propietario_metastore="Admins Metastore",
        grupos_del_llamante={"Admins Metastore"},
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert resultado.alcance_datos is AlcanceDatos.TODO
    assert ("luis@empresa.com", "SELECT", "otro.core.ajena") in _Ternas(resultado)
    assert any(parametros == {"g0": "Admins Metastore"} for _, parametros in inventario.sesion.consultas)


def TestEscenarioElLlamanteNoEsPropietarioNiMiembro():
    """Scenario: El llamante no es propietario ni miembro.

    WHEN el propietario del metastore es otro usuario o un grupo al que el llamante no pertenece
    THEN el llamante se trata como no administrador
    """
    for propietario in ("beto@empresa.com", "Admins Metastore"):
        inventario = _Componer(privilegios=PRIVILEGIOS_ALCANCE, propietario_metastore=propietario, grupos_del_llamante={"Otro"})

        resultado = inventario.Consultar(Llamante(ANA, "Otro"), principal=LUIS)

        assert resultado.alcance_datos is AlcanceDatos.POSEE_O_ADMINISTRA and not resultado.rol_no_determinado
        assert ("luis@empresa.com", "SELECT", "otro.core.ajena") not in _Ternas(resultado)


def TestEscenarioRolNoDeterminable():
    """Scenario: Rol no determinable.

    WHEN el propietario del metastore no puede consultarse
    THEN el llamante se trata como no administrador y el resultado advierte que su alcance pudo quedar reducido
    """
    inventario = _Componer(privilegios=PRIVILEGIOS_ALCANCE, fallar_metastore=True)
    entorno = _Api(lambda token: inventario.servicio)

    resultado = inventario.Consultar(Llamante(), principal=LUIS)
    cuerpo = _ConsultarApi(entorno, {"principal": _PrincipalApi(LUIS), "planos": ["datos"]}).json()

    assert resultado.alcance_datos is AlcanceDatos.POSEE_O_ADMINISTRA
    assert resultado.rol_no_determinado
    assert ("luis@empresa.com", "SELECT", "otro.core.ajena") not in _Ternas(resultado)
    assert cuerpo["rol_no_determinado"] is True and cuerpo["alcance_datos"] == "posee_o_administra"


def TestEscenarioDosLlamantesConsecutivos():
    """Scenario: Dos llamantes consecutivos.

    WHEN un administrador del metastore y un usuario que no lo es consultan el inventario uno después del otro
    THEN cada uno recibe el alcance de su propio rol
    """
    # Un mismo servicio y un mismo detector para ambos: peor caso de reutilización.
    inventario = _Componer(privilegios=PRIVILEGIOS_ALCANCE, propietario_metastore="ana@empresa.com")

    ana = inventario.Consultar(Llamante(ANA), principal=LUIS)
    beto = inventario.Consultar(Llamante(BETO), principal=LUIS)
    ana_otra_vez = inventario.Consultar(Llamante(ANA), principal=LUIS)

    assert ana.alcance_datos is AlcanceDatos.TODO and ana_otra_vez.alcance_datos is AlcanceDatos.TODO
    assert beto.alcance_datos is AlcanceDatos.POSEE_O_ADMINISTRA
    assert ("luis@empresa.com", "SELECT", "otro.core.ajena") in _Ternas(ana)
    assert _Ternas(beto) == set()
    assert sum("metastores" in sentencia for sentencia, _ in inventario.sesion.consultas) == 3


# ===================================================================== #
# Alcance de visibilidad en el plano de control
# ===================================================================== #


def TestEscenarioObjetoDelPlanoDeControlSinAutoridadDelLlamante():
    """Scenario: Objeto del plano de control sin autoridad del llamante.

    WHEN el principal consultado tiene un permiso sobre un SQL warehouse que el llamante no administra
    THEN el inventario no muestra esa entrada
    """
    inventario = _Componer(acls={WH_AJENO: [Permiso(BETO, "CAN_MANAGE", WH_AJENO), Permiso(LUIS, "CAN_USE", WH_AJENO)]})

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert inventario.canal_acl.lecturas == [WH_AJENO]
    assert resultado.entradas == ()


def TestEscenarioObjetoAdministradoPorElLlamante():
    """Scenario: Objeto administrado por el llamante.

    WHEN el llamante tiene autoridad de administración sobre un SQL warehouse con permisos directos de varios principals
    THEN el inventario muestra los permisos directos de todos ellos, sin importar quién los otorgó
    """
    inventario = _Componer(
        acls={
            WH: [
                Permiso(ANA, "CAN_MANAGE", WH),
                Permiso(LUIS, "CAN_USE", WH),
                Permiso(EQUIPO, "CAN_USE", WH),
                Permiso(BETO, "CAN_MONITOR", WH),
            ]
        },
        # Solo uno de ellos lo otorgó la App; los demás, por fuera.
        eventos=[Otorgado(1, LUIS, "CAN_USE", WH, usuario="beto@empresa.com")],
    )

    resultado = inventario.Consultar(Llamante(), objetos=[WH])

    assert _Ternas(resultado) == {
        ("ana@empresa.com", "CAN_MANAGE", "wh-1"),
        ("luis@empresa.com", "CAN_USE", "wh-1"),
        ("Equipo", "CAN_USE", "wh-1"),
        ("beto@empresa.com", "CAN_MONITOR", "wh-1"),
    }


def TestEscenarioAdministradorDelWorkspace():
    """Scenario: Administrador del workspace.

    WHEN un administrador del workspace consulta un principal
    THEN el inventario muestra los permisos directos de ese principal sobre todos los objetos del plano de control
    """
    acls = {
        WH_AJENO: [Permiso(BETO, "CAN_MANAGE", WH_AJENO), Permiso(LUIS, "CAN_USE", WH_AJENO)],
        CLUSTER: [Permiso(LUIS, "CAN_RESTART", CLUSTER)],
        APP: [Permiso(BETO, "CAN_MANAGE", APP), Permiso(LUIS, "CAN_USE", APP)],
    }
    inventario = _Componer(acls=acls)

    resultado = inventario.Consultar(Llamante(ANA, GRUPO_ADMIN_WORKSPACE), principal=LUIS, planos=(Plano.CONTROL,))

    assert _Ternas(resultado) == {
        ("luis@empresa.com", "CAN_USE", "wh-2"),
        ("luis@empresa.com", "CAN_RESTART", CLUSTER.identificador),
        ("luis@empresa.com", "CAN_USE", "mi-app"),
    }


# ===================================================================== #
# La visibilidad no concede autoridad
# ===================================================================== #


def TestEscenarioConsultaDeSoloLectura():
    """Scenario: Consulta de solo lectura.

    WHEN se consulta el inventario
    THEN ningún permiso resulta otorgado, revocado ni modificado
    """
    inventario = _Componer(
        privilegios=PRIVILEGIOS_ALCANCE,
        acls={WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)]},
        eventos=[Otorgado(1, LUIS, "SELECT", CLIENTES)],
    )
    entorno = _Api(lambda token: inventario.servicio)

    respuesta = _ConsultarApi(entorno, {"principal": _PrincipalApi(LUIS)})
    candidatos = entorno.cliente.get(entorno.Ruta("ruta_objetos_candidatos"), headers=entorno.Encabezados())

    assert respuesta.status_code == 200 and candidatos.status_code == 200
    sentencias = [s for s, _ in inventario.sesion.consultas + inventario.bitacora.consultas]
    assert sentencias and all(s.lstrip().upper().startswith("SELECT") for s in sentencias)
    assert inventario.canal_datos.operaciones_ejecutadas == []
    assert entorno.ejecucion.solicitudes == []
    # Las listas de permisos solo se leen (el canal en memoria no expone escrituras).
    assert inventario.canal_acl.acls[WH] == [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)]


def TestEscenarioLaFuenteDevuelveFilasFueraDelAlcance():
    """Scenario: La fuente devuelve filas fuera del alcance.

    WHEN la fuente consultada devuelve a un llamante que no es administrador del metastore un privilegio que no cumple ninguna condición de su alcance
    THEN el inventario no muestra esa entrada
    """
    inventario = _Componer(privilegios=PRIVILEGIOS_ALCANCE)

    leidas = inventario.servicio._lector_uc.LeerPorPrincipal(LUIS).grants
    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert ItemGrant(LUIS, "SELECT", AJENA) in leidas
    assert ("luis@empresa.com", "SELECT", "otro.core.ajena") not in _Ternas(resultado)


def TestEscenarioObjetoDeUnityCatalogNoVisibleParaElLlamante():
    """Scenario: Objeto de Unity Catalog no visible para el llamante.

    WHEN el principal consultado tiene privilegios sobre una tabla que el llamante no puede ver
    THEN el inventario no muestra esa entrada
    """
    inventario = _Componer(
        privilegios={
            "table_privileges": [
                FilaTabla("luis@empresa.com", "SELECT", "secreto.core.oculta"),
                FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),
            ]
        },
        # Las vistas de objetos no devuelven al llamante la tabla que no ve.
        propietarios=PROPIETARIOS,
    )

    resultado = inventario.Consultar(Llamante(), principal=LUIS)

    assert _Ternas(resultado) == {("luis@empresa.com", "SELECT", "ventas.core.clientes")}


def TestEscenarioEntradaVisibleCuyaAutoridadCambio():
    """Scenario: Entrada visible cuya autoridad cambió.

    WHEN una entrada se mostró al llamante y este perdió después la condición que le daba autoridad sobre el objeto
    THEN la revocación se decide con la autoridad vigente al revocar y no con la visibilidad anterior
    """
    entorno, canal_control, _ = _MundoRevocacion()
    item = _ItemApi(LUIS, "CAN_USE", WH)

    visible = _ConsultarApi(entorno, {"principal": _PrincipalApi(LUIS), "planos": ["control"]})
    canal_control.ConfigurarGrantsVigentes(WH, [ItemGrant(LUIS, "CAN_USE", WH)])  # Ana pierde CAN_MANAGE.
    clasificacion = entorno.cliente.post(
        entorno.Ruta("ruta_clasificacion_revocacion"), json={"items": [item]}, headers=entorno.Encabezados()
    ).json()

    assert ("luis@empresa.com", "CAN_USE", "wh-1") in _TernasApi(visible)
    (fila,) = clasificacion["items"]
    assert fila["ejecutable"] is False and fila["motivo"] == "sin_autoridad"
    assert clasificacion["id_confirmacion"] is None
    assert ItemGrant(LUIS, "CAN_USE", WH) in canal_control.ListarGrantsVigentes(WH)


# ===================================================================== #
# Aviso de resultado posiblemente incompleto
# ===================================================================== #


def TestEscenarioContenedorConMasObjetosQueElMaximoDeConsulta():
    """Scenario: Contenedor con más objetos que el máximo de consulta.

    WHEN el llamante tiene `MANAGE` sobre un catálogo con más objetos que el máximo configurado de consultas objeto por objeto
    THEN el inventario devuelve lo obtenido e indica que puede estar incompleto para ese catálogo
    """
    canal = CanalDatosSimulado()
    modelos = [ObjetoSecurable(f"ventas.ml.m{n}", TipoObjeto.MODELO_ML) for n in range(3)]
    for modelo in modelos:
        canal.ConfigurarGrantsVigentes(modelo, [ItemGrant(LUIS, "EXECUTE", modelo)])
    inventario = _Componer(
        privilegios={"catalog_privileges": [FilaCatalogo("ana@empresa.com", "MANAGE", "ventas")]},
        canal_datos=canal,
        tope=2,
    )

    resultado = inventario.Consultar(Llamante(), objetos=modelos)

    assert len(resultado.entradas) == 2
    assert resultado.posiblemente_incompleto and resultado.avisos_incompleto
    assert any("ventas" in aviso for aviso in resultado.avisos_incompleto)


def TestEscenarioResultadoCompleto():
    """Scenario: Resultado completo.

    WHEN todas las fuentes responden y cubren el alcance del llamante
    THEN el inventario se devuelve sin aviso de resultado incompleto
    """
    inventario = _Componer(
        privilegios=PRIVILEGIOS_ALCANCE,
        acls={WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)]},
        propietario_metastore="ana@empresa.com",
    )
    entorno = _Api(lambda token: inventario.servicio)

    resultado = inventario.Consultar(Llamante(), principal=LUIS)
    cuerpo = _ConsultarApi(entorno, {"principal": _PrincipalApi(LUIS)}).json()

    assert len(resultado.entradas) == 4
    assert not resultado.posiblemente_incompleto
    assert resultado.avisos_incompleto == () and resultado.fuentes_fallidas == () and resultado.tipos_no_consultados == ()
    assert not resultado.rol_no_determinado and not resultado.origen_no_determinado
    assert cuerpo["posiblemente_incompleto"] is False and cuerpo["avisos_incompleto"] == []


# ===================================================================== #
# Inventario actualizado tras una revocación
# ===================================================================== #


def TestEscenarioConsultaPosteriorAUnaRevocacion():
    """Scenario: Consulta posterior a una revocación.

    WHEN se revoca un privilegio y se vuelve a consultar el inventario del mismo principal
    THEN el privilegio revocado no aparece
    """
    entorno, canal_control, _ = _MundoRevocacion()
    item = _ItemApi(LUIS, "CAN_USE", WH)
    consulta = {"principal": _PrincipalApi(LUIS), "planos": ["control"]}

    antes = _ConsultarApi(entorno, consulta)
    clasificacion = entorno.cliente.post(
        entorno.Ruta("ruta_clasificacion_revocacion"), json={"items": [item]}, headers=entorno.Encabezados()
    ).json()
    confirmacion = entorno.cliente.post(
        entorno.Ruta("ruta_confirmacion_revocacion"),
        json={"id_confirmacion": clasificacion["id_confirmacion"], "items": [item]},
        headers=entorno.Encabezados(escritura=True),
    )
    despues = _ConsultarApi(entorno, consulta)

    assert ("luis@empresa.com", "CAN_USE", "wh-1") in _TernasApi(antes)
    assert [linea["estado"] for linea in confirmacion.json()["lineas"]] == ["revocado"]
    assert ItemGrant(LUIS, "CAN_USE", WH) not in canal_control.ListarGrantsVigentes(WH)
    assert ("luis@empresa.com", "CAN_USE", "wh-1") not in _TernasApi(despues)
