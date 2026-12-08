"""Pruebas funcionales de la resolución de objetos sin tipo (change `fronted-mejorado-revocar`, tarea 6.2).

Delta de `name-resolution`: un tipo, ambiguo entre tipos, inexistente,
formato inválido, no visible, fallo de un tipo como no verificable y máximo
de nombres. Con el `ResolutorObjetos` real sobre dobles sin red.
"""

import re
from types import SimpleNamespace

from _soporte_api import TOKEN_ANA, TOKEN_BETO, MontarApi

from control_accesos.canales.reales.descubrimiento_control import ObjetoControlDescubierto
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos
from control_accesos.seleccion.resolucion_principales import ResolutorPrincipales
from control_accesos.seleccion.servicio_resolucion import ServicioResolucionNombres

TABLAS = {("ventas", "core", "clientes"): "MANAGED"}
ESQUEMAS = {"ventas": {"core"}}


class _Lista:
    def __init__(self, registros, error=None):
        self._registros, self._error = registros, error

    def list(self, **_):
        if self._error is not None:
            raise self._error
        return iter(self._registros)


class _SesionSql:
    """Sesión OBO con tablas, volúmenes, esquemas y external locations."""

    def __init__(self, volumenes_fallan=False):
        self.sentencias = []
        self.volumenes_fallan = volumenes_fallan

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        return []

    def EjecutarParametrizado(self, sentencia, parametros):
        self.sentencias.append(sentencia)
        catalogo = re.search(r"FROM `([^`]+)`", sentencia).group(1)
        if "information_schema.volumes" in sentencia:
            if self.volumenes_fallan:
                raise RuntimeError("TEMPORARILY_UNAVAILABLE")
            return []
        if "information_schema.schemata" in sentencia:
            pedidos = set(parametros.values())
            return [[e] for e in ESQUEMAS.get(catalogo, ()) if e in pedidos]
        pares = {(parametros[f"esquema_{i}"], parametros[f"nombre_{i}"]) for i in range(len(parametros) // 2)}
        return [[e, t, tipo] for (c, e, t), tipo in TABLAS.items() if c == catalogo and (e, t) in pares]


class _DescubridorControl:
    def ListarClusters(self):
        return ()

    def ListarServerless(self):
        return ()

    def ListarWarehouses(self):
        return (ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, "abc123", "ventas"),)

    def ListarApps(self):
        return ()

    def ListarUsoTokens(self):
        return ()


def _Entorno(volumenes_fallan=False):
    reglas = ReglasSeleccion.DesdeConfiguracion(ConfiguracionApp.Cargar())
    sesiones = {}

    def Fabricar(token):
        sesion = sesiones.setdefault(token, _SesionSql(volumenes_fallan))
        catalogos = ("ventas",) if token == TOKEN_ANA else ()
        cliente_obo = SimpleNamespace(
            catalogs=_Lista([SimpleNamespace(name=n) for n in catalogos]),
            connections=_Lista([]),
            registered_models=_Lista([]),
        )
        return ServicioResolucionNombres(
            resolutor_principales=ResolutorPrincipales(reglas=reglas, cliente_sp=None),
            resolutor_objetos=ResolutorObjetos(
                reglas=reglas, cliente_obo=cliente_obo, sesion_sql=sesion, descubridor_control=_DescubridorControl()
            ),
            reglas=reglas,
        )

    return MontarApi(fabrica_resolucion=Fabricar), sesiones


def _Resolver(entorno, nombres, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_resolucion_objetos_sin_tipo"), json={"nombres": nombres}, headers=entorno.Encabezados(token)
    )


def TestUnTipoAmbiguoInexistenteYFormatoInvalido():
    entorno, _ = _Entorno()
    respuesta = _Resolver(entorno, ["ventas.core.clientes", "ventas.core", "ventas", "ventas.core.nada", "a.b.c.d"])
    assert respuesta.status_code == 200
    resultados = respuesta.json()["resultados"]
    assert [r["estado"] for r in resultados] == ["valido", "valido", "ambiguo", "inexistente", "formato_invalido"]
    assert resultados[0]["elemento"] == {"tipo": "tabla_delta", "identificador": "ventas.core.clientes"}
    assert resultados[1]["elemento"] == {"tipo": "esquema", "identificador": "ventas.core"}
    assert {c["tipo"] for c in resultados[2]["candidatos"]} == {"catalogo", "sql_warehouse"}


def TestNoVisibleEsInexistente():
    entorno, _ = _Entorno()
    (resultado,) = _Resolver(entorno, ["ventas.core.clientes"], token=TOKEN_BETO).json()["resultados"]
    assert resultado["estado"] == "inexistente"


def TestFalloDeUnTipoNoVerificable():
    entorno, _ = _Entorno(volumenes_fallan=True)
    nada, tabla = _Resolver(entorno, ["ventas.core.nada", "ventas.core.clientes"]).json()["resultados"]
    assert nada["estado"] == "no_verificable" and nada["motivo"]
    assert tabla["estado"] == "valido"


def TestMaximoSinConsultar():
    entorno, sesiones = _Entorno()
    maximo = entorno.configuracion.ObtenerAtributo("seleccion_por_nombres")["maximo_nombres_por_pegado"]
    respuesta = _Resolver(entorno, [f"ventas.core.t{i}" for i in range(maximo + 1)])
    assert respuesta.status_code == 422 and str(maximo) in respuesta.json()["mensaje"]
    assert all(not s.sentencias for s in sesiones.values())


def TestSoloLecturaYExigeIdentidad():
    entorno, sesiones = _Entorno()
    assert _Resolver(entorno, ["ventas.core.clientes"]).status_code == 200
    assert all(s.lstrip().upper().startswith(("SELECT", "SHOW")) for sesion in sesiones.values() for s in sesion.sentencias)
    respuesta = entorno.cliente.post(entorno.Ruta("ruta_resolucion_objetos_sin_tipo"), json={"nombres": ["ventas"]})
    assert respuesta.status_code == 401
