"""Filtro de alcance del plano de datos (change `fronted-mejorado-revocar`, design.md D4).

Regla aprobada por el humano (2026-11-30, sin condición de otorgante desde el
2026-12-03): el administrador del metastore ve todos los privilegios
directos; cualquier otro llamante ve los de un objeto solo si:

- es propietario del objeto, o del esquema o catálogo que lo contiene; o
- tiene `MANAGE` sobre el objeto, directo o heredado de su contenedor.

Las condiciones cuentan también por pertenencia a grupo (directa o anidada).
Ser administrador del workspace o de la cuenta no amplía el alcance. La App
aplica el filtro fila a fila sobre lo que devuelvan las fuentes, sin confiar
en que la plataforma ya filtró. La visibilidad no autoriza: al revocar decide
la validación de autoridad.
"""

from control_accesos.dominio.enumeraciones import Plano
from control_accesos.inventario.lector_uc import ContenedoresDe


class FiltroAlcanceDatos:
    """Decide qué objetos del plano de datos puede ver el llamante."""

    def __init__(self, identidad_llamante, es_admin_metastore, propietarios, titulares_manage, grupos_del_llamante):
        """Inicializa el filtro con las condiciones ya leídas.

        Args:
            identidad_llamante (IdentidadLlamante | None): llamante.
            es_admin_metastore (bool): resultado del detector.
            propietarios (dict[ObjetoSecurable, str]): propietario por objeto
                (incluidos los contenedores).
            titulares_manage (dict[ObjetoSecurable, set[str]]): titulares de
                `MANAGE` por objeto (incluidos los contenedores).
            grupos_del_llamante (Callable[[Iterable[str]], set[str] | None]):
                cuáles de esos nombres son grupos del llamante (anidados);
                None si no puede evaluarse.
        """
        self._identidad = identidad_llamante
        self._es_admin = bool(es_admin_metastore) and identidad_llamante is not None
        self._propietarios = dict(propietarios)
        self._titulares = {objeto: set(nombres) for objeto, nombres in titulares_manage.items()}
        self._referencias = self._ReferenciasDelLlamante(grupos_del_llamante)

    def PermiteObjeto(self, objeto):
        """True si el llamante puede ver los privilegios directos del objeto."""
        if self._identidad is None or objeto.plano is not Plano.DATOS:
            return False
        if self._es_admin:
            return True
        for candidato in (objeto, *ContenedoresDe(objeto)):
            propietario = self._propietarios.get(candidato)
            if propietario is not None and propietario.casefold() in self._referencias:
                return True
            if any(nombre.casefold() in self._referencias for nombre in self._titulares.get(candidato, ())):
                return True
        return False

    def VisiblePorManage(self, objeto):
        """True si el objeto es visible solo por `MANAGE` (sin ser administrador ni propietario).

        Es el caso en que las vistas de `system` pueden no devolver al
        llamante las filas que otros otorgaron (design.md D4): el inventario
        lo completa consultando el objeto directamente.
        """
        if self._identidad is None or objeto.plano is not Plano.DATOS or self._es_admin:
            return False
        cadena = (objeto, *ContenedoresDe(objeto))
        for candidato in cadena:
            propietario = self._propietarios.get(candidato)
            if propietario is not None and propietario.casefold() in self._referencias:
                return False
        return any(
            nombre.casefold() in self._referencias for candidato in cadena for nombre in self._titulares.get(candidato, ())
        )

    def Filtrar(self, grants):
        """Deja solo los privilegios de objetos visibles, en el orden recibido."""
        return tuple(grant for grant in grants if self.PermiteObjeto(grant.objeto))

    def _ReferenciasDelLlamante(self, grupos_del_llamante):
        """Nombres (en minúsculas) que representan al llamante: él y sus grupos."""
        if self._identidad is None:
            return set()
        propias = {self._identidad.principal.identificador.casefold()}
        if getattr(self._identidad, "app_id", None):
            propias.add(self._identidad.app_id.casefold())
        if self._es_admin:
            return propias
        nombres = {n for n in self._propietarios.values() if n}
        for titulares in self._titulares.values():
            nombres.update(titulares)
        por_comprobar = sorted(n for n in nombres if n.casefold() not in propias)
        miembros = grupos_del_llamante(por_comprobar) if por_comprobar else set()
        if miembros is None:
            # Sin `is_account_group_member`: los grupos directos de la identidad.
            miembros = {grupo.nombre for grupo in self._identidad.grupos if grupo.nombre}
        return propias | {m.casefold() for m in miembros}
