"""Aceptación del change `ui-uso-real` (tarea 6.1), migrada al API.

Cada prueba es trazable 1:1 a un `Scenario` de los tres delta-specs de
`openspec/changes/ui-uso-real/specs/` (el nombre del escenario va en el
docstring): `app-broker-grants`, `caller-privilege-resolution`,
`grant-management-ui`, `privilege-matrix` y `app-configuration`. Se ejercita la
composición real de la App con dobles solo en los extremos que hablan con el
workspace. Cambiar un delta exige actualizar esta suite en el mismo paso.

Change `fronted-mejorado-base`, tarea 10.1: los escenarios de
`grant-management-ui` que antes recorrían la pantalla de la interfaz anterior
se verifican ahora por HTTP contra el API (`MontarApiReal`), sin depender de
esa interfaz. Cuando un escenario incluye una parte puramente visual (avisos,
indicadores de carga, controles habilitados), la prueba verifica lo observable
en el API y un comentario nombra la prueba del frontend (Vitest o Playwright)
que cubre el resto.

Change `fronted-mejorado-seleccion`, tarea 7.1: la cascada conserva los objetos
de otros contenedores y admite nombres completos en el modo de nombres; el
filtro del principal por tipo se retira y lo sustituye la selección de
principals de tipos mixtos. Las partes visuales se exigen con
`ExigirVitest`/`ExigirNavegador` (`_soporte_frontend`).
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "tests" / "funcionales") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "funcionales"))

if str(RAIZ / "tests" / "aceptacion") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "aceptacion"))

import control_accesos.ui.composicion as composicion  # noqa: E402
from _soporte_frontend import ExigirNavegador, ExigirVitest  # noqa: E402
from _soporte_vertical_api import (  # noqa: E402
    USUARIO,
    ClientePermisos,
    ComponerVertical,
    Descubrimiento,
    DescubrimientoReal,
    EntradaSdk,
    Identidad,
    MontarApiReal,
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


def _Api(monkeypatch, identidad=None, cliente=None, descubrimiento=None,
         canal_datos=None):
    """API sobre la vertical real con los dobles de borde."""
    return MontarApiReal(
        monkeypatch,
        identidad or Identidad("admins"),
        cliente=cliente,
        descubrimiento=descubrimiento or Descubrimiento(),
        canal_datos=canal_datos,
    )


def _SeleccionApi(tipo_objeto, objetos, privilegios,
                  principales=("segundo@example.com",), tipo_principal="usuario"):
    """Selección con el contrato de entrada del API."""
    return {
        "principales": [
            {"tipo": tipo_principal, "identificador": p} for p in principales
        ],
        "objetos": [{"tipo": tipo_objeto, "identificador": o} for o in objetos],
        "privilegios": list(privilegios),
    }


SELECCION_WAREHOUSE = _SeleccionApi("sql_warehouse", ["wh-1"], ["CAN_USE"])


def _Listar(api, ruta, **parametros):
    return api.cliente.get(
        api.Ruta(ruta), params=parametros, headers=api.Encabezados()
    )


def _Opciones(api, ruta, **parametros):
    respuesta = _Listar(api, ruta, **parametros)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["opciones"]


def _Identificadores(opciones):
    return [o["identificador"] for o in opciones]


def _AlmacenPrevisualizaciones(api):
    """Almacén de previsualizaciones que usa la ruta de previsualizar."""
    previsualizar = next(
        r for r in api.cliente.app.routes
        if getattr(r, "path", None) == api.Ruta("ruta_previsualizacion")
    )
    return next(
        celda.cell_contents
        for celda in previsualizar.endpoint.__closure__
        if type(celda.cell_contents).__name__ == "AlmacenPrevisualizaciones"
    )


# ===================================================================== #
# app-broker-grants
# ===================================================================== #


def TestBrokerAutoridadHeredadaRegistrada(monkeypatch):
    """Scenario: Autoridad heredada registrada."""
    identidad = Identidad("equipo")
    app = _Componer(monkeypatch, identidad, acl=[EntradaSdk("equipo")])

    _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    _evento_item, evento = app.bitacora.eventos
    assert evento["usuario"] == USUARIO
    assert "nivel de administración heredado (equipo)" in evento["detalle"]


def TestBrokerAutoridadPorGrupoDeAdministradores(monkeypatch):
    """Scenario: Autoridad por pertenencia al grupo de administradores."""
    identidad = Identidad("admins")
    app = _Componer(monkeypatch, identidad, acl=[])

    _Ejecutar(app, identidad, [WAREHOUSE], "CAN_USE")

    _evento_item, evento = app.bitacora.eventos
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
    api = _Api(monkeypatch)

    assert "ventas" in _Opciones(api, "ruta_catalogos")
    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="esquema", catalogo="ventas")

    assert _Identificadores(opciones) == ["ventas.oro", "ventas.plata"]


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
    api = _Api(monkeypatch, descubrimiento=DescubrimientoCompleto())

    assert "oro" in _Opciones(api, "ruta_esquemas", catalogo="ventas")
    opciones = _Opciones(
        api, "ruta_objetos", tipo_objeto=tipo, catalogo="ventas", esquema="oro"
    )

    assert _Identificadores(opciones) == [f"ventas.oro.{tipo}"]
    # Sin esquema no hay listado en la exploración; catálogo y esquema nunca se
    # piden como texto libre por separado (el modo de nombres exige el nombre
    # completo: «Nombre completo en el modo de nombres»).
    sin_esquema = _Listar(api, "ruta_objetos", tipo_objeto=tipo, catalogo="ventas")
    assert sin_esquema.status_code == 422


def TestUiCambioDelContenedorPadre(monkeypatch):
    """Scenario: Cambio del contenedor padre."""
    api = _Api(monkeypatch)
    seleccion = _SeleccionApi("tabla_delta", ["ventas.oro.t1"], ["SELECT"])
    identificador = api.Previsualizar(seleccion).json()["id_previsualizacion"]
    assert identificador

    esquemas = _Opciones(api, "ruta_esquemas", catalogo="finanzas")
    objetos = _Opciones(
        api, "ruta_objetos", tipo_objeto="tabla_delta",
        catalogo="finanzas", esquema="bronce",
    )
    otra = _SeleccionApi("tabla_delta", ["finanzas.bronce.t1"], ["SELECT"])
    respuesta = api.Confirmar(identificador, otra)

    assert "oro" not in esquemas
    assert not any(i.startswith("ventas.") for i in _Identificadores(objetos))
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "previsualizacion_no_vigente"
    assert api.extremos.cliente.escrituras == []
    # La pantalla descarta el esquema, conserva los objetos de otros
    # contenedores y retira la previsualización anterior.
    ExigirVitest(
        "cambiar el catálogo descarta el esquema pero conserva los objetos de otros contenedores",
        "conserva objetos de varios esquemas y al cambiar de catálogo",
        "cambiar la selección tras previsualizar retira la previsualización",
    )


def TestUiContenedorSinOpciones(monkeypatch):
    """Scenario: Contenedor sin opciones."""
    api = _Api(monkeypatch)

    assert _Opciones(api, "ruta_esquemas", catalogo="vacio") == []
    # Sin esquema elegible no se listan objetos.
    respuesta = _Listar(
        api, "ruta_objetos", tipo_objeto="tabla_delta", catalogo="vacio"
    )
    assert respuesta.status_code == 422
    # El aviso «No hay esquemas» lo cubre `PantallaOtorgar.seleccion.test.tsx`
    # («un contenedor vacío lo avisa sin opción ficticia»).


def TestUiTipoSinContenedor(monkeypatch):
    """Scenario: Tipo de objeto sin contenedor."""
    api = _Api(monkeypatch)

    respuesta = _Listar(api, "ruta_tipos_objeto")
    (warehouse,) = [
        t for t in respuesta.json()["tipos"] if t["tipo"] == "sql_warehouse"
    ]
    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="sql_warehouse")

    assert warehouse["contenedores"] == []
    assert _Identificadores(opciones) == ["wh-1"]


def TestUiObjetosDeVariosEsquemasEnUnaMismaSeleccion(monkeypatch):
    """Scenario: Objetos de varios esquemas en una misma selección.

    WHEN el usuario marca objetos de un esquema, cambia de esquema y marca otros
    THEN la selección conserva los objetos de ambos esquemas, cada uno con su
         nombre completo.
    """
    api = _Api(monkeypatch)
    seleccion = _SeleccionApi("tabla_delta", ["ventas.oro.t1", "ventas.plata.t2"], ["SELECT"])

    filas = api.Previsualizar(seleccion).json()["filas"]

    assert {f["objeto_identificador"] for f in filas} == {"ventas.oro.t1", "ventas.plata.t2"}
    ExigirVitest(
        "los objetos de varios esquemas se acumulan con su nombre completo",
        "conserva objetos de varios esquemas y al cambiar de catálogo",
    )


def TestUiNombreCompletoEnElModoDeNombres():
    """Scenario: Nombre completo en el modo de nombres.

    WHEN el usuario escribe o pega el nombre completo de un objeto en el modo
         «Escribir o pegar nombres»
    THEN la interfaz lo admite sin pedir catálogo ni esquema por separado.
    """
    from fastapi.testclient import TestClient

    from control_accesos.api.servidor_local import CrearAplicacionLocalSimulada

    configuracion = ConfiguracionApp.Cargar()
    rutas = configuracion.ObtenerAtributo("api")
    marca = configuracion.ObtenerAtributo("marca_peticion_interfaz")
    encabezados = {
        configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): "token-local-simulado",
        marca["encabezado"]: marca["valor"],
    }
    cliente = TestClient(CrearAplicacionLocalSimulada())

    respuesta = cliente.post(
        f"{rutas['prefijo']}{rutas['ruta_resolucion_objetos']}",
        json={"grupo": "tablas_vistas", "nombres": ["ventas.core.clientes", "Ventas/Core/Resumen_Mensual"]},
        headers=encabezados,
    )

    assert respuesta.status_code == 200, respuesta.text
    assert [(r["estado"], r["elemento"]["identificador"]) for r in respuesta.json()["resultados"]] == [
        ("valido", "ventas.core.clientes"),
        ("valido", "ventas.core.resumen_mensual"),
    ]
    ExigirVitest("pegar nombres completos cambia al modo de nombres, lo avisa y combina con lo explorado")
    ExigirNavegador("pegar nombres completos explorando cambia de modo, lo avisa y combina lo elegido")


# ===================================================================== #
# grant-management-ui: principals de tipos mixtos (change
# `fronted-mejorado-seleccion`; se retira el filtro del principal por tipo)
# ===================================================================== #


class DescubrimientoMixto(Descubrimiento):
    """Añade un service principal y el listado mixto de los tres tipos."""

    SERVICE_PRINCIPAL = "11111111-2222-3333-4444-555555555555"

    def DescubrirServicePrincipals(self):
        return (Principal(self.SERVICE_PRINCIPAL, TipoPrincipal.SERVICE_PRINCIPAL),)

    def DescubrirPrincipalesMixtos(self):
        from control_accesos.canales.reales.descubrimiento_principales import ListadoPrincipalesMixto

        principales = self.DescubrirUsuarios() + self.DescubrirGrupos() + self.DescubrirServicePrincipals()
        return ListadoPrincipalesMixto(principales=principales, tipos_fallidos=(), truncado=False)

    def EtiquetaDePrincipal(self, principal):
        return principal.identificador

    def UltimoListadoTruncado(self):
        return False


def TestUiListaConLosTresTipos(monkeypatch):
    """Scenario: Lista con los tres tipos.

    WHEN el usuario abre el selector de principals
    THEN la lista contiene usuarios, grupos y service principals, cada uno
         identificado con su tipo.
    """
    api = _Api(monkeypatch, descubrimiento=DescubrimientoMixto())

    opciones = _Opciones(api, "ruta_principales")

    assert {o["tipo"] for o in opciones} == {"usuario", "grupo", "service_principal"}
    assert DescubrimientoMixto.SERVICE_PRINCIPAL in _Identificadores(opciones)
    ExigirVitest("no pide el tipo de principal y la lista ofrece los tres tipos identificados")


def TestUiPrincipalElegidoUsado(monkeypatch):
    """Scenario: Principal elegido usado en la solicitud."""
    api = _Api(monkeypatch)
    previsualizacion = api.Previsualizar(SELECCION_WAREHOUSE).json()
    previa = [f["principal_identificador"] for f in previsualizacion["filas"]]

    reporte = api.Confirmar(
        previsualizacion["id_previsualizacion"], SELECCION_WAREHOUSE
    ).json()

    assert previa == ["segundo@example.com"]
    assert [f["principal_identificador"] for f in reporte["filas"]] == previa


def TestUiSeleccionMixta(monkeypatch):
    """Scenario: Selección mixta.

    WHEN el usuario selecciona un usuario, un grupo y un service principal y previsualiza
    THEN la previsualización contiene ítems para los tres principals, cada uno con su tipo.
    """
    api = _Api(monkeypatch, descubrimiento=DescubrimientoMixto())
    seleccion = {
        **SELECCION_WAREHOUSE,
        "principales": [
            {"tipo": "usuario", "identificador": "segundo@example.com"},
            {"tipo": "grupo", "identificador": "equipo"},
            {"tipo": "service_principal", "identificador": DescubrimientoMixto.SERVICE_PRINCIPAL},
        ],
    }

    filas = api.Previsualizar(seleccion).json()["filas"]

    assert {(f["principal_identificador"], f["principal_tipo"]) for f in filas} == {
        ("segundo@example.com", "usuario"),
        ("equipo", "grupo"),
        (DescubrimientoMixto.SERVICE_PRINCIPAL, "service_principal"),
    }
    ExigirVitest("una selección mixta envía el tipo real de cada principal")


def TestUiWorkspaceSinPrincipalsListables(monkeypatch):
    """Scenario: Workspace sin principals listables.

    WHEN el workspace no devuelve ningún principal
    THEN la interfaz indica que no hay opciones y no permite previsualizar con un
         principal ficticio.
    """

    class SinPrincipales(DescubrimientoMixto):
        USUARIOS = ()
        GRUPOS = ()

        def DescubrirServicePrincipals(self):
            return ()

    api = _Api(monkeypatch, descubrimiento=SinPrincipales())

    opciones = _Opciones(api, "ruta_principales")
    respuesta = api.Previsualizar({**SELECCION_WAREHOUSE, "principales": []})

    assert opciones == []
    assert respuesta.status_code == 422
    assert "filas" not in respuesta.json()
    assert respuesta.json()["errores"][0]["campo"] == "seleccion.principales"
    ExigirVitest("un workspace sin principals lo indica y no permite previsualizar")


# ===================================================================== #
# grant-management-ui: motivos
# ===================================================================== #


def TestUiOtorgamientoRechazadoSobreWarehouse(monkeypatch):
    """Scenario: Otorgamiento rechazado sobre un SQL warehouse."""
    cliente = ClientePermisos([EntradaSdk("admins")])

    def Rechazar(*args, **kwargs):
        raise RuntimeError("[INVALID_PARAMETER_VALUE] exactly one owner required")

    cliente.api_client.do = Rechazar
    api = _Api(monkeypatch, cliente=cliente)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]

    (fila,) = api.Confirmar(identificador, SELECCION_WAREHOUSE).json()["filas"]

    assert fila["estado"] == "fallido"
    assert "wh-1" in fila["motivo"]
    assert "exactly one owner required" in fila["motivo"]


def TestUiSeleccionIncompleta(monkeypatch):
    """Scenario: Selección incompleta al previsualizar."""
    api = _Api(monkeypatch)

    respuesta = api.Previsualizar(
        {"principales": [], "objetos": [], "privilegios": []}
    )

    assert respuesta.status_code == 422
    campos = {e["campo"] for e in respuesta.json()["errores"]}
    assert "seleccion.principales" in campos
    assert "Error" not in respuesta.json()["mensaje"]
    assert "Traceback" not in respuesta.text


# ===================================================================== #
# grant-management-ui: descubrimiento
# ===================================================================== #


def TestUiOpcionesDescubiertas(monkeypatch):
    """Scenario: Opciones descubiertas para el tipo elegido."""
    api = _Api(monkeypatch, descubrimiento=DescubrimientoReal())
    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="databricks_app")
    assert _Identificadores(opciones) == ["mi-app"]
    seleccion = _SeleccionApi(
        "databricks_app", ["mi-app"], ["CAN_USE"],
        principales=("destino@example.com",),
    )

    filas = api.Previsualizar(seleccion).json()["filas"]

    assert [f["objeto_identificador"] for f in filas] == ["mi-app"]


def TestUiListadosConLaIdentidadDeLaApp(monkeypatch):
    """Scenario: Listados SCIM y de cómputo con la identidad de la App."""
    # El cliente OBO del doble no expone SCIM, clusters ni serverless.
    api = _Api(
        monkeypatch, identidad=Identidad("ajeno"),
        cliente=ClientePermisos([EntradaSdk("admins")]),
        descubrimiento=DescubrimientoReal(),
    )
    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="computo_serverless")
    assert len(opciones) == 2
    seleccion = _SeleccionApi(
        "computo_serverless", ["id-int"], ["CAN_USE"],
        principales=("destino@example.com",),
    )

    filas = api.Previsualizar(seleccion).json()["filas"]

    assert [f["estado"] for f in filas] == ["privilegios_insuficientes"]
    assert api.extremos.cliente.escrituras == []


def TestUiDescubrimientoDenegado(monkeypatch):
    """Scenario: Descubrimiento denegado o no disponible."""

    class Denegado(Descubrimiento):
        def DescubrirWarehouses(self):
            raise PermissionError("listado de warehouses denegado")

    api = MontarApiReal(monkeypatch, Identidad(), descubrimiento=Denegado())
    errores = RegistroErrores()
    monkeypatch.setattr(composicion, "BitacoraErroresRemota", lambda **_: errores)

    respuesta = _Listar(api, "ruta_objetos", tipo_objeto="sql_warehouse")

    assert respuesta.status_code == 503
    assert "denegado" in respuesta.json()["mensaje"]
    assert "opciones" not in respuesta.json()
    assert any("denegado" in mensaje for mensaje, _ in errores.registros)
    assert api.extremos.cliente.escrituras == []
    # Que la pantalla deshabilite la previsualización lo cubre
    # `PantallaOtorgar.seleccion.test.tsx` («un fallo de descubrimiento se
    # muestra y deshabilita la previsualización»).


def TestUiVolumenesDeUnEsquema(monkeypatch):
    """Scenario: Volúmenes de un esquema."""
    api = _Api(monkeypatch, descubrimiento=DescubrimientoReal())

    opciones = _Opciones(
        api, "ruta_objetos", tipo_objeto="volumen", catalogo="ventas", esquema="oro"
    )

    assert _Identificadores(opciones) == ["ventas.oro.archivos"]


def TestUiExternalLocations(monkeypatch):
    """Scenario: External locations."""
    api = _Api(monkeypatch, descubrimiento=DescubrimientoReal())

    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="external_location")

    assert _Identificadores(opciones) == ["zona_externa"]


def TestUiServerlessInteractivoYAutomatizado(monkeypatch):
    """Scenario: Serverless compute interactivo y automatizado."""
    api = _Api(monkeypatch, descubrimiento=DescubrimientoReal())

    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="computo_serverless")

    assert [o["etiqueta"] for o in opciones] == [
        "Interactivo (id-int)", "Automatizado (id-aut)",
    ]
    assert _Identificadores(opciones) == ["id-int", "id-aut"]


# ===================================================================== #
# grant-management-ui: disponibilidad
# ===================================================================== #


def TestUiObjetoSinAutorizacion(monkeypatch):
    """Scenario: Objeto sin autorización para el privilegio elegido."""
    identidad = Identidad("equipo")
    app = _Componer(monkeypatch, identidad, acl=[])
    controlador = _Seleccionar(app, [WAREHOUSE], "CAN_USE")

    (disponibilidad,) = controlador.Disponibilidad(identidad)
    api = _Api(monkeypatch, identidad=identidad, cliente=ClientePermisos([]))
    previsualizacion = api.Previsualizar(SELECCION_WAREHOUSE).json()

    assert disponibilidad.estado.value == "no_disponible"
    assert disponibilidad.mensaje.privilegio_requerido == "CAN_USE"
    # Sin ítems ejecutables no hay previsualización confirmable.
    assert previsualizacion["id_previsualizacion"] is None
    assert previsualizacion["totales"]["ejecutables"] == 0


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
    api = _Api(monkeypatch, identidad=Identidad("ajeno"))

    previsualizacion = api.Previsualizar(SELECCION_WAREHOUSE).json()

    assert [f["estado"] for f in previsualizacion["filas"]] == [
        "privilegios_insuficientes"
    ]
    assert previsualizacion["id_previsualizacion"] is None
    # Que la pantalla no ofrezca confirmar lo cubre
    # `PantallaOtorgar.revision.test.tsx` («si todo queda bloqueado no ofrece
    # confirmar y lo explica»).


def TestUiDatosConAutoridadNoDeterminada(monkeypatch):
    """Scenario: Ítem del plano de datos con autoridad no determinada."""
    api = _Api(monkeypatch, identidad=Identidad())
    seleccion = _SeleccionApi("tabla_delta", ["ventas.oro.t1"], ["SELECT"])

    previsualizacion = api.Previsualizar(seleccion).json()

    filas = previsualizacion["filas"]
    assert [f["estado"] for f in filas] == ["ejecutable"]
    assert [f["indicacion"] for f in filas] == [NO_DETERMINADA]
    assert previsualizacion["id_previsualizacion"]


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
    api = _Api(monkeypatch)
    previa = api.Previsualizar(SELECCION_WAREHOUSE)
    identificador = previa.json()["id_previsualizacion"]

    reporte = api.Confirmar(identificador, SELECCION_WAREHOUSE)
    repetida = api.Confirmar(identificador, SELECCION_WAREHOUSE)
    incompleta = api.Previsualizar({**SELECCION_WAREHOUSE, "principales": []})

    assert [f["estado"] for f in reporte.json()["filas"]] == ["otorgado"]
    assert "Previsualiza de nuevo" in repetida.json()["mensaje"]
    textos = " ".join(r.text for r in (previa, reporte, repetida, incompleta))
    assert not any(t in textos for t in ("Traceback", "Exception", "HTTP"))
    # Títulos, rótulos de las acciones y mensajes de la pantalla en español
    # los cubren `PantallaOtorgar.seleccion.test.tsx` («presenta los pasos con
    # su título»), `textos/sinTextosLiterales.test.ts` y
    # `e2e/otorgar.spec.ts` («los mensajes de la pantalla están en español»).


def TestUiMensajeDePrivilegiosInsuficientes(monkeypatch):
    """Scenario: Mensaje de privilegios insuficientes."""
    api = _Api(monkeypatch, identidad=Identidad("ajeno"))

    (fila,) = api.Previsualizar(SELECCION_WAREHOUSE).json()["filas"]

    for fragmento in ("wh-1", "control", "CAN_USE", "CAN_MANAGE"):
        assert fragmento in fila["motivo"]


def TestUiMensajeDeBloqueoEnControl(monkeypatch):
    """Scenario: Mensaje de bloqueo en el plano de control."""
    api = _Api(monkeypatch, identidad=Identidad("ajeno"))

    (fila,) = api.Previsualizar(SELECCION_WAREHOUSE).json()["filas"]

    assert "ni directo ni heredado" in fila["motivo"]
    assert (
        "no es miembro del grupo de administradores del workspace" in fila["motivo"]
    )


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
    api = _Api(monkeypatch)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]

    reporte = api.Confirmar(identificador, SELECCION_WAREHOUSE)

    assert [f["estado"] for f in reporte.json()["filas"]] == ["otorgado"]
    assert len(api.extremos.cliente.escrituras) == 1
    repetida = api.Confirmar(identificador, SELECCION_WAREHOUSE)
    assert repetida.status_code == 409
    assert len(api.extremos.cliente.escrituras) == 1


@pytest.mark.parametrize(
    "clave, valor, estado",
    [
        ("principales", [{"tipo": "usuario", "identificador": "primero@example.com"}], 409),
        ("privilegios", ["CAN_MONITOR"], 409),
        ("objetos", [], 422),
    ],
)
def TestUiFormularioModificado(monkeypatch, clave, valor, estado):
    """Scenario: Formulario modificado tras previsualizar."""
    api = _Api(monkeypatch)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]

    respuesta = api.Confirmar(identificador, {**SELECCION_WAREHOUSE, clave: valor})

    assert respuesta.status_code == estado
    assert api.extremos.cliente.escrituras == []


def TestUiPrivilegiosModificadosEntreRevisionYEjecucion(monkeypatch):
    """Scenario: Privilegios modificados entre revisión y ejecución."""
    cliente = ClientePermisos([EntradaSdk("equipo")])
    api = _Api(monkeypatch, identidad=Identidad("equipo"), cliente=cliente)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]
    assert identificador
    cliente.lecturas = [[]]

    (fila,) = api.Confirmar(identificador, SELECCION_WAREHOUSE).json()["filas"]

    assert fila["estado"] == "privilegios_insuficientes"
    assert cliente.escrituras == []


def TestUiConfirmacionEnInteraccionPosterior(monkeypatch):
    """Scenario: Confirmación en una interacción posterior."""
    api = _Api(monkeypatch)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]
    almacen = _AlmacenPrevisualizaciones(api)
    guardado = repr(vars(almacen)).lower() + "".join(
        repr(vars(entrada.estado)).lower()
        for entradas in almacen._entradas.values()
        for entrada in entradas.values()
    )

    # La confirmación llega en una petición distinta de la previsualización.
    reporte = api.Confirmar(identificador, SELECCION_WAREHOUSE)

    assert reporte.status_code == 200
    assert len(api.extremos.cliente.escrituras) == 1
    assert not any(m in guardado for m in ("token", "bearer", "secret", "dapi"))


# ===================================================================== #
# grant-management-ui: privilegios durante el listado
# ===================================================================== #


def TestUiPrivilegiosDuranteElListado(monkeypatch):
    """Scenario: Privilegios del tipo elegido durante el listado."""

    class ListadoEnCurso(Descubrimiento):
        def __init__(self):
            self.listados = []

        def DescubrirCatalogos(self):
            self.listados.append("catalogos")
            raise TimeoutError("listado en curso")

    descubrimiento = ListadoEnCurso()
    api = _Api(monkeypatch, descubrimiento=descubrimiento)

    respuesta = _Listar(api, "ruta_privilegios", tipo_objeto="volumen")

    # Los privilegios son una operación propia que no espera ni dispara el
    # listado de contenedores u objetos.
    assert respuesta.status_code == 200
    assert respuesta.json()["tipo_objeto"] == "volumen"
    assert respuesta.json()["privilegios"] == list(
        ConsultoraMatrizPrivilegios().ListarOpcionesParaUi(TipoObjeto.VOLUMEN)
    )
    assert "READ VOLUME" in respuesta.json()["privilegios"]
    assert "USE CATALOG" not in respuesta.json()["privilegios"]
    assert descubrimiento.listados == []
    # El indicador «listando» y que los privilegios no esperen al listado en
    # la pantalla los cubren `PantallaOtorgar.seleccion.test.tsx` («los
    # privilegios del tipo elegido no esperan al listado de objetos e indica
    # que lista») y `SeleccionMultiple.test.tsx` («indica que está listando y
    # no se puede abrir»).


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
    _evento_item, evento = app.bitacora.eventos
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
    api = _Api(
        monkeypatch, identidad=Identidad(), descubrimiento=descubrimiento,
        canal_datos=CanalSqlDatos(sesion),
    )
    seleccion = _SeleccionApi("tabla_delta", TABLAS, ["SELECT"])
    identificador = api.Previsualizar(seleccion).json()["id_previsualizacion"]
    assert identificador
    return descubrimiento, sesion, api, identificador, seleccion


def _SinGrants(sesion):
    return not [s for s in sesion.sentencias if s.startswith("GRANT")]


def TestUiObjetoEliminadoAntesDeConfirmar(monkeypatch):
    """Scenario: Objeto eliminado antes de confirmar."""
    descubrimiento, sesion, api, identificador, seleccion = _TablasPrevisualizadas(
        monkeypatch
    )
    descubrimiento.tablas = ["t1"]

    respuesta = api.Confirmar(identificador, seleccion)

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "objeto_no_disponible"
    aviso = respuesta.json()["mensaje"]
    assert "ya no está disponible" in aviso and "ventas.oro.t2" in aviso
    # La previsualización quedó invalidada: ya no puede confirmarse.
    siguiente = api.Confirmar(identificador, seleccion)
    assert siguiente.json()["codigo"] == "previsualizacion_no_vigente"
    assert _SinGrants(sesion)


def TestUiContenedorEliminadoAntesDeConfirmar(monkeypatch):
    """Scenario: Contenedor eliminado antes de confirmar."""
    descubrimiento, sesion, api, identificador, seleccion = _TablasPrevisualizadas(
        monkeypatch
    )
    descubrimiento.ESQUEMAS["ventas"] = ("plata",)

    respuesta = api.Confirmar(identificador, seleccion)

    assert respuesta.json()["codigo"] == "objeto_no_disponible"
    aviso = respuesta.json()["mensaje"]
    assert all(tabla in aviso for tabla in TABLAS)
    siguiente = api.Confirmar(identificador, seleccion)
    assert siguiente.json()["codigo"] == "previsualizacion_no_vigente"
    assert _SinGrants(sesion)


def TestUiCambioDeSeleccionHechoPorElUsuario(monkeypatch):
    """Scenario: Cambio de selección hecho por el usuario."""
    _, sesion, api, identificador, seleccion = _TablasPrevisualizadas(monkeypatch)

    respuesta = api.Confirmar(
        identificador, {**seleccion, "objetos": seleccion["objetos"][:1]}
    )

    assert respuesta.json()["codigo"] == "previsualizacion_no_vigente"
    assert "ya no está disponible" not in respuesta.text
    assert _SinGrants(sesion)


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
