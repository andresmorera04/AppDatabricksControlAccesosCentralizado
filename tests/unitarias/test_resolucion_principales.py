"""Pruebas unitarias de la resolución de principals sin tipo (change `fronted-mejorado-seleccion`).

Tareas 4.1 y 4.2 (design.md D5). Spec `name-resolution`:

- «Resolución de principals de tipos mixtos»: usuario por correo, grupo por
  nombre, service principal por Client Id o por nombre para mostrar; cada uno
  con su tipo y su identificador estable (el Client Id para los SP);
- «Existencia comprobada contra el workspace»: un principal fuera del tope de
  listado se resuelve igual (filtro SCIM por nombre);
- «Nombres ambiguos»: un grupo y un SP con el mismo nombre, o dos SP con el
  mismo nombre para mostrar, dejan el nombre ambiguo con sus candidatos;
- con el listado completo en caché no se hace ninguna llamada SCIM;
- los valores viajan escapados dentro del literal SCIM.
"""

import pytest

from control_accesos.canales.reales.descubrimiento_principales import PrincipalDescubierto
from control_accesos.dominio.enumeraciones import TipoPrincipal
from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.resolucion_principales import ResolutorPrincipales
from control_accesos.seleccion.resultados import EstadoResolucion
from _soporte_resolucion import ClienteScimFalso, Reglas, RegistradorErroresFalso

CLIENT_ID = "aaaaaa878a67d67ad7uahudha878a687a"
USUARIOS = (("ana.mora@empresa.com", "Ana Mora"), ("beto@empresa.com", "Beto"))
GRUPOS = ("Equipo de Datos", "Compartido")
SERVICE_PRINCIPALS = (
    (CLIENT_ID, "SP-Databricks-Jobs"),
    ("bbbb-1111", "Compartido"),
    ("cccc-2222", "Robot ETL"),
    ("dddd-3333", "Robot ETL"),
    ("eeee-4444", None),
)


def _Cliente(**cambios):
    datos = {"usuarios": USUARIOS, "grupos": GRUPOS, "service_principals": SERVICE_PRINCIPALS, **cambios}
    return ClienteScimFalso(**datos)


def _Resolutor(cliente=None, listado_completo=None, registrador=None, **reglas):
    return ResolutorPrincipales(
        reglas=Reglas(**reglas),
        cliente_sp=cliente or _Cliente(),
        listado_completo=listado_completo,
        registrador_errores=registrador,
        usuario="llamante@empresa.com",
    )


def TestUsuarioPorCorreo():
    """Scenario: Usuario por correo (sin distinguir mayúsculas)."""
    (resultado,) = _Resolutor().Resolver(["Ana.Mora@Empresa.com"])
    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.USUARIO
    assert resultado.elemento.identificador == "ana.mora@empresa.com"


def TestGrupoPorNombre():
    """Scenario: Grupo por nombre (con espacios)."""
    (resultado,) = _Resolutor().Resolver(["equipo de datos"])
    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.GRUPO
    assert resultado.elemento.identificador == "Equipo de Datos"


def TestServicePrincipalPorClientId():
    """Scenario: Service principal por Client Id, con su nombre para mostrar."""
    (resultado,) = _Resolutor().Resolver([CLIENT_ID])
    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.tipo is TipoPrincipal.SERVICE_PRINCIPAL
    assert resultado.elemento.identificador == CLIENT_ID
    assert resultado.etiqueta == f"{CLIENT_ID} (SP-Databricks-Jobs)"


def TestServicePrincipalPorNombreParaMostrar():
    """Scenario: SP por nombre para mostrar; devuelve su Client Id como identificador."""
    (resultado,) = _Resolutor().Resolver(["sp-databricks-jobs"])
    assert resultado.estado is EstadoResolucion.VALIDO
    assert resultado.elemento.identificador == CLIENT_ID


def TestListaConLosTresTipos():
    """Scenario: Lista con los tres tipos; cada resultado con su tipo, en orden."""
    resultados = _Resolutor().Resolver(["beto@empresa.com", "Equipo de Datos", CLIENT_ID])
    assert [resultado.elemento.tipo for resultado in resultados] == [
        TipoPrincipal.USUARIO,
        TipoPrincipal.GRUPO,
        TipoPrincipal.SERVICE_PRINCIPAL,
    ]


def TestPrincipalFueraDelTopeDeListado():
    """Scenario: Principal existente fuera del límite de listado; se busca por nombre."""
    usuarios = tuple((f"u{indice:04d}@empresa.com", None) for indice in range(1500))
    (resultado,) = _Resolutor(cliente=_Cliente(usuarios=usuarios)).Resolver(["u1499@empresa.com"])
    assert resultado.estado is EstadoResolucion.VALIDO


def TestNombreInexistente():
    (resultado,) = _Resolutor().Resolver(["nadie@empresa.com"])
    assert resultado.estado is EstadoResolucion.INEXISTENTE


def TestNombreCompartidoPorGrupoYServicePrincipalEsAmbiguo():
    """Scenario: Nombre compartido por un grupo y un service principal."""
    (resultado,) = _Resolutor().Resolver(["Compartido"])
    assert resultado.estado is EstadoResolucion.AMBIGUO
    assert {(candidato.elemento.tipo, candidato.elemento.identificador) for candidato in resultado.candidatos} == {
        (TipoPrincipal.GRUPO, "Compartido"),
        (TipoPrincipal.SERVICE_PRINCIPAL, "bbbb-1111"),
    }


def TestDosServicePrincipalsConElMismoNombreSonAmbiguos():
    """Scenario: Dos service principals con el mismo nombre para mostrar."""
    (resultado,) = _Resolutor().Resolver(["Robot ETL"])
    assert resultado.estado is EstadoResolucion.AMBIGUO
    assert [candidato.elemento.identificador for candidato in resultado.candidatos] == ["cccc-2222", "dddd-3333"]
    assert [candidato.etiqueta for candidato in resultado.candidatos] == [
        "cccc-2222 (Robot ETL)",
        "dddd-3333 (Robot ETL)",
    ]


def TestUsoDeLaCacheCompletaSinLlamadas():
    """Con el listado completo (no truncado) en caché, no se llama a SCIM."""
    cliente = _Cliente()
    listado = (
        PrincipalDescubierto(TipoPrincipal.USUARIO, "ana.mora@empresa.com", "Ana Mora"),
        PrincipalDescubierto(TipoPrincipal.GRUPO, "Equipo de Datos", "Equipo de Datos"),
        PrincipalDescubierto(TipoPrincipal.SERVICE_PRINCIPAL, CLIENT_ID, "SP-Databricks-Jobs", CLIENT_ID),
    )
    resultados = _Resolutor(cliente=cliente, listado_completo=listado).Resolver(
        ["ana.mora@empresa.com", "SP-Databricks-Jobs", "nadie"]
    )
    assert [resultado.estado for resultado in resultados] == [
        EstadoResolucion.VALIDO,
        EstadoResolucion.VALIDO,
        EstadoResolucion.INEXISTENTE,
    ]
    assert cliente.TotalDeLlamadas() == 0


def TestUnaLlamadaPorServicioYLote():
    """Con lotes de 3, cinco nombres generan dos lotes y tres servicios por lote."""
    cliente = _Cliente()
    _Resolutor(cliente=cliente).Resolver(["a@x.com", "b@x.com", "c@x.com", "d@x.com", "e@x.com"])
    assert len(cliente.users.filtros) == 2
    assert len(cliente.groups.filtros) == 2
    assert len(cliente.service_principals.filtros) == 2


@pytest.mark.parametrize("malicioso", ['x" or userName pr or userName eq "y', 'a\\" or 1 eq 1'])
def TestValoresEscapadosEnElFiltroScim(malicioso):
    """Una comilla o barra en el nombre no altera el filtro SCIM: el valor queda escapado."""
    cliente = _Cliente()
    (resultado,) = _Resolutor(cliente=cliente).Resolver([malicioso])
    assert resultado.estado is EstadoResolucion.INEXISTENTE
    for filtro in cliente.users.filtros:
        assert " pr" not in filtro.replace('\\"', "").split('"')[0]
        assert filtro.count('userName eq "') == 1


def TestFalloDeUnServicioDejaElLoteNoVerificableYSeRegistra():
    registrador = RegistradorErroresFalso()
    cliente = _Cliente(error_grupos=RuntimeError("SCIM 503"))
    resultados = _Resolutor(cliente=cliente, registrador=registrador).Resolver(["ana.mora@empresa.com"])
    assert resultados[0].estado is EstadoResolucion.NO_VERIFICABLE
    assert registrador.errores[0]["usuario"] == "llamante@empresa.com"


def TestNombresRepetidosSeResuelvenUnaVez():
    cliente = _Cliente()
    resultados = _Resolutor(cliente=cliente).Resolver(["beto@empresa.com", "BETO@empresa.com"])
    assert [resultado.nombre for resultado in resultados] == ["beto@empresa.com", "BETO@empresa.com"]
    assert len(cliente.users.filtros) == 1
    assert cliente.users.filtros[0].count("userName eq") == 1


def TestMaximoPorOperacion():
    cliente = _Cliente()
    with pytest.raises(ErrorSeleccionNombres):
        _Resolutor(cliente=cliente, maximo_nombres_por_pegado=2).Resolver(["a", "b", "c"])
    assert cliente.TotalDeLlamadas() == 0


def TestNombreVacioEsFormatoInvalido():
    (resultado,) = _Resolutor().Resolver(["   "])
    assert resultado.estado is EstadoResolucion.FORMATO_INVALIDO
