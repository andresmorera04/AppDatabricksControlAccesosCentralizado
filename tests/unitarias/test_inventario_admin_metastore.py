"""Detección del administrador del metastore (change `fronted-mejorado-revocar`, tarea 5.7).

Spec `direct-grants-inventory` («Determinación del administrador del
metastore») y design.md D4: el propietario del metastore se lee por SQL con la
credencial del llamante (respaldo: resumen por SDK con la identidad de la
App) y se compara con el llamante y, con `is_account_group_member`, con sus
grupos (también anidados). Sin ninguna vía, no administrador con aviso. Nunca
se reutiliza el resultado entre llamantes.
"""

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.dominio.enumeraciones import TipoPrincipal
from control_accesos.dominio.modelos import Principal
from control_accesos.inventario.admin_metastore import DetectorAdminMetastore

ANA = IdentidadLlamante(principal=Principal("ana@empresa.com", TipoPrincipal.USUARIO))
LUIS = IdentidadLlamante(
    principal=Principal("luis@empresa.com", TipoPrincipal.USUARIO),
    grupos=(Grupo("id-1", "Plataforma"),),
)


class SesionMetastore:
    def __init__(self, propietario="System user", fallar_vista=False, grupos=(), fallar_pertenencia=False):
        self.propietario = propietario
        self.fallar_vista = fallar_vista
        self.grupos = {g.casefold() for g in grupos}
        self.fallar_pertenencia = fallar_pertenencia
        self.consultas = []

    def EjecutarParametrizado(self, sentencia, parametros):
        self.consultas.append((sentencia, dict(parametros)))
        if "metastores" in sentencia:
            if self.fallar_vista:
                raise RuntimeError("PERMISSION_DENIED: system.information_schema.metastores")
            return [[self.propietario]]
        if "is_account_group_member" in sentencia:
            if self.fallar_pertenencia:
                raise RuntimeError("función no disponible")
            return [["true" if parametros["g0"].casefold() in self.grupos else "false"]]
        raise AssertionError(sentencia)


def _Detector(sesion, respaldo=None):
    return DetectorAdminMetastore(sesion=sesion, propietario_por_sdk=respaldo)


def TestPropietarioIgualAlLlamante():
    resultado = _Detector(SesionMetastore("Ana@Empresa.com")).Evaluar(ANA)
    assert resultado.es_administrador and resultado.determinado


def TestPropietarioEsUnGrupoDelLlamanteAunqueSeaAnidado():
    sesion = SesionMetastore("Admins Metastore", grupos={"Admins Metastore"})
    resultado = _Detector(sesion).Evaluar(LUIS)
    assert resultado.es_administrador
    sentencia, parametros = sesion.consultas[-1]
    assert "Admins Metastore" not in sentencia and parametros == {"g0": "Admins Metastore"}


def TestGrupoDirectoComoRespaldoDeLaPertenencia():
    resultado = _Detector(SesionMetastore("Plataforma", fallar_pertenencia=True)).Evaluar(LUIS)
    assert resultado.es_administrador


def TestLlamanteAjeno():
    resultado = _Detector(SesionMetastore("System user")).Evaluar(LUIS)
    assert not resultado.es_administrador and resultado.determinado


def TestViaPrincipalNoDisponibleConRespaldoPorSdk():
    resultado = _Detector(SesionMetastore(fallar_vista=True), respaldo=lambda: "ana@empresa.com").Evaluar(ANA)
    assert resultado.es_administrador and resultado.determinado


def TestNingunaViaDisponibleNoAdministradorConAviso():
    def RespaldoQueFalla():
        raise RuntimeError("metastores.summary no disponible")

    resultado = _Detector(SesionMetastore(fallar_vista=True), respaldo=RespaldoQueFalla).Evaluar(ANA)
    assert not resultado.es_administrador
    assert not resultado.determinado


def TestSinRespaldoYVistaCaidaNoDeterminado():
    resultado = _Detector(SesionMetastore(fallar_vista=True)).Evaluar(ANA)
    assert (resultado.es_administrador, resultado.determinado) == (False, False)


def TestSinIdentidadNoAdministrador():
    assert not _Detector(SesionMetastore("ana@empresa.com")).Evaluar(None).es_administrador


def TestDosLlamantesConsecutivosSinReutilizar():
    sesion = SesionMetastore("ana@empresa.com")
    detector = _Detector(sesion)
    assert detector.Evaluar(ANA).es_administrador
    assert not detector.Evaluar(LUIS).es_administrador
    assert sum("metastores" in s for s, _ in sesion.consultas) == 2
