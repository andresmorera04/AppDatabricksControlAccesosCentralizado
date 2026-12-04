"""Pruebas funcionales de grupos de tipo, privilegios por grupo y reglas de selección.

Change `fronted-mejorado-seleccion`, tarea 5.1 (design.md D3, D10 y D11).
Spec `grant-management-ui`: «Tipo de objeto unificado Tablas / Vistas» y
«Selección de privilegios guiada por la matriz»; spec `smart-selector`:
separadores y máximos leídos de la configuración.

Las rutas salen de `api` en la configuración y todas exigen identidad.
"""

from fastapi.testclient import TestClient

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios

TIPOS_TABULARES = {"tabla_delta", "streaming_table", "vista_sql", "vista_materializada"}


def _Montar():
    configuracion = ConfiguracionApp.Cargar()
    cliente = TestClient(
        CrearAplicacion(configuracion, fabrica_servicio_identidad=FabricaIdentidadSimulada(configuracion=configuracion))
    )
    rutas = configuracion.ObtenerAtributo("api")
    encabezados = {configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): "token"}
    return cliente, rutas, encabezados, configuracion


def _Ruta(rutas, nombre):
    return f"{rutas['prefijo']}{rutas[nombre]}"


def TestGruposDeTipoConSuFormatoYSinVariantesSeparadas():
    """Scenario: Opciones de tipo de objeto («Tablas / Vistas» sin las cuatro variantes)."""
    cliente, rutas, encabezados, _ = _Montar()

    grupos = cliente.get(_Ruta(rutas, "ruta_grupos_tipo_objeto"), headers=encabezados).json()["grupos"]

    valores = [grupo["grupo"] for grupo in grupos]
    assert valores == [grupo.value for grupo in GrupoTipoObjeto]
    assert not TIPOS_TABULARES & set(valores)
    tablas = grupos[0]
    assert tablas == {
        "grupo": "tablas_vistas",
        "tipos": ["tabla_delta", "streaming_table", "vista_sql", "vista_materializada"],
        "plano": "datos",
        "contenedores": ["catalogo", "esquema"],
        "formato": "catalogo.esquema.objeto",
        "partes": 3,
    }
    por_grupo = {grupo["grupo"]: grupo for grupo in grupos}
    assert por_grupo["esquema"]["formato"] == "catalogo.esquema"
    assert por_grupo["sql_warehouse"]["formato"] == "nombre"
    assert por_grupo["sql_warehouse"]["plano"] == "control"


def TestPrivilegiosDelGrupoTablasVistasSonLaUnion():
    cliente, rutas, encabezados, _ = _Montar()
    consultora = ConsultoraMatrizPrivilegios()

    datos = cliente.get(
        _Ruta(rutas, "ruta_privilegios_grupo"), params={"grupo": "tablas_vistas"}, headers=encabezados
    ).json()

    assert datos["grupo"] == "tablas_vistas"
    assert datos["privilegios"] == list(consultora.ListarOpcionesDelGrupoParaUi(GrupoTipoObjeto.TABLAS_VISTAS))
    assert set(consultora.ListarOpcionesParaUi(TipoObjeto.VISTA_SQL)) <= set(datos["privilegios"])
    assert "MODIFY" in datos["privilegios"]


def TestPrivilegiosDeUnGrupoInexistenteSeRechazan():
    cliente, rutas, encabezados, _ = _Montar()
    respuesta = cliente.get(_Ruta(rutas, "ruta_privilegios_grupo"), params={"grupo": "tabla_delta"}, headers=encabezados)
    assert respuesta.status_code == 422


def TestReglasDeSeleccionDesdeLaConfiguracion():
    cliente, rutas, encabezados, configuracion = _Montar()
    seleccion = configuracion.ObtenerAtributo("seleccion_por_nombres")

    datos = cliente.get(_Ruta(rutas, "ruta_reglas_seleccion"), headers=encabezados).json()

    assert datos == {
        "separadores_de_elementos": seleccion["separadores_de_elementos"],
        "separadores_de_partes": seleccion["separadores_de_partes"],
        "maximo_nombres_por_pegado": seleccion["maximo_nombres_por_pegado"],
        "limite_items_por_lote": configuracion.ObtenerAtributo("limite_items_por_lote"),
        "milisegundos_espera_busqueda": configuracion.ObtenerAtributo("busqueda_remota")["milisegundos_espera"],
        "longitud_minima_busqueda": configuracion.ObtenerAtributo("busqueda_remota")["longitud_minima_texto"],
        "fichas_visibles_sin_desplazamiento": configuracion.ObtenerAtributo("presentacion_selector")[
            "fichas_visibles_sin_desplazamiento"
        ],
    }


def TestLasOperacionesNuevasExigenIdentidad():
    cliente, rutas, _, _ = _Montar()
    for nombre, parametros in (
        ("ruta_grupos_tipo_objeto", None),
        ("ruta_privilegios_grupo", {"grupo": "catalogo"}),
        ("ruta_reglas_seleccion", None),
    ):
        assert cliente.get(_Ruta(rutas, nombre), params=parametros).status_code == 401
