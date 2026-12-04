"""Pruebas unitarias del formato de nombre por grupo de tipos (change `fronted-mejorado-seleccion`).

Tarea 2.3 (design.md D3). Spec `name-resolution` - «Formato exigido por tipo
de objeto»: tres partes para Tablas / Vistas, volúmenes y modelos de ML; dos
para esquemas; una para los demás tipos; un nombre con otra cantidad de
partes o con una parte vacía es formato inválido con el formato esperado.
"""

import pytest

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto
from control_accesos.seleccion.formato import (
    FORMATO_POR_GRUPO,
    FormatoDelGrupo,
    ValidadorFormato,
)
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.seleccion.separacion import NormalizadorNombres


class _ConfiguracionFalsa:
    def ObtenerAtributo(self, nombre):
        return {
            "separadores_de_elementos": [",", ";", "|", "\n", "\t"],
            "separadores_de_partes": [".", "/"],
            "maximo_nombres_por_pegado": 200,
            "tamano_lote_resolucion": 50,
        }


@pytest.fixture
def validador():
    return ValidadorFormato(NormalizadorNombres(ReglasSeleccion.DesdeConfiguracion(_ConfiguracionFalsa())))


GRUPOS_DE_TRES_PARTES = (GrupoTipoObjeto.TABLAS_VISTAS, GrupoTipoObjeto.VOLUMEN, GrupoTipoObjeto.MODELO_ML)
GRUPOS_DE_UNA_PARTE = (
    GrupoTipoObjeto.CATALOGO,
    GrupoTipoObjeto.EXTERNAL_LOCATION,
    GrupoTipoObjeto.CONNECTION,
    GrupoTipoObjeto.COMPUTO_CLASICO,
    GrupoTipoObjeto.COMPUTO_SERVERLESS,
    GrupoTipoObjeto.SQL_WAREHOUSE,
    GrupoTipoObjeto.DATABRICK_APP,
    GrupoTipoObjeto.USO_TOKEN,
)


def TestLaTablaCubreTodosLosGrupos():
    """La tabla declarativa de formato tiene una entrada por cada grupo."""
    assert set(FORMATO_POR_GRUPO) == set(GrupoTipoObjeto)


@pytest.mark.parametrize("grupo", GRUPOS_DE_TRES_PARTES)
def TestGruposDeTresPartes(grupo):
    formato = FormatoDelGrupo(grupo)
    assert formato.partes == 3
    assert formato.forma == "catalogo.esquema.objeto"


def TestEsquemaDeDosPartes():
    formato = FormatoDelGrupo(GrupoTipoObjeto.ESQUEMA)
    assert (formato.partes, formato.forma) == (2, "catalogo.esquema")


@pytest.mark.parametrize("grupo", GRUPOS_DE_UNA_PARTE)
def TestGruposDeUnaParte(grupo):
    formato = FormatoDelGrupo(grupo)
    assert (formato.partes, formato.forma) == (1, "nombre")


def TestTablaConNombreCompleto(validador):
    """Scenario: Tabla con nombre completo; formato aceptado."""
    resultado = validador.Validar("ventas.core.clientes", GrupoTipoObjeto.TABLAS_VISTAS)
    assert resultado.valido
    assert resultado.nombre.partes == ("ventas", "core", "clientes")
    assert resultado.motivo is None


def TestTablaSinCatalogoNiEsquema(validador):
    """Scenario: Tabla sin catálogo ni esquema; indica `catalogo.esquema.objeto`."""
    resultado = validador.Validar("clientes", GrupoTipoObjeto.TABLAS_VISTAS)
    assert not resultado.valido
    assert "catalogo.esquema.objeto" in resultado.motivo
    assert resultado.formato_esperado == "catalogo.esquema.objeto"


def TestEsquemaConNombreCompleto(validador):
    """Scenario: Esquema con nombre completo."""
    assert validador.Validar("ventas.core", GrupoTipoObjeto.ESQUEMA).valido


def TestEsquemaConTresPartes(validador):
    """Scenario: Esquema con tres partes; indica `catalogo.esquema`."""
    resultado = validador.Validar("ventas.core.clientes", GrupoTipoObjeto.ESQUEMA)
    assert not resultado.valido
    assert "catalogo.esquema" in resultado.motivo


@pytest.mark.parametrize("grupo", [GrupoTipoObjeto.VOLUMEN, GrupoTipoObjeto.MODELO_ML])
def TestVolumenYModeloDeMl(validador, grupo):
    """Scenario: Volumen y modelo de ML con `catalogo.esquema.nombre`."""
    assert validador.Validar("ventas.core.archivos", grupo).valido


@pytest.mark.parametrize("grupo", GRUPOS_DE_UNA_PARTE)
def TestTipoDeUnSoloNombre(validador, grupo):
    """Scenario: Tipo de un solo nombre; se acepta el nombre simple."""
    assert validador.Validar("Warehouse Principal", grupo).valido


def TestNombreSimpleConPuntoEsValidoEnTiposDeUnaParte(validador):
    """En los tipos de una parte el punto no separa: una external location puede llevarlo."""
    resultado = validador.Validar("ubicacion.cruda", GrupoTipoObjeto.EXTERNAL_LOCATION)
    assert resultado.valido
    assert resultado.nombre.partes == ("ubicacion.cruda",)


@pytest.mark.parametrize("nombre", ["ventas..clientes", ".core.clientes", "ventas.core.", "ventas.``.clientes"])
def TestParteVacia(validador, nombre):
    """Scenario: Parte vacía; formato inválido."""
    resultado = validador.Validar(nombre, GrupoTipoObjeto.TABLAS_VISTAS)
    assert not resultado.valido
    assert "vací" in resultado.motivo


@pytest.mark.parametrize("nombre", ["", "   "])
def TestNombreVacio(validador, nombre):
    assert not validador.Validar(nombre, GrupoTipoObjeto.CATALOGO).valido


def TestBarraInclinadaSeAceptaComoSeparadorDePartes(validador):
    resultado = validador.Validar("ventas/core/facturas", GrupoTipoObjeto.TABLAS_VISTAS)
    assert resultado.valido
    assert resultado.nombre.texto == "ventas.core.facturas"


def TestMensajeNombraElNombreYElTipo(validador):
    resultado = validador.Validar("ventas", GrupoTipoObjeto.ESQUEMA)
    assert "ventas" in resultado.motivo


def TestGrupoEnTextoSeAcepta(validador):
    assert validador.Validar("ventas.core.t", "tablas_vistas").valido
