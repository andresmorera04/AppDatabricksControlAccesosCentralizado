"""Matriz limitada a privilegios disponibles de forma general (tarea 7.1, D14)."""

import pytest

from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.matriz.errores import ErrorCombinacionInvalida
from control_accesos.matriz.matriz_privilegios import MATRIZ_PRIVILEGIOS

PRIVILEGIOS_EN_BETA = ("INSERT", "UPDATE", "DELETE")
TIPOS_CON_ESCRITURA = (
    TipoObjeto.CATALOGO,
    TipoObjeto.ESQUEMA,
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
)


@pytest.mark.parametrize("tipo", list(TipoObjeto), ids=lambda t: t.value)
def TestNingunTipoOfreceLosPrivilegiosEnBeta(tipo):
    assert not MATRIZ_PRIVILEGIOS[tipo] & set(PRIVILEGIOS_EN_BETA)


@pytest.mark.parametrize("tipo", TIPOS_CON_ESCRITURA, ids=lambda t: t.value)
def TestLaEscrituraSeOtorgaConModify(tipo):
    assert "MODIFY" in ConsultoraMatrizPrivilegios().ListarOpcionesParaUi(tipo)


@pytest.mark.parametrize("privilegio", PRIVILEGIOS_EN_BETA)
def TestLaSolicitudEnBetaSeRechazaConAlternativas(privilegio):
    with pytest.raises(ErrorCombinacionInvalida) as error:
        ConsultoraMatrizPrivilegios().ValidarCombinacion(
            privilegio, TipoObjeto.TABLA_DELTA
        )

    assert "MODIFY" in str(error.value)


def TestElCatalogoAdmiteExternalUseSchema():
    assert "EXTERNAL USE SCHEMA" in MATRIZ_PRIVILEGIOS[TipoObjeto.CATALOGO]
