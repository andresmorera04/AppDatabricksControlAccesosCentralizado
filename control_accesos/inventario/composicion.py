"""Composición del inventario de privilegios directos (change `fronted-mejorado-revocar`, design.md D4).

Identidades por pieza:

- Lector de Unity Catalog, detector del administrador del metastore y
  filtro de candidatos del plano de datos: credencial OBO del llamante.
- Lector del plano de control e índice de la bitácora: identidad de la App
  (respaldo del detector: resumen del metastore por SDK, también con la App).

Las lecturas OBO del plano de datos (lector y detector) comparten un
`LimitadorLecturas` por petición: como máximo
`maximo_lecturas_concurrentes_inventario` sentencias en curso a la vez. El
lector del plano de control usa el mismo valor para sus lecturas en paralelo.

La caché de listas de permisos del plano de control es **una por proceso**,
compartida entre peticiones (guarda listas de permisos, nunca decisiones de un
llamante), para que sirva entre consultas y pueda invalidarse tras revocar u
otorgar.
"""

import threading
import time

from control_accesos.dominio.enumeraciones import Plano
from control_accesos.dominio.modelos import GrupoDeTipo
from control_accesos.inventario.admin_metastore import DetectorAdminMetastore
from control_accesos.inventario.concurrencia import LimitadorLecturas, SesionAcotada
from control_accesos.inventario.indice_bitacora import IndiceBitacora
from control_accesos.inventario.lector_control import CacheAcl, LectorPermisosControl
from control_accesos.inventario.lector_uc import LectorPrivilegiosUc
from control_accesos.inventario.servicio import ServicioInventarioPrivilegios
from control_accesos.seleccion.resultados import EstadoResolucion

ATRIBUTO_MAXIMO_OBJETOS_POR_OBJETO = "maximo_objetos_consulta_por_objeto"
ATRIBUTO_MAXIMO_LECTURAS_CONCURRENTES = "maximo_lecturas_concurrentes_inventario"
ATRIBUTO_SEGUNDOS_VIGENCIA_CACHE = "segundos_vigencia_cache_permisos_control"

_CANDADO_CACHE = threading.Lock()
_CACHE_PROCESO = {}


def CacheProceso(configuracion):
    """Caché de listas de permisos del plano de control compartida por el proceso."""
    vigencia = configuracion.ObtenerAtributo(ATRIBUTO_SEGUNDOS_VIGENCIA_CACHE)
    with _CANDADO_CACHE:
        if vigencia not in _CACHE_PROCESO:
            _CACHE_PROCESO[vigencia] = CacheAcl(vigencia, time.monotonic)
        return _CACHE_PROCESO[vigencia]


def FiltroVisiblesUc(resolutor_objetos):
    """Objetos del plano de datos que el llamante puede ver, por resolución OBO.

    Lo que no se resuelve como válido con el mismo tipo (inexistente, no
    visible, ambiguo o no verificable) se descarta sin revelarlo.

    Args:
        resolutor_objetos (ResolutorObjetos): resolutor con la credencial del llamante.

    Returns:
        Callable[[list[ObjetoSecurable]], list[ObjetoSecurable]]: filtro.
    """

    def Visibles(objetos):
        por_grupo = {}
        for objeto in objetos:
            por_grupo.setdefault(GrupoDeTipo(objeto.tipo), []).append(objeto)
        visibles = set()
        for grupo, del_grupo in por_grupo.items():
            try:
                resultados = resolutor_objetos.Resolver([o.identificador for o in del_grupo], grupo)
            except Exception:  # noqa: BLE001 - sin resolución no se revela nada
                continue
            for objeto, resultado in zip(del_grupo, resultados):
                if resultado.estado is EstadoResolucion.VALIDO and resultado.elemento == objeto:
                    visibles.add(objeto)
        return [objeto for objeto in objetos if objeto in visibles]

    return Visibles


def CrearServicioInventario(
    configuracion,
    sesion_sql_llamante,
    canal_datos_llamante,
    canal_control_app,
    descubridor_control,
    sesion_sql_app,
    politicas,
    resolutor_objetos=None,
    cliente_app=None,
    registrador_errores=None,
):
    """Compone el servicio de inventario de una petición.

    Args:
        configuracion (ConfiguracionApp): configuración cargada.
        sesion_sql_llamante: sesión SQL OBO (`EjecutarParametrizado`).
        canal_datos_llamante: canal de datos OBO (`ListarGrantsDirectos`).
        canal_control_app: canal de lectura del plano de control con la App.
        descubridor_control: enumera los objetos del plano de control.
        sesion_sql_app: sesión SQL con la identidad de la App (bitácora).
        politicas (PoliticasAutoridad): políticas de autoridad configuradas.
        resolutor_objetos (ResolutorObjetos | None): filtro de candidatos UC.
        cliente_app: cliente del workspace con la App (respaldo del detector).
        registrador_errores: bitácora de errores.

    Returns:
        ServicioInventarioPrivilegios: servicio listo para la petición.
    """
    propietario_por_sdk = None
    if cliente_app is not None:

        def propietario_por_sdk():
            return cliente_app.metastores.summary().owner

    politica = politicas.ParaPlano(Plano.CONTROL)
    maximo_concurrentes = configuracion.ObtenerAtributo(ATRIBUTO_MAXIMO_LECTURAS_CONCURRENTES)
    limitador = LimitadorLecturas(maximo_concurrentes)
    return ServicioInventarioPrivilegios(
        lector_uc=LectorPrivilegiosUc(
            sesion=sesion_sql_llamante,
            canal_datos=canal_datos_llamante,
            maximo_objetos_consulta_por_objeto=configuracion.ObtenerAtributo(ATRIBUTO_MAXIMO_OBJETOS_POR_OBJETO),
            registrador_errores=registrador_errores,
            limitador=limitador,
        ),
        lector_control=LectorPermisosControl(
            canal_control=canal_control_app,
            descubridor=descubridor_control,
            politica=politica,
            maximo_lecturas_concurrentes=maximo_concurrentes,
            segundos_vigencia_cache=configuracion.ObtenerAtributo(ATRIBUTO_SEGUNDOS_VIGENCIA_CACHE),
            registrador_errores=registrador_errores,
            cache=CacheProceso(configuracion),
        ),
        indice=IndiceBitacora(sesion=sesion_sql_app, catalogo=configuracion.catalogo),
        detector=DetectorAdminMetastore(
            sesion=SesionAcotada(sesion_sql_llamante, limitador),
            propietario_por_sdk=propietario_por_sdk,
            registrador_errores=registrador_errores,
        ),
        visibles_uc=FiltroVisiblesUc(resolutor_objetos) if resolutor_objetos is not None else None,
        registrador_errores=registrador_errores,
        limitador=limitador,
    )


class InventarioDiferido:
    """Compone el servicio de inventario en su primer uso.

    Así, componer la vertical para otras operaciones (otorgar, listar) no
    exige las piezas del inventario, y un fallo al componerlo solo afecta a
    las operaciones del inventario.
    """

    def __init__(self, fabrica):
        self._fabrica = fabrica
        self._servicio = None

    def _Servicio(self):
        if self._servicio is None:
            self._servicio = self._fabrica()
        return self._servicio

    def Consultar(self, *argumentos, **opciones):
        return self._Servicio().Consultar(*argumentos, **opciones)

    def ObjetosCandidatos(self, *argumentos, **opciones):
        return self._Servicio().ObjetosCandidatos(*argumentos, **opciones)

    def InvalidarObjeto(self, objeto):
        return self._Servicio().InvalidarObjeto(objeto)
