"""Campos estructurados en los eventos por ítem del otorgamiento (tarea 3.5).

Delta de `audit-logging` (design.md D5): los eventos por ítem que
`PipelineGrants` ya registra en ambos caminos llevan la operación, el
principal, el objeto, el privilegio y la identidad de ejecución por ítem; el
campo `usuario` es siempre el llamante. No se añaden eventos y el detalle de
texto y el evento consolidado se conservan.
"""

from control_accesos.autenticacion.modelos import IdentidadLlamante
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal, SolicitudGrant
from control_accesos.pipeline.pipeline_grants import IDENTIDAD_EJECUCION_APP, PipelineGrants
from control_accesos.pipeline.reporte_lote import AgregadorReporteLotePython

LLAMANTE = IdentidadLlamante(principal=Principal("ana.mora@empresa.com", TipoPrincipal.USUARIO))
DESTINO = Principal("Desarrollador", TipoPrincipal.GRUPO)
TABLA = ObjetoSecurable("control.produccion.ventas", TipoObjeto.TABLA_DELTA)
WAREHOUSE = ObjetoSecurable("abc123", TipoObjeto.SQL_WAREHOUSE)


class Bitacora:
    def __init__(self):
        self.eventos = []

    def Registrar(self, **evento):
        self.eventos.append(evento)


def _Pipeline(bitacora, identidad_ejecucion=None):
    return PipelineGrants(
        canal_datos=CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
        agregador_lote=AgregadorReporteLotePython(),
        identidad_ejecucion=identidad_ejecucion,
        registrador_eventos=bitacora,
    )


def TestCamino1a1LlevaLosCamposEstructurados():
    bitacora = Bitacora()
    _Pipeline(bitacora).Procesar(
        SolicitudGrant(principal=DESTINO, privilegios=("SELECT",), objeto=TABLA),
        identidad_llamante=LLAMANTE,
    )
    item, consolidado = bitacora.eventos
    assert item["usuario"] == "ana.mora@empresa.com"
    assert (item["operacion"], item["principal"], item["tipo_principal"]) == ("otorgar", "Desarrollador", "grupo")
    assert (item["objeto"], item["tipo_objeto"], item["privilegio"]) == (
        "control.produccion.ventas",
        "tabla_delta",
        "SELECT",
    )
    assert item["identidad_ejecucion"] == "llamante"
    assert item["detalle"] == "Desarrollador - SELECT - control.produccion.ventas - otorgado"
    assert "operacion" not in consolidado, "El evento consolidado se conserva como estaba."


def TestCaminoDeLoteUnEventoPorItemSinEventosNuevos():
    bitacora = Bitacora()
    _Pipeline(bitacora).ProcesarLoteDesdeEntradas(
        [DESTINO, Principal("ana@empresa.com", TipoPrincipal.USUARIO)],
        ["SELECT"],
        [TABLA],
        identidad_llamante=LLAMANTE,
    )
    assert len(bitacora.eventos) == 3
    por_item = bitacora.eventos[:2]
    assert [e["principal"] for e in por_item] == ["Desarrollador", "ana@empresa.com"]
    assert all(e["operacion"] == "otorgar" and e["usuario"] == "ana.mora@empresa.com" for e in por_item)


def TestOtorgamientoEnModoBrokerDeclaraLaAppPorItem():
    """En broker, el cómputo lo escribe la App y los datos el llamante; el usuario sigue siendo el llamante."""
    bitacora = Bitacora()
    _Pipeline(bitacora, identidad_ejecucion=IDENTIDAD_EJECUCION_APP).ProcesarLoteDesdeEntradas(
        [DESTINO],
        ["CAN_USE"],
        [WAREHOUSE],
        identidad_llamante=LLAMANTE,
    )
    item = bitacora.eventos[0]
    assert item["identidad_ejecucion"] == "app"
    assert item["usuario"] == "ana.mora@empresa.com"
    assert item["tipo_objeto"] == "sql_warehouse"
    assert "ejecución: identidad de la App" in item["detalle"]


def TestModoBrokerConObjetoDeDatosDeclaraAlLlamante():
    bitacora = Bitacora()
    _Pipeline(bitacora, identidad_ejecucion=IDENTIDAD_EJECUCION_APP).ProcesarLoteDesdeEntradas(
        [DESTINO], ["SELECT"], [TABLA], identidad_llamante=LLAMANTE
    )
    assert bitacora.eventos[0]["identidad_ejecucion"] == "llamante"
