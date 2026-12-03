"""Errores de la selección por nombres (change `fronted-mejorado-seleccion`)."""


class ErrorSeleccionNombres(ValueError):
    """Entrada o configuración de la selección por nombres inválida.

    Se usa para el exceso de nombres en un pegado o en una operación de
    resolución, y para reglas de selección mal declaradas en el archivo de
    propiedades. El mensaje está en español y nunca contiene secretos.
    """
