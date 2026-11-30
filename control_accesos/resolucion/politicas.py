"""Políticas de autoridad del llamante por plano (change `ui-uso-real`).

Una política decide si el llamante puede otorgar un privilegio sobre un objeto
(design.md D1). Es una estrategia inyectada y compartida por el pre-flight, el
servicio de disponibilidad y el autorizador del modo broker, de modo que la
previsualización y la ejecución apliquen la misma regla:

- `PoliticaCoincidenciaExacta`: el llamante debe tener el privilegio que
  pretende otorgar. Es el comportamiento de la ruta CLI/lote y el valor por
  defecto de quien no inyecta políticas;
- `PoliticaAdministracion`: autoridad de administración del plano de control
  (design.md D2): nivel de administración directo o heredado, o pertenencia al
  grupo de administradores del workspace. Ningún otro rol autoriza por sí solo;
- `PoliticaDecisionDelegada`: plano de datos (design.md D5). No bloquea: el
  grant se ejecuta con la credencial del llamante y decide Unity Catalog; los
  otorgamientos consultados solo dan una indicación orientativa.

La App construye sus políticas con `CrearPoliticasAutoridad`, que lee de
`config/app_properties.json` qué política aplica a cada plano, los niveles de
administración y el grupo de administradores. La ruta CLI/lote no lee esas
claves.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from control_accesos.configuracion.errores import ErrorAtributoConfiguracionAusente
from control_accesos.dominio.enumeraciones import Plano
from control_accesos.dominio.modelos import NormalizarPrivilegio
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio
from control_accesos.resolucion.errores import (
    ErrorConfiguracionPoliticaAutoridad,
    ErrorObjetivoInaccesible,
)
from control_accesos.resolucion.modelos import PrivilegiosEfectivosVista
from control_accesos.resolucion.resolutor import NOMBRE_CANAL_POR_PLANO

# Atributos del archivo de propiedades.
ATRIBUTO_POLITICA_POR_PLANO = "politica_autoridad_por_plano"
ATRIBUTO_NIVELES_ADMINISTRACION = "niveles_administracion_control"
ATRIBUTO_GRUPO_ADMINISTRADORES = "grupo_administradores_workspace"
ATRIBUTO_PRIVILEGIOS_CONFIRMACION = "privilegios_confirmacion_autoridad_datos"

# Nombres de política admitidos en la configuración.
POLITICA_COINCIDENCIA_EXACTA = "coincidencia_exacta"
POLITICA_ADMINISTRACION = "administracion"
POLITICA_DECISION_DELEGADA = "decision_delegada"

# Explicación del bloqueo por falta de autoridad de administración (D6).
EXPLICACION_SIN_ADMINISTRACION = (
    "no tiene nivel de administración ({niveles}) sobre el objeto, ni directo "
    "ni heredado, y no es miembro del grupo de administradores del workspace "
    "'{grupo}'; la autoridad sobre este objeto exige administrar el workspace "
    "o el propio objeto"
)


class BaseAutoridad(Enum):
    """Fundamento por el que una política autoriza al llamante."""

    COINCIDENCIA_EXACTA = "privilegio solicitado entre los efectivos"
    ADMINISTRACION_DIRECTA = "nivel de administración directo"
    ADMINISTRACION_HEREDADA = "nivel de administración heredado"
    GRUPO_ADMINISTRADORES = (
        "pertenencia al grupo de administradores del workspace"
    )
    DECIDE_UNITY_CATALOG = "decisión delegada en Unity Catalog"


class IndicacionAutoridad(Enum):
    """Indicación orientativa de la autoridad en el plano de datos."""

    CONFIRMADA = "confirmada por los otorgamientos consultados"
    NO_DETERMINADA = "no determinada; decide Unity Catalog"


@dataclass(frozen=True)
class DecisionAutoridad:
    """Decisión de una política sobre un ítem.

    Attributes:
        autorizado (bool): True si el llamante puede otorgar.
        base (BaseAutoridad | None): fundamento de la autorización.
        otorgatario (str | None): otorgatario o grupo que aporta la autoridad.
        privilegio_faltante (str | None): autoridad que realmente se evaluó y
            no se encontró; solo cuando no se autoriza.
        explicacion (str | None): texto que describe la comprobación fallida
            cuando no basta con nombrar un privilegio.
        indicacion (IndicacionAutoridad | None): orientación cuando la
            decisión está delegada; nunca bloquea.
    """

    autorizado: bool
    base: Optional[BaseAutoridad] = None
    otorgatario: Optional[str] = None
    privilegio_faltante: Optional[str] = None
    explicacion: Optional[str] = None
    indicacion: Optional[IndicacionAutoridad] = None

    def DescribirBase(self):
        """Texto de la base de la autoridad para la bitácora.

        Returns:
            str | None: base y otorgatario, o None si no se autorizó.
        """
        if self.base is None:
            return None
        if self.otorgatario is None:
            return self.base.value
        return f"{self.base.value} ({self.otorgatario})"


class PoliticaAutoridad(ABC):
    """Estrategia que decide si el llamante puede otorgar sobre un objeto."""

    def ResolverVista(self, resolutor, identidad_llamante, objeto):
        """Obtiene la vista de privilegios que la política necesita.

        Args:
            resolutor (ResolutorPrivilegiosEfectivos): resolutor inyectado.
            identidad_llamante (IdentidadLlamante): identidad del llamante.
            objeto (ObjetoSecurable): objeto objetivo.

        Returns:
            PrivilegiosEfectivosVista: vista del llamante sobre el objeto.
        """
        return resolutor.ResolverPrivilegiosEfectivos(identidad_llamante, objeto)

    @abstractmethod
    def Decidir(self, identidad_llamante, vista, privilegio):
        """Decide sobre un privilegio a partir de la vista resuelta.

        Args:
            identidad_llamante (IdentidadLlamante): identidad del llamante.
            vista: vista devuelta por `ResolverVista`.
            privilegio (str): privilegio que se pretende otorgar.

        Returns:
            DecisionAutoridad: decisión con su fundamento o su motivo.
        """


class PoliticaCoincidenciaExacta(PoliticaAutoridad):
    """El llamante debe tener el mismo privilegio que pretende otorgar."""

    def Decidir(self, identidad_llamante, vista, privilegio):
        """Autoriza solo si el privilegio figura entre los efectivos."""
        if vista.TieneElPrivilegio(privilegio):
            return DecisionAutoridad(
                autorizado=True, base=BaseAutoridad.COINCIDENCIA_EXACTA
            )
        return DecisionAutoridad(
            autorizado=False,
            privilegio_faltante=NormalizarPrivilegio(privilegio),
        )


class PoliticaAdministracion(PoliticaAutoridad):
    """Autoridad de administración del plano de control (design.md D2).

    Attributes:
        niveles (tuple[str, ...]): niveles que permiten administrar permisos.
        grupo_administradores (str): grupo de administradores del workspace.
    """

    def __init__(self, niveles, grupo_administradores):
        """Inicializa la política con los valores de la configuración.

        Args:
            niveles (Iterable[str]): niveles de administración; el primero es
                el que se nombra como autoridad faltante.
            grupo_administradores (str): nombre del grupo de administradores.

        Raises:
            ErrorConfiguracionPoliticaAutoridad: si falta alguno de los dos.
        """
        niveles = tuple(niveles or ())
        if not niveles or not all(
            isinstance(nivel, str) and nivel.strip() for nivel in niveles
        ):
            raise ErrorConfiguracionPoliticaAutoridad(
                f"'{ATRIBUTO_NIVELES_ADMINISTRACION}' debe ser una lista no "
                "vacía de niveles de permiso."
            )
        if not isinstance(grupo_administradores, str) or not (
            grupo_administradores.strip()
        ):
            raise ErrorConfiguracionPoliticaAutoridad(
                f"'{ATRIBUTO_GRUPO_ADMINISTRADORES}' debe ser un nombre de "
                "grupo no vacío."
            )
        self.niveles = tuple(NormalizarPrivilegio(nivel) for nivel in niveles)
        self.grupo_administradores = grupo_administradores.strip()

    def ResolverVista(self, resolutor, identidad_llamante, objeto):
        """Resuelve con la lectura que incluye los otorgamientos heredados."""
        return resolutor.ResolverPrivilegiosDeAutoridad(identidad_llamante, objeto)

    def Decidir(self, identidad_llamante, vista, privilegio):
        """Autoriza por nivel de administración o por pertenencia al grupo.

        Una lectura de otorgamientos denegada no autoriza a nadie (fail-safe).
        """
        if vista.FueConsultaExitosa:
            de_administracion = [
                otorgamiento
                for otorgamiento in vista.otorgamientos
                if otorgamiento.privilegio in self.niveles
            ]
            if de_administracion:
                # El origen directo prevalece sobre el heredado.
                elegido = min(
                    de_administracion,
                    key=lambda o: o.origen is OrigenPrivilegio.HEREDADO,
                )
                base = (
                    BaseAutoridad.ADMINISTRACION_HEREDADA
                    if elegido.origen is OrigenPrivilegio.HEREDADO
                    else BaseAutoridad.ADMINISTRACION_DIRECTA
                )
                return DecisionAutoridad(
                    autorizado=True, base=base, otorgatario=elegido.otorgatario
                )
            if self._EsAdministrador(identidad_llamante):
                return DecisionAutoridad(
                    autorizado=True,
                    base=BaseAutoridad.GRUPO_ADMINISTRADORES,
                    otorgatario=self.grupo_administradores,
                )
        return DecisionAutoridad(
            autorizado=False,
            privilegio_faltante=self.niveles[0],
            explicacion=EXPLICACION_SIN_ADMINISTRACION.format(
                niveles=" o ".join(self.niveles),
                grupo=self.grupo_administradores,
            ),
        )

    def _EsAdministrador(self, identidad_llamante):
        """Indica si el llamante es miembro del grupo de administradores."""
        buscado = self.grupo_administradores.casefold()
        return any(
            (grupo.nombre or "").casefold() == buscado
            for grupo in getattr(identidad_llamante, "grupos", ())
        )


class PoliticaDecisionDelegada(PoliticaAutoridad):
    """La decisión es de Unity Catalog al ejecutar con la credencial OBO.

    No reimplementa propiedad, herencia ni roles administrativos.

    Attributes:
        privilegios_confirmacion (tuple[str, ...]): privilegios cuya presencia
            en los otorgamientos confirma que el llamante puede otorgar.
    """

    def __init__(self, privilegios_confirmacion):
        """Inicializa la política con los privilegios que confirman autoridad.

        Raises:
            ErrorConfiguracionPoliticaAutoridad: si no es una lista no vacía.
        """
        if not isinstance(privilegios_confirmacion, (list, tuple)) or not (
            privilegios_confirmacion
        ):
            raise ErrorConfiguracionPoliticaAutoridad(
                f"'{ATRIBUTO_PRIVILEGIOS_CONFIRMACION}' debe ser una lista no "
                "vacía de privilegios."
            )
        self.privilegios_confirmacion = tuple(
            NormalizarPrivilegio(p) for p in privilegios_confirmacion
        )

    def ResolverVista(self, resolutor, identidad_llamante, objeto):
        """Consulta los otorgamientos sin que un fallo detenga el ítem.

        El resolutor ya deja el fallo en la bitácora de errores; aquí se
        convierte en una vista sin consulta exitosa.
        """
        try:
            return super().ResolverVista(resolutor, identidad_llamante, objeto)
        except ErrorObjetivoInaccesible:
            return PrivilegiosEfectivosVista(
                objeto=objeto,
                plano=objeto.plano,
                canal_consultado=NOMBRE_CANAL_POR_PLANO[objeto.plano],
                fue_consulta_exitosa=False,
            )

    def Decidir(self, identidad_llamante, vista, privilegio):
        """Autoriza siempre e indica si los otorgamientos lo confirman."""
        confirmada = vista.FueConsultaExitosa and any(
            vista.TieneElPrivilegio(p) for p in self.privilegios_confirmacion
        )
        return DecisionAutoridad(
            autorizado=True,
            base=BaseAutoridad.DECIDE_UNITY_CATALOG,
            indicacion=(
                IndicacionAutoridad.CONFIRMADA
                if confirmada
                else IndicacionAutoridad.NO_DETERMINADA
            ),
        )


class PoliticasAutoridad:
    """Política vigente de cada plano.

    Attributes:
        por_plano (dict[Plano, PoliticaAutoridad]): política de cada plano.
    """

    def __init__(self, por_plano):
        """Inicializa el selector con una política por cada plano.

        Raises:
            ErrorConfiguracionPoliticaAutoridad: si falta la de algún plano.
        """
        faltantes = [plano.value for plano in Plano if plano not in por_plano]
        if faltantes:
            raise ErrorConfiguracionPoliticaAutoridad(
                f"Falta la política de autoridad de: {', '.join(faltantes)}."
            )
        self.por_plano = dict(por_plano)

    @classmethod
    def PorDefecto(cls):
        """Coincidencia exacta en ambos planos (ruta CLI/lote)."""
        return cls({plano: PoliticaCoincidenciaExacta() for plano in Plano})

    def ParaPlano(self, plano):
        """Devuelve la política del plano."""
        return self.por_plano[plano]


def CrearPoliticasAutoridad(configuracion):
    """Construye las políticas de la App desde el archivo de propiedades.

    Args:
        configuracion (ConfiguracionApp): configuración del proyecto.

    Returns:
        PoliticasAutoridad: política de cada plano.

    Raises:
        ErrorConfiguracionPoliticaAutoridad: si un atributo falta o su valor no
            se reconoce. Quien compone no debe clasificar ningún ítem.
    """
    nombres = _Atributo(configuracion, ATRIBUTO_POLITICA_POR_PLANO)
    niveles = _Atributo(configuracion, ATRIBUTO_NIVELES_ADMINISTRACION)
    grupo = _Atributo(configuracion, ATRIBUTO_GRUPO_ADMINISTRADORES)
    if not isinstance(niveles, list):
        raise ErrorConfiguracionPoliticaAutoridad(
            f"'{ATRIBUTO_NIVELES_ADMINISTRACION}' debe ser una lista."
        )
    if not isinstance(nombres, dict):
        raise ErrorConfiguracionPoliticaAutoridad(
            f"'{ATRIBUTO_POLITICA_POR_PLANO}' debe asociar cada plano con una "
            "política."
        )

    constructores = {
        Plano.DATOS: {
            POLITICA_COINCIDENCIA_EXACTA: PoliticaCoincidenciaExacta,
            POLITICA_DECISION_DELEGADA: lambda: PoliticaDecisionDelegada(
                _Atributo(configuracion, ATRIBUTO_PRIVILEGIOS_CONFIRMACION)
            ),
        },
        Plano.CONTROL: {
            POLITICA_COINCIDENCIA_EXACTA: PoliticaCoincidenciaExacta,
            POLITICA_ADMINISTRACION: lambda: PoliticaAdministracion(niveles, grupo),
        },
    }
    por_plano = {}
    for plano, admitidas in constructores.items():
        nombre = nombres.get(plano.value)
        if nombre not in admitidas:
            raise ErrorConfiguracionPoliticaAutoridad(
                f"'{ATRIBUTO_POLITICA_POR_PLANO}' declara '{nombre}' para el "
                f"plano {plano.value}; se admite: {', '.join(sorted(admitidas))}."
            )
        por_plano[plano] = admitidas[nombre]()
    return PoliticasAutoridad(por_plano)


def _Atributo(configuracion, nombre):
    """Lee un atributo obligatorio traduciendo su ausencia al error propio."""
    try:
        return configuracion.ObtenerAtributo(nombre)
    except ErrorAtributoConfiguracionAusente as excepcion:
        raise ErrorConfiguracionPoliticaAutoridad(str(excepcion)) from excepcion
