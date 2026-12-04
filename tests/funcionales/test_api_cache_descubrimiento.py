"""Pruebas funcionales de la caché de descubrimiento del servidor (tarea 6.5).

Change `fronted-mejorado-base`, design.md D6; spec `grant-management-ui`,
«Respuesta ágil de la interfaz» y «Listados reutilizados sin mezclar
llamantes».

- un listado ya obtenido se reutiliza dentro de su vigencia, sin volver a
  componer la vertical ni consultar el workspace;
- la actualización manual vuelve a consultar y refresca la caché;
- los listados que dependen de la visibilidad del llamante (Unity Catalog,
  warehouses, Apps) nunca se comparten entre llamantes; los obtenidos con la
  identidad de la App (principals SCIM, cómputo) sí;
- un fallo no se guarda;
- la caché no interviene en la autorización: previsualizar consulta siempre
  los servicios.
"""

import pytest
from _soporte_api import TOKEN_ANA, TOKEN_BETO, DescubrimientoFalso, ErrorDeDescubrimiento, MontarApi

from control_accesos.api.cache_descubrimiento import CacheDescubrimiento


class RelojFalso:
    def __init__(self):
        self.segundos = 0.0

    def __call__(self):
        return self.segundos


def _Montar(reloj=None, descubrimiento=None):
    cache = CacheDescubrimiento(segundos_vigencia=60, reloj=reloj or RelojFalso())
    return MontarApi(descubrimiento, cache_descubrimiento=cache)


def TestListadoSeReutilizaSinComponerLaVertical():
    """La segunda petición igual se sirve de la caché."""
    entorno = _Montar()

    primera = entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados())
    segunda = entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados())

    assert primera.json() == segunda.json()
    assert entorno.descubrimiento.llamadas.count("catalogos") == 1
    assert len(entorno.verticales_creadas) == 1


def TestActualizacionManualVuelveAConsultar():
    """Con `actualizar`, se vuelve a consultar y la caché queda con lo nuevo."""
    entorno = _Montar()
    ruta = entorno.Ruta("ruta_catalogos")
    entorno.cliente.get(ruta, headers=entorno.Encabezados())

    from control_accesos.dominio.enumeraciones import TipoObjeto
    from control_accesos.dominio.modelos import ObjetoSecurable

    entorno.descubrimiento.catalogos = (ObjetoSecurable("finanzas", TipoObjeto.CATALOGO),)
    actualizada = entorno.cliente.get(ruta, params={"actualizar": "true"}, headers=entorno.Encabezados())
    siguiente = entorno.cliente.get(ruta, headers=entorno.Encabezados())

    assert actualizada.json() == {"opciones": ["finanzas"], "truncado": False}
    assert siguiente.json() == {"opciones": ["finanzas"], "truncado": False}
    assert entorno.descubrimiento.llamadas.count("catalogos") == 2


def TestVigenciaVencidaVuelveAConsultar():
    """Vencida la vigencia, el listado se consulta de nuevo."""
    reloj = RelojFalso()
    entorno = _Montar(reloj)
    ruta = entorno.Ruta("ruta_catalogos")

    entorno.cliente.get(ruta, headers=entorno.Encabezados())
    reloj.segundos = 61
    entorno.cliente.get(ruta, headers=entorno.Encabezados())

    assert entorno.descubrimiento.llamadas.count("catalogos") == 2


@pytest.mark.parametrize(
    ("ruta", "parametros", "llamada"),
    [
        ("ruta_catalogos", {}, "catalogos"),
        ("ruta_esquemas", {"catalogo": "ventas"}, "esquemas:ventas"),
        ("ruta_objetos", {"tipo_objeto": "sql_warehouse"}, "warehouses"),
    ],
)
def TestListadosDelLlamanteNoSeComparten(ruta, parametros, llamada):
    """Lo que depende de la visibilidad del llamante se consulta por llamante."""
    entorno = _Montar()

    entorno.cliente.get(entorno.Ruta(ruta), params=parametros, headers=entorno.Encabezados(TOKEN_ANA))
    entorno.cliente.get(entorno.Ruta(ruta), params=parametros, headers=entorno.Encabezados(TOKEN_BETO))

    assert entorno.descubrimiento.llamadas.count(llamada) == 2


def TestPrincipalesDeLaIdentidadDeLaAppSeComparten():
    """Los principals (SCIM con la identidad de la App) se reutilizan entre llamantes."""
    entorno = _Montar()
    parametros = {"tipo_principal": "usuario"}

    entorno.cliente.get(entorno.Ruta("ruta_principales"), params=parametros, headers=entorno.Encabezados(TOKEN_ANA))
    entorno.cliente.get(entorno.Ruta("ruta_principales"), params=parametros, headers=entorno.Encabezados(TOKEN_BETO))

    assert entorno.descubrimiento.llamadas.count("usuarios") == 1


def TestParametrosDistintosSonEntradasDistintas():
    """Cada combinación de parámetros tiene su propia entrada."""
    entorno = _Montar()

    entorno.cliente.get(entorno.Ruta("ruta_esquemas"), params={"catalogo": "ventas"}, headers=entorno.Encabezados())
    entorno.cliente.get(entorno.Ruta("ruta_esquemas"), params={"catalogo": "otro"}, headers=entorno.Encabezados())

    assert entorno.descubrimiento.llamadas.count("esquemas:ventas") == 1
    assert entorno.descubrimiento.llamadas.count("esquemas:otro") == 1


def TestFalloNoSeGuarda():
    """Un fallo de descubrimiento no queda en la caché."""
    descubrimiento = DescubrimientoFalso(fallo=ErrorDeDescubrimiento())
    entorno = _Montar(descubrimiento=descubrimiento)
    ruta = entorno.Ruta("ruta_catalogos")

    assert entorno.cliente.get(ruta, headers=entorno.Encabezados()).status_code == 503
    descubrimiento.fallo = None
    respuesta = entorno.cliente.get(ruta, headers=entorno.Encabezados())

    assert respuesta.status_code == 200
    assert descubrimiento.llamadas.count("catalogos") == 2


def TestLaAutorizacionNoSeTomaDeLaCache():
    """Previsualizar consulta siempre los servicios, aunque el listado esté en caché."""
    entorno = _Montar()
    entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados())
    seleccion = {
        "principales": [{"tipo": "usuario", "identificador": "ana@empresa.com"}],
        "objetos": [{"tipo": "catalogo", "identificador": "ventas"}],
        "privilegios": ["SELECT"],
    }

    for _ in range(2):
        entorno.cliente.post(
            entorno.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=entorno.Encabezados()
        )

    assert len(entorno.previsualizacion.solicitudes) == 2


def TestCacheDesdeConfiguracion():
    """La vigencia sale del archivo de propiedades."""
    from control_accesos.configuracion import ConfiguracionApp

    configuracion = ConfiguracionApp.Cargar()
    cache = CacheDescubrimiento.DesdeConfiguracion(configuracion)

    assert cache.segundos_vigencia == configuracion.ObtenerAtributo(
        "segundos_vigencia_cache_descubrimiento"
    )
