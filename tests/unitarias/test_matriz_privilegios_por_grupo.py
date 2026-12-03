"""Pruebas unitarias de los privilegios por grupo de tipos (change `fronted-mejorado-seleccion`).

Spec `privilege-matrix` - «Privilegios seleccionables de un grupo de tipos»
(design.md D10, tarea 1.6): la matriz devuelve la unión de los privilegios de
los tipos de un grupo, sin repeticiones ni privilegios ajenos, y la validación
de compatibilidad sigue haciéndose por el tipo real de cada objeto.
"""

import pytest

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.dominio.modelos import TiposDelGrupo
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.matriz.errores import ErrorCombinacionInvalida

TIPOS_TABULARES = (
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
    TipoObjeto.VISTA_SQL,
    TipoObjeto.VISTA_MATERIALIZADA,
)


def TestUnionDePrivilegiosDeTablasVistas():
    """Scenario: Unión de privilegios de Tablas / Vistas, cada uno una sola vez."""
    consultora = ConsultoraMatrizPrivilegios()
    union_esperada = set().union(*(consultora.ObtenerPrivilegios(tipo) for tipo in TIPOS_TABULARES))

    opciones = consultora.ListarOpcionesDelGrupoParaUi(GrupoTipoObjeto.TABLAS_VISTAS)

    assert set(opciones) == union_esperada
    assert len(opciones) == len(set(opciones)), "La unión no debe repetir privilegios"
    assert opciones == sorted(opciones), "El orden debe ser estable (alfabético)"
    # La unión incluye privilegios exclusivos de una variante.
    assert "MODIFY" in opciones and "REFRESH" in opciones


def TestSinPrivilegiosDeOtrosTipos():
    """Scenario: Sin privilegios de otros tipos (catálogos, volúmenes, control)."""
    consultora = ConsultoraMatrizPrivilegios()
    opciones = set(consultora.ObtenerPrivilegiosDelGrupo(GrupoTipoObjeto.TABLAS_VISTAS))

    for ajeno in ("USE CATALOG", "CREATE SCHEMA", "READ VOLUME", "WRITE VOLUME", "CAN_USE", "CAN_MANAGE"):
        assert ajeno not in opciones


def TestPrivilegioDeLaUnionInvalidoParaUnaVariante():
    """Scenario: Privilegio de la unión inválido para una variante (MODIFY en vista SQL)."""
    consultora = ConsultoraMatrizPrivilegios()
    assert "MODIFY" in consultora.ObtenerPrivilegiosDelGrupo(GrupoTipoObjeto.TABLAS_VISTAS)

    assert not consultora.EsCombinacionValida("MODIFY", TipoObjeto.VISTA_SQL)
    with pytest.raises(ErrorCombinacionInvalida) as error:
        consultora.ValidarCombinacion("MODIFY", TipoObjeto.VISTA_SQL)
    mensaje = str(error.value)
    for privilegio in consultora.ObtenerPrivilegios(TipoObjeto.VISTA_SQL):
        assert privilegio in mensaje


@pytest.mark.parametrize(
    "grupo",
    [grupo for grupo in GrupoTipoObjeto if grupo is not GrupoTipoObjeto.TABLAS_VISTAS],
)
def TestGrupoDeUnSoloTipo(grupo):
    """Scenario: Grupo de un solo tipo; la unión son exactamente sus privilegios."""
    consultora = ConsultoraMatrizPrivilegios()
    (tipo,) = TiposDelGrupo(grupo)
    assert consultora.ObtenerPrivilegiosDelGrupo(grupo) == consultora.ObtenerPrivilegios(tipo)


def TestGrupoAceptaElValorEnTexto():
    """Como el resto de la consultora, el grupo se acepta también en texto."""
    consultora = ConsultoraMatrizPrivilegios()
    assert consultora.ObtenerPrivilegiosDelGrupo("tablas_vistas") == consultora.ObtenerPrivilegiosDelGrupo(
        GrupoTipoObjeto.TABLAS_VISTAS
    )


def TestPrivilegioAplicaAlGrupo():
    """EsValidoParaElGrupo: válido si algún tipo del grupo lo declara."""
    consultora = ConsultoraMatrizPrivilegios()
    assert consultora.EsValidoParaElGrupo("refresh", GrupoTipoObjeto.TABLAS_VISTAS)
    assert not consultora.EsValidoParaElGrupo("USE CATALOG", GrupoTipoObjeto.TABLAS_VISTAS)
    assert not consultora.EsValidoParaElGrupo("", GrupoTipoObjeto.TABLAS_VISTAS)


def TestMensajeDePrivilegioFueraDelGrupoListaLaUnion():
    """El mensaje de un privilegio ajeno al grupo nombra el grupo y lista su unión."""
    consultora = ConsultoraMatrizPrivilegios()
    mensaje = consultora.MensajePrivilegioFueraDelGrupo("USE CATALOG", GrupoTipoObjeto.TABLAS_VISTAS)

    assert "USE CATALOG" in mensaje
    assert "tablas_vistas" in mensaje
    for privilegio in consultora.ObtenerPrivilegiosDelGrupo(GrupoTipoObjeto.TABLAS_VISTAS):
        assert privilegio in mensaje


def TestMatrizInyectadaSeRespeta():
    """La consulta por grupo usa la matriz inyectada, sin depender de la declarada."""
    matriz = {
        TipoObjeto.TABLA_DELTA: frozenset({"SELECT", "MODIFY"}),
        TipoObjeto.VISTA_SQL: frozenset({"SELECT"}),
    }
    consultora = ConsultoraMatrizPrivilegios(matriz=matriz)
    assert consultora.ObtenerPrivilegiosDelGrupo(GrupoTipoObjeto.TABLAS_VISTAS) == frozenset({"SELECT", "MODIFY"})
