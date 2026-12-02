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

from control_accesos.api.esquemas import TipoObjetoEntrada
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import MAPA_TIPO_OBJETO_A_PLANO
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.ui.controlador import ContenedoresDelTipo


def RegistrarRutasCatalogos(aplicacion, rutas_api, consultora=None):
    """Registra las operaciones de tipos y privilegios.

    Args:
        aplicacion (FastAPI): aplicación con `state.dependencia_identidad`.
        rutas_api (dict): atributo `api` de la configuración.
        consultora (ConsultoraMatrizPrivilegios | None): matriz; None crea una.
    """
    prefijo = rutas_api["prefijo"]
    consultora = consultora or ConsultoraMatrizPrivilegios()
    identidad = [Depends(aplicacion.state.dependencia_identidad)]

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_tipos_principal']}", dependencies=identidad)
    def TiposDePrincipal():
        """Tipos de principal del dominio."""
        return {"tipos": [tipo.value for tipo in TipoPrincipal]}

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

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_privilegios']}", dependencies=identidad)
    def PrivilegiosDelTipo(tipo_objeto: TipoObjetoEntrada):
        """Privilegios válidos de la matriz para el tipo de objeto."""
        return {
            "tipo_objeto": tipo_objeto,
            "privilegios": list(consultora.ListarOpcionesParaUi(TipoObjeto(tipo_objeto))),
        }
