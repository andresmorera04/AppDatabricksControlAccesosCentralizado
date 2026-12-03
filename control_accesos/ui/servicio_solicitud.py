"""Servicio de construcción y validación de solicitudes de grants de la UI.

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`, tarea 4.1.

Capa de aplicación entre la selección del usuario y el pipeline: valida la
cardinalidad y la forma de la solicitud y construye el modelo del dominio
(`SolicitudGrant` 1 a 1, o `SolicitudLoteGrant` 1 a N / N a 1 / N a M),
reutilizando los modelos del dominio y la `ConsultoraMatrizPrivilegios` (sin
regla de autorización nueva). Valida, antes de invocar al pipeline y en este
orden:

- conjuntos no vacíos (principal, privilegio, objeto), con mensaje por conjunto;
- principals y objetos con identificación de dominio válida (no vacía);
- un único grupo de tipos de objeto por solicitud, en cualquier cardinalidad
  (change `fronted-mejorado-seleccion`): las variantes de «Tablas / Vistas»
  cuentan como un mismo tipo, cualquier otra mezcla se rechaza;
- cada privilegio es válido para al menos un tipo del grupo según la matriz;
  la compatibilidad de cada privilegio con el tipo real de cada objeto se
  resuelve por ítem en la previsualización (spec `grant-management-ui` -
  «Privilegio que no aplica a una de las variantes»).
"""

from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import (
    GrupoDeTipo,
    NormalizarPrivilegio,
    ObjetoSecurable,
    Principal,
    SolicitudGrant,
    SolicitudLoteGrant,
    ValidarLimiteItems,
)
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios

# Identificador del módulo para trazas y mensajes (convención del proyecto).
MODULO_SOLICITUD_UI = "ui.servicio_solicitud"


class ErrorSolicitudUi(RuntimeError):
    """Solicitud de grants de la UI inválida en su forma o cardinalidad."""


class ServicioSolicitudGrantsUi:
    """Valida y construye la solicitud de grants a partir de la selección.

    Attributes:
        consultora (ConsultoraMatrizPrivilegios): consultora de la matriz para
            validar cada combinación privilegio x tipo de objeto.
        limite_items_por_lote (int | None): límite de ítems de una solicitud
            (`limite_items_por_lote` de la configuración, change
            `fronted-mejorado-seleccion`); None no aplica límite.
    """

    def __init__(self, consultora=None, limite_items_por_lote=None):
        """Inicializa el servicio con la consultora y el límite inyectados.

        Args:
            consultora (ConsultoraMatrizPrivilegios | None): consultora a usar;
                None usa la matriz declarada del proyecto.
            limite_items_por_lote (int | None): límite de ítems configurado;
                None no aplica límite.
        """
        self._consultora = (
            ConsultoraMatrizPrivilegios() if consultora is None else consultora
        )
        self._limite_items_por_lote = limite_items_por_lote

    def Construir(self, principales, privilegios, objetos):
        """Valida la selección y construye la solicitud del dominio.

        Args:
            principales (Iterable[Principal]): principals de la selección.
            privilegios (Iterable[str]): privilegios seleccionados.
            objetos (Iterable[ObjetoSecurable]): objetos seleccionados.

        Returns:
            SolicitudGrant | SolicitudLoteGrant: solicitud validada (1 a 1 para
                un principal y un objeto; lote para 1 a N, N a 1 o N a M).

        Raises:
            ErrorSolicitudUi: si la forma es inválida (conjuntos vacíos,
                identificadores inválidos, grupos de tipos de objeto mezclados
                o privilegio que ningún tipo del grupo admite).
        """
        lista_principales = tuple(principales or ())
        lista_privilegios = tuple(privilegios or ())
        lista_objetos = tuple(objetos or ())

        if not lista_principales:
            raise ErrorSolicitudUi(
                "La solicitud de grants requiere al menos un principal."
            )
        if not lista_privilegios:
            raise ErrorSolicitudUi(
                "La solicitud de grants requiere al menos un privilegio."
            )
        if not lista_objetos:
            raise ErrorSolicitudUi(
                "La solicitud de grants requiere al menos un objeto."
            )

        self._ValidarPrincipales(lista_principales)
        grupo_objeto = self._ValidarObjetos(lista_objetos)
        self._ValidarPrivilegios(lista_privilegios, grupo_objeto)

        varios_principales = len(lista_principales) > 1
        varios_objetos = len(lista_objetos) > 1

        privilegios_canonicos = tuple(
            dict.fromkeys(
                NormalizarPrivilegio(privilegio) for privilegio in lista_privilegios
            )
        )

        # Límite de ítems (spec `grant-management-ui` - «Solicitud por encima
        # del límite de ítems»): se cuenta sobre las combinaciones distintas y
        # aplica en cualquier cardinalidad, antes de construir la solicitud.
        cantidad_items = (
            len(dict.fromkeys(lista_principales))
            * len(dict.fromkeys(lista_objetos))
            * len(privilegios_canonicos)
        )
        try:
            ValidarLimiteItems(cantidad_items, self._limite_items_por_lote)
        except ErrorDominio as error:
            raise ErrorSolicitudUi(str(error)) from error

        if not varios_principales and not varios_objetos:
            return SolicitudGrant.Crear(
                principal=lista_principales[0],
                privilegios=privilegios_canonicos,
                objeto=lista_objetos[0],
            )
        return SolicitudLoteGrant(
            principales=lista_principales,
            privilegios=privilegios_canonicos,
            objetos=lista_objetos,
            limite_items=self._limite_items_por_lote,
        )

    @staticmethod
    def _ValidarPrincipales(principales):
        """Valida que cada principal sea un `Principal` con identificador.

        Raises:
            ErrorSolicitudUi: si algún principal no es de dominio o no tiene
                identificador.
        """
        for principal in principales:
            if not isinstance(principal, Principal) or not principal.identificador:
                raise ErrorSolicitudUi(
                    "Principal inválido: se requiere un principal del dominio "
                    "con identificador no vacío."
                )

    @staticmethod
    def _ValidarObjetos(objetos):
        """Valida los objetos y exige un único grupo de tipos para todos.

        Returns:
            GrupoTipoObjeto: el grupo único de los objetos.

        Raises:
            ErrorSolicitudUi: si algún objeto no es de dominio, no tiene
                identificador o los objetos mezclan grupos de tipos.
        """
        for objeto in objetos:
            if not isinstance(objeto, ObjetoSecurable) or not objeto.identificador:
                raise ErrorSolicitudUi(
                    "Objeto inválido: se requiere un objeto del dominio con "
                    "identificador no vacío."
                )

        grupos = {GrupoDeTipo(objeto.tipo) for objeto in objetos}
        if len(grupos) != 1:
            # Tipos reales en orden de aparición, sin repetir, para el mensaje.
            tipos_recibidos = ", ".join(
                dict.fromkeys(objeto.tipo.value for objeto in objetos)
            )
            raise ErrorSolicitudUi(
                "La solicitud debe usar un único tipo de objeto; las variantes "
                "de tablas y vistas cuentan como un mismo tipo. Se recibieron "
                f"objetos de los tipos: {tipos_recibidos}."
            )
        return next(iter(grupos))

    def _ValidarPrivilegios(self, privilegios, grupo_objeto):
        """Valida que cada privilegio aplique a algún tipo del grupo.

        Un privilegio que solo aplica a algunas variantes del grupo se admite:
        la previsualización bloquea por matriz los ítems cuyo tipo real no lo
        admite, con su motivo.

        Raises:
            ErrorSolicitudUi: si algún privilegio no es válido para ningún tipo
                del grupo, con el mensaje preciso de la consultora.
        """
        for privilegio in privilegios:
            if not self._consultora.EsValidoParaElGrupo(privilegio, grupo_objeto):
                raise ErrorSolicitudUi(
                    self._consultora.MensajePrivilegioFueraDelGrupo(
                        privilegio, grupo_objeto
                    )
                )
