"""Resolución de objetos sin tipo (change `fronted-mejorado-revocar`, tarea 6.2).

Delta de `name-resolution` y design.md D7: los nombres se agrupan por
cantidad de partes y se resuelven contra cada grupo de tipo de ese formato,
con una pasada por grupo compatible (no por nombre).
"""

import pytest

from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.dominio.modelos import ObjetoSecurable
from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.seleccion.resolucion_sin_tipo import ResolutorObjetosSinTipo
from control_accesos.seleccion.resultados import EstadoResolucion, ResultadoResolucion

TABLA = ObjetoSecurable("ventas.core.clientes", TipoObjeto.TABLA_DELTA)
ESQUEMA = ObjetoSecurable("ventas.core", TipoObjeto.ESQUEMA)
CATALOGO = ObjetoSecurable("ventas", TipoObjeto.CATALOGO)
WAREHOUSE = ObjetoSecurable("abc123", TipoObjeto.SQL_WAREHOUSE)


class ResolutorPorGrupo:
    """Resolutor con objetos existentes por grupo; registra cada pasada."""

    def __init__(self, existentes, grupos_con_fallo=()):
        self.existentes = existentes
        self.grupos_con_fallo = set(grupos_con_fallo)
        self.pasadas = []
        self.maximos = []

    def ValidarMaximo(self, nombres):
        self.maximos.append(list(nombres))
        if len({n.strip().casefold() for n in nombres}) > 3:
            raise ErrorSeleccionNombres("Se recibieron 4 nombres y el máximo por operación es 3.")

    def Resolver(self, nombres, grupo):
        self.pasadas.append((grupo, tuple(nombres)))
        resultados = []
        for nombre in nombres:
            if grupo in self.grupos_con_fallo:
                resultados.append(ResultadoResolucion.NoVerificable(nombre, "error del workspace"))
                continue
            clave = nombre.replace("`", "").casefold()
            objeto = next((o for o in self.existentes.get(grupo, ()) if o.identificador.casefold() == clave or (o.tipo is TipoObjeto.SQL_WAREHOUSE and clave == "ventas")), None)
            if objeto is None:
                resultados.append(ResultadoResolucion.Inexistente(nombre, "no existe"))
            else:
                resultados.append(ResultadoResolucion.Valido(nombre, objeto, objeto.identificador))
        return resultados


def _Resolutor(existentes, **opciones):
    reglas = ReglasSeleccion.DesdeConfiguracion(ConfiguracionApp.Cargar())
    base = ResolutorPorGrupo(existentes, **opciones)
    return ResolutorObjetosSinTipo(resolutor_objetos=base, reglas=reglas), base


def TestTresPartesQueEsUnaTabla():
    resolutor, base = _Resolutor({GrupoTipoObjeto.TABLAS_VISTAS: [TABLA]})
    (resultado,) = resolutor.Resolver(["ventas.core.clientes"])
    assert resultado.estado is EstadoResolucion.VALIDO and resultado.elemento == TABLA
    assert {g for g, _ in base.pasadas} == {GrupoTipoObjeto.TABLAS_VISTAS, GrupoTipoObjeto.VOLUMEN, GrupoTipoObjeto.MODELO_ML}


def TestDosPartesEsquema():
    resolutor, base = _Resolutor({GrupoTipoObjeto.ESQUEMA: [ESQUEMA]})
    (resultado,) = resolutor.Resolver(["ventas.core"])
    assert resultado.elemento == ESQUEMA
    assert [g for g, _ in base.pasadas] == [GrupoTipoObjeto.ESQUEMA]


def TestNombreSimpleDeTiposDistintosEsAmbiguo():
    resolutor, _ = _Resolutor({GrupoTipoObjeto.CATALOGO: [CATALOGO], GrupoTipoObjeto.SQL_WAREHOUSE: [WAREHOUSE]})
    (resultado,) = resolutor.Resolver(["ventas"])
    assert resultado.estado is EstadoResolucion.AMBIGUO
    assert {c.elemento.tipo for c in resultado.candidatos} == {TipoObjeto.CATALOGO, TipoObjeto.SQL_WAREHOUSE}


def TestNingunTipoEsInexistente():
    resolutor, _ = _Resolutor({})
    (resultado,) = resolutor.Resolver(["ventas.core.nada"])
    assert resultado.estado is EstadoResolucion.INEXISTENTE and resultado.motivo


def TestCuatroPartesFormatoInvalidoConFormatosAdmitidos():
    resolutor, base = _Resolutor({})
    (resultado,) = resolutor.Resolver(["a.b.c.d"])
    assert resultado.estado is EstadoResolucion.FORMATO_INVALIDO
    assert "catalogo.esquema.objeto" in resultado.motivo and "catalogo.esquema" in resultado.motivo
    assert base.pasadas == []


def TestParteVaciaFormatoInvalido():
    resolutor, _ = _Resolutor({})
    (resultado,) = resolutor.Resolver(["ventas..clientes"])
    assert resultado.estado is EstadoResolucion.FORMATO_INVALIDO


def TestFalloDeUnTipoNoVerificableYLosDemasConservanSuResultado():
    resolutor, _ = _Resolutor({GrupoTipoObjeto.ESQUEMA: [ESQUEMA]}, grupos_con_fallo={GrupoTipoObjeto.VOLUMEN})
    nada, esquema = resolutor.Resolver(["ventas.core.nada", "ventas.core"])
    assert nada.estado is EstadoResolucion.NO_VERIFICABLE and nada.motivo
    assert esquema.estado is EstadoResolucion.VALIDO


def TestFalloDeUnTipoConCoincidenciaEnOtroEsValido():
    resolutor, _ = _Resolutor({GrupoTipoObjeto.TABLAS_VISTAS: [TABLA]}, grupos_con_fallo={GrupoTipoObjeto.VOLUMEN})
    (resultado,) = resolutor.Resolver(["ventas.core.clientes"])
    assert resultado.estado is EstadoResolucion.VALIDO


def TestUnaPasadaPorGrupoNoPorNombre():
    resolutor, base = _Resolutor({})
    resolutor.Resolver(["a.b.c", "a.b.d", "x"])
    pasadas_tablas = [n for g, n in base.pasadas if g is GrupoTipoObjeto.TABLAS_VISTAS]
    assert pasadas_tablas == [("a.b.c", "a.b.d")]


def TestOrdenRecibidoYDuplicados():
    resolutor, _ = _Resolutor({GrupoTipoObjeto.ESQUEMA: [ESQUEMA]})
    resultados = resolutor.Resolver(["ventas.core", "x.y.z.w", "VENTAS.CORE"])
    assert [r.nombre for r in resultados] == ["ventas.core", "x.y.z.w", "VENTAS.CORE"]
    assert [r.estado for r in resultados] == [EstadoResolucion.VALIDO, EstadoResolucion.FORMATO_INVALIDO, EstadoResolucion.VALIDO]


def TestMaximoSinConsultar():
    resolutor, base = _Resolutor({})
    with pytest.raises(ErrorSeleccionNombres, match="máximo"):
        resolutor.Resolver(["a", "b", "c", "d"])
    assert base.pasadas == []
