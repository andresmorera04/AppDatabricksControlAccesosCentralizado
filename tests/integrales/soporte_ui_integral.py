"""Soporte compartido de las integrales de la App (change `ui-uso-real`).

Ejecuta `app.py` con la composición de producción contra un workspace real. Solo
cambian el origen de las credenciales y las bitácoras:

- el llamante (OBO) y el modo broker usan el cliente del perfil CLI del
  entorno, es decir, el usuario administrador. El service principal propio de la
  App y sus scopes solo se verifican en la App desplegada;
- las bitácoras son en memoria, para no dejar eventos en las tablas reales.

Los casos (`Caso*`) los comparten los módulos `free` y `azure_approval`. No
conecta con ningún workspace al importarse.
"""

import os
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import control_accesos.ui.composicion as composicion
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.ui.fabrica_contexto import FabricaContextoLlamante
from control_accesos.ui.fabrica_contexto_broker import FabricaContextoBroker

import fixtures_computo
from adaptador_sql_databricks import (
    DescubrirWarehouseServerless,
    SesionSqlDatabricks,
)

RUTA_APP = Path(__file__).resolve().parents[2] / "app.py"
# El warehouse serverless puede arrancar en frío durante una interacción.
SEGUNDOS_POR_INTERACCION = 300
NO_DETERMINADA = "no determinada; decide Unity Catalog"
PREFIJO_LOCATION_INTERNA = "__databricks"
NOMBRES_SERVERLESS = ("Default Interactive Compute", "Default Automated Compute")
RECURSO_WAREHOUSE = "sql/warehouses"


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
# Credenciales y composición.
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
    """Conecta la composición de producción con las credenciales de la prueba."""
    cliente_broker = Cliente(entorno)
    host = cliente_broker.config.host
    configuracion = ConfiguracionApp.Cargar()
    encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    variable_host = configuracion.ObtenerAtributo("variable_entorno_host_workspace")
    llamante = cliente_llamante or Cliente(entorno)
    bitacora = Bitacora()
    monkeypatch.setattr(
        composicion,
        "FabricaContextoLlamante",
        lambda configuracion: FabricaContextoLlamante(
            acceso_encabezados=lambda: {encabezado: "credencial-del-perfil"},
            fabrica_cliente_workspace=lambda **_: llamante,
            configuracion=configuracion,
            entorno={variable_host: host},
        ),
    )
    monkeypatch.setattr(
        composicion,
        "FabricaContextoBroker",
        lambda configuracion: FabricaContextoBroker(
            fabrica_cliente_sp=lambda: cliente_broker,
            configuracion=configuracion,
        ),
    )
    for nombre in ("BitacoraEventosRemota", "BitacoraErroresRemota"):
        monkeypatch.setattr(composicion, nombre, lambda **_: bitacora)
    return bitacora


# --------------------------------------------------------------------- #
# Pantalla.
# --------------------------------------------------------------------- #


def Abrir(monkeypatch, entorno, cliente_llamante=None):
    """Arranca `app.py`; devuelve la pantalla y la bitácora."""
    bitacora = Componer(monkeypatch, entorno, cliente_llamante)
    pantalla = AppTest.from_file(
        str(RUTA_APP), default_timeout=SEGUNDOS_POR_INTERACCION
    )
    pantalla.run()
    SinFallos(pantalla)
    return pantalla, bitacora


def SinFallos(pantalla):
    assert not pantalla.exception, [e.value for e in pantalla.exception]
    assert not pantalla.error, [e.value for e in pantalla.error]


def Elegir(pantalla, tipo, clave, valor):
    getattr(pantalla, tipo)(key=clave).set_value(valor).run()
    SinFallos(pantalla)


def ElegirGrupo(pantalla, entorno):
    Elegir(pantalla, "selectbox", "tipo_principal", "grupo")
    Elegir(pantalla, "multiselect", "principales::grupo", [entorno.grupo])


def Identificador(etiqueta):
    """Identificador de una opción mostrada como «nombre (identificador)»."""
    if etiqueta.endswith(")") and " (" in etiqueta:
        return etiqueta.rsplit(" (", 1)[1][:-1]
    return etiqueta


def ElegirEnEsquema(pantalla, nombres, tipo):
    Elegir(pantalla, "selectbox", "tipo_objeto", tipo)
    Elegir(pantalla, "selectbox", "catalogo", nombres["catalogo"])
    Elegir(
        pantalla, "selectbox", f"esquema::{nombres['catalogo']}",
        nombres["esquema"],
    )
    return f"objetos::{tipo}::{nombres['catalogo']}::{nombres['esquema']}"


def Previsualizar(pantalla, clave_objetos, objetos, tipo, privilegio):
    Elegir(pantalla, "multiselect", clave_objetos, objetos)
    Elegir(pantalla, "multiselect", f"privilegios::{tipo}", [privilegio])
    pantalla.button(key="previsualizar").click().run()
    SinFallos(pantalla)
    return pantalla.dataframe[0].value


def Confirmar(pantalla):
    pantalla.button(key="confirmar").click().run()
    SinFallos(pantalla)
    assert not pantalla.warning, [e.value for e in pantalla.warning]
    return pantalla.dataframe[-1].value


# --------------------------------------------------------------------- #
# Objetos efímeros.
# --------------------------------------------------------------------- #


@contextmanager
def ObjetosUcTemporales(entorno):
    """Catálogo efímero con dos tablas y un volumen; se elimina siempre.

    Salta si el workspace no permite crear el catálogo.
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
        sesion.sql(f"CREATE VOLUME {nombres['volumen']}")
        yield sesion, nombres
    finally:
        sesion.sql(f"DROP CATALOG IF EXISTS `{catalogo}` CASCADE")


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
# Casos compartidos: observaciones de H5.
# --------------------------------------------------------------------- #


def CasoDatosEnCascada(monkeypatch, entorno, objetos_uc):
    """Obs. 1, 2 y 4: sin texto libre, sin falso bloqueo y con el principal elegido."""
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    pantalla, bitacora = Abrir(monkeypatch, entorno)
    ElegirGrupo(pantalla, entorno)
    clave = ElegirEnEsquema(pantalla, nombres, "tabla_delta")
    assert len(pantalla.text_input) == 0
    assert tabla in pantalla.multiselect(key=clave).options
    assert not TieneSelect(sesion, tabla, entorno.grupo)

    try:
        previa = Previsualizar(pantalla, clave, [tabla], "tabla_delta", "SELECT")
        assert list(previa["estado"]) == ["ejecutable"]
        assert list(previa["indicacion"]) == [NO_DETERMINADA]
        assert list(previa["principal_identificador"]) == [entorno.grupo]

        reporte = Confirmar(pantalla)

        assert list(reporte["estado"]) == ["otorgado"], list(reporte["detalle"])
        assert TieneSelect(sesion, tabla, entorno.grupo)
        assert "ejecución: credencial del llamante" in (
            bitacora.eventos[0]["detalle"]
        ), "El grant de Unity Catalog usa la credencial del llamante."
    finally:
        RevocarSelect(sesion, tabla, entorno.grupo)
    assert not TieneSelect(sesion, tabla, entorno.grupo)


def CasoControlSinFalsoBloqueo(monkeypatch, entorno, tipo):
    """Obs. 3: la autoridad heredada de `admins` se reconoce (solo lectura)."""
    pantalla, _ = Abrir(monkeypatch, entorno)
    ElegirGrupo(pantalla, entorno)
    Elegir(pantalla, "selectbox", "tipo_objeto", tipo)
    clave = f"objetos::{tipo}::None::None"
    etiquetas = pantalla.multiselect(key=clave).options
    assert etiquetas, f"No se descubrieron objetos de tipo {tipo}."
    identificadores = [Identificador(etiqueta) for etiqueta in etiquetas]
    Elegir(pantalla, "multiselect", clave, identificadores)
    privilegio = pantalla.multiselect(key=f"privilegios::{tipo}").options[0]

    previa = Previsualizar(pantalla, clave, identificadores, tipo, privilegio)

    assert len(previa) == len(identificadores)
    assert set(previa["estado"]) == {"ejecutable"}, list(previa["motivo"])


def CasoVolumenes(monkeypatch, entorno, objetos_uc):
    """Obs. 5: volúmenes con la credencial del llamante."""
    _, nombres = objetos_uc
    pantalla, _ = Abrir(monkeypatch, entorno)

    clave = ElegirEnEsquema(pantalla, nombres, "volumen")

    assert pantalla.multiselect(key=clave).options == [nombres["volumen"]]


def CasoExternalLocations(monkeypatch, entorno):
    """Obs. 5: external locations con la credencial del llamante."""
    pantalla, _ = Abrir(monkeypatch, entorno)
    Elegir(pantalla, "selectbox", "tipo_objeto", "external_location")

    opciones = pantalla.multiselect(
        key="objetos::external_location::None::None"
    ).options
    # `SHOW EXTERNAL LOCATIONS` no incluye las internas que administra
    # Databricks, que la API del SDK sí devuelve.
    esperadas = [
        location.name
        for location in Cliente(entorno).external_locations.list()
        if not location.name.startswith(PREFIJO_LOCATION_INTERNA)
    ]

    assert esperadas and sorted(opciones) == sorted(esperadas)


def CasoServerless(monkeypatch, entorno):
    """Obs. 6: el interactivo y el automatizado."""
    pantalla, _ = Abrir(monkeypatch, entorno)
    Elegir(pantalla, "selectbox", "tipo_objeto", "computo_serverless")

    opciones = pantalla.multiselect(
        key="objetos::computo_serverless::None::None"
    ).options

    for nombre in NOMBRES_SERVERLESS:
        assert any(opcion.startswith(nombre) for opcion in opciones), opciones


def CasoOtorgarSobreControl(
    monkeypatch, entorno, tipo, recurso, identificador, privilegio
):
    """Obs. 7: previsualizar, confirmar en otra interacción y verificar la ACL."""
    canal = fixtures_computo.CanalParaPerfil(entorno.perfil)
    antes = InstantaneaAcl(canal, recurso, identificador)
    assert entorno.grupo not in [principal for principal, _ in antes], (
        "El grupo de pruebas ya figura en la ACL: el caso no es representativo."
    )

    with fixtures_computo.ACLRestaurada(canal, recurso, identificador):
        pantalla, bitacora = Abrir(monkeypatch, entorno)
        ElegirGrupo(pantalla, entorno)
        Elegir(pantalla, "selectbox", "tipo_objeto", tipo)
        Previsualizar(
            pantalla, f"objetos::{tipo}::None::None", [identificador],
            tipo, privilegio,
        )

        reporte = Confirmar(pantalla)

        assert list(reporte["estado"]) == ["otorgado"], list(reporte["motivo"])
        assert InstantaneaAcl(canal, recurso, identificador) == sorted(
            antes + [(entorno.grupo, privilegio)]
        )
        detalle = bitacora.eventos[0]["detalle"]
        assert "autoridad:" in detalle
        assert "ejecución: identidad de la App" in detalle

    assert InstantaneaAcl(canal, recurso, identificador) == antes, (
        "La ACL quedó distinta."
    )


def PrevisualizarWarehouse(monkeypatch, entorno, cliente_llamante=None):
    """Previsualiza `CAN_USE` sobre el warehouse sin confirmar."""
    warehouse = fixtures_computo.DescubrirWarehouseId(entorno.perfil)
    pantalla, _ = Abrir(monkeypatch, entorno, cliente_llamante)
    ElegirGrupo(pantalla, entorno)
    Elegir(pantalla, "selectbox", "tipo_objeto", "sql_warehouse")
    filas = Previsualizar(
        pantalla, "objetos::sql_warehouse::None::None", [warehouse],
        "sql_warehouse", "CAN_USE",
    )
    return pantalla, filas


def CasoSinAutoridad(monkeypatch, entorno, objetos_uc):
    """Control bloqueado en la previsualización; datos rechazados por UC."""
    restringido, secreto = ClienteRestringido(entorno)
    sesion, nombres = objetos_uc

    pantalla, control = PrevisualizarWarehouse(monkeypatch, entorno, restringido)
    assert list(control["estado"]) == ["privilegios_insuficientes"]
    assert pantalla.button(key="confirmar").disabled

    vertical = composicion.CrearVerticalUi(ConfiguracionApp.Cargar())
    controlador = vertical.controlador
    controlador.SeleccionarObjetos(
        [ObjetoSecurable(nombres["tabla"], TipoObjeto.TABLA_DELTA)]
    )
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales(
        [Principal(entorno.grupo, TipoPrincipal.GRUPO)]
    )
    (previa,) = controlador.Previsualizar(vertical.identidad)
    (fila,) = controlador.ConfirmarYEejecutar(vertical.identidad)

    assert previa.estado == "ejecutable"
    assert fila.estado == "privilegios_insuficientes", fila.detalle
    assert "PERMISSION_DENIED" in fila.detalle
    assert secreto not in fila.detalle
    assert not TieneSelect(sesion, nombres["tabla"], entorno.grupo)
