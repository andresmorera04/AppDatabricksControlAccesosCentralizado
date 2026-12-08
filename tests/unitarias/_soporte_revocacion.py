"""Dobles compartidos por las pruebas de revocación (change `fronted-mejorado-revocar`).

Construyen, sin conexión externa, los colaboradores del pipeline de
revocación: identidades de llamante, políticas de autoridad como las de la
App, canales simulados con privilegios vigentes y un registrador de eventos
espía.
"""

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import Plano, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.pipeline.pre_flight_revocacion import PreFlightRevocacion
from control_accesos.resolucion.politicas import (
    PoliticaAdministracion,
    PoliticaDecisionDelegada,
    PoliticasAutoridad,
)
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

CATALOGO = ObjetoSecurable("control", TipoObjeto.CATALOGO)
ESQUEMA = ObjetoSecurable("control.produccion", TipoObjeto.ESQUEMA)
TABLA = ObjetoSecurable("control.produccion.ventas", TipoObjeto.TABLA_DELTA)
WAREHOUSE = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
APP = ObjetoSecurable("mi-app", TipoObjeto.DATABRICK_APP)

ANA = Principal("ana@empresa.com", TipoPrincipal.USUARIO)
LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
DESARROLLADOR = Principal("Desarrollador", TipoPrincipal.GRUPO)
OPERADORES = Principal("Operadores", TipoPrincipal.GRUPO)


def Identidad(principal=ANA, grupos=()):
    """Identidad del llamante con los grupos indicados (por nombre)."""
    return IdentidadLlamante(
        principal=principal,
        grupos=tuple(Grupo(identificador=f"id-{nombre}", nombre=nombre) for nombre in grupos),
    )


def Item(principal, privilegio, objeto):
    return ItemGrant(principal=principal, privilegio=privilegio, objeto=objeto)


def Politicas():
    """Políticas como las de la App: datos delegada, control por administración."""
    return PoliticasAutoridad(
        {
            Plano.DATOS: PoliticaDecisionDelegada(["MANAGE", "ALL PRIVILEGES"]),
            Plano.CONTROL: PoliticaAdministracion(["CAN_MANAGE", "IS_OWNER"], "admins"),
        }
    )


class CanalQueCuenta:
    """Mezcla que cuenta las lecturas de privilegios vigentes por objeto."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.lecturas = []
        self.fallos_lectura = {}

    def FallarLectura(self, objeto, error):
        self.fallos_lectura[objeto] = error

    def ListarGrantsVigentes(self, objeto):
        self.lecturas.append(objeto)
        if objeto in self.fallos_lectura:
            raise self.fallos_lectura[objeto]
        return super().ListarGrantsVigentes(objeto)


class CanalDatos(CanalQueCuenta, CanalDatosSimulado):
    pass


class CanalControl(CanalQueCuenta, CanalControlSimulado):
    pass


def Canales(datos=None, control=None):
    """Canales simulados con privilegios vigentes (objeto -> lista de ítems)."""
    canal_datos, canal_control = CanalDatos(), CanalControl()
    for objeto, grants in (datos or {}).items():
        canal_datos.ConfigurarGrantsVigentes(objeto, grants)
    for objeto, grants in (control or {}).items():
        canal_control.ConfigurarGrantsVigentes(objeto, grants)
    return canal_datos, canal_control


def CrearPreFlight(canal_datos, canal_control, grupos_de_principal=None):
    resolutor = ResolutorPrivilegiosEfectivos(canal_datos=canal_datos, canal_control=canal_control)
    return PreFlightRevocacion(
        canal_datos=canal_datos,
        canal_control=canal_control,
        resolutor_privilegios=resolutor,
        politicas=Politicas(),
        grupos_de_principal=grupos_de_principal,
    )


class RegistradorEventos:
    """Registrador de eventos espía con la firma de los escritores de bitácora."""

    def __init__(self, fallar=False):
        self.eventos = []
        self._fallar = fallar

    def Registrar(
        self,
        accion,
        usuario=None,
        detalle=None,
        resultado=None,
        marca_tiempo=None,
        operacion=None,
        principal=None,
        tipo_principal=None,
        objeto=None,
        tipo_objeto=None,
        privilegio=None,
        identidad_ejecucion=None,
        origen_privilegio=None,
    ):
        if self._fallar:
            raise RuntimeError("bitácora caída")
        self.eventos.append(
            {
                "accion": accion,
                "usuario": usuario,
                "detalle": detalle,
                "resultado": resultado,
                "operacion": operacion,
                "principal": principal,
                "tipo_principal": tipo_principal,
                "objeto": objeto,
                "tipo_objeto": tipo_objeto,
                "privilegio": privilegio,
                "identidad_ejecucion": identidad_ejecucion,
                "origen_privilegio": origen_privilegio,
            }
        )


class RegistradorErrores:
    def __init__(self):
        self.errores = []

    def Registrar(self, excepcion, modulo=None, contexto=None):
        self.errores.append((excepcion, modulo, contexto))
