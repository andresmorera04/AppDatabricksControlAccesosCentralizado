"""Pruebas unitarias del registro por ítem en la bitácora del camino 1 a 1.

Change `fronted-mejorado-base`, tarea 10.9 (hallazgo 3 de la prueba de uso
real): delta `audit-logging` «Detalle por ítem en las solicitudes 1 a 1». Un
otorgamiento 1 a 1 con varios privilegios dejaba solo un evento consolidado,
sin principal, objeto ni privilegios.
"""

from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
    EscenarioSimulacion,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.pipeline.pipeline_grants import (
    ACCION_PROCESAR_SOLICITUD,
    PipelineGrants,
)

PRINCIPAL = Principal("Desarrollador", TipoPrincipal.GRUPO)
VISTA = ObjetoSecurable("oro.lab1.resumen_integral_cliente", TipoObjeto.VISTA_MATERIALIZADA)
PRIVILEGIOS = ["READ METADATA", "SELECT", "REFRESH"]


class EscritorEventos:
    def __init__(self):
        self.eventos = []

    def Registrar(self, accion, usuario=None, detalle=None, resultado=None):
        self.eventos.append({"accion": accion, "usuario": usuario, "detalle": detalle, "resultado": resultado})


class Identidad:
    def __init__(self, usuario):
        self.usuario_bitacora = usuario


def _Procesar(privilegios=PRIVILEGIOS, identidad=Identidad("ana@empresa.com"), canal_datos=None):
    escritor = EscritorEventos()
    pipeline = PipelineGrants(
        canal_datos=canal_datos or CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
        identidad_llamante=identidad,
        registrador_eventos=escritor,
    )
    reporte = pipeline.ProcesarDesdeEntradas(principal=PRINCIPAL, privilegios=privilegios, objeto=VISTA)
    return reporte, escritor.eventos


def TestVariosPrivilegiosRegistranUnEventoPorItemMasElConsolidado():
    """Scenario: Solicitud 1 a 1 con varios privilegios."""
    reporte, eventos = _Procesar()

    assert len(eventos) == len(PRIVILEGIOS) + 1
    por_item, consolidado = eventos[:-1], eventos[-1]
    for evento, privilegio in zip(por_item, PRIVILEGIOS):
        assert evento["accion"] == ACCION_PROCESAR_SOLICITUD
        assert evento["usuario"] == "ana@empresa.com"
        assert evento["detalle"].startswith(f"Desarrollador - {privilegio} - {VISTA.identificador} - otorgado")
        assert evento["resultado"] == "otorgado"
    assert consolidado["accion"] == ACCION_PROCESAR_SOLICITUD
    assert consolidado["detalle"].startswith("3 ítem(s) procesado(s): otorgado=3")
    assert [linea.estado.value for linea in reporte.lineas] == ["otorgado"] * 3


def TestItemFallidoRegistraSuEstadoYLosDemasElSuyo():
    """Scenario: Ítem bloqueado o fallido en una solicitud 1 a 1."""
    canal = CanalDatosSimulado()
    canal.ConfigurarEscenario(ItemGrant(PRINCIPAL, "SELECT", VISTA), EscenarioSimulacion.OBJETO_INEXISTENTE)
    reporte, eventos = _Procesar(privilegios=["READ METADATA", "SELECT"], canal_datos=canal)

    estados = [linea.estado.value for linea in reporte.lineas]
    por_item = eventos[:-1]
    assert len(por_item) == len(reporte.lineas)
    for evento, linea in zip(por_item, reporte.lineas):
        assert evento["resultado"] == linea.estado.value
        assert f" - {linea.item.privilegio} - " in evento["detalle"]
    assert len(set(estados)) > 1, f"El caso debe mezclar estados: {estados}"


def TestSinIdentidadLosEventosLlevanUsuarioSinValor():
    """Scenario: Solicitud 1 a 1 sin identidad de usuario."""
    _, eventos = _Procesar(privilegios=["SELECT"], identidad=None)

    assert len(eventos) == 2
    assert all(evento["usuario"] is None for evento in eventos)
