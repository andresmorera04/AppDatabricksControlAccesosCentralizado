"""Soporte de pruebas sin Streamlit: vertical real con dobles de borde.

Change `fronted-mejorado-base`, tarea 6.7. Solo se sustituyen los extremos que
hablan con el workspace (contextos OBO y broker, bitácoras y clientes SDK); la
composición, los servicios, el pipeline y los canales del plano de control son
los de producción. Lo usan las pruebas del API (`MontarApiReal`) y, hasta su
retiro en la tarea 10.4, las pruebas de pantalla de Streamlit.
"""

from types import SimpleNamespace

from fastapi.testclient import TestClient

import control_accesos.ui.composicion as composicion
from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.autenticacion.modelos import ContextoLlamante, Grupo, IdentidadLlamante
from control_accesos.canales.reales.canal_control_computo import CanalControlComputo
from control_accesos.canales.reales.cliente_permisos_sdk import ClientePermisosSdk
from control_accesos.canales.reales.descubrimiento_control import DescubridorControl
from control_accesos.canales.reales.descubrimiento_principales import (
    DescubridorPrincipales,
)
from control_accesos.canales.reales.descubrimiento_uc import DescubridorUc
from control_accesos.canales.simulados.canales_simulados import CanalDatosSimulado
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.ui.servicio_descubrimiento import ServicioDescubrimientoUi

USUARIO = "caller@example.com"


def Identidad(*grupos, usuario=USUARIO):
    return IdentidadLlamante(
        principal=Principal(usuario, TipoPrincipal.USUARIO),
        grupos=tuple(Grupo(identificador=g, nombre=g) for g in grupos),
    )


def EntradaSdk(grupo, nivel="CAN_MANAGE", heredado=True, usuario=None):
    permiso = SimpleNamespace(
        permission_level=SimpleNamespace(value=nivel),
        inherited=heredado,
        inherited_from_object=["/padre"] if heredado else None,
    )
    return SimpleNamespace(
        user_name=usuario,
        group_name=grupo,
        service_principal_name=None,
        all_permissions=[permiso],
    )


class ClientePermisos:
    """Cliente SDK mínimo con ACL programable y registro de escrituras.

    Attributes:
        lecturas (list): ACL a devolver en cada lectura; la última se repite.
        escrituras (list): cuerpos enviados por PUT.
    """

    def __init__(self, *lecturas):
        self.lecturas = list(lecturas) or [[EntradaSdk("admins")]]
        self.escrituras = []
        self.statement_execution = SimpleNamespace(
            execute_statement=lambda **k: None, get_statement=lambda *a: None
        )
        self.permissions = SimpleNamespace(get=self._Leer)
        self.api_client = SimpleNamespace(do=self._Escribir)

    def _Leer(self, recurso, identificador):
        acl = self.lecturas.pop(0) if len(self.lecturas) > 1 else self.lecturas[0]
        escritas = [
            EntradaSdk(
                e.get("group_name"),
                e["permission_level"],
                heredado=False,
                usuario=e.get("user_name"),
            )
            for cuerpo in self.escrituras[-1:]
            for e in cuerpo["access_control_list"]
        ]
        return SimpleNamespace(access_control_list=list(acl) + escritas)

    def _Escribir(self, metodo, ruta, body=None, headers=None):
        self.escrituras.append(body)


class Bitacora:
    def __init__(self):
        self.eventos = []

    def Registrar(self, *args, **kwargs):
        self.eventos.append(kwargs)


def PrepararExtremos(
    monkeypatch, identidad, cliente=None, canal_datos=None, descubrimiento=None
):
    """Sustituye los extremos de la composición sin ejecutarla.

    Returns:
        SimpleNamespace: cliente de permisos, canal de datos y bitácora.
    """
    cliente = cliente or ClientePermisos()
    canal_datos = canal_datos or CanalDatosSimulado()
    eventos = Bitacora()
    llamante = SimpleNamespace(
        canal_datos=canal_datos,
        cliente_workspace=cliente,
        warehouse_id="wh-sql",
        identidad=identidad,
        sesion_sql=getattr(canal_datos, "sesion_sql", None),
    )
    broker = SimpleNamespace(
        canal_control=CanalControlComputo(ClientePermisosSdk(cliente)),
        cliente_sp=cliente,
        descubridor_principales=SimpleNamespace(),
        limite_opciones=100,
    )
    for nombre, contexto in (
        ("FabricaContextoLlamante", llamante),
        ("FabricaContextoBroker", broker),
    ):
        monkeypatch.setattr(
            composicion,
            nombre,
            lambda contexto=contexto, **k: SimpleNamespace(
                CrearContexto=lambda: contexto
            ),
        )
    monkeypatch.setattr(composicion, "BitacoraEventosRemota", lambda **k: eventos)
    monkeypatch.setattr(composicion, "BitacoraErroresRemota", lambda **k: Bitacora())
    for nombre in ("DescubridorUc", "DescubridorControl"):
        monkeypatch.setattr(composicion, nombre, lambda **k: SimpleNamespace())
    monkeypatch.setattr(
        composicion,
        "ServicioDescubrimientoUi",
        lambda **k: descubrimiento or SimpleNamespace(),
    )
    return SimpleNamespace(
        cliente=cliente, canal_datos=canal_datos, bitacora=eventos
    )


def ComponerVertical(monkeypatch, identidad, cliente=None, **extremos):
    """Ejecuta `CrearVerticalUi` con los extremos sustituidos.

    Returns:
        SimpleNamespace: los extremos y la vertical compuesta.
    """
    app = PrepararExtremos(monkeypatch, identidad, cliente=cliente, **extremos)
    app.vertical = composicion.CrearVerticalUi(ConfiguracionApp.Cargar())
    return app


class Descubrimiento:
    """Doble del servicio de descubrimiento para las pruebas de pantalla."""

    USUARIOS = ("primero@example.com", "segundo@example.com")
    GRUPOS = ("equipo",)
    ESQUEMAS = {"ventas": ("oro", "plata"), "finanzas": ("bronce",), "vacio": ()}

    def DescubrirUsuarios(self):
        return tuple(Principal(n, TipoPrincipal.USUARIO) for n in self.USUARIOS)

    def DescubrirGrupos(self):
        return tuple(Principal(n, TipoPrincipal.GRUPO) for n in self.GRUPOS)

    def DescubrirServicePrincipals(self):
        return ()

    def DescubrirCatalogos(self):
        return tuple(
            ObjetoSecurable(n, TipoObjeto.CATALOGO) for n in self.ESQUEMAS
        )

    def DescubrirEsquemas(self, catalogo):
        return tuple(
            ObjetoSecurable(f"{catalogo}.{n}", TipoObjeto.ESQUEMA)
            for n in self.ESQUEMAS[catalogo]
        )

    def DescubrirTablas(self, catalogo, esquema):
        return tuple(
            ObjetoSecurable(f"{catalogo}.{esquema}.{n}", TipoObjeto.TABLA_DELTA)
            for n in ("t1", "t2")
        )

    def DescubrirWarehouses(self):
        return (ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE),)

    def DescubrirClusters(self):
        return ()

    def DescubrirServerless(self):
        return ()

    def DescubrirApps(self):
        return ()

    def DescubrirUsoTokens(self):
        return ()


class SesionSqlFalsa:
    """Sesión SQL del llamante: acepta o rechaza GRANT como Unity Catalog.

    Attributes:
        rechazos (dict[str, Exception]): identificador de objeto -> error que
            produce cualquier GRANT sobre él.
        sentencias (list[str]): sentencias recibidas.
    """

    def __init__(self, rechazos=None):
        self.rechazos = dict(rechazos or {})
        self.sentencias = []
        self._grants = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        partes = sentencia.replace("`", "").split()
        if partes[0] == "SHOW":
            return list(self._grants)
        for objeto, error in self.rechazos.items():
            if objeto in partes:
                raise error
        # GRANT <privilegio> ON TABLE <objeto> TO <principal>
        self._grants.append([partes[-1], partes[1], partes[3], partes[4]])
        return []


def _Listado(*registros):
    return SimpleNamespace(list=lambda **_: list(registros))


class SesionListados:
    """Sesión SQL del llamante para los listados `SHOW`."""

    def sql(self, sentencia):
        if sentencia.startswith("SHOW VOLUMES"):
            return [["oro", "archivos"]]
        return [["zona_externa", "s3://zona", ""]]


def DescubrimientoReal(destino="destino@example.com"):
    """Servicio real sobre clientes SDK falsos."""
    r = SimpleNamespace
    principales = DescubridorPrincipales(
        cliente=r(
            users=_Listado(r(user_name=destino, display_name="Destino")),
            groups=_Listado(),
            service_principals=_Listado(),
        )
    )
    uc = DescubridorUc(
        cliente=r(
            catalogs=_Listado(r(name="ventas")),
            schemas=_Listado(r(name="oro")),
            tables=_Listado(r(name="t1", table_type="MANAGED", data_source_format="DELTA")),
            registered_models=_Listado(),
            connections=_Listado(),
        ),
        sesion_sql=SesionListados(),
    )
    serverless = _Listado(r(serverless_compute_id="id-int", name="Interactivo"))
    serverless.list_compute_policies = lambda: [
        r(compute_policy_id="id-aut", display_name="Automatizado")
    ]
    control = DescubridorControl(
        cliente_sp=r(clusters=_Listado(), serverless_compute_service=serverless),
        cliente_obo=r(warehouses=_Listado(), apps=_Listado(r(name="mi-app"))),
        identificador_logico_token="workspace",
    )
    return ServicioDescubrimientoUi(principales, uc, control)


TOKEN_PRUEBA = "token-de-prueba-0123456789"


class ApiReal(SimpleNamespace):
    """App de pruebas sobre la vertical real, con ayudas de petición."""

    def Ruta(self, nombre):
        rutas = self.configuracion.ObtenerAtributo("api")
        return f"{rutas['prefijo']}{rutas[nombre]}"

    def Encabezados(self, escritura=False):
        encabezados = {self.configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): TOKEN_PRUEBA}
        if escritura:
            marca = self.configuracion.ObtenerAtributo("marca_peticion_interfaz")
            encabezados.update({marca["encabezado"]: marca["valor"], "Content-Type": "application/json"})
        return encabezados

    def Previsualizar(self, seleccion):
        return self.cliente.post(
            self.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=self.Encabezados()
        )

    def Confirmar(self, id_previsualizacion, seleccion):
        return self.cliente.post(
            self.Ruta("ruta_confirmacion"),
            json={"id_previsualizacion": id_previsualizacion, "seleccion": seleccion},
            headers=self.Encabezados(escritura=True),
        )


def MontarApiReal(monkeypatch, identidad, **extremos):
    """App con la vertical real por petición y los extremos sustituidos.

    La identidad simulada del API corresponde a la misma identidad que usa la
    vertical, de modo que previsualización, almacén y ejecución coinciden.

    Returns:
        ApiReal: cliente, configuración y extremos (cliente de permisos,
            canal de datos y bitácora).
    """
    extremos_preparados = PrepararExtremos(monkeypatch, identidad, **extremos)
    configuracion = ConfiguracionApp.Cargar()
    contexto = ContextoLlamante(
        tipo=identidad.principal.tipo,
        identificador=identidad.principal.identificador,
        grupos=identidad.grupos,
    )
    aplicacion = CrearAplicacion(
        configuracion,
        fabrica_servicio_identidad=FabricaIdentidadSimulada(
            contextos={TOKEN_PRUEBA: contexto}, configuracion=configuracion
        ),
    )
    return ApiReal(
        cliente=TestClient(aplicacion, raise_server_exceptions=False),
        configuracion=configuracion,
        extremos=extremos_preparados,
    )
