"""Pruebas unitarias del resultado por nombre de la resolución (change `fronted-mejorado-seleccion`).

Tarea 3.4. Spec `name-resolution`:

- «Resolución en lote con resultado por nombre»: un resultado por nombre, en
  el orden recibido, con estados válido, inexistente, formato inválido,
  ambiguo o no verificable; el fallo de un nombre no impide los demás; una
  lista por encima del máximo se rechaza sin consultar el workspace;
- «Errores de resolución controlados y registrados»: el fallo de un lote deja
  sus nombres como no verificables (nunca como inexistentes), se registra con
  el usuario llamante y sin credenciales, y los demás lotes siguen.
"""

import pytest

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto
from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.resolucion_objetos import MOTIVO_NO_VERIFICABLE, ResolutorObjetos
from control_accesos.seleccion.resultados import Candidato, EstadoResolucion, ResultadoResolucion
from _soporte_resolucion import ClienteUcFalso, Reglas, RegistradorErroresFalso, SesionSqlFalsa

TOKEN_OBO = "dapi_token_secreto_0123"
TABLAS = {("ventas", "core", "clientes"): "MANAGED", ("finanzas", "oro", "balances"): "MANAGED"}


def _Resolutor(sesion, registrador=None, cliente=None, **reglas):
    return ResolutorObjetos(
        reglas=Reglas(**reglas),
        cliente_obo=cliente or ClienteUcFalso(catalogos=("ventas", "finanzas")),
        sesion_sql=sesion,
        registrador_errores=registrador,
        usuario="ana@example.com",
    )


def TestListaConResultadosMixtosEnElMismoOrden():
    """Scenario: Lista con resultados mixtos (existente, inexistente, mal formado)."""
    resultados = _Resolutor(SesionSqlFalsa(tablas=TABLAS)).Resolver(
        ["ventas.core.clientes", "ventas.core.no_existe", "clientes"], GrupoTipoObjeto.TABLAS_VISTAS
    )
    assert [resultado.estado for resultado in resultados] == [
        EstadoResolucion.VALIDO,
        EstadoResolucion.INEXISTENTE,
        EstadoResolucion.FORMATO_INVALIDO,
    ]
    assert [resultado.nombre for resultado in resultados] == ["ventas.core.clientes", "ventas.core.no_existe", "clientes"]
    assert "catalogo.esquema.objeto" in resultados[2].motivo


def TestFalloDeUnLoteDejaSusNombresNoVerificablesYLosDemasSiguen():
    """Scenario: Nombre no verificable; el fallo de un catálogo no afecta al otro."""
    registrador = RegistradorErroresFalso()
    sesion = SesionSqlFalsa(tablas=TABLAS, catalogos_con_error={"finanzas"})
    resultados = _Resolutor(sesion, registrador).Resolver(
        ["finanzas.oro.balances", "ventas.core.clientes"], GrupoTipoObjeto.TABLAS_VISTAS
    )
    assert [resultado.estado for resultado in resultados] == [EstadoResolucion.NO_VERIFICABLE, EstadoResolucion.VALIDO]
    assert resultados[0].motivo == MOTIVO_NO_VERIFICABLE


def TestElFalloSeRegistraConElUsuarioYSinCredenciales():
    """Scenario: Fallo de la consulta de existencia; registrado con el llamante, sin credenciales."""
    registrador = RegistradorErroresFalso()
    sesion = SesionSqlFalsa(tablas=TABLAS, catalogos_con_error={"ventas"})
    (resultado,) = _Resolutor(sesion, registrador).Resolver(["ventas.core.clientes"], GrupoTipoObjeto.TABLAS_VISTAS)
    assert resultado.estado is EstadoResolucion.NO_VERIFICABLE
    (error,) = registrador.errores
    assert error["usuario"] == "ana@example.com"
    assert error["modulo"] == "seleccion.resolucion_objetos"
    assert TOKEN_OBO not in error["contexto"]
    assert TOKEN_OBO not in resultado.motivo


def TestUnFalloNoSePresentaComoInexistente():
    """El fallo del listado de catálogos deja todo no verificable, nunca inexistente."""
    cliente = ClienteUcFalso(error_catalogos=RuntimeError("503 Service Unavailable"))
    resultados = _Resolutor(SesionSqlFalsa(tablas=TABLAS), RegistradorErroresFalso(), cliente=cliente).Resolver(
        ["ventas.core.clientes", "otro.core.x"], GrupoTipoObjeto.TABLAS_VISTAS
    )
    assert [resultado.estado for resultado in resultados] == [EstadoResolucion.NO_VERIFICABLE] * 2


def TestLoteFallidoAisladoDentroDeUnMismoCatalogo():
    """Con lotes de 1, el fallo de un lote no arrastra a los demás lotes del mismo catálogo."""

    class _SesionQueFallaUnaVez(SesionSqlFalsa):
        def EjecutarParametrizado(self, sentencia, parametros):
            if not self.consultas:
                self.consultas.append((sentencia, dict(parametros)))
                raise RuntimeError("fallo transitorio")
            return super().EjecutarParametrizado(sentencia, parametros)

    sesion = _SesionQueFallaUnaVez(tablas={**TABLAS, ("ventas", "core", "pedidos"): "MANAGED"})
    resultados = _Resolutor(sesion, RegistradorErroresFalso(), tamano_lote_resolucion=1).Resolver(
        ["ventas.core.clientes", "ventas.core.pedidos"], GrupoTipoObjeto.TABLAS_VISTAS
    )
    assert [resultado.estado for resultado in resultados] == [EstadoResolucion.NO_VERIFICABLE, EstadoResolucion.VALIDO]


def TestListaPorEncimaDelMaximoSeRechazaSinConsultar():
    """Scenario: Lista por encima del máximo; indica máximo y cantidad, sin consultar."""
    sesion = SesionSqlFalsa(tablas=TABLAS)
    cliente = ClienteUcFalso(catalogos=("ventas",))
    nombres = [f"ventas.core.t{indice}" for indice in range(4)]
    with pytest.raises(ErrorSeleccionNombres) as error:
        _Resolutor(sesion, cliente=cliente, maximo_nombres_por_pegado=3).Resolver(nombres, GrupoTipoObjeto.TABLAS_VISTAS)
    assert "3" in str(error.value) and "4" in str(error.value)
    assert sesion.consultas == []
    assert cliente.catalogs.llamadas == []


def TestListaVaciaNoConsulta():
    sesion = SesionSqlFalsa(tablas=TABLAS)
    assert _Resolutor(sesion).Resolver([], GrupoTipoObjeto.TABLAS_VISTAS) == []
    assert sesion.consultas == []


def TestSoloNombresMalFormadosNoConsultan():
    cliente = ClienteUcFalso(catalogos=("ventas",))
    sesion = SesionSqlFalsa(tablas=TABLAS)
    resultados = _Resolutor(sesion, cliente=cliente).Resolver(["a", "b.c"], GrupoTipoObjeto.TABLAS_VISTAS)
    assert all(resultado.estado is EstadoResolucion.FORMATO_INVALIDO for resultado in resultados)
    assert sesion.consultas == [] and cliente.catalogs.llamadas == []


def TestResultadoAmbiguoConservaSusCandidatos():
    candidatos = [Candidato(elemento="a", etiqueta="A"), Candidato(elemento="b", etiqueta="B")]
    resultado = ResultadoResolucion.Ambiguo("x", candidatos, "elija uno")
    assert resultado.estado is EstadoResolucion.AMBIGUO
    assert resultado.candidatos == tuple(candidatos)
    assert resultado.elemento is None


def TestValoresDeLosEstadosEnEspanol():
    assert [estado.value for estado in EstadoResolucion] == [
        "valido",
        "inexistente",
        "formato_invalido",
        "ambiguo",
        "no_verificable",
    ]
