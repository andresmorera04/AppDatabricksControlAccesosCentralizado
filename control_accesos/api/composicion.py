"""Composición de producción de los servicios del API (change `fronted-mejorado-base`).

Construye con clientes reales los servicios que `CrearAplicacion` recibe por
inyección. Reglas:

- Los clientes con la identidad de la App solo se crean cuando hacen falta:
  para la marca, únicamente si el logo es local (Volumes o `abfss`). Así la
  App arranca en local y en las pruebas de navegador sin credenciales del
  workspace cuando el logo es remoto.
- La bitácora de errores se crea de forma diferida, en el primer registro, y
  un fallo al crearla o al escribir nunca detiene la App (spec
  `audit-logging`, «Degradación controlada ante fallo de la propia bitácora»).
"""

import os
import sys
import threading

from control_accesos.api.identidad import FabricaServicioIdentidadDatabricks
from control_accesos.bitacora.escritores_remotos import BitacoraErroresRemota
from control_accesos.canales.reales.sesion_sql_remota import SesionSqlRemota
from control_accesos.marca.configuracion_marca import ConfiguracionMarca
from control_accesos.marca.servicio import CrearServicioMarca
from control_accesos.ui.fabrica_contexto import DescubrirWarehouseServerless
from control_accesos.ui.fabrica_contexto_broker import CrearClienteWorkspaceSp

# Identificador del módulo para trazas locales.
MODULO_COMPOSICION = "api.composicion"

# Atributos de la configuración que fijan el warehouse de la App.
ATRIBUTO_ID_WAREHOUSE = "id_warehouse"
ATRIBUTO_VARIABLE_ENTORNO_ID_WAREHOUSE = "variable_entorno_id_warehouse"


def ResolverIdWarehouseApp(configuracion, entorno=None):
    """Id del SQL warehouse que usa la identidad de la App, o None.

    Orden: la propiedad `id_warehouse` y, si está vacía, su variable de
    entorno (la inyecta el recurso SQL warehouse de la App).

    Args:
        configuracion (ConfiguracionApp): configuración cargada.
        entorno (Mapping | None): variables de entorno; None usa las del proceso.

    Returns:
        str | None: id del warehouse, o None si no está configurado.
    """
    entorno = os.environ if entorno is None else entorno
    id_configurado = str(configuracion.ObtenerAtributo(ATRIBUTO_ID_WAREHOUSE) or "").strip()
    if id_configurado:
        return id_configurado
    variable = configuracion.ObtenerAtributo(ATRIBUTO_VARIABLE_ENTORNO_ID_WAREHOUSE)
    return str(entorno.get(variable) or "").strip() or None


class RegistradorErroresDiferido:
    """Bitácora de errores que se crea en el primer registro.

    Envuelve la bitácora remota con la identidad de la App. El warehouse sale
    de la propiedad `id_warehouse`, de su variable de entorno o, como último
    recurso, del primer warehouse serverless visible para la App (el mismo
    criterio que la vertical, design.md D13 de `ui-uso-real`). Si no hay
    warehouse o el cliente no puede crearse, el error se deja en la salida
    local y la App continúa.
    """

    def __init__(self, configuracion, fabrica_cliente=CrearClienteWorkspaceSp, entorno=None):
        """Inicializa el registrador diferido.

        Args:
            configuracion (ConfiguracionApp): configuración cargada.
            fabrica_cliente (callable): crea el cliente con la identidad de la App.
            entorno (Mapping | None): variables de entorno.
        """
        self._configuracion = configuracion
        self._fabrica_cliente = fabrica_cliente
        self._entorno = entorno
        self._candado = threading.Lock()
        self._bitacora = None
        self._no_disponible = False

    def _Bitacora(self):
        """Crea la bitácora remota la primera vez; None si no es posible."""
        with self._candado:
            if self._bitacora is None and not self._no_disponible:
                try:
                    cliente = self._fabrica_cliente()
                    id_warehouse = ResolverIdWarehouseApp(
                        self._configuracion, self._entorno
                    ) or DescubrirWarehouseServerless(cliente)
                    if id_warehouse is None:
                        self._no_disponible = True
                        return None
                    sesion = SesionSqlRemota(
                        api_ejecucion=cliente.statement_execution,
                        warehouse_id=id_warehouse,
                        token=None,
                    )
                    self._bitacora = BitacoraErroresRemota(
                        sesion=sesion, configuracion=self._configuracion
                    )
                except Exception as excepcion:  # noqa: BLE001 - degradación controlada
                    self._no_disponible = True
                    print(
                        f"[{MODULO_COMPOSICION}] No se pudo crear la bitácora de "
                        f"errores: {type(excepcion).__name__}.",
                        file=sys.stderr,
                    )
            return self._bitacora

    def Registrar(self, excepcion, modulo, usuario=None, contexto="", marca_tiempo=None):
        """Registra el error si la bitácora está disponible; si no, en la salida local."""
        bitacora = self._Bitacora()
        if bitacora is None:
            print(f"[{modulo}] {type(excepcion).__name__}: {excepcion}", file=sys.stderr)
            return None
        return bitacora.Registrar(
            excepcion, modulo, usuario=usuario, contexto=contexto, marca_tiempo=marca_tiempo
        )


def CrearServicioMarcaProduccion(configuracion, fabrica_cliente=CrearClienteWorkspaceSp, entorno=None):
    """Compone el servicio de marca con los clientes reales que necesite.

    Args:
        configuracion (ConfiguracionApp): configuración cargada.
        fabrica_cliente (callable): crea el cliente con la identidad de la App.
        entorno (Mapping | None): variables de entorno.

    Si el logo es local y el cliente de la App no puede crearse, la marca se
    compone igualmente y el logo degrada al nombre de la aplicación.

    Returns:
        ServicioMarca: servicio de marca de producción.
    """
    registrador = RegistradorErroresDiferido(configuracion, fabrica_cliente, entorno)
    marca = ConfiguracionMarca.DesdeConfiguracion(configuracion)
    cliente_app, sesion_sql_app = None, None
    if marca.logo is not None and marca.logo.tipo != "remoto":
        try:
            cliente_app = fabrica_cliente()
        except Exception as excepcion:  # noqa: BLE001 - el logo nunca detiene el arranque
            # Sin cliente de la App (por ejemplo, sin credenciales en una ejecución
            # local) el logo local degrada al nombre de la aplicación, como exige la
            # spec `ui-branding`. Solo se informa el tipo: el mensaje del SDK podría
            # contener credenciales.
            print(
                f"[{MODULO_COMPOSICION}] No se pudo crear el cliente de la App para leer el "
                f"logo: {type(excepcion).__name__}. Se mostrará el nombre de la aplicación.",
                file=sys.stderr,
            )
        id_warehouse = ResolverIdWarehouseApp(configuracion, entorno)
        if cliente_app is not None and marca.logo.tipo == "abfss" and id_warehouse is not None:
            sesion_sql_app = SesionSqlRemota(
                api_ejecucion=cliente_app.statement_execution,
                warehouse_id=id_warehouse,
                token=None,
            )
    return CrearServicioMarca(
        configuracion,
        cliente_app=cliente_app,
        sesion_sql_app=sesion_sql_app,
        registrador_errores=registrador,
    )


# Atributo que selecciona los servicios simulados (desarrollo y pruebas).
ATRIBUTO_MODO_CANALES_SIMULADOS = "modo_canales_simulados"


def CrearDependenciasAplicacion(configuracion, fabrica_cliente=CrearClienteWorkspaceSp, entorno=None):
    """Servicios que `CrearAplicacion` recibe, según el modo configurado.

    Args:
        configuracion (ConfiguracionApp): configuración cargada.
        fabrica_cliente (callable): crea el cliente con la identidad de la App.
        entorno (Mapping | None): variables de entorno.

    Returns:
        dict: argumentos con nombre para `CrearAplicacion`.
    """
    if configuracion.ObtenerAtributo(ATRIBUTO_MODO_CANALES_SIMULADOS) is True:
        from control_accesos.api.simulados import FabricaIdentidadSimulada, FabricaVerticalSimulada
        from control_accesos.marca.servicio import CrearServicioMarca

        return {
            "servicio_marca": CrearServicioMarca(configuracion),
            "fabrica_servicio_identidad": FabricaIdentidadSimulada(configuracion=configuracion),
            "fabrica_vertical": FabricaVerticalSimulada(configuracion),
        }

    registrador = RegistradorErroresDiferido(configuracion, fabrica_cliente, entorno)
    return {
        "servicio_marca": CrearServicioMarcaProduccion(configuracion, fabrica_cliente, entorno),
        "fabrica_servicio_identidad": FabricaServicioIdentidadDatabricks(
            configuracion, registrador_errores=registrador
        ),
        "registrador_errores": registrador,
    }
