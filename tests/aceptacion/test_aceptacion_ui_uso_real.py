"""Aceptación del change `ui-uso-real` (tarea 6.1).

Cada prueba es trazable 1:1 a un `Scenario` de los tres delta-specs de
`openspec/changes/ui-uso-real/specs/` (el nombre del escenario va en el
docstring): `app-broker-grants`, `caller-privilege-resolution`,
`grant-management-ui`, `privilege-matrix` y `app-configuration`. Se ejercita la composición real de la App y `app.py`,
con dobles solo en los extremos que hablan con el workspace. Cambiar un delta
exige actualizar esta suite en el mismo paso.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "tests" / "funcionales") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "funcionales"))

import control_accesos.ui.composicion as composicion  # noqa: E402
from _soporte_vertical_app import (  # noqa: E402
    USUARIO,
    AbrirPantalla,
    Claves,
    ClientePermisos,
    ComponerVertical,
    Descubrimiento,
    DescubrimientoReal,
    Elegir,
    EntradaSdk,
    Identidad,
    PrepararExtremos,
    SesionSqlFalsa,
)
from control_accesos.canales.reales.canal_control_computo import (  # noqa: E402
    CanalControlComputo,
)
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos  # noqa: E402
from control_accesos.canales.reales.cliente_permisos_sdk import (  # noqa: E402
    ClientePermisosSdk,
)
from control_accesos.canales.simulados.canales_simulados import (  # noqa: E402
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.bitacora.escritores_remotos import (  # noqa: E402
    BitacoraEventosRemota,
)
from control_accesos.configuracion.configuracion_app import (  # noqa: E402
    ConfiguracionApp,
)
from control_accesos.configuracion.errores import (  # noqa: E402
    ErrorArchivoPropiedadesInvalido,
    ErrorAtributoConfiguracionAusente,
)
from control_accesos.dominio.enumeraciones import (  # noqa: E402
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.modelos import (  # noqa: E402
    ItemGrant,
    ObjetoSecurable,
    Principal,
)
from control_accesos.matriz.consultora import (  # noqa: E402
    ConsultoraMatrizPrivilegios,
)
from control_accesos.pipeline.pipeline_grants import PipelineGrants  # noqa: E402
from control_accesos.pipeline.pre_flight import PreFlight  # noqa: E402
from control_accesos.pipeline.reporte_lote import (  # noqa: E402
    AgregadorReporteLotePython,
)
from control_accesos.resolucion.enumeraciones import (  # noqa: E402
    OrigenPrivilegio,
)
from control_accesos.resolucion.errores import (  # noqa: E402
    ErrorConfiguracionPoliticaAutoridad,
)
from control_accesos.resolucion.politicas import (  # noqa: E402
    CrearPoliticasAutoridad,
)
from control_accesos.resolucion.resolutor import (  # noqa: E402
    ResolutorPrivilegiosEfectivos,
)
from control_accesos.ui.estado_sesion import EstadoSesionGrantsUi  # noqa: E402

DESTINO = Principal("destino@example.com", TipoPrincipal.USUARIO)
SEGUNDO_DESTINO = Principal("otro-destino@example.com", TipoPrincipal.USUARIO)
WAREHOUSE = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
OTRO_WAREHOUSE = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)
TABLA = ObjetoSecurable("c.e.t", TipoObjeto.TABLA_DELTA)
OTRA_TABLA = ObjetoSecurable("c.e.u", TipoObjeto.TABLA_DELTA)

CONFIRMADA = "confirmada por los otorgamientos consultados"
NO_DETERMINADA = "no determinada; decide Unity Catalog"
MOTIVO_UC = "PERMISSION_DENIED: User is not an owner of Table 'c.e.t'."
OBJETOS_WAREHOUSE = "objetos::sql_warehouse::None::None"

TIPOS_CONTROL = (
    TipoObjeto.COMPUTO_CLASICO,
    TipoObjeto.COMPUTO_SERVERLESS,
    TipoObjeto.SQL_WAREHOUSE,
    TipoObjeto.DATABRICK_APP,
    TipoObjeto.USO_TOKEN,
)
OBJETOS_UC = (
    ObjetoSecurable("c", TipoObjeto.CATALOGO),
    ObjetoSecurable("c.e", TipoObjeto.ESQUEMA),
    TABLA,
    ObjetoSecurable("c.e.v", TipoObjeto.VISTA_SQL),
    ObjetoSecurable("c.e.vol", TipoObjeto.VOLUMEN),
    ObjetoSecurable("c.e.m", TipoObjeto.MODELO_ML),
    ObjetoSecurable("zona", TipoObjeto.EXTERNAL_LOCATION),
    ObjetoSecurable("conexion", TipoObjeto.CONNECTION),
)


# --------------------------------------------------------------------- #
# Apoyo.
# --------------------------------------------------------------------- #


class RegistroErrores:
    """Bitácora de errores en memoria."""

    def __init__(self):
        self.registros = []

    def Registrar(self, excepcion, **datos):
        self.registros.append((str(excepcion), datos))


def _Privilegio(objeto):
    return ConsultoraMatrizPrivilegios().ListarOpcionesParaUi(objeto.tipo)[0]


def _Componer(monkeypatch, identidad, acl=None, cliente=None, **extremos):
    """Vertical real; `acl` es la ACL que devuelve toda lectura."""
    if cliente is None and acl is not None:
        cliente = ClientePermisos(acl)
    return ComponerVertical(monkeypatch, identidad, cliente=cliente, **extremos)


def _Seleccionar(app, objetos, privilegio=None, principales=(DESTINO,)):
    controlador = app.vertical.controlador
    controlador.SeleccionarTipo(objetos[0].tipo)
    controlador.SeleccionarObjetos(objetos)
    controlador.SeleccionarPrivilegios([privilegio or _Privilegio(objetos[0])])
    controlador.SeleccionarPrincipales(list(principales))
    return controlador


def _Ejecutar(app, identidad, objetos, privilegio=None, principales=(DESTINO,)):
    """Previsualiza y confirma; devuelve (previsualización, reporte)."""
    controlador = _Seleccionar(app, objetos, privilegio, principales)
    previsualizacion = controlador.Previsualizar(identidad)
    return previsualizacion, controlador.ConfirmarYEejecutar(identidad)


def _PrevisualizarControl(monkeypatch, identidad, acl, objeto=WAREHOUSE,
                          privilegio=None):
    app = _Componer(monkeypatch, identidad, acl=acl)
    (fila,) = _Seleccionar(app, [objeto], privilegio).Previsualizar(identidad)
    return app, fila


def _SesionQueRechaza(*identificadores):
    return SesionSqlFalsa(
        {i: RuntimeError(MOTIVO_UC) for i in identificadores}
    )


def _ComponerDatos(monkeypatch, identidad, sesion=None, cliente=None):
    sesion = sesion or SesionSqlFalsa()
    app = _Componer(
        monkeypatch, identidad, cliente=cliente,
        canal_datos=CanalSqlDatos(sesion),
    )
    return app, sesion


def _ClientePorObjeto(acl_por_identificador, fallos=None):
    """Cliente cuya ACL depende del objeto; `fallos` produce errores al leer."""
    cliente = ClientePermisos()
    fallos = fallos or {}

    def Leer(recurso, identificador):
        if identificador in fallos:
            raise fallos[identificador]
        return SimpleNamespace(
            access_control_list=list(
                acl_por_identificador.get(identificador, [])
            )
        )

    def Escribir(metodo, ruta, body=None, headers=None):
        cliente.escrituras.append(body)
        identificador = ruta.rstrip("/").rsplit("/", 1)[-1]
        acl_por_identificador[identificador] = list(
            acl_por_identificador.get(identificador, [])
        ) + [
            EntradaSdk(
                e.get("group_name"), e["permission_level"],
                heredado=False, usuario=e.get("user_name"),
            )
            for e in body["access_control_list"]
        ]

    cliente.permissions.get = Leer
    cliente.api_client.do = Escribir
    return cliente


def _EjecutarMixto(monkeypatch, identidad, administrado="equipo"):
    """`wh-1` lo administra `administrado`; sobre `wh-2` nadie del llamante."""
    app = _Componer(
        monkeypatch, identidad,
        cliente=_ClientePorObjeto({"wh-1": [EntradaSdk(administrado)]}),
    )
    previa, reporte = _Ejecutar(
        app, identidad, [WAREHOUSE, OTRO_WAREHOUSE], "CAN_USE"
    )
    por_objeto = {f.objeto_identificador: f for f in reporte}
    return app, previa, por_objeto


def _ConRegistroDeErrores(monkeypatch, identidad, **extremos):
    """Compone la App capturando lo que escribe en la bitácora de errores."""
    app = PrepararExtremos(monkeypatch, identidad, **extremos)
    errores = RegistroErrores()
    monkeypatch.setattr(composicion, "BitacoraErroresRemota", lambda **_: errores)
    app.vertical = composicion.CrearVerticalUi(ConfiguracionApp.Cargar())
    app.errores = errores
    return app


def _PipelineCli(canal_datos, canal_control, identidad):
    """Ruta CLI/lote: sin políticas inyectadas."""
    return PipelineGrants(
        canal_datos=canal_datos,
        canal_control=canal_control,
        identidad_llamante=identidad,
        resolutor_privilegios=ResolutorPrivilegiosEfectivos(
            canal_datos=canal_datos, canal_control=canal_control
        ),
    )


def _Resolutor(canal_datos=None, canal_control=None):
    return ResolutorPrivilegiosEfectivos(
        canal_datos=canal_datos or CanalDatosSimulado(),
        canal_control=canal_control or CanalControlSimulado(),
    )


def _CanalDatosCon(objeto, otorgatario, privilegio):
    canal = CanalDatosSimulado()
    canal.ConfigurarGrantsVigentes(
        objeto,
        [ItemGrant(Principal(otorgatario, TipoPrincipal.USUARIO), privilegio, objeto)],
    )
    return canal


def _Pantalla(monkeypatch, identidad=None, cliente=None, descubrimiento=None,
              canal_datos=None):
    app = PrepararExtremos(
        monkeypatch,
        identidad or Identidad("admins"),
        cliente=cliente,
        descubrimiento=descubrimiento or Descubrimiento(),
        canal_datos=canal_datos,
    )
    return app, AbrirPantalla()


def _PrevisualizarWarehouse(pantalla, principal="segundo@example.com"):
    Elegir(pantalla, "multiselect", "principales::usuario", [principal])
    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")
    Elegir(pantalla, "multiselect", OBJETOS_WAREHOUSE, ["wh-1"])
    Elegir(pantalla, "multiselect", "privilegios::sql_warehouse", ["CAN_USE"])
    pantalla.button(key="previsualizar").click().run()


def _ElegirEsquema(pantalla, tipo="tabla_delta"):
    Elegir(pantalla, "selectbox", "tipo_objeto", tipo)
    Elegir(pantalla, "selectbox", "catalogo", "ventas")
    Elegir(pantalla, "selectbox", "esquema::ventas", "oro")
    return f"objetos::{tipo}::ventas::oro"


def _Textos(pantalla, *tipos):
    return [e.value for tipo in tipos for e in getattr(pantalla, tipo)]


def _ClavesDeObjetos(pantalla):
    return [c for c in Claves(pantalla, "multiselect") if c.startswith("objetos")]


# ===================================================================== #
# app-broker-grants
# ===================================================================== #


def TestBrokerAutoridadHeredadaRegistrada(monkeypatch):
    """Scenario: Autoridad heredada registrada."""
    identidad = Identidad("equipo")
    app = _Componer(monkeypatch, identidad, acl=[EntradaSdk("equipo")])

    _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    (evento,) = app.bitacora.eventos
    assert evento["usuario"] == USUARIO
    assert "nivel de administración heredado (equipo)" in evento["detalle"]


def TestBrokerAutoridadPorGrupoDeAdministradores(monkeypatch):
    """Scenario: Autoridad por pertenencia al grupo de administradores."""
    identidad = Identidad("admins")
    app = _Componer(monkeypatch, identidad, acl=[])

    _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    (evento,) = app.bitacora.eventos
    assert (
        "pertenencia al grupo de administradores del workspace (admins)"
        in evento["detalle"]
    )


def TestBrokerEscrituraAutorizada(monkeypatch):
    """Scenario: Escritura autorizada por el llamante."""
    identidad = Identidad("equipo")
    app = _Componer(monkeypatch, identidad, acl=[EntradaSdk("equipo")])

    _, (fila,) = _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    assert fila.estado == "otorgado", fila.detalle
    assert "verificado" in fila.trazabilidad
    assert len(app.cliente.escrituras) == 1


def TestBrokerEscrituraSinAutoridad(monkeypatch):
    """Scenario: Escritura sin autoridad del llamante."""
    app, _, filas = _EjecutarMixto(monkeypatch, Identidad("equipo"))

    bloqueada = filas["wh-2"]
    assert bloqueada.estado == "privilegios_insuficientes"
    assert "ni directo ni heredado" in bloqueada.detalle
    assert len(app.cliente.escrituras) == 1, "Solo se escribe el autorizado."


def TestBrokerRevalidacionAlConfirmar(monkeypatch):
    """Scenario: Revalidación al confirmar."""
    identidad = Identidad("equipo")
    app = _Componer(
        monkeypatch, identidad,
        cliente=ClientePermisos([EntradaSdk("equipo")], []),
    )

    (previa,), (fila,) = _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    assert previa.estado == "ejecutable"
    assert fila.estado == "privilegios_insuficientes"
    assert app.cliente.escrituras == []


def TestBrokerAdministradorConAutoridadHeredada(monkeypatch):
    """Scenario: Administrador del workspace con autoridad heredada."""
    identidad = Identidad("admins")
    app = _Componer(monkeypatch, identidad, acl=[EntradaSdk("admins")])

    _, (fila,) = _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    assert fila.estado == "otorgado", fila.detalle
    assert len(app.cliente.escrituras) == 1


def TestBrokerPerdidaDeLaPertenencia(monkeypatch):
    """Scenario: Pérdida de la pertenencia al grupo de administradores."""
    administrador = Identidad("admins")
    app = PrepararExtremos(monkeypatch, administrador, cliente=ClientePermisos([]))
    estado = EstadoSesionGrantsUi()
    app.vertical = composicion.CrearVerticalUi(ConfiguracionApp.Cargar(), estado)
    (previa,) = _Seleccionar(app, [WAREHOUSE], "CAN_USE").Previsualizar(
        administrador
    )
    # La siguiente interacción recompone la App con la identidad ya sin grupo.
    sin_grupo = Identidad()
    nueva = PrepararExtremos(monkeypatch, sin_grupo, cliente=app.cliente)
    nueva.vertical = composicion.CrearVerticalUi(ConfiguracionApp.Cargar(), estado)

    (fila,) = _Seleccionar(nueva, [WAREHOUSE], "CAN_USE").ConfirmarYEejecutar(
        sin_grupo
    )

    assert previa.estado == "ejecutable"
    assert fila.estado == "privilegios_insuficientes"
    assert app.cliente.escrituras == []


def TestBrokerMismaReglaEnPrevisualizacionYEjecucion(monkeypatch):
    """Scenario: Misma regla en previsualización y en ejecución."""
    _, previa, filas = _EjecutarMixto(monkeypatch, Identidad("equipo"))

    assert {f.objeto_identificador: f.estado for f in previa} == {
        "wh-1": "ejecutable", "wh-2": "privilegios_insuficientes",
    }
    assert filas["wh-1"].estado == "otorgado", filas["wh-1"].detalle
    assert filas["wh-2"].estado == "privilegios_insuficientes"


# ===================================================================== #
# caller-privilege-resolution: política declarada
# ===================================================================== #


def TestResolucionSolicitudDeLaApp(monkeypatch):
    """Scenario: Solicitud procesada por la Databricks App."""
    identidad = Identidad()
    app = _Componer(monkeypatch, identidad, acl=[])

    (control,) = _Seleccionar(app, [WAREHOUSE], "CAN_USE").Previsualizar(identidad)
    (datos,) = _Seleccionar(app, [TABLA], "SELECT").Previsualizar(identidad)

    assert control.estado == "privilegios_insuficientes"
    assert control.privilegio_faltante == "CAN_MANAGE"
    assert (datos.estado, datos.indicacion) == ("ejecutable", NO_DETERMINADA)


def TestResolucionRutaCliOLote():
    """Scenario: Solicitud procesada por la ruta CLI o lote."""
    identidad = Identidad("admins")
    canal_datos = _CanalDatosCon(TABLA, USUARIO, "SELECT")
    pipeline = _PipelineCli(canal_datos, CanalControlSimulado(), identidad)

    con_privilegio = pipeline.ProcesarDesdeEntradas(DESTINO, ["SELECT"], TABLA)
    sin_privilegio = pipeline.ProcesarDesdeEntradas(DESTINO, ["CAN_USE"], WAREHOUSE)

    assert con_privilegio.lineas[0].estado.value == "otorgado"
    assert sin_privilegio.lineas[0].estado.value == "privilegios_insuficientes"


@pytest.mark.parametrize("valor", [None, {"datos": "otra", "control": "otra"}])
def TestResolucionPoliticaAusenteONoReconocida(monkeypatch, tmp_path, valor):
    """Scenario: Política ausente o no reconocida en la configuración."""
    atributos = json.loads(
        (RAIZ / "config" / "app_properties.json").read_text(encoding="utf-8")
    )
    if valor is None:
        del atributos["politica_autoridad_por_plano"]
    else:
        atributos["politica_autoridad_por_plano"] = valor
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps(atributos), encoding="utf-8")
    PrepararExtremos(monkeypatch, Identidad("admins"))

    with pytest.raises(ErrorConfiguracionPoliticaAutoridad):
        composicion.CrearVerticalUi(ConfiguracionApp.Cargar(ruta))


# ===================================================================== #
# caller-privilege-resolution: autoridad de administración (control)
# ===================================================================== #


def TestResolucionAdministracionHeredadaPorAdmins(monkeypatch):
    """Scenario: Nivel de administración heredado por el grupo de administradores."""
    _, fila = _PrevisualizarControl(
        monkeypatch, Identidad("admins"), [EntradaSdk("admins")],
        privilegio="CAN_MONITOR",
    )

    assert fila.estado == "ejecutable"


@pytest.mark.parametrize(
    "entrada",
    [
        EntradaSdk("equipo", heredado=False),
        EntradaSdk(None, heredado=False, usuario=USUARIO),
    ],
)
def TestResolucionAdministracionDirecta(monkeypatch, entrada):
    """Scenario: Nivel de administración directo."""
    _, fila = _PrevisualizarControl(
        monkeypatch, Identidad("equipo"), [entrada], privilegio="CAN_USE"
    )

    assert fila.estado == "ejecutable"


def TestResolucionPropietario(monkeypatch):
    """Scenario: Propietario del objeto."""
    _, fila = _PrevisualizarControl(
        monkeypatch, Identidad(),
        [EntradaSdk(None, "IS_OWNER", heredado=False, usuario=USUARIO)],
        privilegio="CAN_USE",
    )

    assert fila.estado == "ejecutable"


def TestResolucionAdministradorSinEntradaEnLaAcl(monkeypatch):
    """Scenario: Miembro del grupo de administradores sin entrada en la ACL."""
    identidad = Identidad("admins")
    app = _Componer(monkeypatch, identidad, acl=[])

    (previa,), _ = _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    assert previa.estado == "ejecutable"
    assert "grupo de administradores" in app.bitacora.eventos[0]["detalle"]


@pytest.mark.parametrize("tipo", TIPOS_CONTROL)
def TestResolucionAdminDeCuentaQueAdministraElWorkspace(monkeypatch, tipo):
    """Scenario: Administrador de cuenta o de metastore que también administra el workspace."""
    identidad = Identidad("account admins", "metastore admins", "admins")

    _, fila = _PrevisualizarControl(
        monkeypatch, identidad, [], objeto=ObjetoSecurable("obj-1", tipo)
    )

    assert fila.estado == "ejecutable"


def TestResolucionAdminDeCuentaQueNoAdministraElWorkspace(monkeypatch):
    """Scenario: Administrador de cuenta o de metastore que no administra el workspace."""
    identidad = Identidad("account admins", "metastore admins")
    app = _Componer(monkeypatch, identidad, acl=[EntradaSdk("admins")])

    (fila,), reporte = _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    assert fila.estado == "privilegios_insuficientes"
    assert "exige administrar el workspace o el propio objeto" in fila.detalle
    assert reporte is None and app.cliente.escrituras == []


def TestResolucionPrivilegioSolicitadoSinAdministracion(monkeypatch):
    """Scenario: Llamante con el privilegio solicitado pero sin nivel de administración."""
    _, fila = _PrevisualizarControl(
        monkeypatch, Identidad("equipo"),
        [EntradaSdk("equipo", "CAN_USE", heredado=False)], privilegio="CAN_USE",
    )

    assert fila.estado == "privilegios_insuficientes"


# ===================================================================== #
# caller-privilege-resolution: decisión delegada (datos)
# ===================================================================== #


def _EjecutarTabla(monkeypatch, identidad, sesion=None, cliente=None):
    app, sesion = _ComponerDatos(monkeypatch, identidad, sesion, cliente)
    (previa,), (fila,) = _Ejecutar(app, identidad, [TABLA], "SELECT")
    return sesion, previa, fila


def TestResolucionPropietarioSinOtorgamiento(monkeypatch):
    """Scenario: Propietario del objeto sin otorgamiento explícito."""
    sesion, previa, fila = _EjecutarTabla(monkeypatch, Identidad())

    assert previa.estado == "ejecutable"
    assert fila.estado == "otorgado", fila.detalle
    assert any(s.startswith("GRANT") for s in sesion.sentencias)


def TestResolucionAdministradorDelMetastore(monkeypatch):
    """Scenario: Administrador del metastore."""
    sesion, previa, _ = _EjecutarTabla(monkeypatch, Identidad("metastore admins"))

    assert previa.estado == "ejecutable"
    assert any(s.startswith("GRANT") for s in sesion.sentencias)


@pytest.mark.parametrize("objeto", OBJETOS_UC, ids=lambda o: o.tipo.value)
def TestResolucionMetastoreSobreCualquierObjeto(monkeypatch, objeto):
    """Scenario: Administrador del metastore sobre cualquier objeto de Unity Catalog."""
    identidad = Identidad("metastore admins")
    app = _Componer(monkeypatch, identidad)

    (previa,), (fila,) = _Ejecutar(app, identidad, [objeto])

    assert previa.estado == "ejecutable"
    assert previa.indicacion == NO_DETERMINADA
    assert fila.estado == "otorgado", fila.detalle


@pytest.mark.parametrize(
    "rechaza, final", [(False, "otorgado"), (True, "privilegios_insuficientes")]
)
def TestResolucionAdministradorDeLaCuenta(monkeypatch, rechaza, final):
    """Scenario: Administrador de la cuenta sobre un objeto de Unity Catalog."""
    sesion = _SesionQueRechaza("c.e.t") if rechaza else SesionSqlFalsa()

    _, previa, fila = _EjecutarTabla(
        monkeypatch, Identidad("account admins"), sesion
    )

    assert (previa.estado, previa.indicacion) == ("ejecutable", NO_DETERMINADA)
    assert fila.estado == final


def TestResolucionAdminDelWorkspaceSobreObjetoAjeno(monkeypatch):
    """Scenario: Administrador del workspace sobre un objeto de Unity Catalog ajeno."""
    sesion, previa, fila = _EjecutarTabla(
        monkeypatch, Identidad("admins"), _SesionQueRechaza("c.e.t")
    )

    assert previa.estado == "ejecutable"
    assert any(s.startswith("GRANT") for s in sesion.sentencias)
    assert fila.estado == "privilegios_insuficientes"


def TestResolucionRechazoDeUnityCatalog(monkeypatch):
    """Scenario: Unity Catalog rechaza el otorgamiento."""
    identidad = Identidad()
    app, _ = _ComponerDatos(monkeypatch, identidad, _SesionQueRechaza("c.e.t"))

    _, filas = _Ejecutar(app, identidad, [TABLA, OTRA_TABLA], "SELECT")

    por_objeto = {f.objeto_identificador: f for f in filas}
    assert por_objeto["c.e.t"].estado == "privilegios_insuficientes"
    assert MOTIVO_UC in por_objeto["c.e.t"].detalle
    assert por_objeto["c.e.u"].estado == "otorgado"


def TestResolucionEjecucionNuncaElevada(monkeypatch):
    """Scenario: Ejecución nunca elevada en el plano de datos."""
    cliente = ClientePermisos()
    del_sp = []
    cliente.statement_execution.execute_statement = lambda **k: del_sp.append(k)

    sesion, _, _ = _EjecutarTabla(monkeypatch, Identidad("admins"), cliente=cliente)

    assert any(s.startswith("GRANT") for s in sesion.sentencias)
    assert del_sp == [] and cliente.escrituras == []


# ===================================================================== #
# caller-privilege-resolution: indicación orientativa
# ===================================================================== #


def _IndicacionDe(monkeypatch, canal_datos, errores=False):
    identidad = Identidad()
    componer = _ConRegistroDeErrores if errores else _Componer
    app = componer(monkeypatch, identidad, canal_datos=canal_datos)
    (fila,) = _Seleccionar(app, [TABLA], "SELECT").Previsualizar(identidad)
    return app, fila


class CanalDatosQueNoConsulta(CanalDatosSimulado):
    """Canal de datos cuya lectura de otorgamientos falla."""

    def __init__(self, error=None):
        super().__init__()
        self.error = error or ConnectionError("sin respuesta del warehouse")

    def ListarGrantsVigentes(self, objeto):
        raise self.error


def TestResolucionOtorgamientosQueConfirman(monkeypatch):
    """Scenario: Otorgamientos que confirman la autoridad."""
    _, fila = _IndicacionDe(monkeypatch, _CanalDatosCon(TABLA, USUARIO, "MANAGE"))

    assert (fila.estado, fila.indicacion) == ("ejecutable", CONFIRMADA)


def TestResolucionOtorgamientosQueNoMuestran(monkeypatch):
    """Scenario: Otorgamientos que no muestran la autoridad."""
    _, fila = _IndicacionDe(monkeypatch, _CanalDatosCon(TABLA, USUARIO, "SELECT"))

    assert (fila.estado, fila.indicacion) == ("ejecutable", NO_DETERMINADA)


def TestResolucionConsultaDeOtorgamientosFallida(monkeypatch):
    """Scenario: Consulta de otorgamientos fallida."""
    app, fila = _IndicacionDe(monkeypatch, CanalDatosQueNoConsulta(), errores=True)

    assert (fila.estado, fila.indicacion) == ("ejecutable", NO_DETERMINADA)
    assert any("sin respuesta" in mensaje for mensaje, _ in app.errores.registros)


# ===================================================================== #
# caller-privilege-resolution: herencia
# ===================================================================== #


def TestResolucionPrivilegioHeredadoDelPadre():
    """Scenario: Privilegio heredado del padre."""
    catalogo = ObjetoSecurable("c", TipoObjeto.CATALOGO)
    canal = CanalDatosSimulado()
    canal.ConfigurarGrantsVigentes(
        TABLA,
        [ItemGrant(Principal(USUARIO, TipoPrincipal.USUARIO), "SELECT", catalogo)],
    )

    vista = _Resolutor(canal_datos=canal).ResolverPrivilegiosEfectivos(
        Identidad(), TABLA
    )

    (otorgamiento,) = vista.otorgamientos
    assert otorgamiento.origen is OrigenPrivilegio.HEREDADO
    assert otorgamiento.heredado_de == "c"


def TestResolucionCanalQueNoReportaElOrigen():
    """Scenario: Canal que no reporta el origen."""

    class SinOrigen(CanalDatosSimulado):
        def ListarGrantsVigentes(self, objeto):
            return [
                SimpleNamespace(
                    principal=Principal(USUARIO, TipoPrincipal.USUARIO),
                    privilegio="SELECT",
                    objeto=objeto,
                    origen=None,
                )
            ]

    vista = _Resolutor(canal_datos=SinOrigen()).ResolverPrivilegiosEfectivos(
        Identidad(), TABLA
    )

    (otorgamiento,) = vista.otorgamientos
    assert otorgamiento.origen is OrigenPrivilegio.NO_DETERMINADO


def TestResolucionEntradaHeredadaDeLaAcl():
    """Scenario: Entrada heredada de la ACL del plano de control."""
    canal = CanalControlComputo(
        ClientePermisosSdk(ClientePermisos([EntradaSdk("equipo")]))
    )

    vista = _Resolutor(canal_control=canal).ResolverPrivilegiosDeAutoridad(
        Identidad("equipo"), WAREHOUSE
    )

    (otorgamiento,) = vista.otorgamientos
    assert otorgamiento.privilegio == "CAN_MANAGE"
    assert otorgamiento.origen is OrigenPrivilegio.HEREDADO


def TestResolucionEntradasHeredadasFueraDeLaEscritura(monkeypatch):
    """Scenario: Entradas heredadas fuera de la escritura."""
    identidad = Identidad("admins")
    app = _Componer(
        monkeypatch, identidad,
        acl=[
            EntradaSdk("admins"),
            EntradaSdk("equipo", "CAN_USE", heredado=False),
        ],
    )

    _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    (cuerpo,) = app.cliente.escrituras
    otorgatarios = {
        e.get("group_name") or e.get("user_name")
        for e in cuerpo["access_control_list"]
    }
    assert otorgatarios == {"equipo", DESTINO.identificador}


# ===================================================================== #
# caller-privilege-resolution: división de la solicitud
# ===================================================================== #


def _Preflight(canal_control=None):
    return PreFlight(
        resolutor_privilegios=_Resolutor(canal_control=canal_control),
        politicas=CrearPoliticasAutoridad(ConfiguracionApp.Cargar()),
    )


def _CanalAdministrado(objeto, grupo="equipo"):
    canal = CanalControlSimulado()
    canal.ConfigurarGrantsVigentes(
        objeto,
        [ItemGrant(Principal(grupo, TipoPrincipal.GRUPO), "CAN_MANAGE", objeto)],
    )
    return canal


def TestResolucionItemConAutoridad():
    """Scenario: Ítem con privilegio efectivo."""
    item = ItemGrant(DESTINO, "CAN_USE", WAREHOUSE)

    clasificacion = _Preflight(_CanalAdministrado(WAREHOUSE)).Clasificar(
        [item], Identidad("equipo")
    )

    assert clasificacion.items_ejecutables == (item,)


def TestResolucionItemSinAutoridad():
    """Scenario: Ítem sin privilegio efectivo."""
    item = ItemGrant(DESTINO, "CAN_USE", WAREHOUSE)

    clasificacion = _Preflight().Clasificar([item], Identidad("equipo"))

    assert clasificacion.items_ejecutables == ()
    (bloqueado,) = clasificacion.items_bloqueados
    assert bloqueado.estado.value == "privilegios_insuficientes"
    assert clasificacion.mensaje_de_bloqueo(item).objeto == WAREHOUSE


def TestResolucionSolicitudMixta():
    """Scenario: Solicitud mixta."""
    canal = _CanalAdministrado(WAREHOUSE)
    pipeline = PipelineGrants(
        canal_datos=CanalDatosSimulado(),
        canal_control=canal,
        identidad_llamante=Identidad("equipo"),
        resolutor_privilegios=_Resolutor(canal_control=canal),
        politicas=CrearPoliticasAutoridad(ConfiguracionApp.Cargar()),
    )

    reporte = pipeline.ProcesarLoteDesdeEntradas(
        [DESTINO], ["CAN_USE"], [OTRO_WAREHOUSE, WAREHOUSE]
    )

    assert [linea.estado.value for linea in reporte.lineas] == [
        "privilegios_insuficientes", "otorgado",
    ]


def TestResolucionSinIdentidad():
    """Scenario: Llamante sin identidad resuelta."""
    item = ItemGrant(DESTINO, "CAN_USE", WAREHOUSE)

    clasificacion = _Preflight().Clasificar([item], None)

    assert clasificacion.items_ejecutables == ()
    assert "no se resolvió la identidad" in clasificacion.items_bloqueados[0].detalle


# ===================================================================== #
# caller-privilege-resolution: mensaje estructurado
# ===================================================================== #


def _Bloqueo():
    item = ItemGrant(DESTINO, "CAN_USE", WAREHOUSE)
    clasificacion = _Preflight().Clasificar([item], Identidad("equipo"))
    return clasificacion.mensaje_de_bloqueo(item)


def TestResolucionCamposConsultables():
    """Scenario: Campos consultables por nombre."""
    mensaje = _Bloqueo()

    assert mensaje.objeto == WAREHOUSE
    assert mensaje.plano.value == "control"
    assert mensaje.privilegio_requerido == "CAN_USE"
    assert mensaje.privilegio_faltante == "CAN_MANAGE"


def TestResolucionTextoLegible(monkeypatch):
    """Scenario: Texto legible del bloqueo."""
    _, _, filas = _EjecutarMixto(monkeypatch, Identidad("equipo"))
    fila = filas["wh-2"]

    for fragmento in ("wh-2", "control", "CAN_USE", "CAN_MANAGE"):
        assert fragmento in fila.detalle


def TestResolucionBloqueoPorAdministracion():
    """Scenario: Bloqueo por autoridad de administración en el plano de control."""
    texto = _Bloqueo().ComoTexto()

    assert "no tiene nivel de administración" in texto
    assert "ni directo ni heredado" in texto
    assert "no es miembro del grupo de administradores del workspace" in texto


def TestResolucionRechazoEnElPlanoDeDatos(monkeypatch):
    """Scenario: Rechazo de Unity Catalog en el plano de datos."""
    _, _, fila = _EjecutarTabla(
        monkeypatch, Identidad(), _SesionQueRechaza("c.e.t")
    )

    assert MOTIVO_UC in fila.detalle
    assert "le falta" not in fila.detalle and "MANAGE" not in fila.detalle
    assert fila.privilegio_faltante is None


# ===================================================================== #
# caller-privilege-resolution: errores del resolutor
# ===================================================================== #


def _PrevisualizarConFallo(monkeypatch, error):
    """Dos warehouses; la lectura del primero falla."""
    identidad = Identidad("admins")
    app = _ConRegistroDeErrores(
        monkeypatch, identidad,
        cliente=_ClientePorObjeto({}, fallos={"wh-1": error}),
    )
    filas = _Seleccionar(
        app, [WAREHOUSE, OTRO_WAREHOUSE], "CAN_USE"
    ).Previsualizar(identidad)
    return app, {f.objeto_identificador: f for f in filas}


def TestResolucionObjetoInexistente(monkeypatch):
    """Scenario: Objeto inexistente."""
    app, filas = _PrevisualizarConFallo(
        monkeypatch, RuntimeError("RESOURCE_DOES_NOT_EXIST: wh-1")
    )

    assert filas["wh-1"].estado == "fallido"
    assert any(
        "'wh-1' no existe" in mensaje and datos["modulo"] == "resolucion"
        for mensaje, datos in app.errores.registros
    )


@pytest.mark.parametrize(
    "error", [ConnectionError("conexión cortada"), ValueError("respuesta malformada")]
)
def TestResolucionFalloDeTransporte(monkeypatch, error):
    """Scenario: Fallo de transporte o respuesta inválida."""
    app, filas = _PrevisualizarConFallo(monkeypatch, error)

    assert filas["wh-1"].estado == "fallido"
    assert filas["wh-2"].estado == "ejecutable"
    assert app.errores.registros


def TestResolucionFalloConDecisionDelegada(monkeypatch):
    """Scenario: Fallo de consulta con decisión delegada."""

    class SinLectura(SesionSqlFalsa):
        def sql(self, sentencia):
            if sentencia.startswith("SHOW"):
                raise RuntimeError("TABLE_OR_VIEW_NOT_FOUND")
            return super().sql(sentencia)

    identidad = Identidad()
    app = _ConRegistroDeErrores(
        monkeypatch, identidad, canal_datos=CanalSqlDatos(SinLectura())
    )

    (previa,), (fila,) = _Ejecutar(app, identidad, [TABLA], "SELECT")

    assert previa.estado == "ejecutable"
    # El estado final lo fija la ejecución: aquí no puede verificarse.
    assert fila.estado == "fallido", fila.detalle
    assert any(
        datos["modulo"] == "resolucion" for _, datos in app.errores.registros
    )


# ===================================================================== #
# grant-management-ui: cascada
# ===================================================================== #


def TestUiSeleccionDeUnEsquema(monkeypatch):
    """Scenario: Selección de un esquema."""
    _, pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "esquema")
    Elegir(pantalla, "selectbox", "catalogo", "ventas")

    clave = "objetos::esquema::ventas::None"
    assert pantalla.multiselect(key=clave).options == ["ventas.oro", "ventas.plata"]


class DescubrimientoCompleto(Descubrimiento):
    """Ofrece un objeto de cada tipo contenido en un esquema."""

    def _Uno(self, catalogo, esquema, tipo):
        return (ObjetoSecurable(f"{catalogo}.{esquema}.{tipo.value}", tipo),)

    def DescubrirTablas(self, catalogo, esquema):
        return self._Uno(catalogo, esquema, TipoObjeto.TABLA_DELTA) + self._Uno(
            catalogo, esquema, TipoObjeto.VISTA_SQL
        )

    def DescubrirVolumenes(self, catalogo, esquema):
        return self._Uno(catalogo, esquema, TipoObjeto.VOLUMEN)

    def DescubrirModelosMl(self, catalogo, esquema):
        return self._Uno(catalogo, esquema, TipoObjeto.MODELO_ML)


@pytest.mark.parametrize("tipo", ["tabla_delta", "vista_sql", "volumen", "modelo_ml"])
def TestUiSeleccionDeObjetoContenido(monkeypatch, tipo):
    """Scenario: Selección de una tabla, vista, volumen o modelo."""
    _, pantalla = _Pantalla(monkeypatch, descubrimiento=DescubrimientoCompleto())

    clave = _ElegirEsquema(pantalla, tipo)

    assert pantalla.multiselect(key=clave).options == [f"ventas.oro.{tipo}"]
    assert len(pantalla.text_input) == 0


def TestUiCambioDelContenedorPadre(monkeypatch):
    """Scenario: Cambio del contenedor padre."""
    _, pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    clave = _ElegirEsquema(pantalla)
    Elegir(pantalla, "multiselect", clave, ["ventas.oro.t1"])
    Elegir(pantalla, "multiselect", "privilegios::tabla_delta", ["SELECT"])
    pantalla.button(key="previsualizar").click().run()
    assert "confirmar" in Claves(pantalla, "button")

    Elegir(pantalla, "selectbox", "catalogo", "finanzas")

    assert pantalla.selectbox(key="esquema::finanzas").value is None
    assert _ClavesDeObjetos(pantalla) == []
    assert "confirmar" not in Claves(pantalla, "button")


def TestUiContenedorSinOpciones(monkeypatch):
    """Scenario: Contenedor sin opciones."""
    _, pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "tabla_delta")
    Elegir(pantalla, "selectbox", "catalogo", "vacio")

    assert any("No hay esquemas" in texto for texto in _Textos(pantalla, "info"))
    assert _ClavesDeObjetos(pantalla) == []


def TestUiTipoSinContenedor(monkeypatch):
    """Scenario: Tipo de objeto sin contenedor."""
    _, pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")

    assert "catalogo" not in Claves(pantalla, "selectbox")
    assert pantalla.multiselect(key=OBJETOS_WAREHOUSE).options == ["wh-1"]


# ===================================================================== #
# grant-management-ui: principals
# ===================================================================== #


def TestUiListaFiltradaPorTipo(monkeypatch):
    """Scenario: Lista filtrada por tipo."""
    _, pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_principal", "grupo")

    assert pantalla.multiselect(key="principales::grupo").options == list(
        Descubrimiento.GRUPOS
    )


def TestUiPrincipalElegidoUsado(monkeypatch):
    """Scenario: Principal elegido usado en la solicitud."""
    _, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla, "segundo@example.com")
    previa = list(pantalla.dataframe[0].value["principal_identificador"])

    pantalla.button(key="confirmar").click().run()

    assert previa == ["segundo@example.com"]
    assert list(pantalla.dataframe[-1].value["principal_identificador"]) == previa


def TestUiCambioDelTipoDePrincipal(monkeypatch):
    """Scenario: Cambio del tipo de principal."""
    _, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)

    Elegir(pantalla, "selectbox", "tipo_principal", "grupo")

    assert pantalla.multiselect(key="principales::grupo").value == []
    assert "confirmar" not in Claves(pantalla, "button")


def TestUiVariosPrincipalesSobreUnObjeto(monkeypatch):
    """Scenario: Varios principals sobre un objeto."""
    _, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)
    Elegir(
        pantalla, "multiselect", "principales::usuario",
        list(Descubrimiento.USUARIOS),
    )
    pantalla.button(key="previsualizar").click().run()

    assert set(pantalla.dataframe[0].value["principal_identificador"]) == set(
        Descubrimiento.USUARIOS
    )


def TestUiTipoDePrincipalSinOpciones(monkeypatch):
    """Scenario: Tipo de principal sin opciones."""
    _, pantalla = _Pantalla(monkeypatch)
    Elegir(pantalla, "selectbox", "tipo_principal", "service_principal")

    assert any("No hay principals" in texto for texto in _Textos(pantalla, "info"))
    pantalla.button(key="previsualizar").click().run()
    assert len(pantalla.dataframe) == 0
    assert any("principal" in texto for texto in _Textos(pantalla, "warning"))


# ===================================================================== #
# grant-management-ui: motivos
# ===================================================================== #


def TestUiOtorgamientoRechazadoSobreWarehouse(monkeypatch):
    """Scenario: Otorgamiento rechazado sobre un SQL warehouse."""
    cliente = ClientePermisos([EntradaSdk("admins")])

    def Rechazar(*args, **kwargs):
        raise RuntimeError("[INVALID_PARAMETER_VALUE] exactly one owner required")

    cliente.api_client.do = Rechazar
    _, pantalla = _Pantalla(monkeypatch, cliente=cliente)
    _PrevisualizarWarehouse(pantalla)

    pantalla.button(key="confirmar").click().run()

    tabla = pantalla.dataframe[-1].value
    assert list(tabla["estado"]) == ["fallido"]
    (motivo,) = tabla["motivo"]
    assert "wh-1" in motivo and "exactly one owner required" in motivo


def TestUiSeleccionIncompleta(monkeypatch):
    """Scenario: Selección incompleta al previsualizar."""
    _, pantalla = _Pantalla(monkeypatch)

    pantalla.button(key="previsualizar").click().run()

    (aviso,) = _Textos(pantalla, "warning")
    assert "al menos un principal" in aviso and "Error" not in aviso


# ===================================================================== #
# grant-management-ui: descubrimiento
# ===================================================================== #


def TestUiOpcionesDescubiertas(monkeypatch):
    """Scenario: Opciones descubiertas para el tipo elegido."""
    _, pantalla = _Pantalla(monkeypatch, descubrimiento=DescubrimientoReal())
    Elegir(pantalla, "multiselect", "principales::usuario", ["destino@example.com"])
    Elegir(pantalla, "selectbox", "tipo_objeto", "databricks_app")
    clave = "objetos::databricks_app::None::None"
    assert pantalla.multiselect(key=clave).options == ["mi-app"]
    Elegir(pantalla, "multiselect", clave, ["mi-app"])
    Elegir(pantalla, "multiselect", "privilegios::databricks_app", ["CAN_USE"])

    pantalla.button(key="previsualizar").click().run()

    assert list(pantalla.dataframe[0].value["objeto_identificador"]) == ["mi-app"]


def TestUiListadosConLaIdentidadDeLaApp(monkeypatch):
    """Scenario: Listados SCIM y de cómputo con la identidad de la App."""
    # El cliente OBO del doble no expone SCIM, clusters ni serverless.
    app, pantalla = _Pantalla(
        monkeypatch, identidad=Identidad("ajeno"),
        cliente=ClientePermisos([EntradaSdk("admins")]),
        descubrimiento=DescubrimientoReal(),
    )
    Elegir(pantalla, "multiselect", "principales::usuario", ["destino@example.com"])
    Elegir(pantalla, "selectbox", "tipo_objeto", "computo_serverless")
    clave = "objetos::computo_serverless::None::None"
    assert len(pantalla.multiselect(key=clave).options) == 2
    Elegir(pantalla, "multiselect", clave, ["id-int"])
    Elegir(pantalla, "multiselect", "privilegios::computo_serverless", ["CAN_USE"])

    pantalla.button(key="previsualizar").click().run()

    assert list(pantalla.dataframe[0].value["estado"]) == [
        "privilegios_insuficientes"
    ]
    assert app.cliente.escrituras == []


def TestUiDescubrimientoDenegado(monkeypatch):
    """Scenario: Descubrimiento denegado o no disponible."""

    class Denegado(Descubrimiento):
        def DescubrirWarehouses(self):
            raise PermissionError("listado de warehouses denegado")

    app = PrepararExtremos(monkeypatch, Identidad(), descubrimiento=Denegado())
    errores = RegistroErrores()
    monkeypatch.setattr(composicion, "BitacoraErroresRemota", lambda **_: errores)
    pantalla = AbrirPantalla()

    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")

    assert any("denegado" in texto for texto in _Textos(pantalla, "error"))
    assert pantalla.button(key="previsualizar").disabled
    assert any("denegado" in mensaje for mensaje, _ in errores.registros)
    assert app.cliente.escrituras == []


def TestUiVolumenesDeUnEsquema(monkeypatch):
    """Scenario: Volúmenes de un esquema."""
    _, pantalla = _Pantalla(monkeypatch, descubrimiento=DescubrimientoReal())

    clave = _ElegirEsquema(pantalla, "volumen")

    assert pantalla.multiselect(key=clave).options == ["ventas.oro.archivos"]


def TestUiExternalLocations(monkeypatch):
    """Scenario: External locations."""
    _, pantalla = _Pantalla(monkeypatch, descubrimiento=DescubrimientoReal())
    Elegir(pantalla, "selectbox", "tipo_objeto", "external_location")

    assert pantalla.multiselect(
        key="objetos::external_location::None::None"
    ).options == ["zona_externa"]


def TestUiServerlessInteractivoYAutomatizado(monkeypatch):
    """Scenario: Serverless compute interactivo y automatizado."""
    _, pantalla = _Pantalla(monkeypatch, descubrimiento=DescubrimientoReal())
    Elegir(pantalla, "selectbox", "tipo_objeto", "computo_serverless")

    assert pantalla.multiselect(
        key="objetos::computo_serverless::None::None"
    ).options == ["Interactivo (id-int)", "Automatizado (id-aut)"]


# ===================================================================== #
# grant-management-ui: disponibilidad
# ===================================================================== #


def TestUiObjetoSinAutorizacion(monkeypatch):
    """Scenario: Objeto sin autorización para el privilegio elegido."""
    identidad = Identidad("equipo")
    app = _Componer(monkeypatch, identidad, acl=[])
    controlador = _Seleccionar(app, [WAREHOUSE], "CAN_USE")

    (disponibilidad,) = controlador.Disponibilidad(identidad)
    _, pantalla = _Pantalla(
        monkeypatch, identidad=identidad, cliente=ClientePermisos([])
    )
    _PrevisualizarWarehouse(pantalla)

    assert disponibilidad.estado.value == "no_disponible"
    assert disponibilidad.mensaje.privilegio_requerido == "CAN_USE"
    assert pantalla.button(key="confirmar").disabled


def TestUiDisponibilidadMixta(monkeypatch):
    """Scenario: Selección con disponibilidad mixta."""
    identidad = Identidad("equipo")
    app = _Componer(
        monkeypatch, identidad,
        cliente=_ClientePorObjeto({"wh-1": [EntradaSdk("equipo")]}),
    )
    controlador = _Seleccionar(app, [WAREHOUSE, OTRO_WAREHOUSE], "CAN_USE")

    estados = [d.estado.value for d in controlador.Disponibilidad(identidad)]
    filas = controlador.Previsualizar(identidad)

    assert estados == ["disponible", "no_disponible"]
    assert [f.estado for f in filas] == ["ejecutable", "privilegios_insuficientes"]
    assert filas[1].motivo.startswith("Rechazo por autoridad")


@pytest.mark.parametrize(
    "tipo",
    [
        TipoObjeto.SQL_WAREHOUSE,
        TipoObjeto.COMPUTO_SERVERLESS,
        TipoObjeto.DATABRICK_APP,
        TipoObjeto.USO_TOKEN,
    ],
)
def TestUiAdministradorSobreObjetoDeControl(monkeypatch, tipo):
    """Scenario: Administrador del workspace sobre un objeto del plano de control."""
    identidad = Identidad("admins")
    app = _Componer(monkeypatch, identidad, acl=[])
    controlador = _Seleccionar(app, [ObjetoSecurable("obj-1", tipo)])

    (disponibilidad,) = controlador.Disponibilidad(identidad)

    assert disponibilidad.estado.value == "disponible"


def TestUiDatosSinOtorgamientoVisible(monkeypatch):
    """Scenario: Objeto del plano de datos sin otorgamiento visible."""
    identidad = Identidad()
    app, _ = _ComponerDatos(monkeypatch, identidad)
    controlador = _Seleccionar(app, [TABLA], "SELECT")

    (disponibilidad,) = controlador.Disponibilidad(identidad)
    controlador.Previsualizar(identidad)
    (fila,) = controlador.ConfirmarYEejecutar(identidad)

    assert disponibilidad.estado.value == "disponible"
    assert disponibilidad.indicacion == NO_DETERMINADA
    assert fila.estado == "otorgado", fila.detalle


# ===================================================================== #
# grant-management-ui: previsualización
# ===================================================================== #


def TestUiPrevisualizacionMixta(monkeypatch):
    """Scenario: Previsualización con resultado mixto."""
    identidad = Identidad("equipo")
    app = _Componer(
        monkeypatch, identidad,
        cliente=_ClientePorObjeto({"wh-1": [EntradaSdk("equipo")]}),
    )

    filas = _Seleccionar(
        app, [WAREHOUSE, OTRO_WAREHOUSE], "CAN_USE"
    ).Previsualizar(identidad)

    assert [f.estado for f in filas] == ["ejecutable", "privilegios_insuficientes"]
    assert filas[1].detalle
    assert app.cliente.escrituras == []


def TestUiTodosBloqueados(monkeypatch):
    """Scenario: Todos los ítems bloqueados."""
    _, pantalla = _Pantalla(monkeypatch, identidad=Identidad("ajeno"))
    _PrevisualizarWarehouse(pantalla)

    assert list(pantalla.dataframe[0].value["estado"]) == [
        "privilegios_insuficientes"
    ]
    assert pantalla.button(key="confirmar").disabled


def TestUiDatosConAutoridadNoDeterminada(monkeypatch):
    """Scenario: Ítem del plano de datos con autoridad no determinada."""
    _, pantalla = _Pantalla(monkeypatch, identidad=Identidad())
    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    clave = _ElegirEsquema(pantalla)
    Elegir(pantalla, "multiselect", clave, ["ventas.oro.t1"])
    Elegir(pantalla, "multiselect", "privilegios::tabla_delta", ["SELECT"])

    pantalla.button(key="previsualizar").click().run()

    tabla = pantalla.dataframe[0].value
    assert list(tabla["estado"]) == ["ejecutable"]
    assert list(tabla["indicacion"]) == [NO_DETERMINADA]
    assert not pantalla.button(key="confirmar").disabled


def TestUiDatosIncompatibleConLaMatriz():
    """Scenario: Ítem del plano de datos incompatible con la matriz."""
    item = ItemGrant(DESTINO, "CAN_USE", TABLA)
    canal = _CanalDatosCon(TABLA, USUARIO, "MANAGE")

    clasificacion = PreFlight(
        resolutor_privilegios=_Resolutor(canal_datos=canal),
        politicas=CrearPoliticasAutoridad(ConfiguracionApp.Cargar()),
    ).Clasificar([item], Identidad())

    assert clasificacion.items_ejecutables == ()
    assert clasificacion.items_bloqueados[0].estado.value == "fallido"


# ===================================================================== #
# grant-management-ui: español
# ===================================================================== #


def TestUiFlujoCompletoEnEspanol(monkeypatch):
    """Scenario: Flujo completo comprensible en español."""
    _, pantalla = _Pantalla(monkeypatch)
    assert _Textos(pantalla, "subheader") == [
        "Selección", "Previsualización y ejecución",
    ]
    _PrevisualizarWarehouse(pantalla)
    assert pantalla.button(key="previsualizar").label == "Previsualizar autorización"
    assert pantalla.button(key="confirmar").label == "Confirmar y ejecutar"

    pantalla.button(key="confirmar").click().run()

    assert "Reporte por ítem" in _Textos(pantalla, "subheader")
    mensajes = " ".join(_Textos(pantalla, "error", "warning", "info"))
    assert not any(t in mensajes for t in ("Traceback", "Exception", "HTTP"))


def TestUiMensajeDePrivilegiosInsuficientes(monkeypatch):
    """Scenario: Mensaje de privilegios insuficientes."""
    _, pantalla = _Pantalla(monkeypatch, identidad=Identidad("ajeno"))
    _PrevisualizarWarehouse(pantalla)

    (motivo,) = pantalla.dataframe[0].value["motivo"]

    for fragmento in ("wh-1", "control", "CAN_USE", "CAN_MANAGE"):
        assert fragmento in motivo


def TestUiMensajeDeBloqueoEnControl(monkeypatch):
    """Scenario: Mensaje de bloqueo en el plano de control."""
    _, pantalla = _Pantalla(monkeypatch, identidad=Identidad("ajeno"))
    _PrevisualizarWarehouse(pantalla)

    (motivo,) = pantalla.dataframe[0].value["motivo"]

    assert "ni directo ni heredado" in motivo
    assert "no es miembro del grupo de administradores del workspace" in motivo


def TestUiMensajeDeRechazoEnDatos(monkeypatch):
    """Scenario: Mensaje de rechazo en el plano de datos."""
    identidad = Identidad()
    app, _ = _ComponerDatos(monkeypatch, identidad, _SesionQueRechaza("c.e.t"))

    _, (fila,) = _Ejecutar(app, identidad, [TABLA], "SELECT")

    assert MOTIVO_UC in fila.motivo
    assert "MANAGE" not in fila.motivo


# ===================================================================== #
# grant-management-ui: confirmación
# ===================================================================== #


def TestUiEjecucionConfirmada(monkeypatch):
    """Scenario: Ejecución confirmada por el usuario."""
    app, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)

    pantalla.button(key="confirmar").click().run()

    assert list(pantalla.dataframe[-1].value["estado"]) == ["otorgado"]
    assert len(app.cliente.escrituras) == 1
    pantalla.run()
    assert "confirmar" not in Claves(pantalla, "button")
    assert len(app.cliente.escrituras) == 1


@pytest.mark.parametrize(
    "clave, valor",
    [
        ("principales::usuario", ["primero@example.com"]),
        ("privilegios::sql_warehouse", ["CAN_MONITOR"]),
        (OBJETOS_WAREHOUSE, []),
    ],
)
def TestUiFormularioModificado(monkeypatch, clave, valor):
    """Scenario: Formulario modificado tras previsualizar."""
    app, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)

    Elegir(pantalla, "multiselect", clave, valor)

    assert "confirmar" not in Claves(pantalla, "button")
    assert app.cliente.escrituras == []


def TestUiPrivilegiosModificadosEntreRevisionYEjecucion(monkeypatch):
    """Scenario: Privilegios modificados entre revisión y ejecución."""
    cliente = ClientePermisos([EntradaSdk("equipo")])
    _, pantalla = _Pantalla(
        monkeypatch, identidad=Identidad("equipo"), cliente=cliente
    )
    _PrevisualizarWarehouse(pantalla)
    cliente.lecturas = [[]]

    pantalla.button(key="confirmar").click().run()

    assert list(pantalla.dataframe[-1].value["estado"]) == [
        "privilegios_insuficientes"
    ]
    assert cliente.escrituras == []


def TestUiConfirmacionEnInteraccionPosterior(monkeypatch):
    """Scenario: Confirmación en una interacción posterior."""
    app, pantalla = _Pantalla(monkeypatch)
    _PrevisualizarWarehouse(pantalla)
    pantalla.run()

    pantalla.button(key="confirmar").click().run()

    assert len(app.cliente.escrituras) == 1
    estado = repr(vars(pantalla.session_state["estado_confirmacion"])).lower()
    assert not any(m in estado for m in ("token", "bearer", "secret"))


# ===================================================================== #
# grant-management-ui: privilegios durante el listado
# ===================================================================== #


def TestUiPrivilegiosDuranteElListado(monkeypatch):
    """Scenario: Privilegios del tipo elegido durante el listado."""
    indicadores = []
    spinner_original = st.spinner

    def Spinner(texto, *args, **kwargs):
        indicadores.append(texto)
        return spinner_original(texto, *args, **kwargs)

    class ListadoEnCurso(Descubrimiento):
        def DescubrirCatalogos(self):
            if st.session_state["tipo_objeto"] == "volumen":
                st.stop()
            return super().DescubrirCatalogos()

    monkeypatch.setattr(st, "spinner", Spinner)
    _, pantalla = _Pantalla(monkeypatch, descubrimiento=ListadoEnCurso())

    Elegir(pantalla, "selectbox", "tipo_objeto", "volumen")

    assert "READ VOLUME" in pantalla.multiselect(key="privilegios::volumen").options
    assert "privilegios::catalogo" not in Claves(pantalla, "multiselect")
    assert "Listando opciones…" in indicadores


# ===================================================================== #
# privilege-matrix
# ===================================================================== #

TIPOS_CON_ESCRITURA = (
    TipoObjeto.CATALOGO,
    TipoObjeto.ESQUEMA,
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
)


@pytest.mark.parametrize("tipo", TIPOS_CON_ESCRITURA, ids=lambda t: t.value)
def TestMatrizOpcionesDeEscritura(tipo):
    """Scenario: Opciones de un objeto que admite escritura."""
    opciones = ConsultoraMatrizPrivilegios().ListarOpcionesParaUi(tipo)

    assert "MODIFY" in opciones
    assert not {"INSERT", "UPDATE", "DELETE"} & set(opciones)


@pytest.mark.parametrize("privilegio", ["INSERT", "UPDATE", "DELETE"])
def TestMatrizSolicitudDeUnPrivilegioEnBeta(privilegio):
    """Scenario: Solicitud de un privilegio en Beta."""
    item = ItemGrant(DESTINO, privilegio, TABLA)

    clasificacion = _Preflight().Clasificar([item], Identidad())

    (bloqueado,) = clasificacion.items_bloqueados
    assert bloqueado.estado.value == "fallido"
    assert "MODIFY" in bloqueado.detalle


def TestMatrizUsoExternoDeEsquemas():
    """Scenario: Uso externo de esquemas desde el catálogo."""
    opciones = ConsultoraMatrizPrivilegios().ListarOpcionesParaUi(
        TipoObjeto.CATALOGO
    )

    assert "EXTERNAL USE SCHEMA" in opciones


# ===================================================================== #
# app-broker-grants: aislamiento y auditoría
# ===================================================================== #

IDENTIDAD_APP = "ejecución: identidad de la App"
CREDENCIAL_LLAMANTE = "ejecución: credencial del llamante"


def _EventoDe(monkeypatch, objeto, privilegio, cliente=None):
    identidad = Identidad("equipo")
    app = _Componer(
        monkeypatch, identidad,
        cliente=cliente or ClientePermisos([EntradaSdk("equipo")]),
    )
    _Ejecutar(app, identidad, [objeto], privilegio)
    (evento,) = app.bitacora.eventos
    return app, evento


def TestBrokerDosLlamantesConAutoridadDistinta(monkeypatch):
    """Scenario: Dos llamantes con autoridad distinta."""
    resultados = []
    for grupo in ("equipo", "ajeno", "equipo"):
        identidad = Identidad(grupo)
        app = _Componer(monkeypatch, identidad, acl=[EntradaSdk("equipo")])
        previa, _ = _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")
        resultados.append((previa[0].estado, len(app.cliente.escrituras)))

    assert resultados == [
        ("ejecutable", 1), ("privilegios_insuficientes", 0), ("ejecutable", 1),
    ]


def TestBrokerEventoConIdentidadDeLaApp(monkeypatch):
    """Scenario: Evento con usuario OBO e identidad de ejecución."""
    _, evento = _EventoDe(monkeypatch, WAREHOUSE, "CAN_USE")

    assert evento["usuario"] == USUARIO
    assert IDENTIDAD_APP in evento["detalle"]


@pytest.mark.parametrize(
    "objeto, privilegio",
    [
        (TABLA, "SELECT"),
        (ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP), "CAN_USE"),
    ],
    ids=["unity_catalog", "databricks_app"],
)
def TestBrokerCambioConLaCredencialDelLlamante(monkeypatch, objeto, privilegio):
    """Scenario: Cambio escrito con la credencial del llamante."""
    _, evento = _EventoDe(monkeypatch, objeto, privilegio)

    assert CREDENCIAL_LLAMANTE in evento["detalle"]
    assert "identidad de la App" not in evento["detalle"]


def TestBrokerEventoConDistintasIdentidades():
    """Scenario: Evento que resume cambios escritos con distintas identidades."""
    eventos = []
    pipeline = PipelineGrants(
        canal_datos=CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
        agregador_lote=AgregadorReporteLotePython(),
        identidad_ejecucion="app",
        registrador_eventos=SimpleNamespace(
            Registrar=lambda **evento: eventos.append(evento)
        ),
    )

    pipeline.ProcesarLoteDesdeEntradas(
        [DESTINO], ["MANAGE", "CAN_MANAGE"], [TABLA, WAREHOUSE]
    )

    assert (
        "ejecución: credencial del llamante; identidad de la App"
        in eventos[-1]["detalle"]
    )


def TestBrokerItemQueNoLlegoAEscribirse(monkeypatch):
    """Scenario: Ítem que no llegó a escribirse."""
    # La autoridad desaparece entre la previsualización y la escritura.
    revocada = ClientePermisos(
        [EntradaSdk("equipo")], [EntradaSdk("equipo")], []
    )
    app, evento = _EventoDe(monkeypatch, WAREHOUSE, "CAN_USE", cliente=revocada)
    bloqueado_antes = PipelineGrants(
        canal_datos=CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
        identidad_ejecucion="app",
        registrador_eventos=app.bitacora,
    )
    bloqueado_antes.ProcesarDesdeEntradas(DESTINO, ["CAN_USE"], TABLA)

    assert app.cliente.escrituras == []
    for detalle in (evento["detalle"], app.bitacora.eventos[-1]["detalle"]):
        assert "ejecución:" not in detalle and "autoridad:" not in detalle


# ===================================================================== #
# grant-management-ui: objeto previsualizado que deja de estar disponible
# ===================================================================== #

TABLAS = ["ventas.oro.t1", "ventas.oro.t2"]


class DescubrimientoCambiante(Descubrimiento):
    def __init__(self):
        self.tablas = ["t1", "t2"]
        self.ESQUEMAS = dict(Descubrimiento.ESQUEMAS)

    def DescubrirTablas(self, catalogo, esquema):
        return tuple(
            ObjetoSecurable(f"{catalogo}.{esquema}.{n}", TipoObjeto.TABLA_DELTA)
            for n in self.tablas
        )


def _TablasPrevisualizadas(monkeypatch):
    descubrimiento, sesion = DescubrimientoCambiante(), SesionSqlFalsa()
    _, pantalla = _Pantalla(
        monkeypatch, identidad=Identidad(), descubrimiento=descubrimiento,
        canal_datos=CanalSqlDatos(sesion),
    )
    Elegir(pantalla, "multiselect", "principales::usuario", ["segundo@example.com"])
    clave = _ElegirEsquema(pantalla)
    Elegir(pantalla, "multiselect", clave, TABLAS)
    Elegir(pantalla, "multiselect", "privilegios::tabla_delta", ["SELECT"])
    pantalla.button(key="previsualizar").click().run()
    return descubrimiento, sesion, pantalla, clave


def _AvisosDeNoDisponible(pantalla):
    return [t for t in _Textos(pantalla, "warning") if "ya no está disponible" in t]


def TestUiObjetoEliminadoAntesDeConfirmar(monkeypatch):
    """Scenario: Objeto eliminado antes de confirmar."""
    descubrimiento, sesion, pantalla, _ = _TablasPrevisualizadas(monkeypatch)
    descubrimiento.tablas = ["t1"]

    pantalla.button(key="confirmar").click().run()

    (aviso,) = _AvisosDeNoDisponible(pantalla)
    assert "ventas.oro.t2" in aviso
    assert "confirmar" not in Claves(pantalla, "button")
    assert not [s for s in sesion.sentencias if s.startswith("GRANT")]


def TestUiContenedorEliminadoAntesDeConfirmar(monkeypatch):
    """Scenario: Contenedor eliminado antes de confirmar."""
    descubrimiento, _, pantalla, _ = _TablasPrevisualizadas(monkeypatch)
    descubrimiento.ESQUEMAS["ventas"] = ("plata",)

    pantalla.button(key="confirmar").click().run()

    (aviso,) = _AvisosDeNoDisponible(pantalla)
    assert all(tabla in aviso for tabla in TABLAS)
    assert "confirmar" not in Claves(pantalla, "button")


def TestUiCambioDeSeleccionHechoPorElUsuario(monkeypatch):
    """Scenario: Cambio de selección hecho por el usuario."""
    _, _, pantalla, clave = _TablasPrevisualizadas(monkeypatch)

    Elegir(pantalla, "multiselect", clave, TABLAS[:1])

    assert _AvisosDeNoDisponible(pantalla) == []
    assert "confirmar" not in Claves(pantalla, "button")


# ===================================================================== #
# app-configuration: catálogo por entorno
# ===================================================================== #

HOST_AZURE = "https://adb-1.2.azuredatabricks.net"


def _Propiedades(tmp_path, quitar=None, **cambios):
    atributos = json.loads(
        (RAIZ / "config" / "app_properties.json").read_text(encoding="utf-8")
    )
    atributos.update(cambios)
    if quitar:
        del atributos[quitar]
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps(atributos), encoding="utf-8")
    return ruta


def TestConfiguracionLecturaDelCatalogo():
    """Scenario: Lectura del catálogo configurado."""
    assert ConfiguracionApp.Cargar(entorno={}).catalogo == "control"


def TestConfiguracionCatalogoAusente(tmp_path):
    """Scenario: Atributo catalogo ausente."""
    with pytest.raises(ErrorAtributoConfiguracionAusente):
        ConfiguracionApp.Cargar(_Propiedades(tmp_path, quitar="catalogo"))


def TestConfiguracionCatalogoPropioDeUnEntorno():
    """Scenario: Catálogo propio de un entorno."""
    configuracion = ConfiguracionApp.Cargar(
        entorno={"DATABRICKS_HOST": HOST_AZURE}
    )
    sentencias = []
    BitacoraEventosRemota(
        sesion=SimpleNamespace(sql=sentencias.append),
        configuracion=configuracion,
    ).Registrar("accion")

    assert configuracion.catalogo == "control_dev"
    assert "control_dev.control_acceso_app" in sentencias[0]


@pytest.mark.parametrize(
    "entorno", [{}, {"DATABRICKS_HOST": "https://dbc-1.cloud.databricks.com"}]
)
def TestConfiguracionHostSinCatalogoPropio(entorno):
    """Scenario: Host sin catálogo propio."""
    assert ConfiguracionApp.Cargar(entorno=entorno).catalogo == "control"


def TestConfiguracionCorrespondenciaMalFormada(tmp_path):
    """Scenario: Correspondencia de catálogos mal formada."""
    ruta = _Propiedades(
        tmp_path, catalogo_por_sufijo_host={".azuredatabricks.net": ""}
    )

    with pytest.raises(ErrorArchivoPropiedadesInvalido):
        ConfiguracionApp.Cargar(ruta, entorno={})
