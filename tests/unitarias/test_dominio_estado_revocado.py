"""Pruebas unitarias del estado `revocado` (change `fronted-mejorado-revocar`, tarea 2.1).

Cubren el delta de `grant-domain-model` «Resultado por ítem» (design.md D2):
el resultado admite el estado final `revocado`, tiene su fábrica propia, y un
estado fuera de la enumeración sigue rechazándose listando los válidos.
"""

import pytest

from control_accesos.dominio.enumeraciones import EstadoItem, TipoObjeto, TipoPrincipal
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal, ResultadoItem


def _Item():
    return ItemGrant(
        principal=Principal(identificador="ana.mora@empresa.com", tipo=TipoPrincipal.USUARIO),
        privilegio="SELECT",
        objeto=ObjetoSecurable(identificador="ventas.core.clientes", tipo=TipoObjeto.TABLA_DELTA),
    )


def TestEstadoRevocadoAdmitido():
    """El estado `revocado` es un valor válido del resultado por ítem."""
    resultado = ResultadoItem(item=_Item(), estado="revocado", detalle=None)
    assert resultado.estado is EstadoItem.REVOCADO


def TestFabricaRevocadoConservaElItem():
    """`ResultadoItem.Revocado` produce el estado con la referencia completa al ítem."""
    item = _Item()
    resultado = ResultadoItem.Revocado(item)
    assert resultado.estado is EstadoItem.REVOCADO
    assert resultado.item == item
    assert resultado.detalle is None


def TestFabricaRevocadoAdmiteDetalle():
    """El resultado revocado puede llevar un detalle opcional (por ejemplo, la verificación)."""
    resultado = ResultadoItem.Revocado(_Item(), detalle="Verificado: el privilegio ya no figura.")
    assert resultado.detalle == "Verificado: el privilegio ya no figura."


def TestEstadoFueraDeLaEnumeracionRechazado():
    """Un estado desconocido se rechaza nombrando el recibido y los válidos, incluido `revocado`."""
    with pytest.raises(ErrorDominio) as error:
        ResultadoItem(item=_Item(), estado="retirado", detalle=None)
    assert "'retirado'" in str(error.value)
    assert "revocado" in str(error.value)
