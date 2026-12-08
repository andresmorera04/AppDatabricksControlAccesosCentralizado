"""Detección del administrador del metastore (change `fronted-mejorado-revocar`, design.md D4).

El administrador del metastore es su propietario (un usuario o un grupo). Se
determina en cada consulta del inventario, sin reutilizar el resultado entre
llamantes:

1. Propietario por SQL con la credencial del llamante
   (`system.information_schema.metastores`, consultable sin privilegios;
   spike 1.4). Respaldo: resumen del metastore por SDK con la identidad de la
   App.
2. Igual al llamante (identificador o App Id) → administrador.
3. Si no, `is_account_group_member(<propietario>)` con la credencial del
   llamante (resuelve la pertenencia anidada); si la función no responde, los
   grupos directos que aporta la identidad.

Si no hay forma de leer el propietario, el llamante se trata como **no**
administrador (mínimo privilegio) y el resultado lo indica.
"""

import sys
from dataclasses import dataclass

MODULO_BITACORA_ERRORES = "inventario.admin_metastore"

CONSULTA_PROPIETARIO = "SELECT metastore_owner FROM system.information_schema.metastores"
CONSULTA_PERTENENCIA = "SELECT is_account_group_member(:g0) AS miembro"


@dataclass(frozen=True)
class DeterminacionAdminMetastore:
    """Resultado de la detección.

    Attributes:
        es_administrador (bool): el llamante administra el metastore.
        determinado (bool): False si no pudo leerse el propietario.
    """

    es_administrador: bool
    determinado: bool


class DetectorAdminMetastore:
    """Determina, por llamante, si administra el metastore."""

    def __init__(self, sesion, propietario_por_sdk=None, registrador_errores=None):
        """Inicializa el detector.

        Args:
            sesion: sesión SQL del llamante con `EjecutarParametrizado`.
            propietario_por_sdk (Callable[[], str] | None): respaldo que lee el
                propietario con el SDK y la identidad de la App.
            registrador_errores: bitácora de errores (opcional).

        Raises:
            ValueError: si falta la sesión.
        """
        if sesion is None or not callable(getattr(sesion, "EjecutarParametrizado", None)):
            raise ValueError("El detector del administrador del metastore requiere la sesión SQL del llamante.")
        self._sesion = sesion
        self._propietario_por_sdk = propietario_por_sdk
        self._registrador_errores = registrador_errores

    def Evaluar(self, identidad_llamante):
        """Determina si el llamante es administrador del metastore.

        Args:
            identidad_llamante (IdentidadLlamante | None): llamante.

        Returns:
            DeterminacionAdminMetastore: rol y si pudo determinarse.
        """
        if identidad_llamante is None:
            return DeterminacionAdminMetastore(es_administrador=False, determinado=False)
        propietario = self._Propietario()
        if propietario is None:
            return DeterminacionAdminMetastore(es_administrador=False, determinado=False)
        if self._EsElLlamante(propietario, identidad_llamante):
            return DeterminacionAdminMetastore(es_administrador=True, determinado=True)
        return DeterminacionAdminMetastore(
            es_administrador=self._PerteneceAlGrupo(propietario, identidad_llamante),
            determinado=True,
        )

    def _Propietario(self):
        try:
            filas = self._sesion.EjecutarParametrizado(CONSULTA_PROPIETARIO, {})
            if filas and filas[0] and filas[0][0]:
                return str(filas[0][0])
        except Exception as excepcion:  # noqa: BLE001 - se intenta el respaldo
            self._RegistrarError(excepcion, "lectura del propietario del metastore por SQL")
        if self._propietario_por_sdk is None:
            return None
        try:
            propietario = self._propietario_por_sdk()
        except Exception as excepcion:  # noqa: BLE001 - sin vías: no determinado
            self._RegistrarError(excepcion, "lectura del propietario del metastore por SDK")
            return None
        return str(propietario) if propietario else None

    @staticmethod
    def _EsElLlamante(propietario, identidad):
        referencias = {identidad.principal.identificador.casefold()}
        if getattr(identidad, "app_id", None):
            referencias.add(identidad.app_id.casefold())
        return propietario.casefold() in referencias

    def _PerteneceAlGrupo(self, propietario, identidad):
        try:
            filas = self._sesion.EjecutarParametrizado(CONSULTA_PERTENENCIA, {"g0": propietario})
            if filas and filas[0]:
                return str(filas[0][0]).strip().lower() == "true"
        except Exception as excepcion:  # noqa: BLE001 - respaldo con los grupos directos
            self._RegistrarError(excepcion, "evaluación de is_account_group_member para el metastore")
        buscado = propietario.casefold()
        return any((grupo.nombre or "").casefold() == buscado for grupo in identidad.grupos)

    def _RegistrarError(self, excepcion, contexto):
        try:
            if self._registrador_errores is None:
                raise RuntimeError("sin bitácora de errores")
            self._registrador_errores.Registrar(excepcion, modulo=MODULO_BITACORA_ERRORES, contexto=contexto)
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            print(f"[INVENTARIO] Falló la {contexto}: {excepcion}", file=sys.stderr)
