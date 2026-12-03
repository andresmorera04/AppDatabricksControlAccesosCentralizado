"""Resolución de nombres contra `andresAzureDev`, por el API de la App (change `fronted-mejorado-seleccion`, tarea 9.2).

Gemelo de `test_ui_resolucion_nombres_andresfree.py` con los mismos casos, más
la resolución con un segundo llamante real de visibilidad distinta (el service
principal de aislamiento, sin privilegios sobre el catálogo efímero).

Ejercita las operaciones de resolución (`ruta_resolucion_objetos`,
`ruta_resolucion_principales`) del API construido en local sobre la composición
de producción, con la credencial del perfil CLI como llamante (`ApiLocal`):

- una tabla, una vista y una vista materializada reales quedan válidas con su
  tipo real dentro de «Tablas / Vistas»;
- un esquema real queda válido y un nombre inexistente queda inexistente;
- un objeto que el listado no ofrece (tope de listado reducido para la prueba)
  se resuelve igualmente, porque la existencia se comprueba contra el
  workspace y no contra los listados;
- principals reales de los tres tipos (el usuario del perfil, el grupo y el
  service principal aprobados por el humano en Azure) quedan con su tipo.

Fixtures autocontenidas: un catálogo efímero por prueba que se elimina en
`finally`; la prueba comprueba después que no queda en el metastore. La
resolución es de solo lectura: no otorga ni revoca nada.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte
from control_accesos.configuracion.configuracion_app import ConfiguracionApp

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE
GRUPO_TABLAS_VISTAS = "tablas_vistas"
GRUPO_ESQUEMA = "esquema"
ATRIBUTO_LIMITE_OPCIONES = "limite_opciones_descubrimiento"
# Tope de listado reducido para la prueba «fuera del tope»: menor que los objetos creados.
LIMITE_OPCIONES_PRUEBA = 2
TABLAS_EXTRA_FUERA_DEL_TOPE = 3


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


def _PorNombre(resultados):
    return {resultado["nombre"]: resultado for resultado in resultados}


def _ComprobarSinResiduos(sesion, catalogo):
    assert not soporte.CatalogoExiste(sesion, catalogo), f"Quedó el catálogo de pruebas {catalogo}."


def TestTablaVistaYVistaMaterializadaRealesConSuTipo(monkeypatch):
    """Los objetos de «Tablas / Vistas» quedan válidos con su variante real."""
    api = soporte.ApiLocal(monkeypatch, ENTORNO)
    with soporte.TablasVistasTemporales(ENTORNO) as (sesion, nombres):
        esperados = {nombres["tabla"]: "tabla_delta", nombres["vista"]: "vista_sql"}
        if nombres["vista_materializada"]:
            esperados[nombres["vista_materializada"]] = "vista_materializada"

        resultados = _PorNombre(
            api.Resolver("ruta_resolucion_objetos", {"grupo": GRUPO_TABLAS_VISTAS, "nombres": list(esperados)})
        )

        for nombre, tipo in esperados.items():
            assert resultados[nombre]["estado"] == "valido", resultados[nombre]
            assert resultados[nombre]["elemento"] == {"tipo": tipo, "identificador": nombre}
    _ComprobarSinResiduos(sesion, nombres["catalogo"])
    if not nombres["vista_materializada"]:
        pytest.skip(f"Sin vista materializada en andresAzureDev: {nombres['motivo_sin_mv']}")


def TestEsquemaRealYNombreInexistente(monkeypatch):
    """Un esquema real es válido; un nombre que no existe queda inexistente."""
    api = soporte.ApiLocal(monkeypatch, ENTORNO)
    with soporte.TablasVistasTemporales(ENTORNO) as (sesion, nombres):
        inexistente = f"{nombres['esquema']}.no_existe_it"

        esquema = api.Resolver("ruta_resolucion_objetos", {"grupo": GRUPO_ESQUEMA, "nombres": [nombres["esquema"]]})
        tabla = api.Resolver("ruta_resolucion_objetos", {"grupo": GRUPO_TABLAS_VISTAS, "nombres": [inexistente]})

        assert esquema[0]["estado"] == "valido", esquema
        assert esquema[0]["elemento"] == {"tipo": "esquema", "identificador": nombres["esquema"]}
        assert tabla[0]["estado"] == "inexistente", tabla
        assert tabla[0]["elemento"] is None
    _ComprobarSinResiduos(sesion, nombres["catalogo"])


def TestObjetoFueraDelTopeDeListadoSeResuelve(monkeypatch):
    """Un objeto que el listado recortado no ofrece se resuelve por su nombre."""
    original = ConfiguracionApp.ObtenerAtributo

    def ObtenerConTopeReducido(self, nombre, *argumentos, **opciones):
        if nombre == ATRIBUTO_LIMITE_OPCIONES:
            return LIMITE_OPCIONES_PRUEBA
        return original(self, nombre, *argumentos, **opciones)

    monkeypatch.setattr(ConfiguracionApp, "ObtenerAtributo", ObtenerConTopeReducido)
    api = soporte.ApiLocal(monkeypatch, ENTORNO)
    with soporte.TablasVistasTemporales(ENTORNO, tablas_extra=TABLAS_EXTRA_FUERA_DEL_TOPE) as (sesion, nombres):
        listado = api.Listado(
            "ruta_objetos", grupo=GRUPO_TABLAS_VISTAS, catalogo=nombres["catalogo"], esquema="esq_it", actualizar="true"
        )
        listados = {opcion["identificador"] for opcion in listado["opciones"]}
        fuera = [nombre for nombre in [nombres["tabla"], *nombres["extras"]] if nombre not in listados]

        assert listado["truncado"] is True, listado
        assert fuera, "El tope reducido debería dejar objetos fuera del listado."
        resultados = api.Resolver("ruta_resolucion_objetos", {"grupo": GRUPO_TABLAS_VISTAS, "nombres": fuera})
        assert [resultado["estado"] for resultado in resultados] == ["valido"] * len(fuera), resultados
    _ComprobarSinResiduos(sesion, nombres["catalogo"])


def TestPrincipalsRealesDeLosTresTipos(monkeypatch):
    """El usuario, el grupo y el service principal aprobados quedan con su tipo."""
    api = soporte.ApiLocal(monkeypatch, ENTORNO)
    usuario = soporte.Cliente(ENTORNO).current_user.me().user_name
    service_principal = fixtures_computo.APP_ID_SP_AZURE

    resultados = _PorNombre(
        api.Resolver("ruta_resolucion_principales", {"nombres": [usuario, ENTORNO.grupo, service_principal]})
    )

    assert resultados[usuario]["elemento"] == {"tipo": "usuario", "identificador": usuario}
    assert resultados[ENTORNO.grupo]["elemento"] == {"tipo": "grupo", "identificador": ENTORNO.grupo}
    assert resultados[service_principal]["elemento"] == {"tipo": "service_principal", "identificador": service_principal}
    assert all(resultado["estado"] == "valido" for resultado in resultados.values()), resultados
    # Etiqueta del service principal: `Client Id (Display Name)` o solo el Client Id.
    assert resultados[service_principal]["etiqueta"].startswith(service_principal)


def TestSegundoLlamanteConVisibilidadDistinta(monkeypatch):
    """La existencia se comprueba con la visibilidad del llamante.

    El perfil, que creó el catálogo, ve la tabla como válida; el service
    principal de aislamiento, sin privilegios sobre el catálogo, la recibe como
    inexistente con el mismo nombre. Nunca se le revela que existe.
    """
    cliente_restringido, secreto = soporte.ClienteRestringido(ENTORNO)
    with soporte.TablasVistasTemporales(ENTORNO) as (sesion, nombres):
        cuerpo = {"grupo": GRUPO_TABLAS_VISTAS, "nombres": [nombres["tabla"]]}

        # `ApiLocal` sustituye con monkeypatch las fábricas de la composición:
        # cada API se monta y se usa antes de montar el siguiente.
        visto_por_perfil = soporte.ApiLocal(monkeypatch, ENTORNO).Resolver("ruta_resolucion_objetos", cuerpo)
        api_restringida = soporte.ApiLocal(monkeypatch, ENTORNO, cliente_llamante=cliente_restringido)
        visto_por_restringido = api_restringida.Resolver("ruta_resolucion_objetos", cuerpo)

        assert visto_por_perfil[0]["estado"] == "valido", visto_por_perfil
        assert visto_por_restringido[0]["estado"] == "inexistente", visto_por_restringido
        assert visto_por_restringido[0]["elemento"] is None
        assert secreto not in str(visto_por_restringido)
    _ComprobarSinResiduos(sesion, nombres["catalogo"])
