"""Índice de origen sobre la bitácora (change `fronted-mejorado-revocar`, tarea 5.5).

Spec `direct-grants-inventory` («Origen de cada privilegio», «Objetos
candidatos») y design.md D4: para cada terna principal-objeto-privilegio se
toma el último evento completado; si es un otorgamiento, el origen es «App»;
si es una revocación o no hay evento, «Externo». La bitácora también aporta
los objetos candidatos, y si no es consultable se informa con un error.
"""

import re

import pytest

from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.inventario.indice_bitacora import ErrorIndiceBitacora, IndiceBitacora
from control_accesos.inventario.modelos import OrigenEntrada

LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
EQUIPO = Principal("Equipo", TipoPrincipal.GRUPO)
TABLA = ObjetoSecurable("control.prod.ventas", TipoObjeto.TABLA_DELTA)
OTRA = ObjetoSecurable("control.prod.otra", TipoObjeto.TABLA_DELTA)
WH = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)


def Evento(momento, operacion, resultado, principal, privilegio, objeto):
    return {
        "marca_tiempo": f"2026-12-04T10:{momento:02d}:00",
        "operacion": operacion,
        "resultado": resultado,
        "principal": principal.identificador,
        "objeto": objeto.identificador,
        "tipo_objeto": objeto.tipo.value,
        "privilegio": privilegio,
    }


class SesionBitacoraFalsa:
    """Sesión SQL con la identidad de la App sobre `bitacora_eventos` en memoria."""

    def __init__(self, eventos=(), fallar=False):
        self.eventos = list(eventos)
        self.fallar = fallar
        self.consultas = []

    def EjecutarParametrizado(self, sentencia, parametros):
        self.consultas.append((sentencia, dict(parametros)))
        if self.fallar:
            raise RuntimeError("PERMISSION_DENIED: User does not have SELECT on bitacora_eventos")
        principales = {v.casefold() for k, v in parametros.items() if re.fullmatch(r"p\d+", k)}
        objetos = {v for k, v in parametros.items() if re.fullmatch(r"o\d+", k)}
        filas = [
            e
            for e in self.eventos
            if (not principales or e["principal"].casefold() in principales) and (not objetos or e["objeto"] in objetos)
        ]
        filas = [e for e in filas if e["operacion"] in ("otorgar", "revocar")]
        filas.sort(key=lambda e: e["marca_tiempo"])
        return [
            [e["principal"], e["objeto"], e["tipo_objeto"], e["privilegio"], e["operacion"], e["resultado"], e["marca_tiempo"]]
            for e in filas
        ]


def _Indice(eventos=(), fallar=False):
    sesion = SesionBitacoraFalsa(eventos, fallar)
    return IndiceBitacora(sesion=sesion, catalogo="control"), sesion


def TestOtorgadoPorLaAppSinRevocacionEsApp():
    grant = ItemGrant(LUIS, "SELECT", TABLA)
    indice, _ = _Indice([Evento(1, "otorgar", "otorgado", LUIS, "SELECT", TABLA)])
    assert indice.Origenes([grant]) == {grant: OrigenEntrada.APP}


def TestSinRegistroEsExterno():
    grant = ItemGrant(LUIS, "SELECT", TABLA)
    indice, _ = _Indice()
    assert indice.Origenes([grant]) == {grant: OrigenEntrada.EXTERNO}


def TestRevocacionPosteriorEsExterno():
    grant = ItemGrant(LUIS, "SELECT", TABLA)
    indice, _ = _Indice(
        [
            Evento(1, "otorgar", "otorgado", LUIS, "SELECT", TABLA),
            Evento(2, "revocar", "revocado", LUIS, "SELECT", TABLA),
        ]
    )
    assert indice.Origenes([grant])[grant] is OrigenEntrada.EXTERNO


def TestIntentosNoCompletadosNoCambianElOrigen():
    grant = ItemGrant(LUIS, "SELECT", TABLA)
    indice, _ = _Indice(
        [
            Evento(1, "otorgar", "otorgado", LUIS, "SELECT", TABLA),
            Evento(2, "revocar", "privilegios_insuficientes", LUIS, "SELECT", TABLA),
            Evento(3, "otorgar", "fallido", LUIS, "MODIFY", TABLA),
        ]
    )
    origenes = indice.Origenes([grant, ItemGrant(LUIS, "MODIFY", TABLA)])
    assert origenes[grant] is OrigenEntrada.APP
    assert origenes[ItemGrant(LUIS, "MODIFY", TABLA)] is OrigenEntrada.EXTERNO


def TestOtorgadoRevocadoYVueltoAOtorgarPorLaApp():
    grant = ItemGrant(LUIS, "SELECT", TABLA)
    indice, _ = _Indice(
        [
            Evento(1, "otorgar", "otorgado", LUIS, "SELECT", TABLA),
            Evento(2, "revocar", "revocado", LUIS, "SELECT", TABLA),
            Evento(3, "otorgar", "otorgado", LUIS, "SELECT", TABLA),
        ]
    )
    assert indice.Origenes([grant])[grant] is OrigenEntrada.APP


def TestCoincidenciaSinDistinguirEscritura():
    grant = ItemGrant(LUIS, "APPLY TAG", TABLA)
    otro = Principal("Luis@Empresa.com", TipoPrincipal.USUARIO)
    indice, _ = _Indice([Evento(1, "otorgar", "otorgado", otro, "APPLY_TAG", TABLA)])
    assert indice.Origenes([grant])[grant] is OrigenEntrada.APP


def TestConsultaParametrizada():
    indice, sesion = _Indice()
    indice.Origenes([ItemGrant(LUIS, "SELECT", TABLA)])
    sentencia, parametros = sesion.consultas[0]
    assert "luis@empresa.com" not in sentencia and "control.prod.ventas" not in sentencia
    assert "control.control_acceso_app.bitacora_eventos" in sentencia
    assert "luis@empresa.com" in parametros.values()


def TestSinGrantsNoConsulta():
    indice, sesion = _Indice()
    assert indice.Origenes([]) == {}
    assert sesion.consultas == []


def TestCandidatosDeUnPrincipal():
    indice, _ = _Indice(
        [
            Evento(1, "otorgar", "otorgado", LUIS, "SELECT", TABLA),
            Evento(2, "otorgar", "otorgado", LUIS, "CAN_USE", WH),
            Evento(3, "otorgar", "otorgado", LUIS, "SELECT", OTRA),
            Evento(4, "revocar", "revocado", LUIS, "SELECT", OTRA),
            Evento(5, "otorgar", "otorgado", EQUIPO, "MODIFY", OTRA),
        ]
    )
    assert indice.ObjetosCandidatos(LUIS) == (TABLA, WH)


def TestCandidatosSinPrincipal():
    indice, _ = _Indice(
        [
            Evento(1, "otorgar", "otorgado", LUIS, "SELECT", TABLA),
            Evento(2, "otorgar", "otorgado", EQUIPO, "CAN_USE", WH),
            Evento(3, "otorgar", "otorgado", LUIS, "SELECT", OTRA),
            Evento(4, "revocar", "revocado", LUIS, "SELECT", OTRA),
        ]
    )
    assert indice.ObjetosCandidatos() == (TABLA, WH)


def TestBitacoraNoConsultableEsUnErrorExplicito():
    indice, _ = _Indice(fallar=True)
    with pytest.raises(ErrorIndiceBitacora, match="PERMISSION_DENIED"):
        indice.Origenes([ItemGrant(LUIS, "SELECT", TABLA)])
    with pytest.raises(ErrorIndiceBitacora):
        indice.ObjetosCandidatos(LUIS)
