"""Operaciones de tipos y privilegios del API (change `fronted-mejorado-base`, tarea 6.3).

Exponen a la interfaz los datos de referencia que no dependen del workspace:

- tipos de principal (enumeración del dominio);
- tipos de objeto con su plano y los contenedores que hay que elegir antes de
  listar objetos (spec `grant-management-ui`, «Selección de contenedores en
  cascada»);
- privilegios de un tipo, exactamente los de la matriz (spec
  `grant-management-ui`, «Selección de privilegios guiada por la matriz»).

Todas exigen la identidad de la petición, como el resto del API.
"""

from fastapi import Depends

from control_accesos.api.esquemas import GrupoTipoObjetoEntrada, TipoObjetoEntrada
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.dominio.modelos import MAPA_TIPO_OBJETO_A_PLANO, TiposDelGrupo
from control_accesos.seleccion.formato import FormatoDelGrupo
from control_accesos.seleccion.presentacion import PresentacionSelector
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.ui.controlador import ContenedoresDelTipo


# Atributo de configuración del tope de ítems por lote (lo usa la interfaz
# para avisar antes de enviar).
ATRIBUTO_LIMITE_ITEMS_POR_LOTE = "limite_items_por_lote"
# Atributo de configuración de la búsqueda remota (design.md D6).
ATRIBUTO_BUSQUEDA_REMOTA = "busqueda_remota"


def DescribirGrupo(grupo):
    """Describe un grupo de tipo: sus tipos, plano, contenedores y formato de nombre."""
    tipos = TiposDelGrupo(grupo)
    formato = FormatoDelGrupo(grupo)
    return {
        "grupo": grupo.value,
        "tipos": [tipo.value for tipo in tipos],
        "plano": MAPA_TIPO_OBJETO_A_PLANO[tipos[0]].value,
        "contenedores": list(ContenedoresDelTipo(tipos[0])),
        "formato": formato.forma,
        "partes": formato.partes,
    }


def RegistrarRutasCatalogos(aplicacion, rutas_api, consultora=None, configuracion=None):
    """Registra las operaciones de tipos y privilegios.

    Args:
        aplicacion (FastAPI): aplicación con `state.dependencia_identidad`.
        rutas_api (dict): atributo `api` de la configuración.
        consultora (ConsultoraMatrizPrivilegios | None): matriz; None crea una.
        configuracion (ConfiguracionApp | None): configuración de la que se
            leen las reglas de selección (change `fronted-mejorado-seleccion`);
            sin ella no se registra la operación de reglas.
    """
    prefijo = rutas_api["prefijo"]
    consultora = consultora or ConsultoraMatrizPrivilegios()
    identidad = [Depends(aplicacion.state.dependencia_identidad)]

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_tipos_objeto']}", dependencies=identidad)
    def TiposDeObjeto():
        """Tipos de objeto con su plano y sus contenedores."""
        return {
            "tipos": [
                {
                    "tipo": tipo.value,
                    "plano": MAPA_TIPO_OBJETO_A_PLANO[tipo].value,
                    "contenedores": list(ContenedoresDelTipo(tipo)),
                }
                for tipo in TipoObjeto
            ]
        }

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_grupos_tipo_objeto']}", dependencies=identidad)
    def GruposDeTipoObjeto():
        """Grupos de tipo de objeto con su formato de nombre (sustituye a los tipos en la interfaz)."""
        return {"grupos": [DescribirGrupo(grupo) for grupo in GrupoTipoObjeto]}

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_privilegios_grupo']}", dependencies=identidad)
    def PrivilegiosDelGrupo(grupo: GrupoTipoObjetoEntrada):
        """Unión ordenada de los privilegios de los tipos del grupo."""
        return {
            "grupo": grupo,
            "privilegios": list(consultora.ListarOpcionesDelGrupoParaUi(GrupoTipoObjeto(grupo))),
        }

    if configuracion is not None:
        reglas = ReglasSeleccion.DesdeConfiguracion(configuracion)
        limite_items = configuracion.ObtenerAtributo(ATRIBUTO_LIMITE_ITEMS_POR_LOTE)
        busqueda_remota = configuracion.ObtenerAtributo(ATRIBUTO_BUSQUEDA_REMOTA)
        # Se valida al montar la aplicación: un valor inválido impide arrancarla.
        presentacion = PresentacionSelector.DesdeConfiguracion(configuracion)

        @aplicacion.get(f"{prefijo}{rutas_api['ruta_reglas_seleccion']}", dependencies=identidad)
        def ReglasDeSeleccion():
            """Separadores, máximos, búsqueda remota y presentación del selector, desde la configuración."""
            return {
                "separadores_de_elementos": list(reglas.separadores_de_elementos),
                "separadores_de_partes": list(reglas.separadores_de_partes),
                "maximo_nombres_por_pegado": reglas.maximo_nombres_por_pegado,
                "limite_items_por_lote": limite_items,
                "milisegundos_espera_busqueda": busqueda_remota["milisegundos_espera"],
                "longitud_minima_busqueda": busqueda_remota["longitud_minima_texto"],
                "fichas_visibles_sin_desplazamiento": presentacion.fichas_visibles_sin_desplazamiento,
            }

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_privilegios']}", dependencies=identidad)
    def PrivilegiosDelTipo(tipo_objeto: TipoObjetoEntrada):
        """Privilegios válidos de la matriz para el tipo de objeto."""
        return {
            "tipo_objeto": tipo_objeto,
            "privilegios": list(consultora.ListarOpcionesParaUi(TipoObjeto(tipo_objeto))),
        }
