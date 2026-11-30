"""Fase de verificación del pipeline (capability `grant-pipeline`).

Cuarta fase del flujo `plan -> pre-flight -> ejecutar -> verificar -> reporte`
(README.md - Arquitectura). Tras la ejecución, reconsulta los grants vigentes
del objeto por el canal del plano correspondiente (SHOW GRANTS en el plano de
datos; lectura de la ACL en el plano de control) y confirma que el privilegio
quedó efectivamente concedido (spec `grant-pipeline` - "Fase de verificación
posterior al otorgamiento").

Reglas de la fase:

- Solo se verifican los resultados en estado OTORGADO; los resultados FALLIDO
  y PRIVILEGIOS_INSUFICIENTES pasan al reporte sin cambios (no tiene sentido
  reconsultar lo que no se otorgó).
- Si el ítem otorgado aparece en los grants vigentes, se mantiene OTORGADO.
- Cualquier discrepancia (otorgado que no aparece como vigente) se convierte
  en FALLIDO con un detalle preciso que menciona privilegio, principal y
  objeto.
- Si los grants vigentes no se pueden leer, el ítem se reporta FALLIDO como no
  verificado, el error queda registrado y los demás ítems continúan.
"""

import sys

from control_accesos.dominio.enumeraciones import EstadoItem
from control_accesos.dominio.modelos import ResultadoItem
from control_accesos.pipeline.enrutador import EnrutadorCanales

# Módulo que se reporta en la bitácora de errores.
MODULO_BITACORA_ERRORES = "pipeline"


class Verificador:
    """Fase que confirma los otorgamientos contra los grants vigentes."""

    def __init__(self, canal_datos, canal_control, registrador_errores=None):
        """Inicializa el verificador con los canales de consulta por plano.

        Args:
            canal_datos (Canal): canal del plano de datos, usado para reconsultar
                los grants vigentes (equivalente a SHOW GRANTS).
            canal_control (Canal): canal del plano de control, usado para
                reconsultar la ACL del objeto.
            registrador_errores (BitacoraErrores | None): bitácora de errores,
                opcional.
        """
        # El mismo enrutador del ejecutor garantiza que la verificación
        # consulte el canal del plano que ejecutó el ítem.
        self._enrutador = EnrutadorCanales(
            canal_datos=canal_datos, canal_control=canal_control
        )
        self._registrador_errores = registrador_errores

    def Verificar(self, resultados):
        """Verifica los resultados otorgados contra los grants vigentes.

        Args:
            resultados (list[ResultadoItem]): resultados de la fase de
                ejecución, uno por ítem.

        Returns:
            list[ResultadoItem]: un resultado por ítem, en el mismo orden
                recibido. Los OTORGADO confirmados se mantienen; los OTORGADO
                no confirmados se convierten en FALLIDO con el detalle de la
                discrepancia; el resto pasa sin cambios.
        """
        resultados_verificados = []

        for resultado in resultados:
            if resultado.estado is not EstadoItem.OTORGADO:
                # Nada que verificar: lo no otorgado pasa al reporte tal cual.
                resultados_verificados.append(resultado)
                continue

            resultados_verificados.append(
                self._VerificarOtorgado(resultado)
            )

        return resultados_verificados

    def _VerificarOtorgado(self, resultado):
        """Confirma un resultado OTORGADO reconsultando los grants vigentes.

        Args:
            resultado (ResultadoItem): resultado en estado OTORGADO.

        Returns:
            ResultadoItem: el mismo resultado si el grant aparece vigente, o
                un resultado FALLIDO con el detalle de la discrepancia o del
                fallo de lectura.
        """
        item = resultado.item
        try:
            canal = self._enrutador.CanalParaItem(item)
            grants_vigentes = canal.ListarGrantsVigentes(item.objeto)
        except Exception as excepcion:  # noqa: BLE001 - fallo por ítem
            self._RegistrarFallo(excepcion, item)
            return ResultadoItem.Fallido(
                item, detalle=self._MensajeSinVerificar(item, excepcion)
            )

        if item in grants_vigentes:
            # Confirmado: el privilegio quedó efectivamente concedido.
            return resultado

        return ResultadoItem.Fallido(
            item, detalle=self._MensajeDiscrepancia(item)
        )

    def _RegistrarFallo(self, excepcion, item):
        """Deja el fallo de lectura en la bitácora sin propagarlo.

        Args:
            excepcion (BaseException): error al leer los grants vigentes.
            item (ItemGrant): ítem que se estaba verificando.
        """
        contexto = (
            f"verificación de {item.objeto.tipo.value} "
            f"'{item.objeto.identificador}'"
        )
        try:
            if self._registrador_errores is None:
                raise RuntimeError("sin bitácora de errores")
            self._registrador_errores.Registrar(
                excepcion, modulo=MODULO_BITACORA_ERRORES, contexto=contexto
            )
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            print(f"[PIPELINE] Falló la {contexto}: {excepcion}", file=sys.stderr)

    def _MensajeSinVerificar(self, item, excepcion):
        """Detalle de un otorgamiento ejecutado que no pudo comprobarse.

        Args:
            item (ItemGrant): ítem ejecutado.
            excepcion (BaseException): causa del fallo de lectura.

        Returns:
            str: mensaje en español que no afirma que el privilegio falte.
        """
        return (
            f"El otorgamiento se envió pero no se pudo verificar: falló la "
            f"lectura de los grants vigentes de {item.objeto.tipo.value} "
            f"'{item.objeto.identificador}' para el privilegio "
            f"{item.privilegio} y el principal "
            f"'{item.principal.identificador}'. Compruébelo en el workspace. "
            f"Causa: {excepcion}"
        )

    def _MensajeDiscrepancia(self, item):
        """Construye el detalle de una discrepancia de verificación.

        Args:
            item (ItemGrant): ítem otorgado que no apareció como vigente.

        Returns:
            str: mensaje explícito en español con privilegio, principal y
                objeto involucrados.
        """
        return (
            f"Verificación fallida tras el otorgamiento: el privilegio "
            f"{item.privilegio} para el principal "
            f"'{item.principal.identificador}' no aparece en los grants "
            f"vigentes de {item.objeto.tipo.value} "
            f"'{item.objeto.identificador}'."
        )
