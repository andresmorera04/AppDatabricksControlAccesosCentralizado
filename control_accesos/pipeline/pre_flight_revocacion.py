"""Pre-flight de la revocación (change `fronted-mejorado-revocar`, capability `grant-revocation`).

Primera fase de cada ítem del pipeline de revocación (design.md D1). Es de
solo lectura: consulta los privilegios vigentes de cada objeto y la autoridad
del llamante, y no modifica nada ni registra eventos. Por ítem decide:

1. **No revocable:** la propiedad de un objeto no se retira por esta vía.
2. **Vigencia directa:** el privilegio debe figurar como otorgado
   directamente al principal sobre el objeto. Si no figura, se explica por
   qué: heredado de un contenedor (catálogo o esquema), heredado de un grupo
   del principal, o ya no vigente. En el plano de datos la lectura usa la
   credencial del llamante, y Unity Catalog solo le devuelve todas las filas
   si es propietario, tiene `MANAGE` o administra el metastore: si el
   privilegio es de otro principal y la lectura no muestra filas ajenas ni
   confirma `MANAGE`, no se afirma «ya no vigente» sino «sin autoridad», sin
   revelar si el privilegio existe (hallazgo aprobado el 2026-12-04).
3. **Autoridad del llamante:** la misma regla que al otorgar sobre ese
   objeto (políticas por plano de `control_accesos/resolucion/`): en el plano
   de datos decide Unity Catalog al ejecutar con la credencial del llamante;
   en el plano de control se exige administración del objeto o del workspace.

Marca además si el privilegio es propio: el principal es el llamante, o un
grupo del llamante que le aporta su autoridad sobre el objeto.

Cada objeto distinto se consulta una sola vez por clasificación.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from control_accesos.dominio.enumeraciones import Plano, TipoPrincipal
from control_accesos.dominio.modelos import ResultadoItem
from control_accesos.pipeline.enrutador import EnrutadorCanales
from control_accesos.resolucion.errores import ErrorResolucionPrivilegios
from control_accesos.resolucion.modelos import MensajePrivilegiosInsuficientes
from control_accesos.resolucion.politicas import IndicacionAutoridad

# Privilegios que expresan la propiedad del objeto: no son otorgamientos
# revocables (design.md D9). `IS_OWNER` es el nivel de propiedad de la
# Permissions API; `OWNER`/`OWNERSHIP` cubren la escritura de Unity Catalog.
PRIVILEGIOS_NO_REVOCABLES = ("IS_OWNER", "OWNER", "OWNERSHIP")

# Marcas en el texto de un error de lectura que indican que el objeto no
# existe (Unity Catalog y Permissions API).
MARCAS_OBJETO_INEXISTENTE = (
    "NOT_FOUND",
    "DOES_NOT_EXIST",
    "NOT FOUND",
    "DOES NOT EXIST",
    "CANNOT BE FOUND",
)

CAUSA_VISTA_PARCIAL = (
    "el llamante no tiene autoridad para revocar {privilegio} de '{principal}' sobre {objeto}: "
    "para revocar privilegios de otros principals hay que ser propietario del objeto o de su "
    "esquema o catálogo, tener MANAGE sobre él o administrar el metastore. No se modificó nada"
)

CAUSA_SIN_IDENTIDAD = (
    "no se resolvió la identidad del llamante, por lo que no puede afirmarse "
    "que tenga autoridad para revocar {privilegio} sobre {objeto}"
)


class MotivoBloqueoRevocacion(Enum):
    """Motivo por el que un ítem no se ejecuta."""

    SIN_AUTORIDAD = "sin_autoridad"
    NO_VIGENTE = "no_vigente"
    HEREDADO_GRUPO = "heredado_grupo"
    HEREDADO_CONTENEDOR = "heredado_contenedor"
    NO_REVOCABLE = "no_revocable"
    ERROR_CONSULTA = "error_consulta"


@dataclass(frozen=True)
class ItemClasificadoRevocacion:
    """Clasificación de un ítem de revocación.

    Attributes:
        item (ItemGrant): ítem clasificado.
        ejecutable (bool): True si puede revocarse.
        motivo (MotivoBloqueoRevocacion | None): motivo del bloqueo.
        resultado (ResultadoItem | None): resultado del bloqueo (`fallido` o
            `privilegios_insuficientes`) con su detalle; None si es ejecutable.
        es_propio (bool): el principal es el llamante o un grupo que le
            aporta su autoridad sobre el objeto.
        decision (DecisionAutoridad | None): decisión de la política cuando se
            evaluó la autoridad.
    """

    item: object
    ejecutable: bool
    motivo: Optional[MotivoBloqueoRevocacion] = None
    resultado: Optional[ResultadoItem] = None
    es_propio: bool = False
    decision: object = None

    @property
    def detalle(self):
        """Motivo legible del bloqueo, o None si el ítem es ejecutable."""
        return None if self.resultado is None else self.resultado.detalle


@dataclass(frozen=True)
class ClasificacionRevocacion:
    """Clasificación de un lote de revocación, en el orden recibido.

    Attributes:
        items (tuple[ItemClasificadoRevocacion, ...]): un elemento por ítem.
    """

    items: tuple

    @property
    def ejecutables(self):
        """Ítems que pueden revocarse, en el orden recibido."""
        return tuple(clasificado.item for clasificado in self.items if clasificado.ejecutable)

    @property
    def items_ejecutables(self):
        """Alias de `ejecutables` con el nombre que usa el almacén de confirmaciones."""
        return self.ejecutables

    @property
    def bloqueados(self):
        """Clasificaciones de los ítems bloqueados, en el orden recibido."""
        return tuple(clasificado for clasificado in self.items if not clasificado.ejecutable)

    @property
    def HayEjecutables(self):
        """True si al menos un ítem puede revocarse."""
        return any(clasificado.ejecutable for clasificado in self.items)


def ClaveDePrivilegio(privilegio):
    """Forma comparable de un privilegio: `APPLY TAG` y `APPLY_TAG` coinciden."""
    return " ".join(str(privilegio).replace("_", " ").upper().split())


def MismoPrincipal(uno, otro):
    """Compara principals por identificador sin distinguir mayúsculas.

    El tipo no se compara: Unity Catalog solo informa el texto del
    otorgatario y el tipo se deduce de su forma.
    """
    return uno.identificador.casefold() == otro.identificador.casefold()


def CoincideGrant(grant, item, objeto=None):
    """Indica si un otorgamiento reportado corresponde al ítem.

    Args:
        grant (ItemGrant): otorgamiento reportado por el canal.
        item (ItemGrant): ítem buscado.
        objeto (ObjetoSecurable | None): objeto exigido al otorgamiento; por
            defecto, el del ítem (privilegio directo).

    Returns:
        bool: True si coinciden principal, privilegio y objeto.
    """
    return (
        MismoPrincipal(grant.principal, item.principal)
        and ClaveDePrivilegio(grant.privilegio) == ClaveDePrivilegio(item.privilegio)
        and grant.objeto == (item.objeto if objeto is None else objeto)
    )


def _NombreObjeto(objeto):
    return f"{objeto.tipo.value} '{objeto.identificador}'"


class PreFlightRevocacion:
    """Clasifica los ítems de una revocación sin modificar nada."""

    def __init__(
        self,
        canal_datos,
        canal_control,
        resolutor_privilegios,
        politicas,
        grupos_de_principal=None,
    ):
        """Inicializa la fase con sus colaboradores.

        Args:
            canal_datos (Canal): canal del plano de datos (lectura).
            canal_control (Canal): canal del plano de control (lectura).
            resolutor_privilegios (ResolutorPrivilegiosEfectivos): resuelve los
                privilegios del llamante sobre cada objeto.
            politicas (PoliticasAutoridad): la misma política por plano que se
                aplica al otorgar.
            grupos_de_principal (Callable[[Principal], Iterable[str]] | None):
                nombres de los grupos de un principal, para explicar un
                privilegio heredado de un grupo. Sin ella solo se conocen los
                grupos del propio llamante.

        Raises:
            ValueError: si falta el resolutor o las políticas.
        """
        if resolutor_privilegios is None or politicas is None:
            raise ValueError(
                "El pre-flight de revocación requiere el resolutor de privilegios y las "
                "políticas de autoridad: sin ellos no puede validarse al llamante."
            )
        self._enrutador = EnrutadorCanales(canal_datos=canal_datos, canal_control=canal_control)
        self._resolutor = resolutor_privilegios
        self._politicas = politicas
        self._grupos_de_principal = grupos_de_principal

    def Clasificar(self, items, identidad_llamante):
        """Clasifica cada ítem como ejecutable o bloqueado, con su motivo.

        Args:
            items (Iterable[ItemGrant]): ítems a revocar.
            identidad_llamante (IdentidadLlamante | None): llamante.

        Returns:
            ClasificacionRevocacion: una clasificación por ítem, en orden.
        """
        items = list(items)
        vigentes = {}
        vistas = {}
        clasificados = []
        for item in items:
            clasificados.append(self._ClasificarItem(item, identidad_llamante, vigentes, vistas))
        return ClasificacionRevocacion(items=tuple(clasificados))

    def _ClasificarItem(self, item, identidad, vigentes, vistas):
        """Aplica al ítem, en orden, las comprobaciones de la fase."""
        if identidad is None:
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.SIN_AUTORIDAD,
                ResultadoItem.PrivilegiosInsuficientes(
                    item,
                    causa=CAUSA_SIN_IDENTIDAD.format(
                        privilegio=item.privilegio, objeto=_NombreObjeto(item.objeto)
                    ),
                ),
            )

        if ClaveDePrivilegio(item.privilegio) in {ClaveDePrivilegio(p) for p in PRIVILEGIOS_NO_REVOCABLES}:
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.NO_REVOCABLE,
                ResultadoItem.Fallido(
                    item,
                    detalle=(
                        f"No se revoca {item.privilegio} de '{item.principal.identificador}' sobre "
                        f"{_NombreObjeto(item.objeto)}: es la propiedad del objeto y la propiedad "
                        "no se retira por esta vía; debe transferirse desde el propio objeto."
                    ),
                ),
                es_propio=self._EsPrincipalLlamante(item.principal, identidad),
            )

        grants = self._Vigentes(item.objeto, vigentes)
        if isinstance(grants, Exception):
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.ERROR_CONSULTA,
                ResultadoItem.Fallido(item, detalle=self._MotivoLectura(item, grants)),
            )

        if not any(CoincideGrant(grant, item) for grant in grants):
            return self._BloqueadoPorNoDirecto(item, identidad, grants, vistas)

        vista = self._Vista(item.objeto, identidad, vistas)
        if isinstance(vista, Exception):
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.ERROR_CONSULTA,
                ResultadoItem.Fallido(item, detalle=str(vista)),
            )
        decision = self._politicas.ParaPlano(item.objeto.plano).Decidir(identidad, vista, item.privilegio)
        es_propio = self._EsPropio(item, identidad, vista, decision)
        if not decision.autorizado:
            mensaje = MensajePrivilegiosInsuficientes(
                objeto=item.objeto,
                plano=item.objeto.plano,
                privilegio_requerido=item.privilegio,
                privilegio_faltante=decision.privilegio_faltante,
                explicacion=decision.explicacion,
                operacion="revocar",
            )
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.SIN_AUTORIDAD,
                ResultadoItem.PrivilegiosInsuficientes(item, causa=mensaje.ComoTexto()),
                es_propio=es_propio,
                decision=decision,
            )
        return ItemClasificadoRevocacion(item=item, ejecutable=True, es_propio=es_propio, decision=decision)

    @staticmethod
    def _Bloqueado(item, motivo, resultado, es_propio=False, decision=None):
        return ItemClasificadoRevocacion(
            item=item,
            ejecutable=False,
            motivo=motivo,
            resultado=resultado,
            es_propio=es_propio,
            decision=decision,
        )

    def _BloqueadoPorNoDirecto(self, item, identidad, grants, vistas):
        """Explica por qué el privilegio no figura como directo."""
        contenedor = next(
            (
                grant.objeto
                for grant in grants
                if grant.objeto != item.objeto and CoincideGrant(grant, item, objeto=grant.objeto)
            ),
            None,
        )
        if contenedor is not None:
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.HEREDADO_CONTENEDOR,
                ResultadoItem.Fallido(
                    item,
                    detalle=(
                        f"'{item.principal.identificador}' no tiene {item.privilegio} otorgado "
                        f"directamente sobre {_NombreObjeto(item.objeto)}: lo hereda del "
                        f"{_NombreObjeto(contenedor)}, y debe retirarse allí."
                    ),
                ),
            )

        grupo = self._GrupoQueLoOtorga(item, identidad, grants)
        if grupo is not None:
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.HEREDADO_GRUPO,
                ResultadoItem.Fallido(
                    item,
                    detalle=(
                        f"'{item.principal.identificador}' tiene {item.privilegio} sobre "
                        f"{_NombreObjeto(item.objeto)} por pertenecer al grupo '{grupo}': "
                        "el privilegio proviene del grupo y debe retirarse al grupo o sacar al "
                        "principal del grupo."
                    ),
                ),
            )

        if not self._LecturaCompleta(item, identidad, grants, vistas):
            return self._Bloqueado(
                item,
                MotivoBloqueoRevocacion.SIN_AUTORIDAD,
                ResultadoItem.PrivilegiosInsuficientes(
                    item,
                    causa=CAUSA_VISTA_PARCIAL.format(
                        privilegio=item.privilegio,
                        principal=item.principal.identificador,
                        objeto=_NombreObjeto(item.objeto),
                    ),
                ),
            )

        return self._Bloqueado(
            item,
            MotivoBloqueoRevocacion.NO_VIGENTE,
            ResultadoItem.Fallido(
                item,
                detalle=(
                    f"El privilegio {item.privilegio} de '{item.principal.identificador}' sobre "
                    f"{_NombreObjeto(item.objeto)} ya no estaba vigente: no se modificó nada."
                ),
            ),
        )

    def _LecturaCompleta(self, item, identidad, grants, vistas):
        """True si la lectura permite afirmar que el privilegio ya no está vigente.

        El plano de control se lee con la identidad de la App (lectura
        completa). En el plano de datos el llamante siempre ve sus propias
        filas; las de otros, solo si Unity Catalog se las devuelve: hay filas
        de principals que no son él ni sus grupos, o sus privilegios
        confirman la autoridad (`MANAGE`).
        """
        if item.objeto.plano is not Plano.DATOS or self._EsPrincipalLlamante(item.principal, identidad):
            return True
        propias = {identidad.principal.identificador.casefold()}
        if getattr(identidad, "app_id", None):
            propias.add(identidad.app_id.casefold())
        propias.update(grupo.nombre.casefold() for grupo in identidad.grupos if grupo.nombre)
        if any(grant.principal.identificador.casefold() not in propias for grant in grants):
            return True
        vista = self._Vista(item.objeto, identidad, vistas)
        if isinstance(vista, Exception):
            return False
        decision = self._politicas.ParaPlano(item.objeto.plano).Decidir(identidad, vista, item.privilegio)
        return getattr(decision, "indicacion", None) is IndicacionAutoridad.CONFIRMADA

    def _GrupoQueLoOtorga(self, item, identidad, grants):
        """Nombre del grupo del principal que tiene el privilegio directo."""
        if item.principal.tipo is TipoPrincipal.GRUPO:
            return None
        grupos = {nombre.casefold(): nombre for nombre in self._GruposDe(item.principal, identidad)}
        for grant in grants:
            nombre = grant.principal.identificador
            if (
                nombre.casefold() in grupos
                and grant.objeto == item.objeto
                and ClaveDePrivilegio(grant.privilegio) == ClaveDePrivilegio(item.privilegio)
            ):
                return nombre
        return None

    def _GruposDe(self, principal, identidad):
        """Grupos conocidos del principal (los del llamante si es él mismo)."""
        if self._EsPrincipalLlamante(principal, identidad):
            return [grupo.nombre for grupo in identidad.grupos if grupo.nombre]
        if self._grupos_de_principal is None:
            return []
        try:
            return [nombre for nombre in self._grupos_de_principal(principal) if nombre]
        except Exception:  # noqa: BLE001 - sin grupos solo se pierde la explicación
            return []

    def _Vigentes(self, objeto, cache):
        """Privilegios vigentes del objeto (una lectura por objeto)."""
        if objeto not in cache:
            try:
                cache[objeto] = list(self._enrutador.CanalParaObjeto(objeto).ListarGrantsVigentes(objeto))
            except Exception as excepcion:  # noqa: BLE001 - fallo por objeto
                cache[objeto] = excepcion
        return cache[objeto]

    def _Vista(self, objeto, identidad, cache):
        """Vista de autoridad del llamante sobre el objeto (una por objeto)."""
        if objeto not in cache:
            try:
                cache[objeto] = self._politicas.ParaPlano(objeto.plano).ResolverVista(
                    self._resolutor, identidad, objeto
                )
            except ErrorResolucionPrivilegios as excepcion:
                cache[objeto] = excepcion
        return cache[objeto]

    @staticmethod
    def _MotivoLectura(item, excepcion):
        """Motivo legible de un fallo al consultar los privilegios del objeto."""
        texto = str(excepcion)
        if any(marca in texto.upper() for marca in MARCAS_OBJETO_INEXISTENTE):
            return (
                f"No se puede revocar {item.privilegio} sobre {_NombreObjeto(item.objeto)}: el "
                f"objeto no existe o ya no es accesible. Causa: {texto}"
            )
        return (
            f"No se pudieron consultar los privilegios de {_NombreObjeto(item.objeto)} para "
            f"revocar {item.privilegio} a '{item.principal.identificador}'. Causa: {texto}"
        )

    @staticmethod
    def _EsPrincipalLlamante(principal, identidad):
        if identidad is None:
            return False
        referencias = {identidad.principal.identificador.casefold()}
        if getattr(identidad, "app_id", None):
            referencias.add(identidad.app_id.casefold())
        return principal.identificador.casefold() in referencias

    def _EsPropio(self, item, identidad, vista, decision):
        """El principal es el llamante o un grupo que le aporta su autoridad.

        Un grupo aporta autoridad cuando es el otorgatario de la decisión, o
        cuando tiene sobre el objeto un privilegio de los que la política del
        plano considera autoridad (niveles de administración o privilegios de
        confirmación). Pertenecer al grupo sin más no basta.
        """
        principal = item.principal
        if self._EsPrincipalLlamante(principal, identidad):
            return True
        if principal.tipo is not TipoPrincipal.GRUPO:
            return False
        nombre = principal.identificador.casefold()
        if not any((grupo.nombre or "").casefold() == nombre for grupo in identidad.grupos):
            return False
        if decision is not None and (decision.otorgatario or "").casefold() == nombre:
            return True
        politica = self._politicas.ParaPlano(item.objeto.plano)
        de_autoridad = {
            ClaveDePrivilegio(p)
            for p in (getattr(politica, "niveles", None) or getattr(politica, "privilegios_confirmacion", ()))
        }
        return any(
            ClaveDePrivilegio(o.privilegio) in de_autoridad
            and nombre in {(o.otorgatario or "").casefold(), (o.referencia_coincidente or "").casefold()}
            for o in getattr(vista, "otorgamientos", ())
        )


# Prefijo de la operación en la huella: una confirmación de otorgamiento
# nunca coincide con una de revocación (design.md D6).
PREFIJO_HUELLA_REVOCACION = "revocar"


def HuellaRevocacion(items):
    """Huella canónica de un lote de revocación, independiente del orden.

    Es el conjunto de ternas (tipo e identificador del principal, tipo e
    identificador del objeto, privilegio normalizado) con el prefijo de la
    operación. Un conjunto distinto produce otra huella.

    Args:
        items (Iterable[ItemGrant]): ítems ejecutables del lote.

    Returns:
        str: huella estable ante reordenamientos y duplicados.
    """
    ternas = sorted(
        {
            "|".join(
                (
                    item.principal.tipo.value,
                    item.principal.identificador.casefold(),
                    item.objeto.tipo.value,
                    item.objeto.identificador,
                    ClaveDePrivilegio(item.privilegio),
                )
            )
            for item in items
        }
    )
    return PREFIJO_HUELLA_REVOCACION + ":" + ";".join(ternas)
