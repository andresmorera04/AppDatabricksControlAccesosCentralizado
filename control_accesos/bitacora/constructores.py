"""Constructor compartido de registros de error (Spark-free, C9 D5/D10).

La conversión `excepción -> RegistroError` es lógica pura (sin PySpark). Se
extrae a este módulo para que:

- el escritor REST de la Databricks App (`BitacoraErroresRemota`) la reutilice
  SIN importar `escritores.py` (que arrastra `capa_persistencia` -> `integridad`
  -> `pyspark`, ausente en el runtime de la App);
- el escritor Spark (`BitacoraErrores` de `escritores.py`, ruta CLI/lote) la
  delegue al Mismo lugar, evitando duplicar la regla.

Regla D5: el runtime de la App no instala `pyspark`; ningún módulo alcanzable
desde `control_accesos.ui.composicion` debe importar `pyspark` a nivel de módulo.
"""

import traceback

from control_accesos.bitacora.modelos import AhoraUtc, DetalleError, EventoBitacora, RegistroError

# Marca explícita del campo traza cuando la excepción capturada nunca se lanzó
# (no tiene traceback real). Constante compartida por ambos escritores.
MARCA_TRAZA_NO_DISPONIBLE = "(sin traza disponible: la excepcion no se lanzo)"


def ConstruirRegistroError(excepcion, modulo, usuario=None, contexto="",
                           marca_tiempo=None):
    """Construye el modelo `RegistroError` desde la excepción capturada.

    Extrae el detalle STRUCT con el máximo detalle: tipo de la excepción, su
    mensaje, la traza formateada (o la marca explícita de traza no disponible
    si la excepción se construyó sin lanzarse) y el contexto aportado.

    Args:
        excepcion (BaseException): excepción capturada por el try/except.
        modulo (str): módulo o componente donde se capturó.
        usuario (str | None): usuario que provocaba la operación fallida.
        contexto (str): contexto de la operación que falló.
        marca_tiempo (datetime | None): momento de la captura; por defecto,
            el instante de la construcción.

    Returns:
        RegistroError: modelo listo para registrarse (no escribe nada).
    """
    if excepcion.__traceback__ is not None:
        traza = "".join(
            traceback.format_exception(
                type(excepcion), excepcion, excepcion.__traceback__
            )
        )
    else:
        traza = MARCA_TRAZA_NO_DISPONIBLE

    detalle = DetalleError(
        tipo_excepcion=type(excepcion).__name__,
        mensaje=str(excepcion),
        traza=traza,
        contexto=str(contexto),
    )
    return RegistroError(
        modulo=modulo,
        detalle=detalle,
        usuario=usuario,
        marca_tiempo=marca_tiempo or AhoraUtc(),
    )


def ConstruirEventoItem(
    accion,
    identidad_llamante,
    item,
    resultado,
    operacion,
    identidad_ejecucion,
    detalle=None,
    origen_privilegio=None,
):
    """Construye el evento estructurado de un ítem de otorgamiento o revocación.

    Change `fronted-mejorado-revocar` (delta de `audit-logging`, design.md D5):
    el campo `usuario` sale siempre de la identidad del llamante (el otorgante
    o quien revoca), nunca de la identidad con que se ejecutó, de modo que el
    service principal de la App no puede quedar registrado como usuario.

    Args:
        accion (str): acción canónica del evento.
        identidad_llamante (IdentidadLlamante | None): llamante que provocó la
            operación; sin identidad, el usuario queda explícitamente nulo.
        item (ItemGrant): ítem procesado.
        resultado (str): estado final del ítem.
        operacion (str): `otorgar` o `revocar`.
        identidad_ejecucion (str): `llamante` o `app`.
        detalle (str | None): detalle legible del evento.
        origen_privilegio (str | None): en revocaciones, `app` o `externo`.

    Returns:
        EventoBitacora: evento listo para registrar.
    """
    return EventoBitacora(
        accion=accion,
        usuario=identidad_llamante.usuario_bitacora if identidad_llamante is not None else None,
        detalle=detalle,
        resultado=resultado,
        operacion=operacion,
        principal=item.principal.identificador,
        tipo_principal=item.principal.tipo.value,
        objeto=item.objeto.identificador,
        tipo_objeto=item.objeto.tipo.value,
        privilegio=item.privilegio,
        identidad_ejecucion=identidad_ejecucion,
        origen_privilegio=origen_privilegio,
    )
