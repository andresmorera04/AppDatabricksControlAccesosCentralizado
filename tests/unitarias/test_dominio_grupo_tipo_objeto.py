"""Pruebas unitarias del grupo de tipos de objeto (change `fronted-mejorado-seleccion`).

Spec `grant-domain-model`, requisito «Grupo de tipos de objeto» (design.md D3):
el grupo «Tablas / Vistas» reúne los cuatro tipos tabulares, cada uno de los
demás tipos forma un grupo por sí mismo y la pertenencia a un grupo no cambia
el tipo real del objeto ni su plano. Tarea 1.1.
"""

import pytest

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, Plano, TipoObjeto
from control_accesos.dominio.modelos import (
    MAPA_TIPO_OBJETO_A_GRUPO,
    GrupoDeTipo,
    MismoGrupoDeTipo,
    ObjetoSecurable,
    TiposDelGrupo,
)

# Los cuatro tipos tabulares que la interfaz presenta como «Tablas / Vistas».
TIPOS_TABULARES = (
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
    TipoObjeto.VISTA_SQL,
    TipoObjeto.VISTA_MATERIALIZADA,
)

# Tipos que no son tabulares: cada uno forma su propio grupo.
TIPOS_NO_TABULARES = tuple(tipo for tipo in TipoObjeto if tipo not in TIPOS_TABULARES)


def TestGrupoTablasVistasContieneLosCuatroTiposTabulares():
    """«Tablas / Vistas» contiene exactamente tabla delta, streaming table, vista SQL y vista materializada."""
    assert set(TiposDelGrupo(GrupoTipoObjeto.TABLAS_VISTAS)) == set(TIPOS_TABULARES)


@pytest.mark.parametrize("tipo", TIPOS_TABULARES)
def TestCadaTipoTabularPerteneceATablasVistas(tipo):
    """Cada tipo tabular se resuelve al grupo «Tablas / Vistas»."""
    assert GrupoDeTipo(tipo) is GrupoTipoObjeto.TABLAS_VISTAS


@pytest.mark.parametrize("tipo", TIPOS_NO_TABULARES)
def TestCadaTipoNoTabularFormaSuPropioGrupo(tipo):
    """Un tipo no tabular forma un grupo de un solo tipo: él mismo."""
    grupo = GrupoDeTipo(tipo)
    assert grupo is not GrupoTipoObjeto.TABLAS_VISTAS
    assert TiposDelGrupo(grupo) == (tipo,)


def TestMapaCubreTodosLosTiposDeObjeto():
    """El mapa declarativo tipo -> grupo cubre los 15 tipos sin excepción."""
    assert set(MAPA_TIPO_OBJETO_A_GRUPO) == set(TipoObjeto)


def TestTodoGrupoTieneAlMenosUnTipo():
    """Ningún grupo queda vacío: cada miembro de la enumeración agrupa algún tipo."""
    for grupo in GrupoTipoObjeto:
        assert TiposDelGrupo(grupo), f"El grupo {grupo.value} no contiene tipos"


def TestTablaDeltaYVistaMaterializadaSonDelMismoTipo():
    """Scenario: Tipos de un mismo grupo (tabla delta y vista materializada)."""
    assert MismoGrupoDeTipo([TipoObjeto.TABLA_DELTA, TipoObjeto.VISTA_MATERIALIZADA])


def TestTablaDeltaYVolumenSonDeTiposDistintos():
    """Scenario: Tipos de grupos distintos (tabla delta y volumen)."""
    assert not MismoGrupoDeTipo([TipoObjeto.TABLA_DELTA, TipoObjeto.VOLUMEN])


def TestUnSoloTipoEsSiempreDelMismoGrupo():
    """Una colección con un único tipo cumple la regla de un único grupo."""
    assert MismoGrupoDeTipo([TipoObjeto.SQL_WAREHOUSE, TipoObjeto.SQL_WAREHOUSE])


def TestTipoRealYPlanoConservados():
    """Scenario: Tipo real conservado; la pertenencia al grupo no cambia tipo ni plano."""
    objeto = ObjetoSecurable(identificador="ventas.core.v_clientes", tipo=TipoObjeto.VISTA_SQL)
    assert GrupoDeTipo(objeto.tipo) is GrupoTipoObjeto.TABLAS_VISTAS
    assert objeto.tipo is TipoObjeto.VISTA_SQL
    assert objeto.plano is Plano.DATOS


def TestValoresDelGrupoEnEspanol():
    """El valor del grupo tabular está en español y en snake_case."""
    assert GrupoTipoObjeto.TABLAS_VISTAS.value == "tablas_vistas"


def TestGrupoDeTipoAceptaElValorEnTexto():
    """GrupoDeTipo acepta el valor en texto del tipo, como el resto del dominio."""
    assert GrupoDeTipo("vista_sql") is GrupoTipoObjeto.TABLAS_VISTAS
