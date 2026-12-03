"""Prueba funcional del lote N a M con canales simulados (change `fronted-mejorado-seleccion`).

Tarea 1.7. Specs `batch-grant-operations` («Lote N a M sobre un único tipo de
objeto», «Resultados parciales por ítem», «Reporte consolidado del lote»,
«Registro en bitácora de cada ítem del lote») y `grant-management-ui`
(«Privilegio que no aplica a una de las variantes»).

Un lote de dos principals sobre una tabla delta, una tabla inexistente y una
vista SQL, con los privilegios SELECT y MODIFY:

- MODIFY es válido para tablas delta y no para vistas SQL: los ítems MODIFY de
  la vista se bloquean por la matriz con su motivo, sin llegar al canal;
- la tabla inexistente falla en el canal sin abortar el resto;
- el reporte consolida los doce ítems con sus totales por estado;
- la bitácora registra un evento por ítem con el usuario llamante, más el
  evento consolidado del lote.

Sin conexión externa: canales simulados y agregador Python.
"""

from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
    EscenarioSimulacion,
)
from control_accesos.dominio.enumeraciones import EstadoItem, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.pipeline.pipeline_grants import ACCION_PROCESAR_LOTE, PipelineGrants
from control_accesos.pipeline.reporte_lote import AgregadorReporteLotePython
from control_accesos.pipeline.reportador import TRAZABILIDAD_PRE_FLIGHT_BLOQUEADO

USUARIO_LLAMANTE = "llamante@example.com"


class _EscritorEventos:
    """Doble de la bitácora de eventos que conserva las llamadas en memoria."""

    def __init__(self):
        self.eventos = []

    def Registrar(self, accion, usuario=None, detalle=None, resultado=None):
        self.eventos.append((accion, usuario, detalle, resultado))


class _Llamante:
    """Doble de la identidad on-behalf-of con el usuario de bitácora."""

    usuario_bitacora = USUARIO_LLAMANTE


PRINCIPALES = (
    Principal(identificador="ana@example.com", tipo=TipoPrincipal.USUARIO),
    Principal(identificador="analistas", tipo=TipoPrincipal.GRUPO),
)
TABLA = ObjetoSecurable(identificador="ventas.core.clientes", tipo=TipoObjeto.TABLA_DELTA)
TABLA_INEXISTENTE = ObjetoSecurable(identificador="ventas.core.no_existe", tipo=TipoObjeto.TABLA_DELTA)
VISTA = ObjetoSecurable(identificador="ventas.core.v_clientes", tipo=TipoObjeto.VISTA_SQL)
PRIVILEGIOS = ("SELECT", "MODIFY")


def _Procesar():
    """Ejecuta el lote N a M y devuelve el reporte, el canal y la bitácora."""
    canal_datos = CanalDatosSimulado()
    for principal in PRINCIPALES:
        for privilegio in PRIVILEGIOS:
            canal_datos.ConfigurarEscenario(
                ItemGrant(principal=principal, privilegio=privilegio, objeto=TABLA_INEXISTENTE),
                EscenarioSimulacion.OBJETO_INEXISTENTE,
            )
    escritor = _EscritorEventos()
    pipeline = PipelineGrants(
        canal_datos=canal_datos,
        canal_control=CanalControlSimulado(),
        identidad_llamante=_Llamante(),
        registrador_eventos=escritor,
        agregador_lote=AgregadorReporteLotePython(),
    )
    reporte = pipeline.ProcesarLoteDesdeEntradas(
        principales=list(PRINCIPALES),
        privilegios=list(PRIVILEGIOS),
        objetos=[TABLA, TABLA_INEXISTENTE, VISTA],
    )
    return reporte, canal_datos, escritor


class TestLoteNaMFuncional:
    """Flujo N a M completo sobre «Tablas / Vistas» con resultados parciales."""

    def TestUnaLineaPorCombinacionEnElOrdenEspecificado(self):
        """2 principals × 3 objetos × 2 privilegios = 12 líneas, principal → objeto → privilegio."""
        reporte, _, _ = _Procesar()
        assert [
            (linea.item.principal, linea.item.objeto, linea.item.privilegio) for linea in reporte.lineas
        ] == [
            (principal, objeto, privilegio)
            for principal in PRINCIPALES
            for objeto in (TABLA, TABLA_INEXISTENTE, VISTA)
            for privilegio in PRIVILEGIOS
        ]

    def TestModifySobreLaVistaQuedaBloqueadoPorLaMatrizConMotivo(self):
        """Los ítems MODIFY de la vista SQL se bloquean por la matriz y no llegan al canal."""
        reporte, canal_datos, _ = _Procesar()
        bloqueadas = [
            linea for linea in reporte.lineas if linea.item.objeto == VISTA and linea.item.privilegio == "MODIFY"
        ]
        assert len(bloqueadas) == 2
        for linea in bloqueadas:
            assert linea.estado is EstadoItem.FALLIDO
            assert TRAZABILIDAD_PRE_FLIGHT_BLOQUEADO in linea.trazabilidad
            assert "MODIFY" in linea.detalle and "vista_sql" in linea.detalle
        items_en_canal = {operacion.item for operacion in canal_datos.operaciones_ejecutadas}
        assert not any(linea.item in items_en_canal for linea in bloqueadas)

    def TestSelectSobreLaVistaYLaTablaSeOtorgan(self):
        """La variante real decide: SELECT sobre la vista y SELECT/MODIFY sobre la tabla se otorgan."""
        reporte, _, _ = _Procesar()
        otorgadas = {
            (linea.item.principal, linea.item.objeto, linea.item.privilegio)
            for linea in reporte.lineas
            if linea.estado is EstadoItem.OTORGADO
        }
        esperadas = {
            (principal, TABLA, privilegio) for principal in PRINCIPALES for privilegio in PRIVILEGIOS
        } | {(principal, VISTA, "SELECT") for principal in PRINCIPALES}
        assert otorgadas == esperadas

    def TestTablaInexistenteFallaSinAbortarElResto(self):
        """El objeto inexistente falla en sus cuatro ítems y el resto se procesa."""
        reporte, _, _ = _Procesar()
        fallidas_por_canal = [linea for linea in reporte.lineas if linea.item.objeto == TABLA_INEXISTENTE]
        assert len(fallidas_por_canal) == 4
        assert all(linea.estado is EstadoItem.FALLIDO for linea in fallidas_por_canal)

    def TestReporteConsolidadoConTotalesPorEstado(self):
        """El reporte consolida 12 ítems: 6 otorgados y 6 fallidos (2 por matriz y 4 por canal)."""
        reporte, _, _ = _Procesar()
        assert reporte.total_items == 12
        assert reporte.totales_por_estado[EstadoItem.OTORGADO] == 6
        assert reporte.totales_por_estado[EstadoItem.FALLIDO] == 6

    def TestBitacoraConUnEventoPorItemMasElConsolidado(self):
        """La bitácora registra 12 eventos por ítem con el llamante, más el consolidado."""
        _, _, escritor = _Procesar()
        assert len(escritor.eventos) == 13
        assert all(accion == ACCION_PROCESAR_LOTE for accion, _, _, _ in escritor.eventos)
        assert all(usuario == USUARIO_LLAMANTE for _, usuario, _, _ in escritor.eventos)
