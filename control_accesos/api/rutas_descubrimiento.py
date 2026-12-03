"""Operaciones de descubrimiento del API (change `fronted-mejorado-base`, tarea 6.4).

Spec `grant-management-ui`, «Descubrimiento de principals y objetos» y
«Selección de contenedores en cascada». Cada operación compone la vertical de
la petición (controlador con sus servicios OBO y broker, design.md D3) y
reutiliza el despacho de listados del controlador:

- principals de un tipo (SCIM con la identidad de la App);
- catálogos, esquemas de un catálogo y objetos de un tipo dentro de sus
  contenedores (Unity Catalog con la credencial del llamante; plano de
  control con la identidad de la App o del llamante según el tipo).

Un fallo de listado responde `descubrimiento_fallido` (503) con el motivo
redactado: nunca se presenta como lista vacía. La vertical solo se compone
después de validar la identidad de la petición y solo si el listado no está
vigente en la caché de descubrimiento (tarea 6.5); `actualizar=true` fuerza la
consulta.
"""

from typing import Optional

from fastapi import Depends, Request

from control_accesos.api.cache_descubrimiento import AMBITO_COMPARTIDO
from control_accesos.api.errores import (
    ErrorComposicion,
    ErrorDescubrimientoFallido,
    ErrorEntradaNoValida,
)
from control_accesos.api.esquemas import GrupoTipoObjetoEntrada, TipoObjetoEntrada, TipoPrincipalEntrada
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import TiposDelGrupo
from control_accesos.ui.controlador import ContenedoresDelTipo
from control_accesos.ui.proveedor_identidad_app import CrearAccesoEncabezados


# Tipos de objeto del plano de control que se listan con la identidad de la
# App y, por tanto, no dependen de la visibilidad del llamante.
TIPOS_LISTADOS_CON_LA_APP = (
    TipoObjeto.COMPUTO_CLASICO,
    TipoObjeto.COMPUTO_SERVERLESS,
    TipoObjeto.USO_TOKEN,
)


class ContextoPeticion:
    """Identidad de la petición y vertical compuesta solo si se necesita."""

    def __init__(self, fabrica_vertical, acceso_encabezados, identidad):
        self._fabrica_vertical = fabrica_vertical
        self._acceso_encabezados = acceso_encabezados
        self.identidad = identidad
        self._vertical = None

    @property
    def vertical(self):
        """Vertical de la petición; se compone en el primer uso."""
        if self._vertical is None:
            try:
                self._vertical = self._fabrica_vertical(self._acceso_encabezados)
            except Exception as excepcion:  # noqa: BLE001 - se responde con el motivo redactado
                raise ErrorComposicion(str(excepcion)) from excepcion
        return self._vertical

    @property
    def controlador(self):
        """Controlador de la petición; la vertical se compone en el primer uso."""
        return self.vertical.controlador

    @property
    def ambito_llamante(self):
        """Ámbito de caché de los listados que dependen del llamante."""
        return self.identidad.principal.identificador


def CrearDependenciaVertical(aplicacion, fabrica_vertical):
    """Dependencia que entrega el contexto de la petición tras validar la identidad."""
    dependencia_identidad = aplicacion.state.dependencia_identidad

    def ContextoDeLaPeticion(peticion: Request, identidad=Depends(dependencia_identidad)):
        return ContextoPeticion(fabrica_vertical, CrearAccesoEncabezados(peticion.headers), identidad)

    return ContextoDeLaPeticion


def _ComprobarDescubrimiento(controlador, resultado):
    """Devuelve el resultado o lanza el fallo de descubrimiento del controlador."""
    error = controlador.ErrorDescubrimiento()
    if error is not None:
        raise ErrorDescubrimientoFallido(error)
    return resultado


def _ConRecorte(controlador, opciones):
    """Opciones del listado y si se recortó al tope (design.md D6)."""
    return {"opciones": list(opciones), "truncado": controlador.UltimoListadoTruncado()}


def _OpcionDePrincipal(controlador, principal):
    return {
        "tipo": principal.tipo.value,
        "identificador": principal.identificador,
        "etiqueta": controlador.EtiquetaDePrincipal(principal),
    }


def ValidarContenedores(tipo, catalogo, esquema):
    """Rechaza el listado o la búsqueda si faltan los contenedores que exige el tipo."""
    valores = {"catalogo": catalogo, "esquema": esquema}
    faltantes = [
        {"campo": contenedor, "motivo": "es obligatorio para este tipo de objeto"}
        for contenedor in ContenedoresDelTipo(tipo)
        if not (valores[contenedor] or "").strip()
    ]
    if faltantes:
        raise ErrorEntradaNoValida(faltantes)


def _OpcionDeObjeto(controlador, objeto):
    return {
        "tipo": objeto.tipo.value,
        "identificador": objeto.identificador,
        "etiqueta": controlador.EtiquetaDe(objeto),
    }


def RegistrarRutasDescubrimiento(aplicacion, rutas_api, fabrica_vertical, cache):
    """Registra las operaciones de descubrimiento.

    Args:
        aplicacion (FastAPI): aplicación con `state.dependencia_identidad`.
        rutas_api (dict): atributo `api` de la configuración.
        fabrica_vertical (callable): acceso a encabezados -> `VerticalUi`.
        cache (CacheDescubrimiento): caché de las opciones listadas.
    """
    prefijo = rutas_api["prefijo"]
    vertical = CrearDependenciaVertical(aplicacion, fabrica_vertical)
    aplicacion.state.dependencia_vertical = vertical

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_principales']}")
    def Principales(
        tipo_principal: Optional[TipoPrincipalEntrada] = None, actualizar: bool = False, contexto=Depends(vertical)
    ):
        """Principals (SCIM con la identidad de la App: compartido).

        Sin `tipo_principal` lista los tres tipos a la vez, con los tipos que
        no pudieron listarse en `tipos_fallidos` (change
        `fronted-mejorado-seleccion`); un listado con fallos parciales no se
        guarda en la caché.
        """
        if tipo_principal is None:

            def CalcularMixto():
                controlador = contexto.controlador
                listado = _ComprobarDescubrimiento(controlador, controlador.ListarPrincipalesMixtos())
                return {
                    "opciones": [_OpcionDePrincipal(controlador, p) for p in listado.principales],
                    "truncado": bool(listado.truncado),
                    "tipos_fallidos": [tipo.value for tipo in listado.tipos_fallidos],
                }

            return cache.Obtener(
                (AMBITO_COMPARTIDO, "principales", "todos"),
                CalcularMixto,
                forzar=actualizar,
                guardar_si=lambda valor: not valor["tipos_fallidos"],
            )

        def Calcular():
            controlador = contexto.controlador
            principales = controlador.ListarPrincipales(TipoPrincipal(tipo_principal))
            _ComprobarDescubrimiento(controlador, principales)
            return _ConRecorte(controlador, (_OpcionDePrincipal(controlador, p) for p in principales))

        clave = (AMBITO_COMPARTIDO, "principales", tipo_principal)
        return cache.Obtener(clave, Calcular, forzar=actualizar)

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_catalogos']}")
    def Catalogos(actualizar: bool = False, contexto=Depends(vertical)):
        """Catálogos visibles para el llamante."""

        def Calcular():
            controlador = contexto.controlador
            return _ConRecorte(controlador, _ComprobarDescubrimiento(controlador, controlador.ListarCatalogos()))

        clave = (contexto.ambito_llamante, "catalogos")
        return cache.Obtener(clave, Calcular, forzar=actualizar)

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_esquemas']}")
    def Esquemas(catalogo: str, actualizar: bool = False, contexto=Depends(vertical)):
        """Esquemas de un catálogo, por su nombre simple."""

        def Calcular():
            controlador = contexto.controlador
            return _ConRecorte(controlador, _ComprobarDescubrimiento(controlador, controlador.ListarEsquemas(catalogo)))

        clave = (contexto.ambito_llamante, "esquemas", catalogo)
        return cache.Obtener(clave, Calcular, forzar=actualizar)

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_objetos']}")
    def Objetos(
        tipo_objeto: Optional[TipoObjetoEntrada] = None,
        grupo: Optional[GrupoTipoObjetoEntrada] = None,
        catalogo: Optional[str] = None,
        esquema: Optional[str] = None,
        actualizar: bool = False,
        contexto=Depends(vertical),
    ):
        """Objetos de un tipo, o de un grupo de tipo, dentro de los contenedores que exige.

        Con `grupo` (change `fronted-mejorado-seleccion`), «Tablas / Vistas»
        lista las cuatro variantes con el tipo real de cada objeto.
        """
        if (tipo_objeto is None) == (grupo is None):
            raise ErrorEntradaNoValida(
                [{"campo": "tipo_objeto", "motivo": "indique un tipo de objeto o un grupo de tipo, uno de los dos"}]
            )
        tipos = (TipoObjeto(tipo_objeto),) if grupo is None else TiposDelGrupo(GrupoTipoObjeto(grupo))
        tipo = tipos[0]
        ValidarContenedores(tipo, catalogo, esquema)

        def Calcular():
            controlador = contexto.controlador
            controlador.SeleccionarTipo(tipo)
            controlador.SeleccionarCatalogo(catalogo)
            controlador.SeleccionarEsquema(esquema)
            if grupo is None:
                objetos = controlador.ListarObjetos(tipo)
            else:
                objetos = controlador.ListarObjetosDelGrupo(GrupoTipoObjeto(grupo))
            objetos = _ComprobarDescubrimiento(controlador, objetos)
            return _ConRecorte(controlador, (_OpcionDeObjeto(controlador, objeto) for objeto in objetos))

        ambito = AMBITO_COMPARTIDO if tipo in TIPOS_LISTADOS_CON_LA_APP else contexto.ambito_llamante
        clave = (ambito, "objetos", tipo_objeto or f"grupo:{grupo}", catalogo or "", esquema or "")
        return cache.Obtener(clave, Calcular, forzar=actualizar)
