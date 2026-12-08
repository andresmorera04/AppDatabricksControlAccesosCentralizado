"""Eventos estructurados de la bitácora (change `fronted-mejorado-revocar`, tarea 3.3).

Delta de `audit-logging` (design.md D5): cada ítem de otorgamiento o de
revocación se registra con la operación, el principal, el objeto, el
privilegio, la identidad de ejecución y, en las revocaciones, el origen. El
campo `usuario` es siempre el llamante. Los campos son opcionales para los
llamadores existentes.
"""

import pytest

from control_accesos.autenticacion.modelos import IdentidadLlamante
from control_accesos.bitacora.constructores import ConstruirEventoItem
from control_accesos.bitacora.escritores_remotos import BitacoraEventosRemota
from control_accesos.bitacora.modelos import (
    IDENTIDAD_EJECUCION_APP,
    IDENTIDAD_EJECUCION_LLAMANTE,
    OPERACION_OTORGAR,
    OPERACION_REVOCAR,
    ORIGEN_PRIVILEGIO_APP,
    ORIGEN_PRIVILEGIO_EXTERNO,
    EventoBitacora,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal

LLAMANTE = IdentidadLlamante(principal=Principal("ana.mora@empresa.com", TipoPrincipal.USUARIO))
ITEM = ItemGrant(
    principal=Principal("Desarrollador", TipoPrincipal.GRUPO),
    privilegio="CAN_USE",
    objeto=ObjetoSecurable("abc123", TipoObjeto.SQL_WAREHOUSE),
)


class SesionRegistro:
    def __init__(self):
        self.sentencias = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        return []


def _Configuracion(tmp_path):
    ruta = tmp_path / "app_properties.json"
    ruta.write_text('{"catalogo": "control"}', encoding="utf-8")
    return ConfiguracionApp.Cargar(ruta_archivo=ruta)


def TestEventoSinCamposEstructuradosParaLosLlamadoresExistentes():
    evento = EventoBitacora(accion="consultar_inventario", usuario="ana", resultado="ok")
    assert (evento.operacion, evento.principal, evento.objeto, evento.privilegio) == (None, None, None, None)
    assert (evento.identidad_ejecucion, evento.origen_privilegio) == (None, None)


def TestEventoDeRevocacionConTodosLosCampos():
    evento = ConstruirEventoItem(
        accion="procesar_lote_revocacion",
        identidad_llamante=LLAMANTE,
        item=ITEM,
        resultado="revocado",
        operacion=OPERACION_REVOCAR,
        identidad_ejecucion=IDENTIDAD_EJECUCION_APP,
        origen_privilegio=ORIGEN_PRIVILEGIO_EXTERNO,
        detalle="Desarrollador - CAN_USE - abc123 - revocado",
    )
    assert evento.usuario == "ana.mora@empresa.com"
    assert (evento.operacion, evento.principal, evento.tipo_principal) == ("revocar", "Desarrollador", "grupo")
    assert (evento.objeto, evento.tipo_objeto, evento.privilegio) == ("abc123", "sql_warehouse", "CAN_USE")
    assert (evento.identidad_ejecucion, evento.origen_privilegio, evento.resultado) == ("app", "externo", "revocado")


def TestUsuarioEsSiempreElLlamanteAunqueEjecuteLaApp():
    """El usuario se toma de la identidad del llamante; la App solo figura como identidad de ejecución."""
    evento = ConstruirEventoItem(
        accion="procesar_solicitud",
        identidad_llamante=LLAMANTE,
        item=ITEM,
        resultado="otorgado",
        operacion=OPERACION_OTORGAR,
        identidad_ejecucion=IDENTIDAD_EJECUCION_APP,
    )
    assert evento.usuario == "ana.mora@empresa.com"
    assert evento.origen_privilegio is None


def TestEventoSinIdentidadRegistraUsuarioNulo():
    evento = ConstruirEventoItem(
        accion="procesar_solicitud",
        identidad_llamante=None,
        item=ITEM,
        resultado="otorgado",
        operacion=OPERACION_OTORGAR,
        identidad_ejecucion=IDENTIDAD_EJECUCION_LLAMANTE,
    )
    assert evento.usuario is None


@pytest.mark.parametrize(
    "campos",
    [
        {"operacion": "borrar"},
        {"identidad_ejecucion": "otra"},
        {"origen_privilegio": "desconocido"},
    ],
)
def TestValoresFueraDeLoDeclaradoSeRechazan(campos):
    with pytest.raises(ValueError):
        EventoBitacora(accion="x", **campos)


def TestOrigenSoloEnRevocaciones():
    with pytest.raises(ValueError, match="revoc"):
        EventoBitacora(accion="x", operacion=OPERACION_OTORGAR, origen_privilegio=ORIGEN_PRIVILEGIO_APP)


def TestInsercionRemotaIncluyeLosCamposNuevos(tmp_path):
    sesion = SesionRegistro()
    BitacoraEventosRemota(sesion=sesion, configuracion=_Configuracion(tmp_path)).Registrar(
        accion="procesar_lote_revocacion",
        usuario="ana.mora@empresa.com",
        resultado="revocado",
        operacion=OPERACION_REVOCAR,
        principal="Desarrollador",
        tipo_principal="grupo",
        objeto="abc123",
        tipo_objeto="sql_warehouse",
        privilegio="CAN_USE",
        identidad_ejecucion=IDENTIDAD_EJECUCION_APP,
        origen_privilegio=ORIGEN_PRIVILEGIO_EXTERNO,
    )
    sentencia = sesion.sentencias[0]
    assert (
        "(id_evento, marca_tiempo, usuario, accion, detalle, resultado, operacion, principal, "
        "tipo_principal, objeto, tipo_objeto, privilegio, identidad_ejecucion, origen_privilegio)"
    ) in sentencia
    assert "'revocar', 'Desarrollador', 'grupo', 'abc123', 'sql_warehouse', 'CAN_USE', 'app', 'externo')" in sentencia


def TestLiteralesProtegidosEnLaInsercionRemota(tmp_path):
    """Comillas y barras invertidas de los datos no rompen la sentencia."""
    sesion = SesionRegistro()
    BitacoraEventosRemota(sesion=sesion, configuracion=_Configuracion(tmp_path)).Registrar(
        accion="procesar_lote_revocacion",
        principal="o'brien\\",
        objeto="cat.esq.t",
    )
    assert "'o''brien\\\\'" in sesion.sentencias[0]
