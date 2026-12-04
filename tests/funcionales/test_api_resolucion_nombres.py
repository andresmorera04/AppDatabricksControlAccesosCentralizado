"""Pruebas funcionales de las operaciones de resolución de nombres.

Change `fronted-mejorado-seleccion`, tarea 5.2 (design.md D4, D5 y D11). Spec
`name-resolution`:

- resultados mixtos, uno por nombre y en el orden recibido;
- máximo de nombres por operación, rechazado sin consultar;
- dos llamantes con visibilidad distinta obtienen resultados distintos;
- la resolución es de solo lectura: no ejecuta nada, solo SELECT, y no exige
  la protección de escritura de permisos;
- un fallo del workspace es «no verificable», distinto de «inexistente».
"""

import re
from types import SimpleNamespace

from _soporte_api import TOKEN_ANA, TOKEN_BETO, MontarApi

from control_accesos.configuracion import ConfiguracionApp
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos
from control_accesos.seleccion.resolucion_principales import ResolutorPrincipales
from control_accesos.seleccion.servicio_resolucion import ServicioResolucionNombres

TABLAS = {("ventas", "core", "clientes"): "MANAGED", ("ventas", "core", "v_clientes"): "VIEW"}


class _Lista:
    def __init__(self, registros, error=None):
        self._registros, self._error = registros, error

    def list(self, **_):
        if self._error is not None:
            raise self._error
        return iter(self._registros)


class _SesionSql:
    """Sesión OBO que solo responde a `information_schema.tables`."""

    def __init__(self, catalogos_con_error=()):
        self.sentencias = []
        self._catalogos_con_error = set(catalogos_con_error)

    def EjecutarParametrizado(self, sentencia, parametros):
        self.sentencias.append(sentencia)
        catalogo = re.search(r"FROM `([^`]+)`", sentencia).group(1)
        if catalogo in self._catalogos_con_error:
            raise RuntimeError("TEMPORARILY_UNAVAILABLE")
        pares = {
            (parametros[f"esquema_{i}"], parametros[f"nombre_{i}"]) for i in range(len(parametros) // 2)
        }
        return [[e, t, tipo] for (c, e, t), tipo in TABLAS.items() if c == catalogo and (e, t) in pares]


class _ScimSp:
    def __init__(self):
        registro = SimpleNamespace
        self.users = _ListaScim([registro(user_name="ana@empresa.com", display_name="Ana")])
        self.groups = _ListaScim([registro(display_name="Equipo de Datos")])
        self.service_principals = _ListaScim([registro(application_id="app-1", display_name="Robot")])


class _ListaScim:
    def __init__(self, registros):
        self._registros = registros

    def list(self, filter=None, **_):
        valores = {valor.casefold() for valor in re.findall(r'eq "([^"]*)"', filter or "")}
        return iter(
            [
                r
                for r in self._registros
                if any(str(v).casefold() in valores for v in vars(r).values() if v)
            ]
        )


def _Fabrica(catalogos_por_token, sesiones):
    """Ana ve el catálogo `ventas`; Beto no ve ninguno."""
    reglas = ReglasSeleccion.DesdeConfiguracion(ConfiguracionApp.Cargar())

    def Fabricar(token):
        sesion = sesiones.setdefault(token, _SesionSql(catalogos_con_error={"roto"}))
        cliente_obo = SimpleNamespace(
            catalogs=_Lista([SimpleNamespace(name=nombre) for nombre in catalogos_por_token.get(token, ())])
        )
        return ServicioResolucionNombres(
            resolutor_principales=ResolutorPrincipales(reglas=reglas, cliente_sp=_ScimSp()),
            resolutor_objetos=ResolutorObjetos(reglas=reglas, cliente_obo=cliente_obo, sesion_sql=sesion),
        )

    return Fabricar


def _Entorno(sesiones=None):
    sesiones = {} if sesiones is None else sesiones
    return MontarApi(fabrica_resolucion=_Fabrica({TOKEN_ANA: ("ventas", "roto")}, sesiones)), sesiones


def _ResolverObjetos(entorno, nombres, token=TOKEN_ANA, grupo="tablas_vistas"):
    return entorno.cliente.post(
        entorno.Ruta("ruta_resolucion_objetos"),
        json={"grupo": grupo, "nombres": nombres},
        headers=entorno.Encabezados(token=token),
    )


def TestResultadosMixtosEnElOrdenRecibido():
    entorno, _ = _Entorno()
    respuesta = _ResolverObjetos(entorno, ["ventas.core.v_clientes", "ventas.core.nada", "clientes"])
    assert respuesta.status_code == 200
    resultados = respuesta.json()["resultados"]
    assert [r["nombre"] for r in resultados] == ["ventas.core.v_clientes", "ventas.core.nada", "clientes"]
    assert [r["estado"] for r in resultados] == ["valido", "inexistente", "formato_invalido"]
    assert resultados[0]["elemento"] == {"tipo": "vista_sql", "identificador": "ventas.core.v_clientes"}
    assert resultados[1]["elemento"] is None and resultados[1]["motivo"]


def TestPrincipalsDeTiposMixtos():
    entorno, _ = _Entorno()
    respuesta = entorno.cliente.post(
        entorno.Ruta("ruta_resolucion_principales"),
        json={"nombres": ["ana@empresa.com", "Equipo de Datos", "robot", "nadie"]},
        headers=entorno.Encabezados(),
    )
    resultados = respuesta.json()["resultados"]
    assert [r["estado"] for r in resultados] == ["valido", "valido", "valido", "inexistente"]
    assert [r["elemento"]["tipo"] for r in resultados[:3]] == ["usuario", "grupo", "service_principal"]
    assert resultados[2]["etiqueta"] == "app-1 (Robot)"


def TestMaximoPorOperacionSinConsultar():
    entorno, sesiones = _Entorno()
    maximo = entorno.configuracion.ObtenerAtributo("seleccion_por_nombres")["maximo_nombres_por_pegado"]
    respuesta = _ResolverObjetos(entorno, [f"ventas.core.t{i}" for i in range(maximo + 1)])
    assert respuesta.status_code == 422
    assert str(maximo) in respuesta.json()["mensaje"]
    assert all(not sesion.sentencias for sesion in sesiones.values())


def TestDosLlamantesConVisibilidadDistinta():
    entorno, _ = _Entorno()
    (ana,) = _ResolverObjetos(entorno, ["ventas.core.clientes"]).json()["resultados"]
    (beto,) = _ResolverObjetos(entorno, ["ventas.core.clientes"], token=TOKEN_BETO).json()["resultados"]
    assert ana["estado"] == "valido"
    assert beto["estado"] == "inexistente"


def TestSoloLecturaSinProteccionDeEscritura():
    """Sin la marca de escritura y sin ejecutar nada: solo SELECT."""
    entorno, sesiones = _Entorno()
    respuesta = _ResolverObjetos(entorno, ["ventas.core.clientes"])
    assert respuesta.status_code == 200
    assert entorno.ejecucion.solicitudes == []
    for sesion in sesiones.values():
        assert all(sentencia.lstrip().upper().startswith("SELECT") for sentencia in sesion.sentencias)


def TestNoVerificableDistintoDeInexistente():
    entorno, _ = _Entorno()
    resultados = _ResolverObjetos(entorno, ["roto.core.t", "ventas.core.nada"]).json()["resultados"]
    assert [r["estado"] for r in resultados] == ["no_verificable", "inexistente"]


def TestGrupoInvalidoSeRechaza():
    entorno, _ = _Entorno()
    assert _ResolverObjetos(entorno, ["x"], grupo="tabla_delta").status_code == 422


def TestExigeIdentidad():
    entorno, _ = _Entorno()
    respuesta = entorno.cliente.post(
        entorno.Ruta("ruta_resolucion_objetos"), json={"grupo": "catalogo", "nombres": ["ventas"]}
    )
    assert respuesta.status_code == 401
