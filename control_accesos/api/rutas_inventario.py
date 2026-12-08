"""Operaciones del inventario de privilegios directos (change `fronted-mejorado-revocar`, tarea 6.1).

Design.md D7 y spec `direct-grants-inventory`. Ambas son de **solo lectura**:
no llevan la protección de escritura de permisos y nunca ejecutan grants.

- Inventario (POST por el tamaño del cuerpo): entradas por principal, por
  objetos o por ambos, con los planos pedidos (carga incremental), el
  alcance aplicado al llamante, las fuentes que fallaron y los avisos.
- Objetos candidatos (GET): con principal, los objetos de sus entradas
  visibles; sin principal, los registrados por la App que el llamante ve o
  administra.

Los motivos de las fuentes fallidas pasan por `RedactorSecretos`.

Cada objeto serializado lleva `nombre` (tarea 7.11): el nombre legible de
los objetos del plano de control cuando se conoce (un SQL warehouse se
identifica por un id opaco), o null; siempre null en el plano de datos,
cuyo identificador ya es el nombre completo.
"""

from typing import Optional

from fastapi import Depends

from control_accesos.api.errores import ErrorEntradaNoValida, ErrorSolicitudNoValida
from control_accesos.api.esquemas import (
    PrincipalEntrada,
    SolicitudInventario,
    TipoPrincipalEntrada,
    ValidarLimitesListas,
)
from control_accesos.dominio.enumeraciones import Plano, TipoPrincipal
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import Principal
from control_accesos.ui.redaccion import RedactorSecretos

MENSAJE_INVENTARIO_NO_DISPONIBLE = "El inventario de privilegios no está disponible en esta sesión."
MENSAJE_SIN_CRITERIO = "Indique un principal, uno o varios objetos, o ambos."

_REDACTOR = RedactorSecretos()


def _Inventario(contexto):
    """Servicio de inventario de la vertical de la petición."""
    inventario = getattr(contexto.vertical, "inventario", None)
    if inventario is None:
        raise ErrorSolicitudNoValida(MENSAJE_INVENTARIO_NO_DISPONIBLE)
    return inventario


def _Etiquetas(contexto, principales):
    """Etiqueta de cada principal (service principals con su nombre); nunca falla."""
    etiquetador = getattr(contexto.vertical, "etiquetador", None)
    if etiquetador is None or not principales:
        return {}
    try:
        return etiquetador.EtiquetasDe(list(dict.fromkeys(principales)))
    except Exception:  # noqa: BLE001 - sin etiqueta se muestra el identificador
        return {}


def _Principal(principal, etiquetas):
    return {
        "tipo": principal.tipo.value,
        "identificador": principal.identificador,
        "etiqueta": etiquetas.get(principal, principal.identificador),
    }


def _Objeto(objeto, nombres):
    nombre = nombres.get(objeto) if objeto.plano is Plano.CONTROL else None
    return {"tipo": objeto.tipo.value, "identificador": objeto.identificador, "nombre": nombre}


def _NombresDe(inventario, objetos):
    """Nombres legibles de los objetos del plano de control; nunca falla."""
    if not any(objeto.plano is Plano.CONTROL for objeto in objetos):
        return {}
    try:
        return dict(inventario.NombresObjetos(objetos))
    except Exception:  # noqa: BLE001 - sin nombre se muestra el identificador
        return {}


def InvalidarInventario(contexto, objetos):
    """Invalida el inventario de los objetos tras revocar u otorgar (tarea 6.4).

    Nunca hace fallar la respuesta: si la invalidación falla, la caché caduca
    sola con su vigencia.
    """
    inventario = getattr(contexto.vertical, "inventario", None)
    if inventario is None:
        return
    for objeto in dict.fromkeys(objetos):
        try:
            inventario.InvalidarObjeto(objeto)
        except Exception:  # noqa: BLE001 - la caché caduca sola
            continue


def ResultadoComoDiccionario(resultado, etiquetas):
    """Convierte un `ResultadoInventario` al contrato de salida."""
    nombres = getattr(resultado, "nombres_objetos", None) or {}
    return {
        "entradas": [
            {
                "principal": _Principal(entrada.grant.principal, etiquetas),
                "privilegio": entrada.grant.privilegio,
                "objeto": _Objeto(entrada.grant.objeto, nombres),
                "plano": entrada.grant.objeto.plano.value,
                "origen": entrada.origen.value,
                "revocable": entrada.revocable,
                "motivo_no_revocable": entrada.motivo_no_revocable,
            }
            for entrada in resultado.entradas
        ],
        "alcance_datos": resultado.alcance_datos.value,
        "fuentes_fallidas": [
            {
                "fuente": fuente.fuente,
                "tipos": [tipo.value for tipo in fuente.tipos],
                "motivo": _REDACTOR.Redactar(str(fuente.motivo)),
            }
            for fuente in resultado.fuentes_fallidas
        ],
        "tipos_no_consultados": [tipo.value for tipo in resultado.tipos_no_consultados],
        "rol_no_determinado": resultado.rol_no_determinado,
        "avisos_incompleto": list(resultado.avisos_incompleto),
        "origen_no_determinado": resultado.origen_no_determinado,
        "posiblemente_incompleto": resultado.posiblemente_incompleto,
        "vacio": resultado.vacio,
    }


def RegistrarRutasInventario(aplicacion, rutas_api, limites):
    """Registra las operaciones del inventario.

    Args:
        aplicacion (FastAPI): con `state.dependencia_vertical` ya registrada.
        rutas_api (dict): atributo `api` de la configuración.
        limites (LimitesEntrada): límites de entrada configurados.
    """
    prefijo = rutas_api["prefijo"]
    vertical = aplicacion.state.dependencia_vertical

    @aplicacion.post(f"{prefijo}{rutas_api['ruta_inventario']}")
    def ConsultarInventario(solicitud: SolicitudInventario, contexto=Depends(vertical)):
        """Privilegios directos visibles para el llamante."""
        if solicitud.principal is None and not solicitud.objetos:
            raise ErrorEntradaNoValida([{"campo": "principal", "motivo": MENSAJE_SIN_CRITERIO}])
        listas = {"objetos": solicitud.objetos}
        if solicitud.principal is not None:
            listas["principal"] = [solicitud.principal]
        errores = ValidarLimitesListas(listas, limites)
        if errores:
            raise ErrorEntradaNoValida(errores)
        try:
            principal, objetos = solicitud.ADominio()
        except ErrorDominio as excepcion:
            raise ErrorSolicitudNoValida(str(excepcion)) from excepcion
        resultado = _Inventario(contexto).Consultar(
            contexto.identidad,
            principal=principal,
            objetos=objetos or None,
            planos=tuple(Plano.DATOS if p == "datos" else Plano.CONTROL for p in dict.fromkeys(solicitud.planos)),
        )
        etiquetas = _Etiquetas(contexto, [e.grant.principal for e in resultado.entradas])
        return ResultadoComoDiccionario(resultado, etiquetas)

    @aplicacion.get(f"{prefijo}{rutas_api['ruta_objetos_candidatos']}")
    def ObjetosCandidatos(
        principal_tipo: Optional[TipoPrincipalEntrada] = None,
        principal_identificador: Optional[str] = None,
        contexto=Depends(vertical),
    ):
        """Objetos sugeridos para el filtro de objetos."""
        principal = None
        if principal_tipo is not None or principal_identificador is not None:
            if not principal_tipo or not (principal_identificador or "").strip():
                raise ErrorEntradaNoValida(
                    [{"campo": "principal", "motivo": "indique el tipo y el identificador del principal"}]
                )
            entrada = PrincipalEntrada(tipo=principal_tipo, identificador=principal_identificador)
            errores = ValidarLimitesListas({"principal": [entrada]}, limites)
            if errores:
                raise ErrorEntradaNoValida(errores)
            principal = Principal(identificador=entrada.identificador, tipo=TipoPrincipal(entrada.tipo))
        inventario = _Inventario(contexto)
        objetos = inventario.ObjetosCandidatos(contexto.identidad, principal=principal)
        nombres = _NombresDe(inventario, objetos)
        return {"objetos": [_Objeto(objeto, nombres) for objeto in objetos]}
