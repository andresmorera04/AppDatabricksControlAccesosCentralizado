"""Pruebas funcionales del listado mixto, el aviso de recorte y la búsqueda remota.

Change `fronted-mejorado-seleccion`, tarea 5.3 (design.md D6 y D11). Specs:

- `grant-management-ui` - «Fallo parcial del listado de principals» y
  «Tipo de objeto unificado Tablas / Vistas» (listado por grupo con el tipo
  real de cada objeto);
- `smart-selector` - listados truncados: el listado lo indica y la búsqueda
  remota encuentra en el workspace lo que no estaba cargado, con consultas
  parametrizadas (el texto nunca se concatena en el SQL).
"""

import re
from types import SimpleNamespace

from _soporte_api import TOKEN_ANA, DescubrimientoFalso, MontarApi

from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.seleccion.busqueda import BuscadorObjetos, BuscadorPrincipales, ServicioBusquedaOpciones

TABLAS = [("core", f"clientes_{i}", "MANAGED") for i in range(5)] + [("core", "resumen", "VIEW")]


class _Lista:
    def __init__(self, registros):
        self._registros = registros

    def list(self, **_):
        return iter(self._registros)


class _ListaScimContiene:
    """SCIM con `co` (contiene) sobre los atributos del filtro."""

    def __init__(self, registros, error=None):
        self._registros, self._error = registros, error
        self.filtros = []

    def list(self, filter=None, **_):
        self.filtros.append(filter)
        if self._error is not None:
            raise self._error
        clausulas = re.findall(r'(\w+) co "((?:[^"\\]|\\.)*)"', filter or "")
        mapa = {"userName": "user_name", "displayName": "display_name", "applicationId": "application_id"}
        return iter(
            [
                r
                for r in self._registros
                if any(valor.casefold() in str(getattr(r, mapa[a], "") or "").casefold() for a, valor in clausulas)
            ]
        )


class _SesionSql:
    def __init__(self):
        self.consultas = []

    def EjecutarParametrizado(self, sentencia, parametros):
        self.consultas.append((sentencia, dict(parametros)))
        patron = parametros["patron"].strip("%").replace("!_", "_").replace("!%", "%").replace("!!", "!")
        return [
            [esquema, tabla, tipo]
            for esquema, tabla, tipo in TABLAS
            if esquema == parametros["esquema"] and patron in tabla
        ]


def _Busqueda(sesion, error_grupos=None, limite=3):
    registro = SimpleNamespace
    cliente_sp = SimpleNamespace(
        users=_ListaScimContiene([registro(user_name=f"ana{i}@empresa.com", display_name="Ana") for i in range(5)]),
        groups=_ListaScimContiene([registro(display_name="Analistas")], error=error_grupos),
        service_principals=_ListaScimContiene([registro(application_id="app-1", display_name="Analitica Bot")]),
    )
    cliente_obo = SimpleNamespace(catalogs=_Lista([SimpleNamespace(name="ventas")]))
    return ServicioBusquedaOpciones(
        buscador_principales=BuscadorPrincipales(cliente_sp=cliente_sp, limite=limite),
        buscador_objetos=BuscadorObjetos(cliente_obo=cliente_obo, sesion_sql=sesion, limite=limite),
    )


def _Entorno(descubrimiento=None, sesion=None, **opciones):
    sesion = sesion or _SesionSql()
    return MontarApi(descubrimiento=descubrimiento, fabrica_busqueda=lambda token: _Busqueda(sesion, **opciones)), sesion


class TestListadoDePrincipals:
    def TestSinTipoDevuelveLosTresTipos(self):
        descubrimiento = DescubrimientoFalso(
            service_principals=(Principal("app-1", TipoPrincipal.SERVICE_PRINCIPAL),)
        )
        entorno, _ = _Entorno(descubrimiento)
        datos = entorno.cliente.get(entorno.Ruta("ruta_principales"), headers=entorno.Encabezados()).json()
        assert [opcion["tipo"] for opcion in datos["opciones"]] == ["usuario", "grupo", "service_principal"]
        assert datos["truncado"] is False
        assert datos["tipos_fallidos"] == []

    def TestFalloParcialInformaElTipoYOfreceLosDemas(self):
        """Scenario: Fallo parcial del listado de principals."""
        entorno, _ = _Entorno(DescubrimientoFalso(tipos_fallidos=(TipoPrincipal.GRUPO,)))
        datos = entorno.cliente.get(entorno.Ruta("ruta_principales"), headers=entorno.Encabezados()).json()
        assert [opcion["tipo"] for opcion in datos["opciones"]] == ["usuario"]
        assert datos["tipos_fallidos"] == ["grupo"]

    def TestUnFalloParcialNoSeGuardaEnCache(self):
        descubrimiento = DescubrimientoFalso(tipos_fallidos=(TipoPrincipal.GRUPO,))
        entorno, _ = _Entorno(descubrimiento)
        for _ in range(2):
            entorno.cliente.get(entorno.Ruta("ruta_principales"), headers=entorno.Encabezados())
        assert descubrimiento.llamadas.count("principales_mixtos") == 2

    def TestListadoCompletoSeGuardaEnCacheCompartida(self):
        descubrimiento = DescubrimientoFalso()
        entorno, _ = _Entorno(descubrimiento)
        for _ in range(2):
            entorno.cliente.get(entorno.Ruta("ruta_principales"), headers=entorno.Encabezados())
        assert descubrimiento.llamadas.count("principales_mixtos") == 1

    def TestListadoTruncadoLoIndica(self):
        entorno, _ = _Entorno(DescubrimientoFalso(truncado=True))
        datos = entorno.cliente.get(entorno.Ruta("ruta_principales"), headers=entorno.Encabezados()).json()
        assert datos["truncado"] is True

    def TestConTipoSigueFuncionando(self):
        entorno, _ = _Entorno()
        datos = entorno.cliente.get(
            entorno.Ruta("ruta_principales"), params={"tipo_principal": "grupo"}, headers=entorno.Encabezados()
        ).json()
        assert [opcion["tipo"] for opcion in datos["opciones"]] == ["grupo"]


class TestListadoDeObjetos:
    def TestListadoIndicaElRecorte(self):
        entorno, _ = _Entorno(DescubrimientoFalso(truncado=True))
        datos = entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados()).json()
        assert datos["truncado"] is True

    def TestListadoPorGrupoTablasVistasConElTipoReal(self):
        """Scenario: Tablas / Vistas lista las cuatro variantes con su tipo real."""
        entorno, _ = _Entorno()
        datos = entorno.cliente.get(
            entorno.Ruta("ruta_objetos"),
            params={"grupo": "tablas_vistas", "catalogo": "ventas", "esquema": "core"},
            headers=entorno.Encabezados(),
        ).json()
        assert [(o["tipo"], o["identificador"]) for o in datos["opciones"]] == [
            ("tabla_delta", "ventas.core.clientes"),
            ("vista_sql", "ventas.core.resumen"),
        ]
        assert datos["truncado"] is False

    def TestGrupoSinContenedoresExigidosSeRechaza(self):
        entorno, _ = _Entorno()
        respuesta = entorno.cliente.get(
            entorno.Ruta("ruta_objetos"), params={"grupo": "tablas_vistas"}, headers=entorno.Encabezados()
        )
        assert respuesta.status_code == 422

    def TestSinTipoNiGrupoSeRechaza(self):
        entorno, _ = _Entorno()
        assert entorno.cliente.get(entorno.Ruta("ruta_objetos"), headers=entorno.Encabezados()).status_code == 422


class TestBusquedaRemota:
    def TestBusquedaDePrincipalsPorContenidoConFalloParcial(self):
        entorno, _ = _Entorno(error_grupos=RuntimeError("SCIM 503"))
        datos = entorno.cliente.get(
            entorno.Ruta("ruta_busqueda_principales"), params={"texto": "anal"}, headers=entorno.Encabezados()
        ).json()
        assert [(o["tipo"], o["etiqueta"]) for o in datos["opciones"]] == [
            ("service_principal", "app-1 (Analitica Bot)")
        ]
        assert datos["tipos_fallidos"] == ["grupo"]

    def TestBusquedaDePrincipalsTruncadaAlTope(self):
        entorno, _ = _Entorno()
        datos = entorno.cliente.get(
            entorno.Ruta("ruta_busqueda_principales"), params={"texto": "ana"}, headers=entorno.Encabezados()
        ).json()
        assert len([o for o in datos["opciones"] if o["tipo"] == "usuario"]) == 3
        assert datos["truncado"] is True

    def TestBusquedaDeTablasVistasParametrizada(self):
        """Encuentra lo que no estaba cargado; el texto viaja solo como parámetro."""
        entorno, sesion = _Entorno()
        datos = entorno.cliente.get(
            entorno.Ruta("ruta_busqueda_objetos"),
            params={"grupo": "tablas_vistas", "texto": "resu", "catalogo": "ventas", "esquema": "core"},
            headers=entorno.Encabezados(),
        ).json()
        assert [(o["tipo"], o["identificador"]) for o in datos["opciones"]] == [("vista_sql", "ventas.core.resumen")]
        (sentencia, parametros) = sesion.consultas[0]
        assert "resu" not in sentencia
        assert parametros["patron"] == "%resu%"
        assert sentencia.lstrip().upper().startswith("SELECT")

    def TestComodinesDelTextoSeEscapan(self):
        entorno, sesion = _Entorno()
        entorno.cliente.get(
            entorno.Ruta("ruta_busqueda_objetos"),
            params={"grupo": "tablas_vistas", "texto": "a_b%", "catalogo": "ventas", "esquema": "core"},
            headers=entorno.Encabezados(),
        )
        assert sesion.consultas[0][1]["patron"] == "%a!_b!%%"

    def TestBusquedaDeCatalogos(self):
        entorno, _ = _Entorno()
        datos = entorno.cliente.get(
            entorno.Ruta("ruta_busqueda_objetos"), params={"grupo": "catalogo", "texto": "ven"}, headers=entorno.Encabezados()
        ).json()
        assert [o["identificador"] for o in datos["opciones"]] == ["ventas"]

    def TestTextoMasCortoQueElMinimoSeRechaza(self):
        entorno, _ = _Entorno()
        minimo = entorno.configuracion.ObtenerAtributo("busqueda_remota")["longitud_minima_texto"]
        respuesta = entorno.cliente.get(
            entorno.Ruta("ruta_busqueda_principales"), params={"texto": "a" * (minimo - 1)}, headers=entorno.Encabezados()
        )
        assert respuesta.status_code == 422

    def TestBusquedaExigeIdentidad(self):
        entorno, _ = _Entorno()
        assert entorno.cliente.get(entorno.Ruta("ruta_busqueda_principales"), params={"texto": "ana"}).status_code == 401
