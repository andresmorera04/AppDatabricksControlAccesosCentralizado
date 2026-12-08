"""Revocación e inventario en el modo de canales simulados (change `fronted-mejorado-revocar`, tarea 6.6).

Design.md D7: la ejecución local sin workspace y las pruebas de navegador
corren contra `CrearAplicacionLocalSimulada`. Este módulo da contraparte a
las operaciones del change:

- un **mundo simulado** por proceso (canales simulados con privilegios
  vigentes de ambos planos), para que una revocación se refleje en la
  consulta siguiente;
- un **inventario simulado** que lee esos canales: entradas de ambos planos
  y de ambos orígenes, una fuente con fallo parcial y un aviso de posible
  incompleto, y objetos candidatos con y sin principal;
- el **pipeline real de revocación** sobre esos canales, con un ítem no
  revocable (la propiedad de la App), uno de privilegio propio (el permiso de
  administración del usuario de demostración) y un resultado mixto (un
  privilegio del plano de datos cuya revocación rechaza el canal).
"""

import threading

from control_accesos.autenticacion.simulados import IDENTIFICADOR_USUARIO_DEMO
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
    EscenarioSimulacion,
)
from control_accesos.dominio.enumeraciones import Plano, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.inventario.lector_uc import FuenteFallida
from control_accesos.inventario.modelos import AlcanceDatos, EntradaInventario, OrigenEntrada, ResultadoInventario
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion
from control_accesos.pipeline.pre_flight_revocacion import ClaveDePrivilegio, PreFlightRevocacion
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

ANA = Principal("ana.mora@empresa.com", TipoPrincipal.USUARIO)
BETO = Principal("beto.solis@empresa.com", TipoPrincipal.USUARIO)
ANALISTAS = Principal("analistas", TipoPrincipal.GRUPO)
SP_JOBS = Principal("11111111-2222-3333-4444-555555555555", TipoPrincipal.SERVICE_PRINCIPAL)
DEMO = Principal(IDENTIFICADOR_USUARIO_DEMO, TipoPrincipal.USUARIO)

CLIENTES = ObjetoSecurable("ventas.core.clientes", TipoObjeto.TABLA_DELTA)
PEDIDOS = ObjetoSecurable("ventas.core.pedidos", TipoObjeto.TABLA_DELTA)
CATALOGO_VENTAS = ObjetoSecurable("ventas", TipoObjeto.CATALOGO)
ESQUEMA_CORE = ObjetoSecurable("ventas.core", TipoObjeto.ESQUEMA)
WAREHOUSE = ObjetoSecurable("abc123def456", TipoObjeto.SQL_WAREHOUSE)
APP = ObjetoSecurable("securitymanager", TipoObjeto.DATABRICK_APP)
CLUSTER = ObjetoSecurable("0123-456789-demo", TipoObjeto.COMPUTO_CLASICO)

# Nombres legibles de los objetos del plano de control (tarea 7.11), los
# mismos que usa `DescubrimientoSimulado` en el modo simulado. La App se
# identifica por su nombre: no lleva nombre aparte.
NOMBRES_OBJETOS_CONTROL = {WAREHOUSE: "Warehouse de ventas", CLUSTER: "Cluster de análisis"}

# Privilegios vigentes iniciales por objeto.
PRIVILEGIOS_INICIALES = {
    CATALOGO_VENTAS: [ItemGrant(ANA, "USE CATALOG", CATALOGO_VENTAS), ItemGrant(ANALISTAS, "USE CATALOG", CATALOGO_VENTAS)],
    ESQUEMA_CORE: [ItemGrant(ANA, "USE SCHEMA", ESQUEMA_CORE)],
    CLIENTES: [
        ItemGrant(ANA, "SELECT", CLIENTES),
        ItemGrant(ANA, "MODIFY", CLIENTES),
        ItemGrant(ANALISTAS, "SELECT", CLIENTES),
        ItemGrant(BETO, "SELECT", CLIENTES),
    ],
    PEDIDOS: [ItemGrant(ANA, "SELECT", PEDIDOS), ItemGrant(SP_JOBS, "MODIFY", PEDIDOS)],
    WAREHOUSE: [
        ItemGrant(DEMO, "CAN_MANAGE", WAREHOUSE),
        ItemGrant(ANA, "CAN_USE", WAREHOUSE),
        ItemGrant(SP_JOBS, "CAN_USE", WAREHOUSE),
    ],
    APP: [ItemGrant(DEMO, "IS_OWNER", APP), ItemGrant(ANA, "CAN_USE", APP)],
    CLUSTER: [ItemGrant(BETO, "CAN_ATTACH_TO", CLUSTER)],
}

# Privilegios otorgados por la App según la bitácora simulada.
OTORGADOS_POR_LA_APP = {
    ItemGrant(ANA, "SELECT", CLIENTES),
    ItemGrant(ANA, "USE CATALOG", CATALOGO_VENTAS),
    ItemGrant(ANA, "CAN_USE", WAREHOUSE),
    ItemGrant(BETO, "SELECT", CLIENTES),
}

# El canal rechaza esta revocación: produce el resultado mixto del lote.
REVOCACION_RECHAZADA = ItemGrant(ANA, "MODIFY", CLIENTES)

FUENTE_FALLIDA_SIMULADA = FuenteFallida(
    fuente="volume_privileges",
    tipos=(TipoObjeto.VOLUMEN,),
    motivo="TEMPORARILY_UNAVAILABLE: el warehouse simulado no respondió.",
)
AVISO_INCOMPLETO_SIMULADO = (
    "Se consultaron uno por uno 100 de 140 objetos (máximo configurado: 100); el resultado puede "
    "estar incompleto para el catálogo ventas."
)


def _Clave(grant):
    return (grant.principal.identificador.casefold(), ClaveDePrivilegio(grant.privilegio), grant.objeto)


class MundoSimulado:
    """Privilegios vigentes de demostración compartidos por todas las peticiones."""

    def __init__(self):
        self.canal_datos = CanalDatosSimulado()
        self.canal_control = CanalControlSimulado()
        self.objetos = list(PRIVILEGIOS_INICIALES)
        for objeto, grants in PRIVILEGIOS_INICIALES.items():
            canal = self.canal_datos if objeto.plano is Plano.DATOS else self.canal_control
            canal.ConfigurarGrantsVigentes(objeto, grants)
        self.canal_datos.ConfigurarEscenario(REVOCACION_RECHAZADA, EscenarioSimulacion.PERMISO_DENEGADO)
        self.de_la_app = {_Clave(g) for g in OTORGADOS_POR_LA_APP}
        self.candado = threading.Lock()

    def Vigentes(self, objeto):
        canal = self.canal_datos if objeto.plano is Plano.DATOS else self.canal_control
        return list(canal.ListarGrantsVigentes(objeto))


class InventarioSimulado:
    """Inventario sobre el mundo simulado (el usuario de demostración lo ve todo)."""

    def __init__(self, mundo):
        self._mundo = mundo

    def Consultar(self, identidad_llamante, principal=None, objetos=None, planos=(Plano.DATOS, Plano.CONTROL)):
        if principal is None and not objetos:
            raise ValueError("Indique un principal, uno o varios objetos, o ambos.")
        if identidad_llamante is None:
            return ResultadoInventario()
        pedidos = list(objetos) if objetos else self._mundo.objetos
        entradas = []
        for objeto in pedidos:
            if objeto.plano not in planos:
                continue
            for grant in self._mundo.Vigentes(objeto):
                if principal is not None and grant.principal.identificador.casefold() != principal.identificador.casefold():
                    continue
                origen = OrigenEntrada.APP if _Clave(grant) in self._mundo.de_la_app else OrigenEntrada.EXTERNO
                entradas.append(EntradaInventario.Desde(grant, origen))
        con_datos = Plano.DATOS in planos
        return ResultadoInventario(
            nombres_objetos=self.NombresObjetos(e.grant.objeto for e in entradas),
            entradas=tuple(entradas),
            alcance_datos=AlcanceDatos.TODO,
            fuentes_fallidas=(FUENTE_FALLIDA_SIMULADA,) if con_datos else (),
            tipos_no_consultados=(TipoObjeto.VOLUMEN,) if con_datos else (),
            avisos_incompleto=(AVISO_INCOMPLETO_SIMULADO,) if con_datos else (),
        )

    def ObjetosCandidatos(self, identidad_llamante, principal=None, visibles_uc=None):
        if identidad_llamante is None:
            return ()
        if principal is not None:
            resultado = self.Consultar(identidad_llamante, principal=principal)
            return tuple(dict.fromkeys(e.grant.objeto for e in resultado.entradas))
        return tuple(dict.fromkeys(objeto for _, _, objeto in sorted(self._mundo.de_la_app, key=str)))

    def NombresObjetos(self, objetos):
        """Nombres legibles de los objetos del plano de control indicados."""
        return {o: NOMBRES_OBJETOS_CONTROL[o] for o in objetos if o in NOMBRES_OBJETOS_CONTROL}

    def InvalidarObjeto(self, objeto):
        """Sin caché: el mundo simulado siempre está al día."""


class _OrigenDesdeElMundo:
    def __init__(self, mundo):
        self._mundo = mundo

    def __call__(self, item):
        return "app" if _Clave(item) in self._mundo.de_la_app else "externo"


def CrearPipelineRevocacionSimulado(mundo, configuracion, limite_items_por_lote):
    """Pipeline real de revocación sobre el mundo simulado, con la política de la App."""
    politicas = CrearPoliticasAutoridad(configuracion)
    resolutor = ResolutorPrivilegiosEfectivos(canal_datos=mundo.canal_datos, canal_control=mundo.canal_control)
    return PipelineRevocacion(
        canal_datos=mundo.canal_datos,
        canal_control=mundo.canal_control,
        pre_flight=PreFlightRevocacion(
            canal_datos=mundo.canal_datos,
            canal_control=mundo.canal_control,
            resolutor_privilegios=resolutor,
            politicas=politicas,
        ),
        origen_de=_OrigenDesdeElMundo(mundo),
        limite_items_por_lote=limite_items_por_lote,
    )
