"""Excepciones de la marca visual (capability `ui-branding`).

Change `fronted-mejorado-base`. La marca visual se valida al cargarla y, ante
cualquier dato inválido, se reporta un error explícito que identifica el
atributo y el motivo, sin aplicar valores parciales (spec `ui-branding`,
«Validación de la configuración de marca»).
"""

from control_accesos.configuracion.errores import ErrorConfiguracion


class ErrorConfiguracionMarca(ErrorConfiguracion):
    """La configuración de la marca visual no es válida.

    Attributes:
        atributo (str): ruta del atributo inválido dentro del archivo de
            propiedades (por ejemplo, `marca_visual.paleta_colores`).
        motivo (str): explicación en español de por qué no es válido.
    """

    def __init__(self, atributo, motivo):
        """Inicializa el error con el atributo y el motivo.

        Args:
            atributo (str): ruta del atributo inválido.
            motivo (str): explicación en español.
        """
        super().__init__(
            f"Configuración de marca inválida en '{atributo}': {motivo}"
        )
        self.atributo = atributo
        self.motivo = motivo


class AvisoContrasteAjustado(Exception):
    """Aviso registrado cuando un color declarado se ajustó por contraste.

    No interrumpe la carga: la marca se resuelve con el color ajustado y este
    aviso se entrega a la bitácora de errores para dejar constancia (spec
    `ui-branding`, «Contraste legible garantizado»).
    """


class ErrorLogoNoDisponible(Exception):
    """El logo configurado no pudo obtenerse o no es una imagen admitida.

    La interfaz degrada al nombre de la aplicación; el error se registra en la
    bitácora de errores sin credenciales (spec `ui-branding`, «Degradación
    controlada ante un logo no disponible»).
    """
