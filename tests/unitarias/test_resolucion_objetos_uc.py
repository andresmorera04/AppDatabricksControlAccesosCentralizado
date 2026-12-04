"""Pruebas unitarias de la resolución de objetos de Unity Catalog (change `fronted-mejorado-seleccion`).

Tareas 3.1 y 3.2 (design.md D4). Spec `name-resolution`:

- «Existencia comprobada contra el workspace y no contra los listados»;
- «Tipo real de los objetos de Tablas / Vistas»;
- «Resolución con la visibilidad del llamante»: todo va con la credencial
  OBO; lo que el llamante no ve (incluido un catálogo) resulta inexistente;
- consultas parametrizadas: un nombre pegado nunca se concatena en el SQL, y
  el catálogo del `FROM` sale del listado de catálogos visibles, entrecomillado.
"""

import pytest

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos
from control_accesos.seleccion.resultados import EstadoResolucion
from _soporte_resolucion import ClienteUcFalso, Reglas, SesionSqlFalsa

TABLAS = {
    ("ventas", "core", "clientes"): "MANAGED",
    ("ventas", "core", "pedidos"): "EXTERNAL",
    ("ventas", "core", "v_clientes"): "VIEW",
    ("ventas", "core", "mv_ventas"): "MATERIALIZED_VIEW",
    ("ventas", "core", "st_eventos"): "STREAMING_TABLE",
    ("ventas", "core", "foranea"): "FOREIGN",
    ("finanzas", "oro", "balances"): "MANAGED",
}


def _Resolutor(sesion=None, cliente=None):
    return ResolutorObjetos(
        reglas=Reglas(),
        cliente_obo=cliente or ClienteUcFalso(catalogos=("ventas", "finanzas")),
        sesion_sql=sesion or SesionSqlFalsa(tablas=TABLAS),
    )


def _Estados(resultados):
    return [resultado.estado for resultado in resultados]


class TestTablasYVistas:
    """Resolución del grupo «Tablas / Vistas» con su tipo real."""

    def TestVistaMaterializadaConSuTipoReal(self):
        """Scenario: Vista materializada."""
        (resultado,) = _Resolutor().Resolver(["ventas.core.mv_ventas"], GrupoTipoObjeto.TABLAS_VISTAS)
        assert resultado.estado is EstadoResolucion.VALIDO
        assert resultado.elemento.tipo is TipoObjeto.VISTA_MATERIALIZADA
        assert resultado.elemento.identificador == "ventas.core.mv_ventas"

    def TestMezclaDeVariantesCadaUnaConSuTipo(self):
        """Scenario: Mezcla de variantes (tabla delta, vista SQL, streaming table)."""
        resultados = _Resolutor().Resolver(
            ["ventas.core.clientes", "ventas.core.v_clientes", "ventas.core.st_eventos", "ventas.core.pedidos"],
            GrupoTipoObjeto.TABLAS_VISTAS,
        )
        assert _Estados(resultados) == [EstadoResolucion.VALIDO] * 4
        assert [resultado.elemento.tipo for resultado in resultados] == [
            TipoObjeto.TABLA_DELTA,
            TipoObjeto.VISTA_SQL,
            TipoObjeto.STREAMING_TABLE,
            TipoObjeto.TABLA_DELTA,
        ]

    def TestObjetoDeOtroTipoEsInexistenteParaTablasVistas(self):
        """Scenario: Objeto de otro tipo; un volumen no es una tabla o vista."""
        sesion = SesionSqlFalsa(tablas=TABLAS, volumenes={("ventas", "core", "archivos")})
        (resultado,) = _Resolutor(sesion=sesion).Resolver(["ventas.core.archivos"], GrupoTipoObjeto.TABLAS_VISTAS)
        assert resultado.estado is EstadoResolucion.INEXISTENTE
        assert "tabla o vista" in resultado.motivo

    def TestTablaDeTipoNoSoportadoEsInexistente(self):
        """Una tabla foránea (table_type no tabular del dominio) no se resuelve como tabla o vista."""
        (resultado,) = _Resolutor().Resolver(["ventas.core.foranea"], GrupoTipoObjeto.TABLAS_VISTAS)
        assert resultado.estado is EstadoResolucion.INEXISTENTE

    def TestDistintaEscrituraDeMayusculasDevuelveElNombreCanonico(self):
        """Scenario (normalización): `Ventas.Core.Clientes` resuelve a `ventas.core.clientes`."""
        (resultado,) = _Resolutor().Resolver(["Ventas.Core.Clientes"], GrupoTipoObjeto.TABLAS_VISTAS)
        assert resultado.estado is EstadoResolucion.VALIDO
        assert resultado.elemento.identificador == "ventas.core.clientes"
        assert resultado.nombre == "Ventas.Core.Clientes"

    def TestBarraInclinadaSeResuelveComoPunto(self):
        """Scenario (normalización): `ventas/core/pedidos` se comprueba como `ventas.core.pedidos`."""
        (resultado,) = _Resolutor().Resolver(["ventas/core/pedidos"], GrupoTipoObjeto.TABLAS_VISTAS)
        assert resultado.estado is EstadoResolucion.VALIDO
        assert resultado.elemento.identificador == "ventas.core.pedidos"

    def TestTablaInexistente(self):
        """Scenario: Nombre inexistente."""
        (resultado,) = _Resolutor().Resolver(["ventas.core.no_existe"], GrupoTipoObjeto.TABLAS_VISTAS)
        assert resultado.estado is EstadoResolucion.INEXISTENTE

    def TestObjetoFueraDelLimiteDeListado(self):
        """Scenario: Objeto existente fuera del límite de listado; se consulta por nombre."""
        tablas = {("ventas", "grande", f"t{indice:04d}"): "MANAGED" for indice in range(1000)}
        (resultado,) = _Resolutor(sesion=SesionSqlFalsa(tablas=tablas)).Resolver(
            ["ventas.grande.t0999"], GrupoTipoObjeto.TABLAS_VISTAS
        )
        assert resultado.estado is EstadoResolucion.VALIDO

    def TestUnaConsultaPorCatalogoYLote(self):
        """Los nombres se agrupan por catálogo y por lotes de `tamano_lote_resolucion` (3)."""
        sesion = SesionSqlFalsa(tablas=TABLAS)
        nombres = [f"ventas.core.t{indice}" for indice in range(4)] + ["finanzas.oro.balances"]
        _Resolutor(sesion=sesion).Resolver(nombres, GrupoTipoObjeto.TABLAS_VISTAS)
        catalogos_consultados = [sentencia.split("FROM ")[1].split(".")[0] for sentencia, _ in sesion.consultas]
        assert sorted(catalogos_consultados) == ["`finanzas`", "`ventas`", "`ventas`"]

    def TestNombresRepetidosSeConsultanUnaVezYConservanElOrden(self):
        sesion = SesionSqlFalsa(tablas=TABLAS)
        resultados = _Resolutor(sesion=sesion).Resolver(
            ["ventas.core.clientes", "VENTAS.CORE.CLIENTES", "ventas.core.no_existe"], GrupoTipoObjeto.TABLAS_VISTAS
        )
        assert _Estados(resultados) == [
            EstadoResolucion.VALIDO,
            EstadoResolucion.VALIDO,
            EstadoResolucion.INEXISTENTE,
        ]
        assert [resultado.nombre for resultado in resultados] == [
            "ventas.core.clientes",
            "VENTAS.CORE.CLIENTES",
            "ventas.core.no_existe",
        ]
        (sentencia, parametros) = sesion.consultas[0]
        assert len(parametros) == 4, "Dos pares (esquema, nombre) distintos"


class TestCatalogos:
    """Catálogos inexistentes o invisibles y resolución de catálogos."""

    def TestCatalogoInexistenteHaceInexistentesSusNombresSinConsultar(self):
        """Un catálogo que el llamante no ve deja sus nombres como inexistentes, sin error ni consulta."""
        sesion = SesionSqlFalsa(tablas=TABLAS)
        resultados = _Resolutor(sesion=sesion).Resolver(
            ["secreto.core.nominas", "ventas.core.clientes"], GrupoTipoObjeto.TABLAS_VISTAS
        )
        assert _Estados(resultados) == [EstadoResolucion.INEXISTENTE, EstadoResolucion.VALIDO]
        assert all("secreto" not in sentencia for sentencia, _ in sesion.consultas)

    def TestCatalogosPorNombre(self):
        resultados = _Resolutor().Resolver(["VENTAS", "otro"], GrupoTipoObjeto.CATALOGO)
        assert _Estados(resultados) == [EstadoResolucion.VALIDO, EstadoResolucion.INEXISTENTE]
        assert resultados[0].elemento.identificador == "ventas"
        assert resultados[0].elemento.tipo is TipoObjeto.CATALOGO


class TestEsquemasYVolumenes:
    def TestEsquemaConNombreCompleto(self):
        sesion = SesionSqlFalsa(esquemas={("ventas", "core"), ("ventas", "stg")})
        resultados = _Resolutor(sesion=sesion).Resolver(["ventas.core", "ventas.oro"], GrupoTipoObjeto.ESQUEMA)
        assert _Estados(resultados) == [EstadoResolucion.VALIDO, EstadoResolucion.INEXISTENTE]
        assert resultados[0].elemento.tipo is TipoObjeto.ESQUEMA
        assert resultados[0].elemento.identificador == "ventas.core"

    def TestVolumen(self):
        sesion = SesionSqlFalsa(volumenes={("ventas", "core", "archivos")})
        (resultado,) = _Resolutor(sesion=sesion).Resolver(["ventas.core.archivos"], GrupoTipoObjeto.VOLUMEN)
        assert resultado.estado is EstadoResolucion.VALIDO
        assert resultado.elemento.tipo is TipoObjeto.VOLUMEN


class TestSeguridadDeLaConsulta:
    """Ningún nombre pegado se concatena en el SQL."""

    @pytest.mark.parametrize(
        "malicioso",
        [
            "ventas.core.x' OR '1'='1",
            "ventas.core.x; DROP TABLE ventas.core.clientes --",
            "ventas.`core`.`x` UNION SELECT 1",
        ],
    )
    def TestNombreMaliciosoSoloViajaComoParametro(self, malicioso):
        sesion = SesionSqlFalsa(tablas=TABLAS)
        (resultado,) = _Resolutor(sesion=sesion).Resolver([malicioso], GrupoTipoObjeto.TABLAS_VISTAS)
        assert resultado.estado in (EstadoResolucion.INEXISTENTE, EstadoResolucion.FORMATO_INVALIDO)
        for sentencia, _ in sesion.consultas:
            assert "OR '1'" not in sentencia
            assert "DROP" not in sentencia
            assert "UNION" not in sentencia

    def TestCatalogoConAcentoGraveSeEntrecomillaEscapado(self):
        """El catálogo del FROM, tomado del listado visible, se entrecomilla escapando los acentos graves."""
        cliente = ClienteUcFalso(catalogos=("raro`cat",))
        sesion = SesionSqlFalsa(tablas={("raro`cat", "core", "t"): "MANAGED"})
        (resultado,) = _Resolutor(sesion=sesion, cliente=cliente).Resolver(
            ["`raro``cat`.core.t"], GrupoTipoObjeto.TABLAS_VISTAS
        )
        assert any("`raro``cat`.information_schema" in sentencia for sentencia, _ in sesion.consultas)
        assert resultado.estado is EstadoResolucion.VALIDO

    def TestLaResolucionNoEjecutaSentenciasDeEscritura(self):
        """Scenario: Resolución de solo lectura; solo SELECT sobre information_schema."""
        sesion = SesionSqlFalsa(tablas=TABLAS)
        _Resolutor(sesion=sesion).Resolver(["ventas.core.clientes", "ventas.core.v_clientes"], GrupoTipoObjeto.TABLAS_VISTAS)
        assert sesion.consultas
        for sentencia, _ in sesion.consultas:
            assert sentencia.lstrip().upper().startswith("SELECT")
            assert "GRANT" not in sentencia.upper() and "REVOKE" not in sentencia.upper()
