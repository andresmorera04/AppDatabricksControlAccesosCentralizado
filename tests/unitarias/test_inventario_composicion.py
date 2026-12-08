"""Composición del inventario (change `fronted-mejorado-revocar`, tarea 6.1).

Caché de permisos del plano de control compartida por el proceso, filtro de
candidatos del plano de datos por resolución OBO (sin revelar lo no visible)
y respaldo del detector por SDK con la identidad de la App.
"""

from types import SimpleNamespace

from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.dominio.modelos import GrupoDeTipo, ObjetoSecurable
from control_accesos.inventario.composicion import CacheProceso, CrearServicioInventario, FiltroVisiblesUc
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.seleccion.resultados import EstadoResolucion

TABLA = ObjetoSecurable("ventas.core.clientes", TipoObjeto.TABLA_DELTA)
OCULTA = ObjetoSecurable("otro.core.oculta", TipoObjeto.TABLA_DELTA)
ESQUEMA = ObjetoSecurable("ventas.core", TipoObjeto.ESQUEMA)


class ResolutorFalso:
    def __init__(self, visibles, fallar_grupo=None):
        self.visibles, self.fallar_grupo, self.llamadas = set(visibles), fallar_grupo, []

    def Resolver(self, nombres, grupo):
        self.llamadas.append((tuple(nombres), grupo))
        if grupo == self.fallar_grupo:
            raise RuntimeError("TEMPORARILY_UNAVAILABLE")
        resultados = []
        for nombre in nombres:
            objeto = next((o for o in self.visibles if o.identificador == nombre), None)
            estado = EstadoResolucion.VALIDO if objeto else EstadoResolucion.INEXISTENTE
            resultados.append(SimpleNamespace(estado=estado, elemento=objeto))
        return resultados


def TestFiltroVisiblesUcDescartaLoNoVisibleYAgrupaPorTipo():
    resolutor = ResolutorFalso({TABLA, ESQUEMA})
    assert FiltroVisiblesUc(resolutor)([TABLA, OCULTA, ESQUEMA]) == [TABLA, ESQUEMA]
    assert len(resolutor.llamadas) == 2


def TestFiltroVisiblesUcSinResolucionNoRevela():
    filtro = FiltroVisiblesUc(ResolutorFalso({TABLA}, fallar_grupo=GrupoDeTipo(TABLA.tipo)))
    assert filtro([TABLA]) == []


def TestCacheCompartidaPorElProceso():
    configuracion = ConfiguracionApp.Cargar()
    assert CacheProceso(configuracion) is CacheProceso(configuracion)


class SesionMetastoreCaida:
    def EjecutarParametrizado(self, sentencia, parametros):
        raise RuntimeError("PERMISSION_DENIED")


def TestServicioCompuestoConRespaldoDelDetectorPorSdk():
    configuracion = ConfiguracionApp.Cargar()
    cliente_app = SimpleNamespace(metastores=SimpleNamespace(summary=lambda: SimpleNamespace(owner="ana@empresa.com")))
    servicio = CrearServicioInventario(
        configuracion,
        sesion_sql_llamante=SesionMetastoreCaida(),
        canal_datos_llamante=object(),
        canal_control_app=object(),
        descubridor_control=object(),
        sesion_sql_app=SesionMetastoreCaida(),
        politicas=CrearPoliticasAutoridad(configuracion),
        cliente_app=cliente_app,
    )
    from control_accesos.autenticacion.modelos import IdentidadLlamante
    from control_accesos.dominio.enumeraciones import TipoPrincipal
    from control_accesos.dominio.modelos import Principal

    identidad = IdentidadLlamante(principal=Principal("ana@empresa.com", TipoPrincipal.USUARIO))
    assert servicio._detector.Evaluar(identidad).es_administrador
    assert servicio._lector_control._cache is CacheProceso(configuracion)


def TestInventarioDiferidoSeComponeEnElPrimerUso():
    from control_accesos.inventario.composicion import InventarioDiferido

    llamadas = []

    class Servicio:
        def Consultar(self, identidad, **opciones):
            return ("consulta", identidad, opciones)

    def Fabrica():
        llamadas.append(1)
        return Servicio()

    diferido = InventarioDiferido(Fabrica)
    assert llamadas == []
    assert diferido.Consultar("ana", principal=None) == ("consulta", "ana", {"principal": None})
    diferido.Consultar("ana")
    assert llamadas == [1]
