"""Cableado de la revocación y del inventario en la vertical real (change `fronted-mejorado-revocar`).

`CrearVerticalUi` compone el pipeline de revocación con el modo broker (el
plano de control lo escribe la App tras revalidar al llamante), la misma
política que el otorgamiento y la bitácora de eventos de la App; y el
inventario de forma diferida, con la caché de permisos compartida.
"""

from _soporte_vertical_api import ComponerVertical, Identidad

from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import Plano
from control_accesos.inventario.composicion import InventarioDiferido
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion
from control_accesos.resolucion.autorizador_broker import CanalControlBroker


def TestLaVerticalExponeRevocacionEInventario(monkeypatch):
    app = ComponerVertical(monkeypatch, Identidad())
    vertical = app.vertical
    assert isinstance(vertical.revocacion, PipelineRevocacion)
    assert isinstance(vertical.inventario, InventarioDiferido)
    assert vertical.etiquetador is not None


def TestLaRevocacionUsaElModoBrokerYLaBitacoraDeLaApp(monkeypatch):
    app = ComponerVertical(monkeypatch, Identidad())
    pipeline = app.vertical.revocacion
    assert pipeline._identidad_ejecucion == "app"
    assert isinstance(pipeline._enrutador._canales_por_plano[Plano.CONTROL], CanalControlBroker)
    assert pipeline._registrador_eventos is app.bitacora
    limite = ConfiguracionApp.Cargar().ObtenerAtributo("limite_items_por_lote")
    assert pipeline._limite_items_por_lote == limite
