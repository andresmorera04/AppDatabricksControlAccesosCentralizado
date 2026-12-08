"""Lector de permisos del plano de control (change `fronted-mejorado-revocar`, design.md D4).

No existe un índice inverso de permisos en el plano de control: se enumeran
los objetos de cada tipo con el descubridor y se lee la lista de permisos de
cada uno con la identidad de la App. Una sola lectura por objeto sirve para:

- las **entradas directas** (las heredadas se descartan), y
- la **autoridad del llamante** sobre el objeto, evaluada con la misma
  política de administración que al otorgar (nivel de administración directo
  o heredado, o administrador del workspace).

Como la lectura va con la identidad de la App, solo se devuelven entradas de
objetos que el llamante administra. Las lecturas se hacen en paralelo con
concurrencia acotada, los objetos candidatos van primero y la lista de
permisos se guarda en caché por objeto con vigencia, invalidable tras una
revocación u otorgamiento. La caché guarda la lista de permisos, nunca la
decisión de un llamante.

Nombres legibles (tarea 7.11): los listados del descubridor informan el
nombre de cada objeto (p. ej. «Serverless Starter Warehouse» para un SQL
warehouse identificado por un id opaco). La enumeración los guarda en la
misma caché, por listado; cuando se leen objetos indicados, se reutiliza esa
caché o se enumera solo el listado de los tipos pedidos. Un fallo al obtener
nombres nunca hace fallar la lectura: el objeto queda sin nombre.
"""

import sys
import threading
import time
from dataclasses import dataclass, field

from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable
from control_accesos.inventario.concurrencia import MapearEnParalelo
from control_accesos.inventario.lector_uc import FuenteFallida
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

MODULO_BITACORA_ERRORES = "inventario.lector_control"

# Listado del descubridor de cada tipo del plano de control, en orden.
_TIPO_DE_LISTADO = {
    "ListarClusters": TipoObjeto.COMPUTO_CLASICO,
    "ListarServerless": TipoObjeto.COMPUTO_SERVERLESS,
    "ListarWarehouses": TipoObjeto.SQL_WAREHOUSE,
    "ListarApps": TipoObjeto.DATABRICK_APP,
    "ListarUsoTokens": TipoObjeto.USO_TOKEN,
}
LISTADOS_DESCUBRIDOR = tuple(_TIPO_DE_LISTADO)


@dataclass(frozen=True)
class _ClaveNombres:
    """Clave de la caché para los nombres de un listado (distinta de cualquier objeto)."""

    listado: str


@dataclass(frozen=True)
class LecturaControl:
    """Resultado de una lectura del plano de control.

    Attributes:
        grants (tuple[ItemGrant, ...]): permisos directos de los objetos que
            el llamante administra.
        fuentes_fallidas (tuple[FuenteFallida, ...]): listados o lecturas con fallo.
        nombres (dict[ObjetoSecurable, str]): nombre legible de los objetos
            de las entradas, cuando se conoce y difiere del identificador.
    """

    grants: tuple = ()
    fuentes_fallidas: tuple = ()
    nombres: dict = field(default_factory=dict, hash=False)


def EsDirecto(otorgamiento):
    """Un permiso sin origen informado (canales simulados) se trata como directo."""
    return getattr(otorgamiento, "origen", OrigenPrivilegio.DIRECTO) is not OrigenPrivilegio.HEREDADO


class CacheAcl:
    """Caché de listas de permisos por objeto, con vigencia y segura entre hilos."""

    def __init__(self, segundos_vigencia, reloj):
        self._vigencia = segundos_vigencia
        self._reloj = reloj
        self._entradas = {}
        self._cerrojo = threading.Lock()

    def Obtener(self, objeto):
        with self._cerrojo:
            guardado = self._entradas.get(objeto)
            if guardado is None:
                return None
            instante, permisos = guardado
            if self._reloj() - instante > self._vigencia:
                del self._entradas[objeto]
                return None
            return permisos

    def Guardar(self, objeto, permisos):
        with self._cerrojo:
            self._entradas[objeto] = (self._reloj(), permisos)

    def Invalidar(self, objeto):
        with self._cerrojo:
            self._entradas.pop(objeto, None)


class _CanalDeLecturaFija:
    """Expone al resolutor una lista de permisos ya leída (sin nueva lectura)."""

    def __init__(self, permisos):
        self._permisos = permisos

    def ListarGrantsParaAutoridad(self, objeto):
        return list(self._permisos)

    def ListarGrantsVigentes(self, objeto):
        return [permiso for permiso in self._permisos if EsDirecto(permiso)]


class _EnrutadorFijo:
    def __init__(self, canal):
        self._canal = canal

    def CanalParaObjeto(self, objeto):
        return self._canal

    def CanalParaItem(self, item):
        return self._canal


class LectorPermisosControl:
    """Lee los permisos directos de los objetos del plano de control que el llamante administra."""

    def __init__(
        self,
        canal_control,
        descubridor,
        politica,
        maximo_lecturas_concurrentes,
        segundos_vigencia_cache,
        reloj=time.monotonic,
        registrador_errores=None,
        cache=None,
    ):
        """Inicializa el lector.

        Args:
            canal_control: canal de lectura con la identidad de la App
                (`ListarGrantsParaAutoridad`, directos y heredados con origen).
            descubridor: enumera los objetos de cada tipo (`ListarWarehouses`...).
            politica (PoliticaAdministracion): política del plano de control.
            maximo_lecturas_concurrentes (int): lecturas simultáneas máximas.
            segundos_vigencia_cache (int | float): vigencia de la caché.
            reloj (Callable[[], float]): reloj monotónico (inyectable).
            registrador_errores: bitácora de errores (opcional).
            cache (CacheAcl | None): caché compartida entre peticiones; None
                crea una propia con la vigencia y el reloj indicados.

        Raises:
            ValueError: si falta un colaborador o un valor no es positivo.
        """
        if canal_control is None or descubridor is None or politica is None:
            raise ValueError("El lector del plano de control requiere el canal, el descubridor y la política.")
        if not isinstance(maximo_lecturas_concurrentes, int) or maximo_lecturas_concurrentes < 1:
            raise ValueError("'maximo_lecturas_concurrentes_inventario' debe ser un entero positivo.")
        if not isinstance(segundos_vigencia_cache, (int, float)) or segundos_vigencia_cache < 0:
            raise ValueError("'segundos_vigencia_cache_permisos_control' debe ser un número no negativo.")
        self._canal = canal_control
        self._descubridor = descubridor
        self._politica = politica
        self._concurrencia = maximo_lecturas_concurrentes
        self._cache = cache if cache is not None else CacheAcl(segundos_vigencia_cache, reloj)
        self._registrador_errores = registrador_errores

    def Leer(self, identidad_llamante, principal=None, objetos=None, candidatos=()):
        """Permisos directos visibles para el llamante.

        Args:
            identidad_llamante (IdentidadLlamante | None): llamante; sin
                identidad no se devuelve nada.
            principal (Principal | None): beneficiario, o None para todos.
            objetos (Iterable[ObjetoSecurable] | None): objetos a leer; None
                enumera todos los del plano de control.
            candidatos (Iterable[ObjetoSecurable]): objetos a leer primero.

        Returns:
            LecturaControl: entradas directas y fuentes fallidas.
        """
        if identidad_llamante is None:
            return LecturaControl()
        fallidas = []
        if objetos is None:
            objetos = self._Enumerar(fallidas)
        objetos = self._Ordenar(objetos, candidatos)
        lecturas = MapearEnParalelo(self._LeerAcl, objetos, self._concurrencia)
        grants = []
        for objeto, permisos in zip(objetos, lecturas):
            if isinstance(permisos, Exception):
                fallidas.append(
                    FuenteFallida(
                        fuente=f"permisos de {objeto.tipo.value} '{objeto.identificador}'",
                        tipos=(objeto.tipo,),
                        motivo=f"{objeto.tipo.value} '{objeto.identificador}': {permisos}",
                    )
                )
                continue
            if not self._Administra(identidad_llamante, objeto, permisos):
                continue
            for permiso in permisos:
                if not EsDirecto(permiso):
                    continue
                if principal is not None and permiso.principal.identificador.casefold() != principal.identificador.casefold():
                    continue
                grants.append(ItemGrant(principal=permiso.principal, privilegio=permiso.privilegio, objeto=objeto))
        grants = tuple(dict.fromkeys(grants))
        return LecturaControl(
            grants=grants,
            fuentes_fallidas=tuple(fallidas),
            nombres=self.NombresDe(g.objeto for g in grants),
        )

    def ObjetosAdministrados(self, identidad_llamante, objetos):
        """Objetos, de los indicados, que el llamante administra.

        Args:
            identidad_llamante (IdentidadLlamante | None): llamante.
            objetos (Iterable[ObjetoSecurable]): objetos del plano de control.

        Returns:
            tuple[ObjetoSecurable, ...]: los administrados, en el orden recibido;
                los que no pudieron leerse se omiten.
        """
        if identidad_llamante is None:
            return ()
        objetos = list(dict.fromkeys(objetos))
        lecturas = MapearEnParalelo(self._LeerAcl, objetos, self._concurrencia)
        return tuple(
            objeto
            for objeto, permisos in zip(objetos, lecturas)
            if not isinstance(permisos, Exception) and self._Administra(identidad_llamante, objeto, permisos)
        )

    def NombresDe(self, objetos):
        """Nombre legible de los objetos indicados; nunca falla.

        Usa los nombres guardados de una enumeración vigente o enumera solo
        los listados de los tipos pedidos. Si un listado falla, sus objetos
        quedan sin nombre (el fallo va a la bitácora de errores).

        Args:
            objetos (Iterable[ObjetoSecurable]): objetos del plano de control.

        Returns:
            dict[ObjetoSecurable, str]: solo los objetos con nombre conocido
                y distinto de su identificador.
        """
        objetos = list(dict.fromkeys(objetos))
        tipos = {objeto.tipo for objeto in objetos}
        por_tipo = {}
        for listado, tipo in _TIPO_DE_LISTADO.items():
            if tipo in tipos:
                por_tipo[tipo] = self._NombresDelListado(listado)
        nombres = {}
        for objeto in objetos:
            nombre = por_tipo.get(objeto.tipo, {}).get(objeto.identificador)
            if nombre:
                nombres[objeto] = nombre
        return nombres

    def Invalidar(self, objeto):
        """Descarta de la caché la lista de permisos de un objeto."""
        self._cache.Invalidar(objeto)

    def _Enumerar(self, fallidas):
        objetos = []
        for listado in LISTADOS_DESCUBRIDOR:
            try:
                descubiertos = tuple(getattr(self._descubridor, listado)())
            except Exception as excepcion:  # noqa: BLE001 - fallo por tipo
                self._RegistrarError(excepcion, f"enumeración del plano de control ({listado})")
                tipo = _TIPO_DE_LISTADO.get(listado)
                fallidas.append(FuenteFallida(fuente=listado, tipos=(tipo,) if tipo else (), motivo=str(excepcion)))
                continue
            self._GuardarNombres(listado, descubiertos)
            for descubierto in descubiertos:
                try:
                    objetos.append(ObjetoSecurable(descubierto.identificador, descubierto.tipo))
                except Exception:  # noqa: BLE001 - registro mal formado
                    continue
        return objetos

    def _NombresDelListado(self, listado):
        """Nombres por identificador de un listado: de la caché o enumerándolo; nunca falla."""
        nombres = self._cache.Obtener(_ClaveNombres(listado))
        if nombres is not None:
            return nombres
        try:
            descubiertos = tuple(getattr(self._descubridor, listado)())
        except Exception as excepcion:  # noqa: BLE001 - sin nombre se muestra el identificador
            self._RegistrarError(excepcion, f"obtención de nombres del plano de control ({listado})")
            return {}
        return self._GuardarNombres(listado, descubiertos)

    def _GuardarNombres(self, listado, descubiertos):
        nombres = {}
        for descubierto in descubiertos:
            identificador = getattr(descubierto, "identificador", None)
            nombre = getattr(descubierto, "nombre", None)
            if isinstance(nombre, str) and nombre.strip() and nombre != identificador:
                nombres[identificador] = nombre
        self._cache.Guardar(_ClaveNombres(listado), nombres)
        return nombres

    @staticmethod
    def _Ordenar(objetos, candidatos):
        objetos = list(dict.fromkeys(objetos))
        presentes = set(objetos)
        primero = [c for c in dict.fromkeys(candidatos) if c in presentes]
        return primero + [o for o in objetos if o not in set(primero)]

    def _LeerAcl(self, objeto):
        permisos = self._cache.Obtener(objeto)
        if permisos is not None:
            return permisos
        try:
            permisos = tuple(self._canal.ListarGrantsParaAutoridad(objeto))
        except Exception as excepcion:  # noqa: BLE001 - fallo por objeto
            self._RegistrarError(excepcion, f"lectura de permisos de {objeto.tipo.value} '{objeto.identificador}'")
            return excepcion
        self._cache.Guardar(objeto, permisos)
        return permisos

    def _Administra(self, identidad, objeto, permisos):
        """Autoridad de administración del llamante, con la lectura ya hecha."""
        resolutor = ResolutorPrivilegiosEfectivos(enrutador=_EnrutadorFijo(_CanalDeLecturaFija(permisos)))
        try:
            vista = self._politica.ResolverVista(resolutor, identidad, objeto)
        except Exception as excepcion:  # noqa: BLE001 - sin vista no se autoriza
            self._RegistrarError(excepcion, f"autoridad sobre {objeto.tipo.value} '{objeto.identificador}'")
            return False
        return self._politica.Decidir(identidad, vista, None).autorizado

    def _RegistrarError(self, excepcion, contexto):
        try:
            if self._registrador_errores is None:
                raise RuntimeError("sin bitácora de errores")
            self._registrador_errores.Registrar(excepcion, modulo=MODULO_BITACORA_ERRORES, contexto=contexto)
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            print(f"[INVENTARIO] Falló la {contexto}: {excepcion}", file=sys.stderr)

