"""Índice de origen y de objetos candidatos sobre la bitácora (change `fronted-mejorado-revocar`, design.md D4).

Lee `bitacora_eventos` con la identidad de la App, filtrando por los campos
estructurados. Para cada terna principal-objeto-privilegio toma el último
evento **completado** (un otorgamiento `otorgado` o una revocación
`revocado`; los intentos que no se completaron no cambian nada): si es un
otorgamiento, el origen es «App»; si es una revocación o no hay evento,
«Externo». La bitácora nunca se usa para afirmar que un privilegio está
vigente: solo describe el origen y prioriza objetos candidatos.

Si la bitácora no es consultable, se lanza `ErrorIndiceBitacora`; el servicio
entrega el inventario con origen no determinado.
"""

from control_accesos.bitacora.modelos import OPERACION_OTORGAR, OPERACION_REVOCAR
from control_accesos.dominio.enumeraciones import EstadoItem
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import ObjetoSecurable
from control_accesos.inventario.modelos import OrigenEntrada
from control_accesos.persistencia.ddl import DEFINICION_BITACORA_EVENTOS, ConstructorDdl
from control_accesos.pipeline.pre_flight_revocacion import ClaveDePrivilegio

# Resultado con el que se completa cada operación.
RESULTADO_COMPLETADO = {
    OPERACION_OTORGAR: EstadoItem.OTORGADO.value,
    OPERACION_REVOCAR: EstadoItem.REVOCADO.value,
}

COLUMNAS = ("principal", "objeto", "tipo_objeto", "privilegio", "operacion", "resultado", "marca_tiempo")


class ErrorIndiceBitacora(RuntimeError):
    """La bitácora de eventos no pudo consultarse."""


def _Clave(principal, objeto, tipo_objeto, privilegio):
    # El identificador del objeto ya llega normalizado por el dominio (en
    # minúsculas en el plano de datos; con su escritura en el de control).
    return (str(principal).casefold(), str(objeto), str(tipo_objeto), ClaveDePrivilegio(privilegio))


class IndiceBitacora:
    """Origen de los privilegios y objetos candidatos según la bitácora."""

    def __init__(self, sesion, catalogo):
        """Inicializa el índice.

        Args:
            sesion: sesión SQL con la identidad de la App (`EjecutarParametrizado`).
            catalogo (str): catálogo configurado de la aplicación.

        Raises:
            ValueError: si falta la sesión.
        """
        if sesion is None or not callable(getattr(sesion, "EjecutarParametrizado", None)):
            raise ValueError("El índice de la bitácora requiere una sesión SQL con consultas parametrizadas.")
        self._sesion = sesion
        self._tabla = ConstructorDdl(catalogo=catalogo).NombreTablaCalificado(DEFINICION_BITACORA_EVENTOS)

    def Origenes(self, grants):
        """Origen de cada privilegio.

        Args:
            grants (Iterable[ItemGrant]): privilegios vigentes.

        Returns:
            dict[ItemGrant, OrigenEntrada]: «App» o «Externo» por privilegio.

        Raises:
            ErrorIndiceBitacora: si la bitácora no es consultable.
        """
        grants = list(dict.fromkeys(grants))
        if not grants:
            return {}
        principales = list(dict.fromkeys(g.principal.identificador for g in grants))
        objetos = list(dict.fromkeys(g.objeto.identificador for g in grants))
        estado = self._UltimoCompletado(self._Leer(principales=principales, objetos=objetos))
        return {
            grant: (
                OrigenEntrada.APP
                if estado.get(_Clave(grant.principal.identificador, grant.objeto.identificador, grant.objeto.tipo.value, grant.privilegio))
                == OPERACION_OTORGAR
                else OrigenEntrada.EXTERNO
            )
            for grant in grants
        }

    def ObjetosCandidatos(self, principal=None):
        """Objetos con privilegios otorgados por la App y no revocados después.

        Args:
            principal (Principal | None): beneficiario, o None para todos.

        Returns:
            tuple[ObjetoSecurable, ...]: en el orden del primer otorgamiento.

        Raises:
            ErrorIndiceBitacora: si la bitácora no es consultable.
        """
        filas = self._Leer(principales=[principal.identificador] if principal is not None else None)
        estado = self._UltimoCompletado(filas)
        objetos = []
        for clave, operacion in estado.items():
            if operacion != OPERACION_OTORGAR:
                continue
            try:
                objetos.append(ObjetoSecurable(clave[1], clave[2]))
            except ErrorDominio:
                continue
        return tuple(dict.fromkeys(objetos))

    def _Leer(self, principales=None, objetos=None):
        """Eventos de otorgamiento y revocación, en orden cronológico."""
        condiciones = ["operacion IN (:op_otorgar, :op_revocar)"]
        parametros = {"op_otorgar": OPERACION_OTORGAR, "op_revocar": OPERACION_REVOCAR}
        if principales:
            marcadores = []
            for indice, valor in enumerate(principales):
                parametros[f"p{indice}"] = valor
                marcadores.append(f"lower(:p{indice})")
            condiciones.append(f"lower(principal) IN ({', '.join(marcadores)})")
        if objetos:
            marcadores = []
            for indice, valor in enumerate(objetos):
                parametros[f"o{indice}"] = valor
                marcadores.append(f":o{indice}")
            condiciones.append(f"objeto IN ({', '.join(marcadores)})")
        consulta = (
            f"SELECT {', '.join(COLUMNAS)} FROM {self._tabla} "
            f"WHERE {' AND '.join(condiciones)} ORDER BY marca_tiempo"
        )
        try:
            return self._sesion.EjecutarParametrizado(consulta, parametros)
        except Exception as excepcion:  # noqa: BLE001 - se traduce a error explícito
            raise ErrorIndiceBitacora(f"No se pudo consultar la bitácora de eventos '{self._tabla}': {excepcion}") from excepcion

    @staticmethod
    def _UltimoCompletado(filas):
        """Última operación completada por terna (filas en orden cronológico)."""
        estado = {}
        for fila in filas:
            principal, objeto, tipo_objeto, privilegio, operacion, resultado = fila[:6]
            if not (principal and objeto and tipo_objeto and privilegio):
                continue
            if RESULTADO_COMPLETADO.get(operacion) != resultado:
                continue
            estado[_Clave(principal, objeto, tipo_objeto, privilegio)] = operacion
        return estado


def OrigenDeItem(indice):
    """Callable `item -> "app" | "externo"` para la bitácora de la revocación.

    Args:
        indice (IndiceBitacora): índice con la identidad de la App.

    Returns:
        Callable[[ItemGrant], str]: origen del privilegio; propaga
            `ErrorIndiceBitacora` para que el pipeline lo registre y deje el
            origen sin determinar.
    """

    def Origen(item):
        return indice.Origenes([item])[item].value

    return Origen
