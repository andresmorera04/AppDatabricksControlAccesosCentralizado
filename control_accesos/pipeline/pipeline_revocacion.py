"""Pipeline de revocación (change `fronted-mejorado-revocar`, capability `grant-revocation`).

Flujo propio con las mismas fases que el de otorgamiento (design.md D1):

```
 item -> [pre-flight] -> [ejecución] -> [verificación] -> [reporte + bitácora]
```

- **Pre-flight** (`PreFlightRevocacion`): vigencia directa, privilegios no
  revocables y autoridad del llamante, de solo lectura.
- **Ejecución**: por el canal del plano del objeto (`Ejecutor.Revocar`); en
  el modo broker el canal de control revalida la autoridad antes de escribir
  con la identidad de la App.
- **Verificación**: el privilegio debe haber dejado de figurar como directo
  (`ListarGrantsDirectos`); si sigue, el resultado es `fallido`.

Ningún error del sistema externo se propaga: cada ítem termina con un
resultado y, si no es `revocado`, con un motivo en español que nombra la
operación, el principal, el objeto y la causa.
"""

import sys
from dataclasses import dataclass
from typing import Optional

from control_accesos.bitacora.modelos import (
    IDENTIDAD_EJECUCION_APP,
    IDENTIDAD_EJECUCION_LLAMANTE,
    OPERACION_REVOCAR,
    ORIGENES_PRIVILEGIO,
)
from control_accesos.dominio.enumeraciones import ESTADOS_REVOCACION, EstadoItem, Plano
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import ResultadoItem
from control_accesos.pipeline.ejecutor import Ejecutor
from control_accesos.pipeline.enrutador import EnrutadorCanales
from control_accesos.pipeline.pre_flight_revocacion import (
    MARCAS_OBJETO_INEXISTENTE,
    CoincideGrant,
    MotivoBloqueoRevocacion,
)

# Módulo declarado en la bitácora de errores.
MODULO_BITACORA_ERRORES = "pipeline.revocacion"

# Acción canónica de los eventos de revocación, también con un solo ítem
# (design.md D5).
ACCION_PROCESAR_LOTE_REVOCACION = "procesar_lote_revocacion"

# Resultados del evento consolidado de una confirmación.
RESULTADO_TODO_REVOCADO = "revocado"
RESULTADO_PARCIAL = "parcial"
RESULTADO_SIN_REVOCADOS = "sin_revocados"

# Contexto declarado al registrar el fallo de un evento de bitácora.
CONTEXTO_REGISTRO_EVENTO = "registro del evento de bitácora de la revocación"


class ErrorLoteRevocacion(ErrorDominio):
    """Lote de revocación rechazado antes de clasificar (vacío o excesivo)."""

# Marcas de un principal inexistente en el texto de un error de ejecución.
MARCAS_PRINCIPAL_INEXISTENTE = (
    "PRINCIPAL_DOES_NOT_EXIST",
    "PRINCIPAL_NOT_FOUND",
    "USER_OR_GROUP_NOT_FOUND",
    "PRINCIPAL INEXISTENTE",
    "NO EXISTE EN EL WORKSPACE",
)


def _NombreObjeto(objeto):
    return f"{objeto.tipo.value} '{objeto.identificador}'"


@dataclass(frozen=True)
class LineaRevocacion:
    """Resultado de un ítem de revocación.

    Attributes:
        item (ItemGrant): ítem procesado.
        estado (EstadoItem): `revocado`, `fallido` o `privilegios_insuficientes`.
        detalle (str | None): motivo cuando el estado no es `revocado`.
        motivo (MotivoBloqueoRevocacion | None): motivo del bloqueo en el
            pre-flight; None si el ítem llegó a ejecutarse.
        es_propio (bool): el principal es el llamante o un grupo que le
            aporta su autoridad.
        origen (str | None): `app`, `externo` o None si no se determinó.
        identidad_ejecucion (str | None): `llamante` o `app` cuando se
            ejecutó; None si no se llegó a ejecutar.
    """

    item: object
    estado: EstadoItem
    detalle: Optional[str] = None
    motivo: Optional[MotivoBloqueoRevocacion] = None
    es_propio: bool = False
    origen: Optional[str] = None
    identidad_ejecucion: Optional[str] = None

    @property
    def ya_no_vigente(self):
        """True si el privilegio ya no estaba vigente: no se ejecutó nada."""
        return self.motivo is MotivoBloqueoRevocacion.NO_VIGENTE

    @property
    def se_intento(self):
        """True si el ítem cuenta como intento de revocación (se registra).

        Un ítem que ya no estaba vigente no se intentó: no se registra una
        revocación que no se realizó.
        """
        return not self.ya_no_vigente


@dataclass(frozen=True)
class ReporteRevocacion:
    """Reporte de un lote de revocación.

    Attributes:
        lineas (tuple[LineaRevocacion, ...]): una línea por ítem, en orden.
    """

    lineas: tuple

    @property
    def total_items(self):
        return len(self.lineas)

    @property
    def totales_por_estado(self):
        """Recuento por estado de revocación, con ceros explícitos."""
        totales = {estado: 0 for estado in ESTADOS_REVOCACION}
        for linea in self.lineas:
            totales[linea.estado] = totales.get(linea.estado, 0) + 1
        return totales

    @property
    def ya_no_vigentes(self):
        """Líneas de privilegios que ya no estaban vigentes."""
        return tuple(linea for linea in self.lineas if linea.ya_no_vigente)


class PipelineRevocacion:
    """Orquestador de la revocación de privilegios directos."""

    def __init__(
        self,
        canal_datos,
        canal_control,
        pre_flight,
        registrador_eventos=None,
        registrador_errores=None,
        identidad_ejecucion=None,
        usa_credencial_llamante=None,
        origen_de=None,
        limite_items_por_lote=None,
    ):
        """Inicializa el pipeline con sus colaboradores inyectados.

        Args:
            canal_datos (Canal): canal del plano de datos (credencial del
                llamante).
            canal_control (Canal): canal del plano de control; en la App, el
                canal broker que revalida la autoridad antes de escribir.
            pre_flight (PreFlightRevocacion): clasificación de solo lectura.
            registrador_eventos: escritor de la bitácora de eventos (opcional).
            registrador_errores: escritor de la bitácora de errores (opcional).
            identidad_ejecucion (str | None): `app` en el modo broker; None si
                todo se ejecuta con la credencial del llamante.
            usa_credencial_llamante (Callable[[ObjetoSecurable], bool] | None):
                en el modo broker, qué objetos se escriben con la credencial
                del llamante; por defecto, los del plano de datos.
            origen_de (Callable[[ItemGrant], str | None] | None): origen del
                privilegio (`app` o `externo`), consultado en la bitácora.
            limite_items_por_lote (int | None): máximo de ítems por lote.

        Raises:
            ValueError: si falta el pre-flight.
        """
        if pre_flight is None:
            raise ValueError("El pipeline de revocación requiere su fase de pre-flight.")
        self._ejecutor = Ejecutor(canal_datos=canal_datos, canal_control=canal_control)
        self._enrutador = EnrutadorCanales(canal_datos=canal_datos, canal_control=canal_control)
        self._pre_flight = pre_flight
        self._registrador_eventos = registrador_eventos
        self._registrador_errores = registrador_errores
        self._identidad_ejecucion = identidad_ejecucion
        self._usa_credencial_llamante = usa_credencial_llamante or (lambda objeto: objeto.plano is Plano.DATOS)
        self._origen_de = origen_de
        self._limite_items_por_lote = limite_items_por_lote

    # ------------------------------------------------------------------
    # Lote
    # ------------------------------------------------------------------

    def ClasificarLote(self, items, identidad_llamante):
        """Clasifica el lote sin modificar permisos ni registrar eventos.

        Args:
            items (Iterable[ItemGrant]): ítems del lote.
            identidad_llamante (IdentidadLlamante | None): llamante.

        Returns:
            ClasificacionRevocacion: una clasificación por ítem, en orden.

        Raises:
            ErrorLoteRevocacion: si el lote está vacío o supera el máximo.
        """
        items = self._ValidarLote(items)
        return self._pre_flight.Clasificar(items, identidad_llamante)

    def ProcesarLote(self, items, identidad_llamante):
        """Revoca el lote confirmado, ítem por ítem y en el orden recibido.

        Reclasifica cada ítem al confirmar: lo que dejó de estar vigente se
        informa sin ejecutar ni registrar, y lo que perdió la autoridad queda
        `privilegios_insuficientes` y se registra como intento. El fallo de un
        ítem no detiene los demás. Después registra un evento por ítem
        intentado y el consolidado de la confirmación.

        Args:
            items (Iterable[ItemGrant]): ítems confirmados.
            identidad_llamante (IdentidadLlamante | None): llamante.

        Returns:
            ReporteRevocacion: resultado por ítem y totales por estado.

        Raises:
            ErrorLoteRevocacion: si el lote está vacío o supera el máximo.
        """
        items = self._ValidarLote(items)
        clasificacion = self._pre_flight.Clasificar(items, identidad_llamante)
        reporte = ReporteRevocacion(
            lineas=tuple(self._ProcesarClasificado(clasificado) for clasificado in clasificacion.items)
        )
        # La auditoría va después del resultado: un fallo de la bitácora no
        # deja al lote sin reporte.
        self._RegistrarEventos(reporte, identidad_llamante)
        return reporte

    def _ValidarLote(self, items):
        """Rechaza un lote vacío o por encima del máximo configurado."""
        items = list(items or ())
        if not items:
            raise ErrorLoteRevocacion("El lote de revocación está vacío: falta al menos un ítem que revocar.")
        limite = self._limite_items_por_lote
        if limite is not None and len(items) > limite:
            raise ErrorLoteRevocacion(
                f"El lote de revocación tiene {len(items)} ítems y el máximo permitido es {limite}: "
                "divídalo en lotes más pequeños."
            )
        return items

    # ------------------------------------------------------------------
    # Fases por ítem
    # ------------------------------------------------------------------

    def Revocar(self, item, identidad_llamante):
        """Aplica al ítem todas sus fases: pre-flight, ejecución y verificación.

        Args:
            item (ItemGrant): privilegio a revocar.
            identidad_llamante (IdentidadLlamante | None): llamante.

        Returns:
            LineaRevocacion: resultado del ítem.
        """
        clasificacion = self._pre_flight.Clasificar([item], identidad_llamante)
        return self._ProcesarClasificado(clasificacion.items[0])

    def _ProcesarClasificado(self, clasificado):
        """Ejecuta y verifica un ítem ya clasificado (o informa su bloqueo)."""
        item = clasificado.item
        if not clasificado.ejecutable:
            return LineaRevocacion(
                item=item,
                estado=clasificado.resultado.estado,
                detalle=clasificado.resultado.detalle,
                motivo=clasificado.motivo,
                es_propio=clasificado.es_propio,
                origen=self._Origen(item) if clasificado.motivo is not MotivoBloqueoRevocacion.NO_VIGENTE else None,
            )

        # El origen se consulta antes de ejecutar: describe cómo se otorgó el
        # privilegio que se va a retirar.
        origen = self._Origen(item)
        identidad_ejecucion = self._IdentidadEjecucionDeItem(item)
        resultado = self._Ejecutar(item)
        if resultado.estado is EstadoItem.REVOCADO:
            resultado = self._Verificar(item)
        return LineaRevocacion(
            item=item,
            estado=resultado.estado,
            detalle=resultado.detalle,
            es_propio=clasificado.es_propio,
            origen=origen,
            identidad_ejecucion=identidad_ejecucion,
        )

    def _Ejecutar(self, item):
        """Ejecuta la revocación por el canal del plano del objeto."""
        try:
            resultado = self._ejecutor.Revocar([item])[0]
        except Exception as excepcion:  # noqa: BLE001 - el pipeline nunca propaga
            self._RegistrarError(excepcion, f"revocación sobre {_NombreObjeto(item.objeto)}")
            return ResultadoItem.Fallido(item, detalle=self._MotivoEjecucion(item, str(excepcion)))
        if resultado.estado is EstadoItem.FALLIDO:
            return ResultadoItem.Fallido(item, detalle=self._MotivoEjecucion(item, resultado.detalle))
        return resultado

    def _Verificar(self, item):
        """Confirma que el privilegio ya no figura como directo."""
        try:
            directos = self._enrutador.CanalParaItem(item).ListarGrantsDirectos(item.objeto)
        except Exception as excepcion:  # noqa: BLE001 - fallo de lectura por ítem
            self._RegistrarError(excepcion, f"verificación de la revocación sobre {_NombreObjeto(item.objeto)}")
            return ResultadoItem.Fallido(
                item,
                detalle=(
                    f"La revocación de {item.privilegio} a '{item.principal.identificador}' sobre "
                    f"{_NombreObjeto(item.objeto)} se envió, pero no se pudo verificar: falló la "
                    f"lectura de sus privilegios. Compruébelo en el workspace. Causa: {excepcion}"
                ),
            )
        if any(CoincideGrant(grant, item) for grant in directos):
            return ResultadoItem.Fallido(
                item,
                detalle=(
                    f"Verificación fallida tras la revocación: el privilegio {item.privilegio} de "
                    f"'{item.principal.identificador}' sigue vigente sobre {_NombreObjeto(item.objeto)}."
                ),
            )
        return ResultadoItem.Revocado(item)

    @staticmethod
    def _MotivoEjecucion(item, causa):
        """Motivo en español de una revocación que no se completó."""
        texto = (causa or "").strip() or "el sistema externo no informó la causa"
        mayusculas = texto.upper()
        explicacion = ""
        if any(marca in mayusculas for marca in MARCAS_PRINCIPAL_INEXISTENTE):
            explicacion = f" el principal '{item.principal.identificador}' no existe en el workspace."
        elif any(marca in mayusculas for marca in MARCAS_OBJETO_INEXISTENTE):
            explicacion = f" el objeto {_NombreObjeto(item.objeto)} no existe."
        return (
            f"No se pudo revocar {item.privilegio} a '{item.principal.identificador}' sobre "
            f"{_NombreObjeto(item.objeto)}:{explicacion} Causa: {texto}"
        )

    def _IdentidadEjecucionDeItem(self, item):
        """`app` si en el modo broker lo escribe la App; `llamante` si no."""
        if self._identidad_ejecucion == IDENTIDAD_EJECUCION_APP and not self._usa_credencial_llamante(item.objeto):
            return IDENTIDAD_EJECUCION_APP
        return IDENTIDAD_EJECUCION_LLAMANTE

    def _Origen(self, item):
        """Origen del privilegio; None si no se puede determinar."""
        if self._origen_de is None:
            return None
        try:
            origen = self._origen_de(item)
        except Exception as excepcion:  # noqa: BLE001 - el origen es informativo
            self._RegistrarError(excepcion, f"consulta del origen de {item.privilegio} sobre {_NombreObjeto(item.objeto)}")
            return None
        return origen if origen in ORIGENES_PRIVILEGIO else None

    # ------------------------------------------------------------------
    # Bitácora
    # ------------------------------------------------------------------

    def _RegistrarEventos(self, reporte, identidad_llamante):
        """Un evento por ítem intentado y el consolidado de la confirmación."""
        if self._registrador_eventos is None:
            return
        intentadas = [linea for linea in reporte.lineas if linea.se_intento]
        if not intentadas:
            # Nada se intentó (todo ya no estaba vigente): no hay revocación
            # que registrar.
            return
        usuario = identidad_llamante.usuario_bitacora if identidad_llamante is not None else None
        for linea in intentadas:
            item = linea.item
            self._Registrar(
                accion=ACCION_PROCESAR_LOTE_REVOCACION,
                usuario=usuario,
                detalle=self._DetalleEventoPorItem(linea),
                resultado=linea.estado.value,
                operacion=OPERACION_REVOCAR,
                principal=item.principal.identificador,
                tipo_principal=item.principal.tipo.value,
                objeto=item.objeto.identificador,
                tipo_objeto=item.objeto.tipo.value,
                privilegio=item.privilegio,
                identidad_ejecucion=linea.identidad_ejecucion,
                origen_privilegio=linea.origen,
            )
        self._Registrar(
            accion=ACCION_PROCESAR_LOTE_REVOCACION,
            usuario=usuario,
            detalle=self._DetalleConsolidado(intentadas, len(reporte.ya_no_vigentes)),
            resultado=self._ResultadoConsolidado(intentadas),
            operacion=OPERACION_REVOCAR,
        )

    def _Registrar(self, **evento):
        """Registra un evento; un fallo se deja en la bitácora de errores."""
        try:
            self._registrador_eventos.Registrar(**evento)
        except Exception as excepcion:  # noqa: BLE001 - degradación controlada
            self._RegistrarError(excepcion, f"{CONTEXTO_REGISTRO_EVENTO} (usuario: {evento.get('usuario')})")

    @staticmethod
    def _DetalleEventoPorItem(linea):
        item = linea.item
        detalle = (
            f"{item.principal.identificador} - {item.privilegio} - "
            f"{item.objeto.identificador} - {linea.estado.value}"
        )
        if linea.detalle:
            detalle += f" | motivo: {linea.detalle}"
        return detalle

    @staticmethod
    def _DetalleConsolidado(intentadas, ya_no_vigentes):
        totales = {estado: 0 for estado in ESTADOS_REVOCACION}
        for linea in intentadas:
            totales[linea.estado] = totales.get(linea.estado, 0) + 1
        desglose = ", ".join(f"{estado.value}={cantidad}" for estado, cantidad in totales.items())
        detalle = f"{len(intentadas)} ítem(s) procesado(s): {desglose}"
        if ya_no_vigentes:
            detalle += f" | {ya_no_vigentes} ya no vigente(s), sin ejecutar"
        return detalle

    @staticmethod
    def _ResultadoConsolidado(intentadas):
        revocados = sum(1 for linea in intentadas if linea.estado is EstadoItem.REVOCADO)
        if revocados == len(intentadas):
            return RESULTADO_TODO_REVOCADO
        if revocados:
            return RESULTADO_PARCIAL
        return RESULTADO_SIN_REVOCADOS

    def _RegistrarError(self, excepcion, contexto):
        """Deja el error en la bitácora de errores sin propagarlo nunca."""
        try:
            if self._registrador_errores is None:
                raise RuntimeError("sin bitácora de errores")
            self._registrador_errores.Registrar(excepcion, modulo=MODULO_BITACORA_ERRORES, contexto=contexto)
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            print(f"[REVOCACIÓN] Falló la {contexto}: {excepcion}", file=sys.stderr)
