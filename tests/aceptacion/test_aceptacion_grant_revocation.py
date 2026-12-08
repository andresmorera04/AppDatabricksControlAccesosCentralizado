"""Pruebas de aceptación de la spec `grant-revocation` (change `fronted-mejorado-revocar`, tarea 8.1).

Trazabilidad 1:1 con los escenarios de
`openspec/changes/fronted-mejorado-revocar/specs/grant-revocation/spec.md`, en
el orden de la spec y agrupados por requirement.

Se ejercita la lógica real de producción sin red, sin Databricks y sin Azure:

- `PipelineRevocacion` y `PreFlightRevocacion` reales (clasificación, ejecución
  por el canal del plano, verificación posterior, resultados por ítem,
  totales, límites y registro en bitácora) con las políticas de autoridad de
  la App (`PoliticaDecisionDelegada` en datos y `PoliticaAdministracion` en
  control) sobre los canales simulados de `canales_simulados.py`, con
  privilegios vigentes en memoria (`tests/unitarias/_soporte_revocacion.py`).
- Las rutas reales de clasificar y confirmar la revocación de FastAPI
  (`rutas_revocacion.py`) con el almacén de confirmaciones compartido con el
  otorgamiento, montadas con `MontarApi` (`tests/funcionales/_soporte_api.py`)
  y `TestClient`, con identidades simuladas por token.
- El criterio de escritura real de la composición (`_CriterioDeEscritura` con
  `TransportePermisosMixto`) y el origen real del privilegio (`OrigenDeItem`)
  sobre un índice de bitácora falso.
- La bitácora se observa con un registrador espía con la firma de los
  escritores de eventos.

Los escenarios que en el workspace decide Unity Catalog (propietario,
administrador del metastore, administrador del workspace sin autoridad en
datos) se demuestran sobre el contrato del canal de datos simulado: la App no
decide y ejecuta con la credencial del llamante; la aceptación o el rechazo
real solo se verifica en la integración contra Databricks.
"""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
for _carpeta in ("unitarias", "funcionales"):
    if str(RAIZ / "tests" / _carpeta) not in sys.path:
        sys.path.insert(0, str(RAIZ / "tests" / _carpeta))

from _soporte_api import TOKEN_ANA, TOKEN_BETO, MontarApi  # noqa: E402
from _soporte_revocacion import (  # noqa: E402
    ANA,
    DESARROLLADOR,
    ESQUEMA,
    LUIS,
    OPERADORES,
    TABLA,
    WAREHOUSE,
    CanalDatos,
    Canales,
    CrearPreFlight,
    Identidad,
    Item,
    RegistradorEventos,
)

from control_accesos.api.almacen_previsualizaciones import AlmacenPrevisualizaciones  # noqa: E402
from control_accesos.canales.errores import ErrorCanal  # noqa: E402
from control_accesos.canales.reales.transporte_permisos_mixto import TransportePermisosMixto  # noqa: E402
from control_accesos.canales.simulados.canales_simulados import EscenarioSimulacion  # noqa: E402
from control_accesos.dominio.enumeraciones import EstadoItem, TipoObjeto, TipoPrincipal  # noqa: E402
from control_accesos.dominio.modelos import ObjetoSecurable, Principal  # noqa: E402
from control_accesos.inventario.indice_bitacora import OrigenDeItem  # noqa: E402
from control_accesos.inventario.modelos import OrigenEntrada  # noqa: E402
from control_accesos.pipeline.pipeline_revocacion import (  # noqa: E402
    ACCION_PROCESAR_LOTE_REVOCACION,
    ErrorLoteRevocacion,
    PipelineRevocacion,
)
from control_accesos.pipeline.pre_flight_revocacion import MotivoBloqueoRevocacion  # noqa: E402
from control_accesos.resolucion.politicas import BaseAutoridad  # noqa: E402
from control_accesos.ui.composicion import IDENTIDAD_EJECUCION_BROKER, _CriterioDeEscritura  # noqa: E402

ADMIN = Identidad(grupos=["admins"])
BETO = Principal("beto@empresa.com", TipoPrincipal.USUARIO)
COMPUTO = ObjetoSecurable("cluster-1", TipoObjeto.COMPUTO_CLASICO)
TOKENS = ObjetoSecurable("tokens", TipoObjeto.USO_TOKEN)
APP_DATABRICKS = ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP)
WH_AJENO = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)


# ----------------------------------------------------------------------
# Construcción del pipeline y del API
# ----------------------------------------------------------------------


def _CriterioProduccion():
    """Criterio real de la composición: apps con OBO, resto con la App."""
    return _CriterioDeEscritura(TransportePermisosMixto(object(), object()))


def _Pipeline(datos, control, bitacora=None, limite=10, **opciones):
    """Pipeline de revocación en modo broker, como lo compone la App."""
    opciones.setdefault("identidad_ejecucion", IDENTIDAD_EJECUCION_BROKER)
    opciones.setdefault("usa_credencial_llamante", _CriterioProduccion())
    return PipelineRevocacion(
        canal_datos=datos,
        canal_control=control,
        pre_flight=CrearPreFlight(datos, control),
        registrador_eventos=bitacora,
        limite_items_por_lote=limite,
        **opciones,
    )


def _PorItem(bitacora):
    return [evento for evento in bitacora.eventos if evento["principal"] is not None]


class IndiceBitacoraFalso:
    """Índice de bitácora en memoria con los privilegios que otorgó la App."""

    def __init__(self, otorgados_por_app=()):
        self._otorgados = set(otorgados_por_app)

    def Origenes(self, grants):
        return {
            grant: OrigenEntrada.APP if grant in self._otorgados else OrigenEntrada.EXTERNO for grant in grants
        }


def _ItemApi(principal, privilegio, objeto):
    return {
        "principal": {"tipo": principal.tipo.value, "identificador": principal.identificador},
        "privilegio": privilegio,
        "objeto": {"tipo": objeto.tipo.value, "identificador": objeto.identificador},
    }


class Mundo:
    """Estado compartido entre peticiones del API: canales y bitácora."""

    def __init__(self, datos=None, control=None, limite=3):
        self.canal_datos, self.canal_control = Canales(
            datos=datos
            if datos is not None
            else {TABLA: [Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)]},
            control=control
            if control is not None
            else {
                WAREHOUSE: [Item(ANA, "CAN_MANAGE", WAREHOUSE), Item(LUIS, "CAN_USE", WAREHOUSE)],
                WH_AJENO: [Item(LUIS, "CAN_USE", WH_AJENO)],
            },
        )
        self.eventos = RegistradorEventos()
        self._limite = limite

    def Pipeline(self, token):
        return _Pipeline(self.canal_datos, self.canal_control, self.eventos, limite=self._limite)


def _Api(mundo=None, reloj=None):
    mundo = mundo or Mundo()
    opciones = {}
    if reloj is not None:
        opciones["almacen_previsualizaciones"] = AlmacenPrevisualizaciones(15, 5, reloj=reloj)
    return MontarApi(fabrica_revocacion=mundo.Pipeline, **opciones), mundo


def _Clasificar(entorno, items, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_clasificacion_revocacion"), json={"items": items}, headers=entorno.Encabezados(token)
    )


def _Confirmar(entorno, identificador, items, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_confirmacion_revocacion"),
        json={"id_confirmacion": identificador, "items": items},
        headers=entorno.Encabezados(token, escritura=True),
    )


USO_WH = _ItemApi(LUIS, "CAN_USE", WAREHOUSE)
SELECT_TABLA = _ItemApi(LUIS, "SELECT", TABLA)
MODIFY_TABLA = _ItemApi(LUIS, "MODIFY", TABLA)
USO_WH_AJENO = _ItemApi(LUIS, "CAN_USE", WH_AJENO)


def _SinEscrituras(mundo):
    return mundo.canal_datos.operaciones_ejecutadas == [] and mundo.canal_control.operaciones_ejecutadas == []


# ----------------------------------------------------------------------
# Requirement: Revocación de un privilegio directo
# ----------------------------------------------------------------------


def TestEscenarioRevocacionEnElPlanoDeDatos():
    """Scenario: Revocación en el plano de datos.

    WHEN se revoca `SELECT` a un usuario sobre una tabla en la que lo tiene otorgado directamente
    THEN el usuario deja de tener ese privilegio directo sobre la tabla y conserva sus demás privilegios
    """
    select, modify, uso = Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA), Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(datos={TABLA: [select, modify]}, control={WAREHOUSE: [uso]})
    reporte = _Pipeline(datos, control).ProcesarLote([select], ADMIN)
    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    assert [op.item for op in datos.operaciones_ejecutadas] == [select]
    assert datos.ListarGrantsVigentes(TABLA) == [modify]
    assert control.ListarGrantsVigentes(WAREHOUSE) == [uso]


def TestEscenarioRevocacionEnElPlanoDeControl():
    """Scenario: Revocación en el plano de control.

    WHEN se revoca `CAN_USE` a un grupo sobre un SQL warehouse en el que lo tiene asignado directamente
    THEN el grupo deja de figurar con ese nivel en los permisos del warehouse y los permisos de los demás principals no cambian
    """
    grupo, otro, admin = (
        Item(DESARROLLADOR, "CAN_USE", WAREHOUSE),
        Item(LUIS, "CAN_USE", WAREHOUSE),
        Item(OPERADORES, "CAN_MANAGE", WAREHOUSE),
    )
    datos, control = Canales(control={WAREHOUSE: [grupo, otro, admin]})
    reporte = _Pipeline(datos, control).ProcesarLote([grupo], ADMIN)
    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    assert [op.item for op in control.operaciones_ejecutadas] == [grupo]
    assert control.ListarGrantsVigentes(WAREHOUSE) == [otro, admin]
    assert datos.operaciones_ejecutadas == []


def TestEscenarioOtrosPrivilegiosDelMismoPrincipal():
    """Scenario: Otros privilegios del mismo principal.

    WHEN un principal tiene `SELECT` y `MODIFY` sobre una tabla y se revoca `SELECT`
    THEN el principal conserva `MODIFY`
    """
    select, modify = Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)
    datos, control = Canales(datos={TABLA: [select, modify]})
    _Pipeline(datos, control).ProcesarLote([select], ADMIN)
    assert modify in datos.ListarGrantsVigentes(TABLA)
    assert select not in datos.ListarGrantsVigentes(TABLA)


# ----------------------------------------------------------------------
# Requirement: Autorización del llamante previa a la revocación
# ----------------------------------------------------------------------


def TestEscenarioLlamanteConAutoridadEnElPlanoDeControl():
    """Scenario: Llamante con autoridad en el plano de control.

    WHEN un llamante con nivel de administración sobre un SQL warehouse revoca un permiso de ese warehouse
    THEN la revocación se ejecuta con la identidad de la App y la bitácora registra al llamante como usuario del evento
    """
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item, Item(ANA, "CAN_MANAGE", WAREHOUSE)]})
    bitacora = RegistradorEventos()
    reporte = _Pipeline(datos, control, bitacora).ProcesarLote([item], Identidad())
    linea = reporte.lineas[0]
    assert linea.estado is EstadoItem.REVOCADO
    assert linea.identidad_ejecucion == "app"
    (evento,) = _PorItem(bitacora)
    assert evento["usuario"] == "ana@empresa.com"
    assert evento["identidad_ejecucion"] == "app"
    assert {e["usuario"] for e in bitacora.eventos} == {"ana@empresa.com"}


def TestEscenarioLlamanteSinAutoridadEnElPlanoDeControl():
    """Scenario: Llamante sin autoridad en el plano de control.

    WHEN un llamante sin nivel de administración sobre un objeto del plano de control, y que no es administrador del workspace, intenta revocar un permiso de ese objeto
    THEN la revocación no se ejecuta, aunque el service principal de la App pudiera realizarla, y el resultado es `privilegios_insuficientes` con su motivo
    """
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    # El canal de control simulado (identidad de la App) aceptaría la escritura.
    datos, control = Canales(control={WAREHOUSE: [item]})
    linea = _Pipeline(datos, control).ProcesarLote([item], Identidad(grupos=["Desarrollador"])).lineas[0]
    assert linea.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert linea.motivo is MotivoBloqueoRevocacion.SIN_AUTORIDAD
    assert linea.detalle and "CAN_MANAGE" in linea.detalle
    assert control.operaciones_ejecutadas == []
    assert control.ListarGrantsVigentes(WAREHOUSE) == [item]


def TestEscenarioLlamanteSinAutoridadEnElPlanoDeDatos():
    """Scenario: Llamante sin autoridad en el plano de datos.

    WHEN un llamante intenta revocar un privilegio sobre una tabla y Unity Catalog lo rechaza
    THEN el resultado es `privilegios_insuficientes` con el motivo reportado por Unity Catalog y el privilegio sigue vigente
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    datos.ConfigurarEscenario(item, EscenarioSimulacion.PERMISO_DENEGADO)
    linea = _Pipeline(datos, control).ProcesarLote([item], Identidad()).lineas[0]
    assert linea.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert "PERMISSION_DENIED" in linea.detalle
    assert datos.ListarGrantsVigentes(TABLA) == [item]


def TestEscenarioAislamientoEntreLlamantes():
    """Scenario: Aislamiento entre llamantes.

    WHEN dos llamantes con autoridad distinta intentan revocar el mismo privilegio
    THEN cada intento se autoriza exclusivamente con la identidad y la autoridad de su propio llamante
    """
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item, Item(ANA, "CAN_MANAGE", WAREHOUSE)]})
    bitacora = RegistradorEventos()
    pipeline = _Pipeline(datos, control, bitacora)
    sin_autoridad = pipeline.ProcesarLote([item], Identidad(principal=BETO)).lineas[0]
    assert sin_autoridad.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert control.operaciones_ejecutadas == []
    con_autoridad = pipeline.ProcesarLote([item], Identidad(principal=ANA)).lineas[0]
    assert con_autoridad.estado is EstadoItem.REVOCADO
    assert [(e["usuario"], e["resultado"]) for e in _PorItem(bitacora)] == [
        ("beto@empresa.com", "privilegios_insuficientes"),
        ("ana@empresa.com", "revocado"),
    ]


def TestEscenarioPropietarioDelObjetoEnElPlanoDeDatos():
    """Scenario: Propietario del objeto en el plano de datos.

    WHEN el propietario de una tabla revoca un privilegio que otro usuario otorgó sobre ella
    THEN la revocación se ejecuta con la credencial del propietario y Unity Catalog la acepta
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    linea = _Pipeline(datos, control).ProcesarLote([item], Identidad(principal=BETO)).lineas[0]
    assert linea.estado is EstadoItem.REVOCADO
    assert linea.identidad_ejecucion == "llamante"
    assert [op.item for op in datos.operaciones_ejecutadas] == [item]


def TestEscenarioAdministradorDelMetastore():
    """Scenario: Administrador del metastore.

    WHEN un administrador del metastore revoca un privilegio otorgado por otro usuario sobre un objeto que no posee
    THEN la revocación se ejecuta con su credencial y Unity Catalog la acepta
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    clasificado = CrearPreFlight(datos, control).Clasificar([item], Identidad(grupos=["metastore_admins"])).items[0]
    assert clasificado.decision.base is BaseAutoridad.DECIDE_UNITY_CATALOG
    linea = _Pipeline(datos, control).ProcesarLote([item], Identidad(grupos=["metastore_admins"])).lineas[0]
    assert linea.estado is EstadoItem.REVOCADO
    assert linea.identidad_ejecucion == "llamante"


def TestEscenarioAdministradorDelWorkspaceSobreUnObjetoDeDatosAjeno():
    """Scenario: Administrador del workspace sobre un objeto de datos ajeno.

    WHEN un administrador del workspace que no es administrador del metastore, ni propietario, ni tiene `MANAGE`, intenta revocar un privilegio sobre una tabla ajena
    THEN Unity Catalog rechaza la operación y el resultado es `privilegios_insuficientes`
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    datos.ConfigurarEscenario(item, EscenarioSimulacion.PERMISO_DENEGADO)
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert linea.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert linea.identidad_ejecucion == "llamante", "En datos la App no suple al llamante aunque sea admin."
    assert datos.ListarGrantsVigentes(TABLA) == [item]


def TestEscenarioIdentidadDeEjecucionEnElPlanoDeControl():
    """Scenario: Identidad de ejecución en el plano de control.

    WHEN un llamante con autoridad revoca un permiso sobre un SQL warehouse, un cómputo o el uso de tokens
    THEN la operación se ejecuta con la identidad de la App en modo broker, y sobre una Databricks App se ejecuta con la credencial del llamante, igual que al otorgar
    """
    objetos = (WAREHOUSE, COMPUTO, TOKENS, APP_DATABRICKS)
    items = [Item(LUIS, "CAN_USE", objeto) for objeto in objetos]
    datos, control = Canales(control={objeto: [item] for objeto, item in zip(objetos, items)})
    reporte = _Pipeline(datos, control).ProcesarLote(items, ADMIN)
    assert [linea.estado for linea in reporte.lineas] == [EstadoItem.REVOCADO] * 4
    assert [linea.identidad_ejecucion for linea in reporte.lineas] == ["app", "app", "app", "llamante"]


# ----------------------------------------------------------------------
# Requirement: Verificación posterior a la revocación
# ----------------------------------------------------------------------


class _CanalQueNoRetira(CanalDatos):
    """Acepta la revocación sin error, pero el privilegio sigue vigente."""

    def _EliminarGrantVigente(self, item):
        return None


def TestEscenarioRevocacionVerificada():
    """Scenario: Revocación verificada.

    WHEN una revocación se ejecuta sin error y la consulta posterior no encuentra el privilegio directo
    THEN el resultado es `revocado`
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert linea.estado is EstadoItem.REVOCADO
    assert datos.lecturas.count(TABLA) >= 2, "Se vuelve a consultar el objeto tras ejecutar."
    assert item not in datos.ListarGrantsVigentes(TABLA)


def TestEscenarioDiscrepanciaTrasLaRevocacion():
    """Scenario: Discrepancia tras la revocación.

    WHEN una revocación se ejecuta sin error pero la consulta posterior aún encuentra el privilegio directo
    THEN el resultado es `fallido` con un detalle que indica que el privilegio sigue vigente
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos = _CanalQueNoRetira()
    datos.ConfigurarGrantsVigentes(TABLA, [item])
    _, control = Canales()
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert [op.item for op in datos.operaciones_ejecutadas] == [item]
    assert linea.estado is EstadoItem.FALLIDO
    assert "sigue vigente" in linea.detalle


# ----------------------------------------------------------------------
# Requirement: Resultado por ítem de la revocación
# ----------------------------------------------------------------------


class _CanalPrincipalInexistente(CanalDatos):
    def EjecutarRevocacion(self, item):
        raise ErrorCanal(
            f"[PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name {item.principal.identificador}."
        )


def TestEscenarioObjetoInexistente():
    """Scenario: Objeto inexistente.

    WHEN se intenta revocar un privilegio sobre un objeto que ya no existe
    THEN el resultado es `fallido` con un motivo que nombra el objeto y explica que no existe
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    datos.ConfigurarEscenario(item, EscenarioSimulacion.OBJETO_INEXISTENTE)
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert linea.estado is EstadoItem.FALLIDO
    assert "control.produccion.ventas" in linea.detalle and "no existe" in linea.detalle


def TestEscenarioPrincipalInexistente():
    """Scenario: Principal inexistente.

    WHEN se intenta revocar un privilegio a un principal que ya no existe en el workspace
    THEN el resultado es `fallido` con un motivo que nombra el principal
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos = _CanalPrincipalInexistente()
    datos.ConfigurarGrantsVigentes(TABLA, [item])
    _, control = Canales()
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert linea.estado is EstadoItem.FALLIDO
    assert "luis@empresa.com" in linea.detalle and "no existe" in linea.detalle


class _CanalQueExplota(CanalDatos):
    def EjecutarRevocacion(self, item):
        raise KeyError("respuesta inesperada")


def TestEscenarioMotivoComprensible():
    """Scenario: Motivo comprensible.

    WHEN una revocación no termina en `revocado`
    THEN el resultado muestra un motivo en español y no únicamente el nombre de una excepción o un código de transporte
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos = _CanalQueExplota()
    datos.ConfigurarGrantsVigentes(TABLA, [item])
    _, control = Canales()
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert linea.estado is EstadoItem.FALLIDO
    assert linea.detalle.startswith("No se pudo revocar SELECT a 'luis@empresa.com'")
    assert "control.produccion.ventas" in linea.detalle
    assert linea.detalle.strip() not in ("KeyError", "'respuesta inesperada'", "500")


# ----------------------------------------------------------------------
# Requirement: Privilegio que ya no está vigente
# ----------------------------------------------------------------------


def TestEscenarioRevocadoPorFueraEntreLaConsultaYLaConfirmacion():
    """Scenario: Revocado por fuera entre la consulta y la confirmación.

    WHEN el usuario confirma la revocación de un privilegio que otro medio retiró después de mostrarse en pantalla
    THEN el sistema no modifica nada, informa que el privilegio ya no estaba vigente y no registra un evento de revocación
    """
    entorno, mundo = _Api()
    identificador = _Clasificar(entorno, [SELECT_TABLA]).json()["id_confirmacion"]
    assert identificador
    mundo.canal_datos.ConfigurarGrantsVigentes(TABLA, [Item(LUIS, "MODIFY", TABLA)])  # Retirado por fuera.
    respuesta = _Confirmar(entorno, identificador, [SELECT_TABLA])
    assert respuesta.status_code == 200
    (linea,) = respuesta.json()["lineas"]
    assert linea["ya_no_vigente"] is True
    assert "ya no estaba vigente" in linea["detalle"]
    assert _SinEscrituras(mundo)
    assert mundo.eventos.eventos == []


# ----------------------------------------------------------------------
# Requirement: Solo se revocan privilegios directos y revocables
# ----------------------------------------------------------------------


def TestEscenarioPrivilegioHeredadoDeUnGrupo():
    """Scenario: Privilegio heredado de un grupo.

    WHEN se intenta revocar a un usuario un privilegio que solo tiene por pertenecer a un grupo
    THEN el sistema no ejecuta la revocación y explica que el privilegio proviene del grupo
    """
    item = Item(ANA, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(DESARROLLADOR, "SELECT", TABLA)]})
    linea = _Pipeline(datos, control).ProcesarLote([item], Identidad(grupos=["Desarrollador"])).lineas[0]
    assert linea.motivo is MotivoBloqueoRevocacion.HEREDADO_GRUPO
    assert "Desarrollador" in linea.detalle and "proviene del grupo" in linea.detalle
    assert datos.operaciones_ejecutadas == []


def TestEscenarioPrivilegioHeredadoDeUnContenedor():
    """Scenario: Privilegio heredado de un contenedor.

    WHEN se intenta revocar sobre una tabla un privilegio que el principal tiene por un otorgamiento en el catálogo o el esquema
    THEN el sistema no ejecuta la revocación y explica que el privilegio está otorgado en el contenedor
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(LUIS, "SELECT", ESQUEMA)]})
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert linea.motivo is MotivoBloqueoRevocacion.HEREDADO_CONTENEDOR
    assert "control.produccion" in linea.detalle and "debe retirarse allí" in linea.detalle
    assert datos.operaciones_ejecutadas == []


def TestEscenarioPropiedadDelObjeto():
    """Scenario: Propiedad del objeto.

    WHEN se intenta revocar la propiedad de un objeto
    THEN el sistema no ejecuta la revocación y explica que la propiedad no se retira por esta vía
    """
    item = Item(LUIS, "IS_OWNER", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    linea = _Pipeline(datos, control).ProcesarLote([item], ADMIN).lineas[0]
    assert linea.motivo is MotivoBloqueoRevocacion.NO_REVOCABLE
    assert "la propiedad no se retira por esta vía" in linea.detalle
    assert control.operaciones_ejecutadas == []
    assert control.ListarGrantsVigentes(WAREHOUSE) == [item]


# ----------------------------------------------------------------------
# Requirement: Confirmación explícita y de un solo uso
# ----------------------------------------------------------------------


def TestEscenarioConfirmacionValida():
    """Scenario: Confirmación válida.

    WHEN el llamante confirma el lote de revocación que solicitó, dentro del tiempo de vigencia
    THEN el lote se ejecuta una sola vez
    """
    entorno, mundo = _Api()
    identificador = _Clasificar(entorno, [USO_WH, SELECT_TABLA]).json()["id_confirmacion"]
    respuesta = _Confirmar(entorno, identificador, [USO_WH, SELECT_TABLA])
    assert respuesta.status_code == 200
    assert [l["estado"] for l in respuesta.json()["lineas"]] == ["revocado", "revocado"]
    assert len(mundo.canal_control.operaciones_ejecutadas) == 1
    assert len(mundo.canal_datos.operaciones_ejecutadas) == 1


def TestEscenarioConfirmacionRepetida():
    """Scenario: Confirmación repetida.

    WHEN la misma confirmación se envía dos veces
    THEN la revocación se ejecuta una sola vez y la segunda indica que no hay confirmación vigente
    """
    entorno, mundo = _Api()
    identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
    assert _Confirmar(entorno, identificador, [USO_WH]).status_code == 200
    repetida = _Confirmar(entorno, identificador, [USO_WH])
    assert repetida.status_code == 409
    assert repetida.json()["codigo"] == "confirmacion_no_vigente"
    assert len(mundo.canal_control.operaciones_ejecutadas) == 1


def TestEscenarioConfirmacionDeOtroLlamante():
    """Scenario: Confirmación de otro llamante.

    WHEN un llamante intenta confirmar una revocación solicitada por otro
    THEN la revocación no se ejecuta
    """
    entorno, mundo = _Api()
    identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
    assert _Confirmar(entorno, identificador, [USO_WH], token=TOKEN_BETO).status_code == 409
    assert _SinEscrituras(mundo)
    assert Item(LUIS, "CAN_USE", WAREHOUSE) in mundo.canal_control.ListarGrantsVigentes(WAREHOUSE)


def TestEscenarioConfirmacionCaducada():
    """Scenario: Confirmación caducada.

    WHEN el llamante confirma después de vencido el tiempo de vigencia
    THEN la revocación no se ejecuta y se indica que debe solicitarse de nuevo
    """
    instante = [0.0]
    entorno, mundo = _Api(reloj=lambda: instante[0])
    identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
    instante[0] = 16 * 60
    respuesta = _Confirmar(entorno, identificador, [USO_WH])
    assert respuesta.status_code == 409
    assert "caducó" in respuesta.json()["mensaje"] and "Vuelva a" in respuesta.json()["mensaje"]
    assert _SinEscrituras(mundo)


def TestEscenarioAutoridadPerdidaAntesDeConfirmar():
    """Scenario: Autoridad perdida antes de confirmar.

    WHEN el llamante pierde la autoridad sobre el objeto entre la solicitud y la confirmación
    THEN ese ítem no se ejecuta y su resultado es `privilegios_insuficientes`, sin impedir los demás ítems del lote
    """
    entorno, mundo = _Api()
    identificador = _Clasificar(entorno, [USO_WH, SELECT_TABLA]).json()["id_confirmacion"]
    mundo.canal_control.ConfigurarGrantsVigentes(WAREHOUSE, [Item(LUIS, "CAN_USE", WAREHOUSE)])  # Ana pierde CAN_MANAGE.
    cuerpo = _Confirmar(entorno, identificador, [USO_WH, SELECT_TABLA]).json()
    assert [l["estado"] for l in cuerpo["lineas"]] == ["privilegios_insuficientes", "revocado"]
    assert mundo.canal_control.operaciones_ejecutadas == []
    assert Item(LUIS, "CAN_USE", WAREHOUSE) in mundo.canal_control.ListarGrantsVigentes(WAREHOUSE)


def TestEscenarioItemsDistintosDeLosConfirmados():
    """Scenario: Ítems distintos de los confirmados.

    WHEN se intenta ejecutar con una confirmación un conjunto de ítems distinto del que se solicitó
    THEN no se ejecuta ninguna revocación y se indica que debe solicitarse de nuevo
    """
    entorno, mundo = _Api()
    identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
    respuesta = _Confirmar(entorno, identificador, [USO_WH, MODIFY_TABLA])
    assert respuesta.status_code == 409
    assert "Vuelva a" in respuesta.json()["mensaje"]
    assert _SinEscrituras(mundo)


def TestEscenarioConfirmacionDeOtorgamientoUsadaParaRevocar():
    """Scenario: Confirmación de otorgamiento usada para revocar.

    WHEN se envía como confirmación de revocación una confirmación obtenida al previsualizar un otorgamiento
    THEN no se ejecuta ninguna revocación
    """
    entorno, mundo = _Api()
    seleccion = {
        "principales": [{"tipo": "usuario", "identificador": "luis@empresa.com"}],
        "objetos": [{"tipo": "sql_warehouse", "identificador": "wh-1"}],
        "privilegios": ["CAN_USE"],
    }
    id_otorgamiento = entorno.cliente.post(
        entorno.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=entorno.Encabezados()
    ).json()["id_previsualizacion"]
    assert id_otorgamiento
    respuesta = _Confirmar(entorno, id_otorgamiento, [USO_WH])
    assert respuesta.status_code == 409
    assert _SinEscrituras(mundo)
    assert mundo.eventos.eventos == []


# ----------------------------------------------------------------------
# Requirement: Revocación de privilegios no otorgados por la App
# ----------------------------------------------------------------------


def TestEscenarioPrivilegioAnteriorAlDespliegueDeLaApp():
    """Scenario: Privilegio anterior al despliegue de la App.

    WHEN un llamante con autoridad revoca un privilegio que fue otorgado antes de que la App existiera
    THEN la revocación se ejecuta, se verifica y queda registrada en la bitácora indicando que el privilegio era externo
    """
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    bitacora = RegistradorEventos()
    pipeline = _Pipeline(datos, control, bitacora, origen_de=OrigenDeItem(IndiceBitacoraFalso()))
    linea = pipeline.ProcesarLote([item], ADMIN).lineas[0]
    assert linea.estado is EstadoItem.REVOCADO
    assert item not in datos.ListarGrantsVigentes(TABLA)
    (evento,) = _PorItem(bitacora)
    assert (evento["accion"], evento["operacion"], evento["resultado"]) == (
        ACCION_PROCESAR_LOTE_REVOCACION,
        "revocar",
        "revocado",
    )
    assert evento["origen_privilegio"] == "externo"


def TestEscenarioPrivilegioOtorgadoPorLaApp():
    """Scenario: Privilegio otorgado por la App.

    WHEN un llamante con autoridad revoca un privilegio que la App otorgó
    THEN la revocación se ejecuta, se verifica y queda registrada en la bitácora indicando que el privilegio lo había otorgado la App
    """
    item = Item(DESARROLLADOR, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    bitacora = RegistradorEventos()
    pipeline = _Pipeline(datos, control, bitacora, origen_de=OrigenDeItem(IndiceBitacoraFalso([item])))
    linea = pipeline.ProcesarLote([item], ADMIN).lineas[0]
    assert linea.estado is EstadoItem.REVOCADO
    assert control.ListarGrantsVigentes(WAREHOUSE) == []
    (evento,) = _PorItem(bitacora)
    assert evento["resultado"] == "revocado"
    assert evento["origen_privilegio"] == "app"


# ----------------------------------------------------------------------
# Requirement: Clasificación previa del lote de revocación
# ----------------------------------------------------------------------


def TestEscenarioLoteConItemsEjecutablesYBloqueados():
    """Scenario: Lote con ítems ejecutables y bloqueados.

    WHEN se clasifica un lote con dos privilegios revocables y uno sobre un objeto del plano de control que el llamante no administra
    THEN la clasificación devuelve dos ítems ejecutables y uno bloqueado con su motivo, sin modificar ningún permiso
    """
    entorno, mundo = _Api()
    respuesta = _Clasificar(entorno, [SELECT_TABLA, MODIFY_TABLA, USO_WH_AJENO])
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["totales"] == {"ejecutables": 2, "bloqueados": 1}
    assert [f["ejecutable"] for f in cuerpo["items"]] == [True, True, False]
    bloqueado = cuerpo["items"][2]
    assert bloqueado["motivo"] == "sin_autoridad" and bloqueado["detalle"]
    assert _SinEscrituras(mundo)
    assert mundo.eventos.eventos == []


def TestEscenarioTodosLosItemsBloqueados():
    """Scenario: Todos los ítems bloqueados.

    WHEN ningún ítem del lote es ejecutable
    THEN la clasificación lo indica y no entrega una confirmación utilizable
    """
    entorno, mundo = _Api()
    cuerpo = _Clasificar(entorno, [USO_WH_AJENO]).json()
    assert cuerpo["totales"] == {"ejecutables": 0, "bloqueados": 1}
    assert cuerpo["id_confirmacion"] is None
    assert _Confirmar(entorno, cuerpo["id_confirmacion"], [USO_WH_AJENO]).status_code in (409, 422)
    assert _SinEscrituras(mundo)


def TestEscenarioPrivilegioPropio():
    """Scenario: Privilegio propio.

    WHEN un ítem del lote tiene como principal al propio llamante
    THEN la clasificación lo marca como privilegio propio
    """
    entorno, _ = _Api()
    cuerpo = _Clasificar(entorno, [_ItemApi(ANA, "CAN_MANAGE", WAREHOUSE), USO_WH]).json()
    assert [f["es_propio"] for f in cuerpo["items"]] == [True, False]


# ----------------------------------------------------------------------
# Requirement: Revocación por lote con resultados parciales
# ----------------------------------------------------------------------


def TestEscenarioLoteDeUnSoloItem():
    """Scenario: Lote de un solo ítem.

    WHEN se confirma un lote con un único privilegio
    THEN se revoca ese privilegio y el reporte contiene un ítem
    """
    entorno, mundo = _Api()
    identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
    cuerpo = _Confirmar(entorno, identificador, [USO_WH]).json()
    assert len(cuerpo["lineas"]) == 1
    assert cuerpo["lineas"][0]["estado"] == "revocado"
    assert Item(LUIS, "CAN_USE", WAREHOUSE) not in mundo.canal_control.ListarGrantsVigentes(WAREHOUSE)


def TestEscenarioFalloPuntualEnUnLote():
    """Scenario: Fallo puntual en un lote.

    WHEN en un lote de tres ítems el segundo falla durante la ejecución
    THEN el primero y el tercero se revocan y se verifican, el segundo queda `fallido` con su motivo y el reporte incluye los tres
    """
    items = [Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA), Item(ANA, "SELECT", TABLA)]
    datos, control = Canales(datos={TABLA: list(items)})
    datos.ConfigurarEscenario(items[1], EscenarioSimulacion.OBJETO_INEXISTENTE)
    reporte = _Pipeline(datos, control).ProcesarLote(items, ADMIN)
    assert reporte.total_items == 3
    assert [linea.estado for linea in reporte.lineas] == [EstadoItem.REVOCADO, EstadoItem.FALLIDO, EstadoItem.REVOCADO]
    assert reporte.lineas[1].detalle
    assert datos.ListarGrantsVigentes(TABLA) == [items[1]]


def TestEscenarioItemsDePlanosDistintos():
    """Scenario: Ítems de planos distintos.

    WHEN un lote incluye un privilegio sobre una tabla y un permiso sobre un SQL warehouse
    THEN cada ítem se revoca por el canal del plano de su objeto
    """
    tabla, warehouse = Item(LUIS, "SELECT", TABLA), Item(DESARROLLADOR, "CAN_USE", WAREHOUSE)
    datos, control = Canales(datos={TABLA: [tabla]}, control={WAREHOUSE: [warehouse]})
    reporte = _Pipeline(datos, control).ProcesarLote([tabla, warehouse], ADMIN)
    assert [op.item for op in datos.operaciones_ejecutadas] == [tabla]
    assert [op.item for op in control.operaciones_ejecutadas] == [warehouse]
    assert [linea.estado for linea in reporte.lineas] == [EstadoItem.REVOCADO, EstadoItem.REVOCADO]


def TestEscenarioItemQueDejoDeEstarVigenteDentroDeUnLote():
    """Scenario: Ítem que dejó de estar vigente dentro de un lote.

    WHEN al confirmar, uno de los ítems ya no está vigente
    THEN ese ítem se informa como ya no vigente, sin ejecutar ni registrar una revocación, y los demás se procesan
    """
    vigente, retirado = Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)
    datos, control = Canales(datos={TABLA: [vigente, retirado]})
    bitacora = RegistradorEventos()
    pipeline = _Pipeline(datos, control, bitacora)
    assert pipeline.ClasificarLote([vigente, retirado], ADMIN).ejecutables == (vigente, retirado)
    datos.ConfigurarGrantsVigentes(TABLA, [vigente])  # Retirado por fuera antes de confirmar.
    reporte = pipeline.ProcesarLote([vigente, retirado], ADMIN)
    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    assert reporte.lineas[1].ya_no_vigente
    assert [op.item for op in datos.operaciones_ejecutadas] == [vigente]
    assert [e["privilegio"] for e in _PorItem(bitacora)] == ["SELECT"]


def TestEscenarioTotalesDelLote():
    """Scenario: Totales del lote.

    WHEN un lote termina con dos ítems revocados, uno fallido y uno con privilegios insuficientes
    THEN el reporte expone cuatro ítems y los totales dos revocados, uno fallido y uno con privilegios insuficientes
    """
    revocados = [Item(LUIS, "SELECT", TABLA), Item(ANA, "SELECT", TABLA)]
    fallido = Item(LUIS, "MODIFY", TABLA)
    insuficiente = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(datos={TABLA: [*revocados, fallido]}, control={WAREHOUSE: [insuficiente]})
    datos.ConfigurarEscenario(fallido, EscenarioSimulacion.OBJETO_INEXISTENTE)
    reporte = _Pipeline(datos, control).ProcesarLote([*revocados, fallido, insuficiente], Identidad())
    assert reporte.total_items == 4
    assert reporte.totales_por_estado == {
        EstadoItem.REVOCADO: 2,
        EstadoItem.FALLIDO: 1,
        EstadoItem.PRIVILEGIOS_INSUFICIENTES: 1,
    }


# ----------------------------------------------------------------------
# Requirement: Límite de ítems del lote de revocación
# ----------------------------------------------------------------------


def TestEscenarioLotePorEncimaDelMaximo():
    """Scenario: Lote por encima del máximo.

    WHEN se solicita un lote de revocación con más ítems que el máximo configurado
    THEN el sistema lo rechaza indicando el máximo y la cantidad recibida, sin clasificar ni revocar nada
    """
    items = [Item(LUIS, privilegio, TABLA) for privilegio in ("SELECT", "MODIFY", "APPLY TAG")]
    datos, control = Canales(datos={TABLA: items})
    pipeline = _Pipeline(datos, control, limite=2)
    for operacion in (pipeline.ClasificarLote, pipeline.ProcesarLote):
        with pytest.raises(ErrorLoteRevocacion) as error:
            operacion(items, ADMIN)
        assert "3 ítems" in str(error.value) and "máximo permitido es 2" in str(error.value)
    assert datos.lecturas == [] and control.lecturas == []
    assert datos.operaciones_ejecutadas == []


def TestEscenarioLoteVacio():
    """Scenario: Lote vacío.

    WHEN se solicita un lote de revocación sin ítems
    THEN el sistema lo rechaza con un mensaje que indica que falta al menos un ítem
    """
    datos, control = Canales()
    pipeline = _Pipeline(datos, control)
    for operacion in (pipeline.ClasificarLote, pipeline.ProcesarLote):
        with pytest.raises(ErrorLoteRevocacion, match="falta al menos un ítem"):
            operacion([], ADMIN)
    assert datos.lecturas == [] and control.lecturas == []
    entorno, _ = _Api()
    assert _Clasificar(entorno, []).status_code == 422
