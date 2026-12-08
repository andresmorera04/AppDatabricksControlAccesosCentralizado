"""Autorizador de las escrituras del modo broker (design.md D2).

Change `app-broker-identidad-ejecucion`, capability `app-broker-grants`.

Es el cerrojo que cierra el modelo broker: aunque el service principal de la App
PUEDA ejecutar cualquier escritura de ACL del plano de control (rol Workspace
admin + entitlements, design.md D5), ninguna escritura se ejecuta sin validar
previamente, en la MISMA acción, que el llamante posee el privilegio efectivo que
autoriza esa operación (spec `app-broker-grants` - "Autorización por llamante
previa a toda ejecución elevada").

Cómo funciona:

- la autoridad del llamante se resuelve leyendo la ACL con el canal del
  service principal (el `ResolutorPrivilegiosEfectivos` inyectado), que empareja
  los otorgamientos con la identidad y los grupos del llamante;
- la regla es la de la política de autoridad del plano de control, la misma que
  usan la previsualización y el pre-flight (change `ui-uso-real`, design.md D4):
  nivel de administración directo o heredado, o pertenencia al grupo de
  administradores del workspace;
- el plano de datos nunca se ejecuta por el broker: sus grants usan la
  credencial del llamante;
- la escritura se DELEGA al canal del SP solo tras validar esa autoridad; sin
  autoridad se lanza `ErrorPrivilegiosInsuficientes` (que el contrato traduce a
  resultado bloqueado por ítem) y la operación NO llega al workspace;
- cada escritura re-valida (re-resuelve) en el momento de ejecutarse: los
  privilegios vigentes se releen, no se cachean entre previsualización y
  confirmación (TOCTOU, spec - "Revalidación al confirmar");
- no existe estado compartido entre llamantes: el autorizador no guarda
  cache de autoridad alguna (spec - "Aislamiento entre llamantes").
"""

from control_accesos.canales.contratos import CanalControl
from control_accesos.canales.errores import ErrorPrivilegiosInsuficientes
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import Plano
from control_accesos.resolucion.modelos import PRIVILEGIO_AUTORIZADOR_POR_PLANO
from control_accesos.resolucion.politicas import (
    CrearPoliticasAutoridad,
    DecisionAutoridad,
)

# Identificador del módulo para la bitácora de errores.
MODULO_AUTORIZADOR_BROKER = "resolucion.autorizador_broker"


class AutorizadorBroker:
    """Valida la autoridad del llamante antes de cada escritura del SP.

    Attributes:
        canal_control: canal del plano de control con la identidad del SP
            (`CanalControlComputo` en producción), que ejecuta la escritura
            una vez validada la autoridad del llamante.
        resolutor_privilegios: `ResolutorPrivilegiosEfectivos` que lee las ACL
            con el canal del SP y las empareja con la identidad del llamante.
    """

    def __init__(
        self,
        canal_control,
        resolutor_privilegios,
        registrador_errores=None,
        politicas=None,
    ):
        """Inicializa el autorizador con el canal SP y el resolutor inyectados.

        Args:
            canal_control: canal del SP con `EjecutarOtorgamiento(item)` y
                `EjecutarRevocacion(item)` (la escritura delegada).
            resolutor_privilegios: resolutor cuyo `ResolverPrivilegiosEfectivos`
                devuelve la vista de privilegios efectivos del llamante.
            registrador_errores (BitacoraErrores | None): bitácora opcional.
            politicas (PoliticasAutoridad | None): políticas de autoridad; None
                las construye desde la configuración del proyecto.

        Raises:
            ValueError: si falta el canal o el resolutor.
        """
        if canal_control is None:
            raise ValueError("Se requiere el canal de control del SP para el broker.")
        if resolutor_privilegios is None:
            raise ValueError(
                "Se requiere el resolutor de privilegios efectivos para validar "
                "la autoridad del llamante."
            )
        self._canal_control = canal_control
        self._resolutor_privilegios = resolutor_privilegios
        self._registrador_errores = registrador_errores
        self._politicas = politicas or CrearPoliticasAutoridad(
            ConfiguracionApp.Cargar()
        )

    def ValidarAutoridad(self, identidad_llamante, objeto, privilegio=None):
        """Indica si el llamante tiene la autoridad para gestionar el objeto.

        Re-resuelve SIEMPRE los privilegios vigentes (sin cache), de modo que un
        cambio entre previsualización y confirmación se detecta aquí (TOCTOU).

        Args:
            identidad_llamante (IdentidadLlamante): identidad del llamante.
            objeto (ObjetoSecurable): objeto sobre el que se va a escribir.
            privilegio (str | None): privilegio que se pretende otorgar.

        Returns:
            bool: True si la política del plano de control lo autoriza.

        Raises:
            ErrorIdentidadNoResuelta: si no hay identidad que evaluar.
            ErrorObjetivoInaccesible: si la ACL no puede consultarse.
        """
        return self._Decidir(identidad_llamante, objeto, privilegio).autorizado

    def _Decidir(self, identidad_llamante, objeto, privilegio):
        """Aplica la política del plano de control sobre una lectura nueva."""
        if objeto.plano is not Plano.CONTROL:
            # El broker no ejecuta fuera del plano de control (fail-safe).
            return DecisionAutoridad(
                autorizado=False,
                explicacion=(
                    "el modo broker solo ejecuta en el plano de control; este "
                    "objeto se otorga con la credencial del llamante"
                ),
            )
        politica = self._politicas.ParaPlano(objeto.plano)
        vista = politica.ResolverVista(
            self._resolutor_privilegios, identidad_llamante, objeto
        )
        return politica.Decidir(
            identidad_llamante,
            vista,
            privilegio or PRIVILEGIO_AUTORIZADOR_POR_PLANO[objeto.plano],
        )

    def EjecutarOtorgamiento(self, item, identidad_llamante):
        """Valida la autoridad del llamante y, si la tiene, otorga con el SP.

        Args:
            item (ItemGrant): ítem a otorgar (escritura del broker).
            identidad_llamante (IdentidadLlamante): identidad del llamante.

        Raises:
            ErrorPrivilegiosInsuficientes: si el llamante no tiene la autoridad.
        """
        self._ExigirAutoridad(identidad_llamante, item)
        return self._canal_control.EjecutarOtorgamiento(item)

    def EjecutarRevocacion(self, item, identidad_llamante):
        """Valida la autoridad del llamante y, si la tiene, revoca con el SP.

        Args:
            item (ItemGrant): ítem a revocar (escritura del broker).
            identidad_llamante (IdentidadLlamante): identidad del llamante.

        Raises:
            ErrorPrivilegiosInsuficientes: si el llamante no tiene la autoridad.
        """
        self._ExigirAutoridad(identidad_llamante, item)
        return self._canal_control.EjecutarRevocacion(item)

    def _ExigirAutoridad(self, identidad_llamante, item):
        """Bloquea la escritura si el llamante no tiene la autoridad requerida.

        Args:
            identidad_llamante (IdentidadLlamante): identidad del llamante.
            item (ItemGrant): ítem que se pretende escribir.

        Raises:
            ErrorPrivilegiosInsuficientes: si la política no lo autoriza; la
                escritura NO se ejecuta.
        """
        decision = self._Decidir(identidad_llamante, item.objeto, item.privilegio)
        if decision.autorizado:
            return
        motivo = decision.explicacion or (
            f"le falta el privilegio {decision.privilegio_faltante}"
        )
        raise ErrorPrivilegiosInsuficientes(
            f"[{MODULO_AUTORIZADOR_BROKER}] Escritura en modo broker "
            f"bloqueada sobre {item.objeto.tipo.value} "
            f"'{item.objeto.identificador}': el llamante {motivo}."
        )


class CanalControlBroker(CanalControl):
    """Canal del plano de control que escribe siempre a través del autorizador.

    Lo usa la composición de la App como canal de ejecución: cada escritura
    revalida la autoridad del llamante (design.md D4). Las lecturas se delegan
    sin cambios en el canal envuelto.
    """

    def __init__(self, autorizador, canal_lectura, identidad_llamante):
        """Inicializa el canal para el llamante de la acción.

        Args:
            autorizador (AutorizadorBroker): cerrojo que ejecuta la escritura.
            canal_lectura (CanalControl): canal para consultar la ACL.
            identidad_llamante (IdentidadLlamante | None): llamante de esta
                composición; sin identidad no se escribe nada.

        Raises:
            ValueError: si falta el autorizador o el canal.
        """
        if autorizador is None or canal_lectura is None:
            raise ValueError(
                "El canal broker requiere el autorizador y el canal de lectura."
            )
        self._autorizador = autorizador
        self._canal_lectura = canal_lectura
        self._identidad_llamante = identidad_llamante

    def EjecutarOtorgamiento(self, item):
        """Revalida la autoridad del llamante y otorga."""
        self._autorizador.EjecutarOtorgamiento(item, self._identidad_llamante)

    def EjecutarRevocacion(self, item):
        """Revalida la autoridad del llamante y revoca."""
        self._autorizador.EjecutarRevocacion(item, self._identidad_llamante)

    def ListarGrantsVigentes(self, objeto):
        """Permisos vigentes escribibles del objeto."""
        return self._canal_lectura.ListarGrantsVigentes(objeto)

    def ListarGrantsDirectos(self, objeto):
        """Permisos directos del objeto (change `fronted-mejorado-revocar`)."""
        return self._canal_lectura.ListarGrantsDirectos(objeto)

    def ListarGrantsParaAutoridad(self, objeto):
        """Permisos del objeto para evaluar autoridad."""
        return self._canal_lectura.ListarGrantsParaAutoridad(objeto)
