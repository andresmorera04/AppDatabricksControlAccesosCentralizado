"""S1: tiempo por ítem con las piezas reales (change `spikes-extension-capacidades`, tareas 2.1 y 2.2).

Capa integral (marker `free`) contra `andresFree`, design.md D4:

- **Plano de datos** (2.1): `CanalSqlDatos` sobre `SesionSqlRemota`, la sesión
  de producción que usa la Statement Execution API del SDK. Por cada ítem se
  miden por separado otorgar, verificar (`SHOW GRANTS`), revocar y verificar
  la revocación, sobre tablas desechables.
- **Plano de control** (2.1): `CanalControlComputo` sobre `ClientePermisosSdk`
  (Permissions API) con el SQL warehouse aprobado; la ACL original se
  restaura al terminar.
- **Clasificación previa** (2.2): la fase `PreFlight.Clasificar` real, que lee
  los privilegios de cada objeto distinto, con la cantidad de objetos de la
  configuración.

Se reportan mediana, percentil 95 y proyección a los ítems de la
configuración en `results/spikes-extension-capacidades/s1_tiempos.json`, con
el workspace donde se midió. Las sondas crean y eliminan sus propios objetos.
"""

import json
import shutil
import subprocess
import time

import httpx
import pytest

import fixtures_computo
from adaptador_auth_databricks import ProveedorIdentidadScimCli
from adaptador_sql_databricks import SesionSqlDatabricks
from control_accesos.autenticacion.servicio import ServicioIdentidadLlamante
from control_accesos.canales.reales.canal_control_computo import CanalControlComputo
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos
from control_accesos.canales.reales.cliente_permisos_sdk import ClientePermisosSdk
from control_accesos.canales.reales.sesion_sql_remota import SesionSqlRemota
from control_accesos.dominio.enumeraciones import EstadoItem, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.pipeline.pre_flight import PreFlight
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

from soporte_spike_extension import (
    CONFIGURACION,
    PERFIL_FREE,
    PerfilDelModulo,
    SpRestringidoDePerfil,
    WarehouseDePerfil,
    Estadisticos,
    Evidencia,
    EsquemaDesechable,
    Medir,
    NoEvaluada,
)

pytestmark = pytest.mark.free

PERFIL = PerfilDelModulo(globals())
ESTADO_APP_EN_EJECUCION = "RUNNING"
CANTIDAD_ITEMS = CONFIGURACION.Obtener("s1.cantidad_items_muestra")
CANTIDAD_OBJETOS_CLASIFICACION = CONFIGURACION.Obtener("s1.cantidad_objetos_clasificacion")
ITEMS_PROYECCION = CONFIGURACION.Obtener("s1.items_proyeccion")
PRIVILEGIO_DATOS = CONFIGURACION.Obtener("s1.privilegio_plano_datos")
NIVEL_CONTROL = CONFIGURACION.Obtener("s1.nivel_permiso_plano_control")
PREFIJO_TABLA = CONFIGURACION.Obtener("objetos_prueba.prefijo_tabla_tiempos")

EVIDENCIA = Evidencia("s1_tiempos.json", PERFIL)


@pytest.fixture(scope="module", autouse=True)
def EscribirEvidencia():
    yield
    EVIDENCIA.Escribir()


@pytest.fixture(scope="module")
def Cliente():
    if shutil.which("databricks") is None:
        pytest.skip("CLI de Databricks no disponible.")
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(profile=PERFIL)


@pytest.fixture(scope="module")
def IdWarehouse():
    return WarehouseDePerfil(PERFIL)


@pytest.fixture(scope="module")
def SqlCli(IdWarehouse):
    """Transporte CLI solo para preparar y limpiar fixtures (no se mide)."""
    return SesionSqlDatabricks(IdWarehouse, PERFIL)


@pytest.fixture(scope="module")
def CanalDatos(Cliente, IdWarehouse):
    """Canal SQL de producción sobre la sesión remota de producción."""
    return CanalSqlDatos(SesionSqlRemota(Cliente.statement_execution, IdWarehouse))


@pytest.fixture(scope="module")
def Tablas(SqlCli):
    """Tablas desechables, tantas como la mayor muestra de la configuración."""
    cantidad = max(CANTIDAD_ITEMS, CANTIDAD_OBJETOS_CLASIFICACION)
    with EsquemaDesechable(SqlCli, PERFIL, EVIDENCIA) as esquema:
        nombres = []
        for indice in range(cantidad):
            nombre = f"{esquema}.{PREFIJO_TABLA}{indice:03d}"
            SqlCli.EjecutarYLeer(f"CREATE TABLE {nombre} (ID INT)")
            nombres.append(nombre)
        yield nombres


def _Beneficiario(clave):
    return CONFIGURACION.Obtener(clave)[PERFIL]


def _Presente(grants, item):
    """El grant del ítem figura entre los vigentes leídos del canal."""
    return any(
        grant.privilegio.upper() == item.privilegio.upper()
        and grant.principal.identificador.lower() == item.principal.identificador.lower()
        for grant in grants
    )


def _MedirCiclo(canal, items):
    """Mide otorgar, verificar, revocar y verificar la revocación, ítem a ítem."""
    fases = {"otorgar": [], "verificar_otorgamiento": [], "revocar": [], "verificar_revocacion": []}
    incidencias = []
    for item in items:
        segundos, resultado = Medir(canal.Otorgar, item)
        fases["otorgar"].append(segundos)
        if resultado.estado is not EstadoItem.OTORGADO:
            incidencias.append({"fase": "otorgar", "estado": resultado.estado.value, "detalle": str(resultado)[:500]})
            continue
        segundos, grants = Medir(canal.ListarGrantsVigentes, item.objeto)
        fases["verificar_otorgamiento"].append(segundos)
        if not _Presente(grants, item):
            incidencias.append({"fase": "verificar_otorgamiento", "detalle": "el grant no figura tras otorgarlo"})
        segundos, resultado = Medir(canal.Revocar, item)
        fases["revocar"].append(segundos)
        if resultado.estado is not EstadoItem.REVOCADO:
            incidencias.append({"fase": "revocar", "estado": resultado.estado.value, "detalle": str(resultado)[:500]})
        segundos, grants = Medir(canal.ListarGrantsVigentes, item.objeto)
        fases["verificar_revocacion"].append(segundos)
        if _Presente(grants, item):
            incidencias.append({"fase": "verificar_revocacion", "detalle": "el grant sigue vigente tras revocarlo"})

    por_item_otorgar = [a + b for a, b in zip(fases["otorgar"], fases["verificar_otorgamiento"])]
    por_item_revocar = [a + b for a, b in zip(fases["revocar"], fases["verificar_revocacion"])]
    return {
        "fases": {nombre: Estadisticos(valores, ITEMS_PROYECCION) for nombre, valores in fases.items()},
        "por_item_otorgar_y_verificar": Estadisticos(por_item_otorgar, ITEMS_PROYECCION),
        "por_item_revocar_y_verificar": Estadisticos(por_item_revocar, ITEMS_PROYECCION),
        "incidencias": incidencias,
    }


class TestTiemposPorItem:
    def TestPlanoDeDatosConCanalSqlReal(self, CanalDatos, Tablas):
        beneficiario = Principal(_Beneficiario("beneficiario_prueba_por_perfil"), TipoPrincipal.GRUPO)
        items = [
            ItemGrant(beneficiario, PRIVILEGIO_DATOS, ObjetoSecurable(nombre, TipoObjeto.TABLA_DELTA))
            for nombre in Tablas[:CANTIDAD_ITEMS]
        ]

        resultado = _MedirCiclo(CanalDatos, items)
        EVIDENCIA.Registrar(
            "plano_datos",
            "canal_sql",
            {
                "piezas": "CanalSqlDatos + SesionSqlRemota (Statement Execution API, perfil del CLI)",
                "privilegio": PRIVILEGIO_DATOS,
                "tipo_objeto": TipoObjeto.TABLA_DELTA.value,
                **resultado,
            },
        )

        assert resultado["incidencias"] == []
        assert resultado["por_item_otorgar_y_verificar"]["muestras"] == CANTIDAD_ITEMS

    def TestPlanoDeControlConPermissionsApi(self, Cliente, IdWarehouse):
        canal = CanalControlComputo(ClientePermisosSdk(Cliente))
        beneficiario = Principal(_Beneficiario("beneficiario_plano_control_por_perfil"), TipoPrincipal.GRUPO)
        objeto = ObjetoSecurable(IdWarehouse, TipoObjeto.SQL_WAREHOUSE)
        items = [ItemGrant(beneficiario, NIVEL_CONTROL, objeto)] * CANTIDAD_ITEMS

        with fixtures_computo.ACLRestaurada(canal, canal.RecursoDeTipo(TipoObjeto.SQL_WAREHOUSE), IdWarehouse):
            resultado = _MedirCiclo(canal, items)
        EVIDENCIA.Registrar(
            "plano_control",
            "sql_warehouse",
            {
                "piezas": "CanalControlComputo + ClientePermisosSdk (Permissions API)",
                "nivel": NIVEL_CONTROL,
                "objeto": "SQL warehouse aprobado (ACL restaurada al terminar)",
                **resultado,
            },
        )

        assert resultado["incidencias"] == []


class TestClasificacionPrevia:
    def TestTiempoPorObjetoDistinto(self, CanalDatos, Cliente, Tablas):
        identidad = ServicioIdentidadLlamante(proveedor=ProveedorIdentidadScimCli(PERFIL)).ObtenerIdentidadLlamante()
        canal_control = CanalControlComputo(ClientePermisosSdk(Cliente))
        # Mismas políticas de autoridad que la App (config/app_properties.json,
        # solo lectura); sin ellas el pre-flight usa la coincidencia exacta de
        # la ruta CLI/lote y bloquea al propietario sin SELECT explícito.
        pre_flight = PreFlight(
            resolutor_privilegios=ResolutorPrivilegiosEfectivos(canal_datos=CanalDatos, canal_control=canal_control),
            politicas=CrearPoliticasAutoridad(ConfiguracionApp()),
        )
        beneficiario = Principal(_Beneficiario("beneficiario_prueba_por_perfil"), TipoPrincipal.GRUPO)
        objetos = Tablas[:CANTIDAD_OBJETOS_CLASIFICACION]
        items = [
            ItemGrant(beneficiario, PRIVILEGIO_DATOS, ObjetoSecurable(nombre, TipoObjeto.TABLA_DELTA))
            for nombre in objetos
        ]

        segundos, clasificacion = Medir(pre_flight.Clasificar, items, identidad)
        por_objeto = segundos / len(objetos)
        EVIDENCIA.Registrar(
            "clasificacion_previa",
            "pre_flight",
            {
                "piezas": "PreFlight.Clasificar + ResolutorPrivilegiosEfectivos + CanalSqlDatos + políticas de autoridad de la App",
                "objetos_distintos": len(objetos),
                "segundos_totales": round(segundos, 3),
                "segundos_por_objeto": round(por_objeto, 3),
                "proyeccion_s": round(por_objeto * ITEMS_PROYECCION, 1),
                "objetos_proyeccion": ITEMS_PROYECCION,
                "nota": "Proyección para el peor caso: tantos objetos distintos como ítems.",
                "ejecutables": len(clasificacion.items_ejecutables),
                "bloqueados": len(clasificacion.items_bloqueados),
                "motivos_bloqueo": sorted(
                    {
                        f"{resultado.estado.value}: {resultado.detalle}"
                        for resultado in clasificacion.items_bloqueados
                    }
                ),
            },
        )

        assert len(clasificacion.items_ejecutables) + len(clasificacion.items_bloqueados) == len(items)


def _TokenDelPerfil():
    """Token OAuth del usuario del perfil CLI, solo en memoria (nunca se registra)."""
    salida = subprocess.run(
        ["databricks", "auth", "token", "--profile", PERFIL, "-o", "json"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(salida.stdout)["access_token"]


class TestCorteDePeticion:
    """Tarea 2.5: corte real de una petición a la App de spike desplegada."""

    def TestDuracionesCrecientesHastaElCorte(self, Cliente):
        nombre_app = CONFIGURACION.Obtener("app_spike.nombre_app")
        try:
            app = Cliente.apps.get(nombre_app)
        except Exception as excepcion:  # noqa: BLE001 - la ausencia es un dato
            EVIDENCIA.Registrar("corte_peticion", "app_spike", NoEvaluada(f"La App de spike no existe: {excepcion}"))
            pytest.skip("La App de spike no está desplegada (tarea 2.4).")
        estado_app = app.app_status.state.value if app.app_status and app.app_status.state else None
        if estado_app != ESTADO_APP_EN_EJECUCION or not app.url:
            EVIDENCIA.Registrar("corte_peticion", "app_spike", NoEvaluada(f"La App de spike no está en ejecución: {estado_app}"))
            pytest.skip(f"La App de spike no está en ejecución: {estado_app}")

        token = _TokenDelPerfil()
        ruta = CONFIGURACION.Obtener("app_spike.ruta_sonda_retencion")
        holgura = CONFIGURACION.Obtener("s1.segundos_holgura_cliente_corte")
        intentos = []
        corte = None
        for duracion in CONFIGURACION.Obtener("s1.duraciones_sonda_corte_segundos"):
            inicio = time.monotonic()
            try:
                respuesta = httpx.get(
                    f"{app.url.rstrip('/')}{ruta}",
                    params={"segundos": duracion},
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=duracion + holgura,
                )
                intento = {
                    "segundos_pedidos": duracion,
                    "segundos_hasta_respuesta": round(time.monotonic() - inicio, 1),
                    "codigo_http": respuesta.status_code,
                    "cuerpo": respuesta.text[:300],
                }
                completa = respuesta.status_code == 200 and respuesta.json().get("estado") == "ok"
            except (httpx.HTTPError, ValueError) as excepcion:
                intento = {
                    "segundos_pedidos": duracion,
                    "segundos_hasta_respuesta": round(time.monotonic() - inicio, 1),
                    "error": f"{type(excepcion).__name__}: {str(excepcion)[:300]}",
                }
                completa = False
            intentos.append(intento)
            if not completa:
                corte = intento
                break

        maxima = CONFIGURACION.Obtener("s1.duraciones_sonda_corte_segundos")[-1]
        EVIDENCIA.Registrar(
            "corte_peticion",
            "app_spike",
            {
                "estado": "ok",
                "app": nombre_app,
                "intentos": intentos,
                "corte": corte,
                "conclusion": (
                    f"Corte observado al pedir {corte['segundos_pedidos']} s, "
                    f"tras {corte['segundos_hasta_respuesta']} s de espera"
                    if corte
                    else f"Sin corte hasta {maxima} segundos"
                ),
                "ultima_duracion_completa_s": next(
                    (i["segundos_pedidos"] for i in reversed(intentos) if i.get("codigo_http") == 200), None
                ),
            },
        )

        assert intentos, "No se llamó al endpoint."
