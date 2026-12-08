"""Presentador de grants de la UI (design.md D2, tarea 4.4).

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`.

Capa de presentación que transforma la previsualización y el reporte del
pipeline en filas inmutables listas para la vista, sin reimplementar lógica ni
parsear textos: cada campo de la fila proviene del modelo del dominio y, para
el motivo de privilegios insuficientes, del `MensajePrivilegiosInsuficientes`
estructurado (privilegio requerido/faltante por campo). No serializa ni expone
credenciales (el dominio no las contiene).

Fila presentada (modelo de vista):
- principal (identificador y tipo), privilegio, objeto (identificador y tipo);
- estado, detalle y trazabilidad;
- motivo de insuficiencia por campo (privilegio requerido y faltante).
"""

from dataclasses import dataclass, replace
from typing import Optional

from control_accesos.dominio.enumeraciones import (
    ESTADOS_OTORGAMIENTO,
    ESTADOS_REVOCACION,
    EstadoItem,
)
from control_accesos.pipeline.reportador import (
    TRAZABILIDAD_ITINERARIO_BLOQUEADO,
)
from control_accesos.dominio.modelos import Principal, ResultadoItem

# Identificador del módulo para trazas y mensajes (convención del proyecto).
MODULO_PRESENTADOR = "ui.presentador"

# Estado de presentación de un ítem ejecutable en la previsualización (no es un
# estado final del dominio: aún no se ejecutó).
ESTADO_PREVISUALIZACION_EJECUTABLE = "ejecutable"


# Encabezados del motivo según la causa de que un ítem no se otorgara.
MOTIVO_RECHAZO_AUTORIDAD = "Rechazo por autoridad"
MOTIVO_FALLO_TECNICO = "Fallo técnico"
MOTIVO_SOLICITUD_NO_VALIDA = "Solicitud no válida"
PLANTILLA_MOTIVO = (
    "{encabezado} al otorgar {privilegio} sobre {tipo} '{objeto}' a "
    "'{principal}'. Causa: {causa}"
)


def _MotivoComprensible(item, estado, detalle, se_intento):
    """Explica en español por qué un ítem no se otorgó.

    Args:
        item (ItemGrant): ítem afectado.
        estado (EstadoItem): estado final del ítem.
        detalle (str | None): causa informada.
        se_intento (bool): False si se bloqueó antes de ejecutar.

    Returns:
        str | None: motivo, o None si el ítem se otorgó.
    """
    if estado is EstadoItem.OTORGADO:
        return None
    if estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES:
        encabezado = MOTIVO_RECHAZO_AUTORIDAD
    elif se_intento:
        encabezado = MOTIVO_FALLO_TECNICO
    else:
        encabezado = MOTIVO_SOLICITUD_NO_VALIDA
    return PLANTILLA_MOTIVO.format(
        encabezado=encabezado,
        privilegio=item.privilegio,
        tipo=item.objeto.tipo.value,
        objeto=item.objeto.identificador,
        principal=item.principal.identificador,
        causa=detalle or "sin detalle informado",
    )


@dataclass(frozen=True)
class FilaPresentacion:
    """Fila inmutable presentada a la vista (previsualización o reporte).

    Attributes:
        principal_identificador (str): identificador del principal del ítem.
        principal_tipo (str): tipo del principal (texto de la enumeración).
        privilegio (str): privilegio del ítem (forma canónica).
        objeto_identificador (str): identificador del objeto.
        objeto_tipo (str): tipo del objeto (texto de la enumeración).
        estado (str): estado para la vista (`ejecutable` en previsualización, o
            el estado final `EstadoItem` en el reporte/blockeos).
        detalle (str | None): detalle del error o motivo; None si no aplica.
        trazabilidad (tuple[str, ...]): fases que atravesó el ítem.
        privilegio_requerido (str | None): privilegio que se pretendía otorgar
            (bloqueos por privilegios insuficientes), desde el dato estructurado.
        privilegio_faltante (str | None): autoridad faltante para poder
            otorgarlo, desde el dato estructurado.
        indicacion (str | None): orientación sobre la autoridad de un ítem
            ejecutable cuando la decisión está delegada; nunca bloquea.
        motivo (str | None): explicación en español de un ítem no otorgado, con
            objeto, operación y causa; distingue autoridad de fallo técnico.
        principal_etiqueta (str | None): etiqueta del principal para la vista
            (`Client Id (Display Name)` en los service principals; change
            `fronted-mejorado-seleccion`, tarea 4.3).
    """

    principal_identificador: str
    principal_tipo: str
    privilegio: str
    objeto_identificador: str
    objeto_tipo: str
    estado: str
    detalle: Optional[str]
    trazabilidad: tuple
    privilegio_requerido: Optional[str] = None
    privilegio_faltante: Optional[str] = None
    indicacion: Optional[str] = None
    motivo: Optional[str] = None
    principal_etiqueta: Optional[str] = None


class PresentadorGrantsUi:
    """Transforma previsualización y reporte en filas para la vista.

    Attributes:
        etiquetador_principales (EtiquetadorPrincipales | None): presentador
            único de la etiqueta de los principals; sin él, la etiqueta es el
            identificador.
    """

    def __init__(self, etiquetador_principales=None):
        self._etiquetador_principales = etiquetador_principales

    def _ConEtiquetas(self, filas):
        """Añade a cada fila la etiqueta de su principal (una petición por presentación)."""
        filas = tuple(filas)
        principales = [Principal(identificador=f.principal_identificador, tipo=f.principal_tipo) for f in filas]
        if self._etiquetador_principales is None or not filas:
            etiquetas = {}
        else:
            etiquetas = self._etiquetador_principales.EtiquetasDe(list(dict.fromkeys(principales)))
        return tuple(
            replace(fila, principal_etiqueta=etiquetas.get(principal, fila.principal_identificador))
            for fila, principal in zip(filas, principales)
        )

    def PresentarPrevisualizacion(self, clasificacion):
        """Presenta el split de pre-flight (ejecutables y bloqueados).

        Args:
            clasificacion (ClasificacionPreFlight): resultado del pre-flight,
                con ejecutables, bloqueados y mensajes estructurados.

        Returns:
            tuple[FilaPresentacion, ...]: ejecutables primero (estado
                `ejecutable`) y luego bloqueados en su orden, con su estado
                final, detalle y motivo de insuficiencia por campo.
        """
        filas = []

        decisiones = getattr(clasificacion, "decisiones_por_item", {})
        for item in clasificacion.items_ejecutables:
            indicacion = getattr(decisiones.get(item), "indicacion", None)
            filas.append(
                self._FilaDesdeItem(
                    item,
                    estado=ESTADO_PREVISUALIZACION_EJECUTABLE,
                    detalle=None,
                    trazabilidad=(),
                    indicacion=getattr(indicacion, "value", None),
                )
            )

        obtener_motivo = getattr(clasificacion, "mensaje_de_bloqueo", lambda i: None)
        for resultado in clasificacion.items_bloqueados:
            motivo = obtener_motivo(resultado.item)
            filas.append(
                self._FilaDesdeResultado(resultado, motivo=motivo)
            )

        return self._ConEtiquetas(filas)

    def PresentarReporte(self, reporte):
        """Presenta las líneas del reporte en el orden de planificación.

        Args:
            reporte (ReporteGrant): reporte consolidado con una línea por ítem,
                en el orden de planificación.

        Returns:
            tuple[FilaPresentacion, ...]: una fila por línea, en el mismo orden.
        """
        return self._ConEtiquetas(
            self._FilaDesdeLinea(linea) for linea in reporte.lineas
        )

    def PresentarTotales(self, reporte_lote):
        """Presenta los totales del lote, con los estados de su operación (ceros incluidos).

        Los estados presentados son los de la operación del lote: los de
        `ESTADOS_REVOCACION` cuando sus totales cuentan `revocado` (aunque sea
        en cero) y, en otro caso, los del otorgamiento (change
        `fronted-mejorado-revocar`), en su orden de presentación.

        Args:
            reporte_lote (ReporteLoteGrant): reporte consolidado del lote.

        Returns:
            dict: `{"total_items": int, "totales_por_estado": {valor_estado:
                cantidad}}` con los estados de la operación aunque queden en cero.
        """
        estados = (
            ESTADOS_REVOCACION
            if EstadoItem.REVOCADO in reporte_lote.totales_por_estado
            else ESTADOS_OTORGAMIENTO
        )
        totales_por_estado = {
            estado.value: reporte_lote.totales_por_estado.get(estado, 0)
            for estado in estados
        }
        return {
            "total_items": reporte_lote.total_items,
            "totales_por_estado": totales_por_estado,
        }

    # ------------------------------------------------------------------ #
    # Construcción de filas desde cada forma del dominio.
    # ------------------------------------------------------------------ #

    @staticmethod
    def _FilaDesdeItem(item, estado, detalle, trazabilidad, indicacion=None):
        """Construye una fila desde un `ItemGrant` (sin resultado)."""
        return FilaPresentacion(
            principal_identificador=item.principal.identificador,
            principal_tipo=item.principal.tipo.value,
            privilegio=item.privilegio,
            objeto_identificador=item.objeto.identificador,
            objeto_tipo=item.objeto.tipo.value,
            estado=estado,
            detalle=detalle,
            trazabilidad=tuple(trazabilidad),
            indicacion=indicacion,
        )

    @staticmethod
    def _FilaDesdeResultado(resultado, motivo=None):
        """Construye una fila desde un `ResultadoItem` (bloqueado en pre-flight)."""
        return FilaPresentacion(
            motivo=_MotivoComprensible(
                resultado.item, resultado.estado, resultado.detalle,
                se_intento=False,
            ),
            principal_identificador=resultado.item.principal.identificador,
            principal_tipo=resultado.item.principal.tipo.value,
            privilegio=resultado.item.privilegio,
            objeto_identificador=resultado.item.objeto.identificador,
            objeto_tipo=resultado.item.objeto.tipo.value,
            estado=resultado.estado.value,
            detalle=resultado.detalle,
            trazabilidad=(),
            privilegio_requerido=(
                getattr(motivo, "privilegio_requerido", None)
                if motivo is not None
                else None
            ),
            privilegio_faltante=(
                getattr(motivo, "privilegio_faltante", None)
                if motivo is not None
                else None
            ),
        )

    @staticmethod
    def _FilaDesdeLinea(linea):
        """Construye una fila desde una `LineaReporte` del reporte."""
        motivo = linea.motivo_insuficiencia
        return FilaPresentacion(
            motivo=_MotivoComprensible(
                linea.item, linea.estado, linea.detalle,
                se_intento=linea.trazabilidad != TRAZABILIDAD_ITINERARIO_BLOQUEADO,
            ),
            principal_identificador=linea.item.principal.identificador,
            principal_tipo=linea.item.principal.tipo.value,
            privilegio=linea.item.privilegio,
            objeto_identificador=linea.item.objeto.identificador,
            objeto_tipo=linea.item.objeto.tipo.value,
            estado=linea.estado.value,
            detalle=linea.detalle,
            trazabilidad=tuple(linea.trazabilidad),
            privilegio_requerido=(
                getattr(motivo, "privilegio_requerido", None)
                if motivo is not None
                else None
            ),
            privilegio_faltante=(
                getattr(motivo, "privilegio_faltante", None)
                if motivo is not None
                else None
            ),
        )
