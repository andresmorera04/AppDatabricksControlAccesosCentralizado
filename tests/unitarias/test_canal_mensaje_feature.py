"""Mensaje de feature no habilitada (change `compute-grants-mensaje-feature`).

Design D1: texto neutral respecto al tipo de objeto, con la marca
«(feature no habilitada)» y el motivo reportado por el workspace.
"""

import pytest

from control_accesos.canales.errores import ErrorCanal
from control_accesos.canales.reales.canal_control_computo import (
    CanalControlComputo,
)
from control_accesos.dominio.enumeraciones import (
    EstadoItem,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal

MOTIVO = "Serverless access control is not enabled for this workspace."
OBJETO = ObjetoSecurable("sc-1", TipoObjeto.COMPUTO_SERVERLESS)
ITEM = ItemGrant(
    Principal("beneficiario@example.com", TipoPrincipal.USUARIO), "CAN_USE", OBJETO
)


class TransporteSinFeature:
    """Transporte cuya lectura de ACL responde que la feature no está activa."""

    def __init__(self):
        self.escrituras = []

    def LeerAcl(self, recurso, identificador):
        raise ErrorCanal(MOTIVO)

    def EscribirAcl(self, recurso, identificador, entradas):
        self.escrituras.append((recurso, identificador, entradas))


def _ComprobarMensaje(mensaje):
    assert "computo_serverless" in mensaje
    assert "(feature no habilitada)" in mensaje
    assert f"Motivo reportado por el workspace: {MOTIVO}" in mensaje
    assert "Token Permissions API" not in mensaje


def TestElItemReportaUnMensajeNeutralConElMotivo():
    transporte = TransporteSinFeature()

    resultado = CanalControlComputo(transporte).Otorgar(ITEM)

    assert resultado.estado is EstadoItem.FALLIDO
    _ComprobarMensaje(resultado.detalle)
    assert "CAN_USE" in resultado.detalle
    assert transporte.escrituras == []


def TestLaLecturaDeAclReportaElMismoMensaje():
    with pytest.raises(ErrorCanal) as error:
        CanalControlComputo(TransporteSinFeature()).ListarGrantsVigentes(OBJETO)

    _ComprobarMensaje(str(error.value))
