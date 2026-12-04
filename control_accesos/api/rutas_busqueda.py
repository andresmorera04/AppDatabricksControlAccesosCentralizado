"""Operaciones de búsqueda remota de opciones (change `fronted-mejorado-seleccion`, tarea 5.3).

Design.md D6: cuando un listado quedó recortado al tope, el selector busca en
el workspace con el texto escrito. Principals con SCIM (identidad de la App);
objetos con la visibilidad del llamante y consultas parametrizadas. Son de
solo lectura. El texto debe tener al menos `longitud_minima_texto`
caracteres (atributo `busqueda_remota` de la configuración).
"""

from typing import Optional

from fastapi import Depends

from control_accesos.api.errores import ErrorDescubrimientoFallido, ErrorEntradaNoValida, ErrorSolicitudNoValida
from control_accesos.api.esquemas import GrupoTipoObjetoEntrada
from control_accesos.api.rutas_descubrimiento import ValidarContenedores
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto
from control_accesos.dominio.modelos import TiposDelGrupo
from control_accesos.seleccion.busqueda import ErrorBusquedaOpciones

ATRIBUTO_BUSQUEDA_REMOTA = "busqueda_remota"
MENSAJE_BUSQUEDA_NO_DISPONIBLE = "La búsqueda remota no está disponible en esta sesión."


def RegistrarRutasBusqueda(aplicacion, rutas_api, configuracion):
    """Registra las operaciones de búsqueda remota.

    Args:
        aplicacion (FastAPI): con `state.dependencia_vertical` ya registrada.
        rutas_api (dict): atributo `api` de la configuración.
        configuracion (ConfiguracionApp): de la que se lee `busqueda_remota`.
    """
    prefijo = rutas_api["prefijo"]
    vertical = aplicacion.state.dependencia_vertical
    longitud_minima = int(configuracion.ObtenerAtributo(ATRIBUTO_BUSQUEDA_REMOTA)["longitud_minima_texto"])

    def _Texto(texto):
        texto = (texto or "").strip()
        if len(texto) < longitud_minima:
            raise ErrorEntradaNoValida(
                [{"campo": "texto", "motivo": f"debe tener al menos {longitud_minima} caracteres"}]
            )
        return texto

    def _Busqueda(contexto):
        busqueda = getattr(contexto.vertical, "busqueda", None)
        if busqueda is None:
            raise ErrorSolicitudNoValida(MENSAJE_BUSQUEDA_NO_DISPONIBLE)
        return busqueda

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_busqueda_principales']}")
    def BuscarPrincipales(texto: str, contexto=Depends(vertical)):
        """Principals cuyo nombre o identificador contiene el texto."""
        return _Busqueda(contexto).BuscarPrincipales(_Texto(texto))

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_busqueda_objetos']}")
    def BuscarObjetos(
        grupo: GrupoTipoObjetoEntrada,
        texto: str,
        catalogo: Optional[str] = None,
        esquema: Optional[str] = None,
        contexto=Depends(vertical),
    ):
        """Objetos del grupo cuyo nombre contiene el texto, en sus contenedores."""
        grupo_tipo = GrupoTipoObjeto(grupo)
        ValidarContenedores(TiposDelGrupo(grupo_tipo)[0], catalogo, esquema)
        try:
            return _Busqueda(contexto).BuscarObjetos(grupo_tipo, _Texto(texto), catalogo=catalogo, esquema=esquema)
        except ErrorBusquedaOpciones as error:
            raise ErrorDescubrimientoFallido(str(error)) from error
