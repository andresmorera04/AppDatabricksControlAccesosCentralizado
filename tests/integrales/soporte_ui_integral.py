"""Soporte compartido de las integrales de la App (changes `ui-uso-real` y `fronted-mejorado-base`).

Change `fronted-mejorado-base`, tarea 10.2: las integrales recorren el **API**
de la App, ya no la pantalla de Streamlit. Hay dos formas de hacerlo, con la
misma interfaz (`Opciones`, `Previsualizar`, `Confirmar`, `Eventos`):

- `ApiDesplegada`: peticiones HTTPS a la App `securitymanager` desplegada en
  el workspace, con el token del perfil CLI (el proxy de Databricks Apps añade
  el encabezado on-behalf-of). La App ejecuta con la credencial del llamante y,
  en el plano de control, con su service principal en modo broker; los eventos
  se leen de la bitácora real.
- `ApiLocal`: el API construido en local sobre la composición de producción,
  con las credenciales del perfil (o las de un service principal restringido)
  y bitácoras en memoria. Se usa para el llamante sin autoridad, que no puede
  pasar por el proxy de la App.

Los casos (`Caso*`) los comparten los módulos `free` y `azure_approval`. No
conecta con ningún workspace al importarse.
"""

import json
import os
import subprocess
import uuid
from contextlib import contextmanager
from dataclasses import dataclass

import httpx
import pytest
from fastapi.testclient import TestClient

import control_accesos.ui.composicion as composicion
from control_accesos.api import CrearAplicacion
from control_accesos.autenticacion.servicio import ServicioIdentidadLlamante
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.ui.fabrica_contexto import FabricaContextoLlamante
from control_accesos.ui.fabrica_contexto_broker import FabricaContextoBroker
from control_accesos.ui.proveedor_identidad_app import ProveedorIdentidadDatabricksApp

import fixtures_computo
from adaptador_sql_databricks import (
    DescubrirWarehouseServerless,
    EjecutarComandoCli,
    SesionSqlDatabricks,
)

NOMBRE_APP = "securitymanager"
# El warehouse serverless puede arrancar en frío durante una petición.
SEGUNDOS_POR_PETICION = 300
NO_DETERMINADA = "no determinada; decide Unity Catalog"
PREFIJO_LOCATION_INTERNA = "__databricks"
NOMBRES_SERVERLESS = ("Default Interactive Compute", "Default Automated Compute")
RECURSO_WAREHOUSE = "sql/warehouses"
TOKEN_LOCAL = "token-integral-local"
ESTADOS_APP_OPERATIVA = ("RUNNING", "ACTIVE")


@dataclass(frozen=True)
class EntornoIntegral:
    """Datos de un workspace de pruebas aprobados por el humano.

    Attributes:
        perfil (str): perfil CLI autenticado.
        grupo (str): grupo beneficiario de los otorgamientos de prueba.
        app_id_restringido (str): Client Id del service principal sin
            autoridad (no es secreto).
        variable_secreto (str): variable de entorno con su secret.
    """

    perfil: str
    grupo: str
    app_id_restringido: str
    variable_secreto: str


ENTORNO_FREE = EntornoIntegral(
    perfil=fixtures_computo.PERFIL_FREE,
    grupo=fixtures_computo.NOMBRE_GRUPO_FREE,
    app_id_restringido=fixtures_computo.APP_ID_SP_EJECUTOR_RESTRINGIDO,
    variable_secreto=fixtures_computo.VARIABLE_SECRET_EJECUTOR,
)
ENTORNO_AZURE = EntornoIntegral(
    perfil=fixtures_computo.PERFIL_AZURE,
    grupo=fixtures_computo.NOMBRE_GRUPO_AZURE,
    app_id_restringido=fixtures_computo.APP_ID_SP_AISLAMIENTO_AZURE,
    variable_secreto=fixtures_computo.VARIABLE_SECRET_AISLAMIENTO_AZURE,
)


class Bitacora:
    """Bitácora en memoria (no escribe en las tablas del workspace)."""

    def __init__(self):
        self.eventos = []
        self.errores = []

    def Registrar(self, *args, **datos):
        if args:
            self.errores.append((str(args[0]), datos))
        else:
            self.eventos.append(datos)


# --------------------------------------------------------------------- #
# Credenciales y composición local.
# --------------------------------------------------------------------- #


def Cliente(entorno):
    """Cliente del workspace con la identidad del perfil."""
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(profile=entorno.perfil)


def ClienteRestringido(entorno):
    """Cliente del service principal sin autoridad, o salta sin su secret.

    Returns:
        tuple: cliente y secret (para comprobar que no se filtra).
    """
    secreto = os.environ.get(entorno.variable_secreto)
    if not secreto:
        pytest.skip(
            f"Sin la variable {entorno.variable_secreto} (secret del service "
            "principal restringido)."
        )
    from databricks.sdk import WorkspaceClient

    cliente = WorkspaceClient(
        host=fixtures_computo.HostDePerfil(entorno.perfil),
        client_id=entorno.app_id_restringido,
        client_secret=secreto,
        auth_type="oauth-m2m",
    )
    return cliente, secreto


def Componer(monkeypatch, entorno, cliente_llamante=None):
    """Conecta la composición de producción con las credenciales de la prueba.

    Las fábricas sustituidas aceptan los argumentos con nombre que la
    composición les pasa (incluido el acceso a los encabezados, tarea 5.1).
    """
    cliente_broker = Cliente(entorno)
    host = cliente_broker.config.host
    configuracion = ConfiguracionApp.Cargar()
    encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    variable_host = configuracion.ObtenerAtributo("variable_entorno_host_workspace")
    llamante = cliente_llamante or Cliente(entorno)
    # Como en la App desplegada: el host del workspace en el entorno resuelve el
    # catálogo de la bitácora (`catalogo_por_sufijo_host`, `control_dev` en Azure).
    monkeypatch.setenv(variable_host, host)
    bitacora = Bitacora()
    monkeypatch.setattr(
        composicion,
        "FabricaContextoLlamante",
        lambda configuracion, **_: FabricaContextoLlamante(
            acceso_encabezados=lambda: {encabezado: "credencial-del-perfil"},
            fabrica_cliente_workspace=lambda **_: llamante,
            configuracion=configuracion,
            entorno={variable_host: host},
        ),
    )
    monkeypatch.setattr(
        composicion,
        "FabricaContextoBroker",
        lambda configuracion, **_: FabricaContextoBroker(
            fabrica_cliente_sp=lambda: cliente_broker,
            configuracion=configuracion,
        ),
    )
    for nombre in ("BitacoraEventosRemota", "BitacoraErroresRemota"):
        monkeypatch.setattr(composicion, nombre, lambda **_: bitacora)
    return bitacora


# --------------------------------------------------------------------- #
# Clientes del API.
# --------------------------------------------------------------------- #


class _ApiBase:
    """Operaciones del API comunes a la App desplegada y al API local."""

    def __init__(self):
        configuracion = ConfiguracionApp.Cargar()
        self._rutas = configuracion.ObtenerAtributo("api")
        marca = configuracion.ObtenerAtributo("marca_peticion_interfaz")
        self._marca = {marca["encabezado"]: marca["valor"]}

    def Ruta(self, nombre):
        return f"{self._rutas['prefijo']}{self._rutas[nombre]}"

    def Obtener(self, ruta):
        """GET de una ruta cualquiera de la App (por ejemplo, la raíz)."""
        return self._cliente.get(ruta)

    def Opciones(self, nombre_ruta, **parametros):
        """Opciones de un listado; falla con el motivo si no responde 200."""
        respuesta = self._cliente.get(self.Ruta(nombre_ruta), params=parametros)
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()["opciones"]

    def Privilegios(self, tipo_objeto):
        respuesta = self._cliente.get(self.Ruta("ruta_privilegios"), params={"tipo_objeto": tipo_objeto})
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()["privilegios"]

    def Resolver(self, nombre_ruta, cuerpo):
        """Resultados de una operación de resolución de nombres (change `fronted-mejorado-seleccion`)."""
        respuesta = self._cliente.post(self.Ruta(nombre_ruta), json=cuerpo)
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()["resultados"]

    def Listado(self, nombre_ruta, **parametros):
        """Listado completo con su aviso de recorte (`opciones`, `truncado`)."""
        respuesta = self._cliente.get(self.Ruta(nombre_ruta), params=parametros)
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()

    def PrevisualizarRespuesta(self, seleccion):
        return self._cliente.post(self.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion})

    def Previsualizar(self, seleccion):
        """Previsualización correcta (200), con sus filas y su identificador."""
        respuesta = self.PrevisualizarRespuesta(seleccion)
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()

    def Confirmar(self, id_previsualizacion, seleccion):
        """Confirma con la protección de escritura de la interfaz."""
        return self._cliente.post(
            self.Ruta("ruta_confirmacion"),
            json={"id_previsualizacion": id_previsualizacion, "seleccion": seleccion},
            headers=self._marca,
        )

    def Revocar(self, items):
        """Clasifica y confirma la revocación de `items` (change `fronted-mejorado-revocar`).

        Returns:
            dict: respuesta de la confirmación, con una línea por ítem.
        """
        clasificacion = self._cliente.post(self.Ruta("ruta_clasificacion_revocacion"), json={"items": items})
        assert clasificacion.status_code == 200, clasificacion.text
        id_confirmacion = clasificacion.json()["id_confirmacion"]
        assert id_confirmacion, clasificacion.text
        respuesta = self._cliente.post(
            self.Ruta("ruta_confirmacion_revocacion"),
            json={"id_confirmacion": id_confirmacion, "items": items},
            headers=self._marca,
        )
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()


class ApiDesplegada(_ApiBase):
    """API de la App desplegada, con el token del perfil CLI."""

    def __init__(self, entorno):
        super().__init__()
        try:
            app = EjecutarComandoCli(["get", f"/api/2.0/apps/{NOMBRE_APP}"], entorno.perfil)
        except Exception as excepcion:  # noqa: BLE001 - App no desplegada
            pytest.skip(f"La App {NOMBRE_APP} no está desplegada en {entorno.perfil}: {excepcion}")
        estado = (app.get("app_status") or {}).get("state")
        if estado not in ESTADOS_APP_OPERATIVA or not app.get("url"):
            pytest.skip(f"La App {NOMBRE_APP} no está en ejecución en {entorno.perfil} ({estado}).")
        token = json.loads(
            subprocess.run(
                ["databricks", "auth", "token", "--profile", entorno.perfil],
                capture_output=True, text=True, check=True,
            ).stdout
        )["access_token"]
        self.url = app["url"]
        self._cliente = httpx.Client(
            base_url=self.url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=SEGUNDOS_POR_PETICION,
        )
        self._sesion = SesionSqlDatabricks(
            warehouse_id=DescubrirWarehouseServerless(entorno.perfil), perfil=entorno.perfil
        )
        self.usuario = Cliente(entorno).current_user.me().user_name
        self._catalogo = _CatalogoDelEntorno(entorno)
        (self._inicio,) = self._sesion.EjecutarYLeer("SELECT CAST(current_timestamp() AS STRING)")[0]

    def Eventos(self):
        """Eventos que el llamante provocó desde que se creó este cliente (bitácora real)."""
        filas = self._sesion.EjecutarYLeer(
            f"SELECT detalle, resultado FROM `{self._catalogo}`.control_acceso_app.bitacora_eventos "
            f"WHERE usuario = '{self.usuario}' AND marca_tiempo >= TIMESTAMP '{self._inicio}' "
            f"ORDER BY marca_tiempo"
        )
        return [{"detalle": fila[0] or "", "resultado": fila[1]} for fila in filas]


class ApiLocal(_ApiBase):
    """API construido en local sobre la composición de producción."""

    def __init__(self, monkeypatch, entorno, cliente_llamante=None):
        super().__init__()
        self._bitacora = Componer(monkeypatch, entorno, cliente_llamante)
        configuracion = ConfiguracionApp.Cargar()
        llamante = cliente_llamante or Cliente(entorno)
        variable_host = configuracion.ObtenerAtributo("variable_entorno_host_workspace")
        host = Cliente(entorno).config.host

        def FabricaIdentidad(acceso_encabezados):
            proveedor = ProveedorIdentidadDatabricksApp(
                acceso_encabezados=acceso_encabezados,
                fabrica_cliente=lambda **_: llamante,
                configuracion=configuracion,
                entorno={variable_host: host},
            )
            return ServicioIdentidadLlamante(proveedor)

        aplicacion = CrearAplicacion(configuracion, fabrica_servicio_identidad=FabricaIdentidad)
        encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
        self._cliente = TestClient(
            aplicacion, headers={encabezado: TOKEN_LOCAL}, raise_server_exceptions=False
        )

    def Eventos(self):
        """Eventos registrados en la bitácora en memoria."""
        return list(self._bitacora.eventos)


def _CatalogoDelEntorno(entorno):
    """Catálogo de las bitácoras según el host del perfil (como la App)."""
    host = Cliente(entorno).config.host
    variable = ConfiguracionApp.Cargar().ObtenerAtributo("variable_entorno_host_workspace")
    return ConfiguracionApp.Cargar(entorno={variable: host}).catalogo


def Seleccion(tipo_objeto, objetos, privilegios, principales, tipo_principal="grupo"):
    """Selección en el contrato del API."""
    return {
        "principales": [{"tipo": tipo_principal, "identificador": p} for p in principales],
        "objetos": [{"tipo": tipo_objeto, "identificador": o} for o in objetos],
        "privilegios": list(privilegios),
    }


def Estados(filas):
    return [fila["estado"] for fila in filas]


# --------------------------------------------------------------------- #
# Objetos efímeros.
# --------------------------------------------------------------------- #


@contextmanager
def ObjetosUcTemporales(entorno, con_volumen=False):
    """Catálogo efímero con dos tablas y, si se pide, un volumen; se elimina siempre.

    El volumen solo se crea para las pruebas que lo listan: Unity Catalog sigue
    contando los volúmenes borrados en la cuota del metastore hasta purgarlos,
    y crear uno por cada catálogo efímero la agotó en `andresFree` (límite de
    50) el 2026-12-01.

    Salta si el workspace no permite crear el catálogo.

    Args:
        entorno (EntornoIntegral): workspace de la prueba.
        con_volumen (bool): si True, crea también `volumen_it` en el esquema.
    """
    sesion = SesionSqlDatabricks(
        warehouse_id=DescubrirWarehouseServerless(entorno.perfil),
        perfil=entorno.perfil,
    )
    catalogo = f"uso_real_it_{uuid.uuid4().hex[:8]}"
    nombres = {
        "catalogo": catalogo,
        "esquema": "esq_it",
        "tabla": f"{catalogo}.esq_it.tabla_it",
        "otra_tabla": f"{catalogo}.esq_it.tabla_dos",
        "volumen": f"{catalogo}.esq_it.volumen_it",
    }
    try:
        sesion.sql(f"CREATE CATALOG `{catalogo}`")
    except Exception as excepcion:  # noqa: BLE001 - workspace sin permiso
        pytest.skip(f"No se pudo crear el catálogo de pruebas: {excepcion}")
    try:
        sesion.sql(f"CREATE SCHEMA `{catalogo}`.`esq_it`")
        sesion.sql(f"CREATE TABLE {nombres['tabla']} (id INT)")
        sesion.sql(f"CREATE TABLE {nombres['otra_tabla']} (id INT)")
        if con_volumen:
            sesion.sql(f"CREATE VOLUME {nombres['volumen']}")
        yield sesion, nombres
    finally:
        sesion.sql(f"DROP CATALOG IF EXISTS `{catalogo}` CASCADE")


@contextmanager
def TablasVistasTemporales(entorno, tablas_extra=0):
    """Catálogo efímero con una tabla, una vista y una vista materializada; se elimina siempre.

    Change `fronted-mejorado-seleccion` (tareas 8.1 y 8.2). No crea volúmenes
    (ver la cuota en `ObjetosUcTemporales`). La vista materializada es
    best-effort: si el warehouse no puede crearla, `nombres["vista_materializada"]`
    queda en None y su motivo en `nombres["motivo_sin_mv"]`.

    Args:
        entorno (EntornoIntegral): workspace de la prueba.
        tablas_extra (int): tablas adicionales `extra_000`… para superar topes de listado.

    Yields:
        tuple: sesión SQL y nombres calificados de lo creado.
    """
    sesion = SesionSqlDatabricks(
        warehouse_id=DescubrirWarehouseServerless(entorno.perfil),
        perfil=entorno.perfil,
    )
    catalogo = f"seleccion_it_{uuid.uuid4().hex[:8]}"
    esquema = f"{catalogo}.esq_it"
    nombres = {
        "catalogo": catalogo,
        "esquema": esquema,
        "tabla": f"{esquema}.tabla_it",
        "vista": f"{esquema}.vista_it",
        "vista_materializada": f"{esquema}.mv_it",
        "extras": [f"{esquema}.extra_{indice:03d}" for indice in range(tablas_extra)],
        "motivo_sin_mv": None,
    }
    try:
        sesion.sql(f"CREATE CATALOG `{catalogo}`")
    except Exception as excepcion:  # noqa: BLE001 - workspace sin permiso
        pytest.skip(f"No se pudo crear el catálogo de pruebas: {excepcion}")
    try:
        sesion.sql(f"CREATE SCHEMA `{catalogo}`.`esq_it`")
        sesion.sql(f"CREATE TABLE {nombres['tabla']} (id INT)")
        sesion.sql(f"CREATE VIEW {nombres['vista']} AS SELECT id FROM {nombres['tabla']}")
        for extra in nombres["extras"]:
            sesion.sql(f"CREATE TABLE {extra} (id INT)")
        try:
            sesion.sql(
                f"CREATE MATERIALIZED VIEW {nombres['vista_materializada']} AS SELECT id FROM {nombres['tabla']}"
            )
        except Exception as excepcion:  # noqa: BLE001 - best-effort por tipo
            nombres["vista_materializada"] = None
            nombres["motivo_sin_mv"] = f"{type(excepcion).__name__}: {excepcion}"
        yield sesion, nombres
    finally:
        sesion.sql(f"DROP CATALOG IF EXISTS `{catalogo}` CASCADE")


def CatalogoExiste(sesion, catalogo):
    """Indica si el catálogo sigue en el metastore (comprobación de residuos)."""
    return any(fila[0] == catalogo for fila in sesion.sql("SHOW CATALOGS"))


def TieneSelect(sesion, tabla, principal):
    return any(
        fila[0] == principal and fila[1] == "SELECT"
        for fila in sesion.sql(f"SHOW GRANTS ON TABLE {tabla}")
    )


def RevocarSelect(sesion, tabla, principal):
    sesion.sql(f"REVOKE SELECT ON TABLE {tabla} FROM `{principal}`")


def InstantaneaAcl(canal, recurso, identificador):
    """ACL directa como lista ordenada y comparable."""
    return sorted(
        (e.principal.identificador, e.nivel)
        for e in canal.transporte.LeerAcl(recurso, identificador)
    )


# --------------------------------------------------------------------- #
# Casos compartidos: observaciones de H5, ahora por el API.
# --------------------------------------------------------------------- #


def CasoDatosEnCascada(monkeypatch, entorno, objetos_uc):
    """Obs. 1, 2 y 4: cascada por contenedores, sin falso bloqueo y con el principal elegido."""
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    api = ApiDesplegada(entorno)
    assert nombres["catalogo"] in api.Opciones("ruta_catalogos", actualizar="true")
    assert nombres["esquema"] in api.Opciones("ruta_esquemas", catalogo=nombres["catalogo"], actualizar="true")
    tablas = api.Opciones(
        "ruta_objetos", tipo_objeto="tabla_delta", catalogo=nombres["catalogo"],
        esquema=nombres["esquema"], actualizar="true",
    )
    assert tabla in [opcion["identificador"] for opcion in tablas]
    assert not TieneSelect(sesion, tabla, entorno.grupo)
    seleccion = Seleccion("tabla_delta", [tabla], ["SELECT"], [entorno.grupo])

    try:
        previa = api.Previsualizar(seleccion)
        assert Estados(previa["filas"]) == ["ejecutable"]
        assert [f["indicacion"] for f in previa["filas"]] == [NO_DETERMINADA]
        assert [f["principal_identificador"] for f in previa["filas"]] == [entorno.grupo]

        respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

        assert respuesta.status_code == 200, respuesta.text
        assert Estados(respuesta.json()["filas"]) == ["otorgado"], respuesta.text
        assert TieneSelect(sesion, tabla, entorno.grupo)
        assert any("ejecución: credencial del llamante" in e["detalle"] for e in api.Eventos()), (
            "El grant de Unity Catalog usa la credencial del llamante y queda en la bitácora."
        )
    finally:
        RevocarSelect(sesion, tabla, entorno.grupo)
    assert not TieneSelect(sesion, tabla, entorno.grupo)


def CasoControlSinFalsoBloqueo(monkeypatch, entorno, tipo):
    """Obs. 3: la autoridad heredada de `admins` se reconoce (solo lectura)."""
    api = ApiDesplegada(entorno)
    opciones = api.Opciones("ruta_objetos", tipo_objeto=tipo, actualizar="true")
    assert opciones, f"No se descubrieron objetos de tipo {tipo}."
    identificadores = [opcion["identificador"] for opcion in opciones]
    privilegio = api.Privilegios(tipo)[0]

    previa = api.Previsualizar(Seleccion(tipo, identificadores, [privilegio], [entorno.grupo]))

    assert len(previa["filas"]) == len(identificadores)
    assert set(Estados(previa["filas"])) == {"ejecutable"}, [f["motivo"] for f in previa["filas"]]


def CasoVolumenes(monkeypatch, entorno, objetos_uc):
    """Obs. 5: volúmenes con la credencial del llamante."""
    _, nombres = objetos_uc
    api = ApiDesplegada(entorno)

    opciones = api.Opciones(
        "ruta_objetos", tipo_objeto="volumen", catalogo=nombres["catalogo"],
        esquema=nombres["esquema"], actualizar="true",
    )

    assert [opcion["identificador"] for opcion in opciones] == [nombres["volumen"]]


def CasoExternalLocations(monkeypatch, entorno):
    """Obs. 5: external locations con la credencial del llamante."""
    api = ApiDesplegada(entorno)

    opciones = [o["identificador"] for o in api.Opciones("ruta_objetos", tipo_objeto="external_location")]
    # `SHOW EXTERNAL LOCATIONS` no incluye las internas que administra
    # Databricks, que la API del SDK sí devuelve.
    esperadas = [
        location.name
        for location in Cliente(entorno).external_locations.list()
        if not location.name.startswith(PREFIJO_LOCATION_INTERNA)
    ]

    assert esperadas and sorted(opciones) == sorted(esperadas)


def CasoServerless(monkeypatch, entorno):
    """Obs. 6: el interactivo y el automatizado, con su nombre."""
    api = ApiDesplegada(entorno)

    etiquetas = [o["etiqueta"] for o in api.Opciones("ruta_objetos", tipo_objeto="computo_serverless")]

    for nombre in NOMBRES_SERVERLESS:
        assert any(etiqueta.startswith(nombre) for etiqueta in etiquetas), etiquetas


def CasoOtorgarSobreControl(monkeypatch, entorno, tipo, recurso, identificador, privilegio):
    """Obs. 7: previsualizar, confirmar en otra petición y verificar la ACL."""
    canal = fixtures_computo.CanalParaPerfil(entorno.perfil)
    antes = InstantaneaAcl(canal, recurso, identificador)
    assert entorno.grupo not in [principal for principal, _ in antes], (
        "El grupo de pruebas ya figura en la ACL: el caso no es representativo."
    )
    seleccion = Seleccion(tipo, [identificador], [privilegio], [entorno.grupo])

    with fixtures_computo.ACLRestaurada(canal, recurso, identificador):
        api = ApiDesplegada(entorno)
        previa = api.Previsualizar(seleccion)

        respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

        assert respuesta.status_code == 200, respuesta.text
        assert Estados(respuesta.json()["filas"]) == ["otorgado"], respuesta.text
        assert InstantaneaAcl(canal, recurso, identificador) == sorted(antes + [(entorno.grupo, privilegio)])
        detalles = [e["detalle"] for e in api.Eventos()]
        assert any("autoridad:" in d for d in detalles), detalles
        assert any("ejecución: identidad de la App" in d for d in detalles), detalles
        # Se retira por la App y no solo restaurando la ACL: así la bitácora no
        # conserva un otorgamiento de la App ya retirado, que haría ver como
        # «Otorgado por la App» el mismo privilegio asignado luego por fuera.
        retiro = api.Revocar([{
            "principal": {"tipo": "grupo", "identificador": entorno.grupo},
            "privilegio": privilegio,
            "objeto": {"tipo": tipo, "identificador": identificador},
        }])
        assert Estados(retiro["lineas"]) == ["revocado"], retiro

    assert InstantaneaAcl(canal, recurso, identificador) == antes, "La ACL quedó distinta."


def PrevisualizarWarehouse(monkeypatch, entorno, cliente_llamante=None):
    """Previsualiza `CAN_USE` sobre el warehouse sin confirmar.

    Con `cliente_llamante` usa el API local con esa identidad; sin él, la App
    desplegada.

    Returns:
        tuple: (api, previsualización).
    """
    warehouse = fixtures_computo.DescubrirWarehouseId(entorno.perfil)
    api = ApiLocal(monkeypatch, entorno, cliente_llamante) if cliente_llamante else ApiDesplegada(entorno)
    previa = api.Previsualizar(Seleccion("sql_warehouse", [warehouse], ["CAN_USE"], [entorno.grupo]))
    return api, previa


def CasoSinAutoridad(monkeypatch, entorno, objetos_uc):
    """Control bloqueado en la previsualización; datos sin efecto para quien no los ve.

    El catálogo efímero lo crea el administrador y el service principal
    restringido no tiene `USE CATALOG` sobre él: al confirmar, la comprobación
    de disponibilidad del API (con la credencial del llamante) no lo encuentra
    y rechaza con 409 sin ejecutar, antes de que Unity Catalog tenga que
    denegar nada. Comportamiento observado en Azure el 2026-12-01 (tarea 11.4).
    """
    restringido, secreto = ClienteRestringido(entorno)
    sesion, nombres = objetos_uc

    api, control = PrevisualizarWarehouse(monkeypatch, entorno, restringido)
    assert Estados(control["filas"]) == ["privilegios_insuficientes"]
    assert control["id_previsualizacion"] is None

    seleccion = Seleccion("tabla_delta", [nombres["tabla"]], ["SELECT"], [entorno.grupo])
    previa = api.Previsualizar(seleccion)
    respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

    assert Estados(previa["filas"]) == ["ejecutable"]
    assert nombres["catalogo"] not in [c.name for c in restringido.catalogs.list()], (
        "El caso exige que el llamante restringido no vea el catálogo efímero."
    )
    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["codigo"] == "objeto_no_disponible"
    assert api.Eventos() == [], "No se ejecutó ni se registró ningún otorgamiento."
    assert secreto not in respuesta.text
    assert not TieneSelect(sesion, nombres["tabla"], entorno.grupo)
