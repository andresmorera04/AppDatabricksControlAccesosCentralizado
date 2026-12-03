"""Pruebas funcionales de sesión, tipos y privilegios por tipo (tarea 6.3).

Change `fronted-mejorado-base`, capabilities `app-web-api` y
`grant-management-ui` («Selección de privilegios guiada por la matriz»).

- sesión: identidad visible del llamante;
- tipos de principal y tipos de objeto, con el plano y los contenedores que
  hay que elegir antes de listar objetos (catálogo y, si aplica, esquema);
- privilegios por tipo: exactamente los válidos de la matriz para ese tipo y
  ninguno de otro tipo.

Todas exigen identidad (tarea 5.4).
"""

from fastapi.testclient import TestClient

from control_accesos.api import CrearAplicacion
from control_accesos.api.simulados import FabricaIdentidadSimulada
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios


def _Montar():
    configuracion = ConfiguracionApp.Cargar()
    cliente = TestClient(
        CrearAplicacion(
            configuracion, fabrica_servicio_identidad=FabricaIdentidadSimulada(configuracion=configuracion)
        )
    )
    rutas = configuracion.ObtenerAtributo("api")
    encabezados = {configuracion.ObtenerAtributo("nombre_encabezado_token_obo"): "token"}
    return cliente, rutas, encabezados


def _Ruta(rutas, nombre):
    return f"{rutas['prefijo']}{rutas[nombre]}"


def TestSesionDevuelveLaIdentidadVisible():
    """La sesión devuelve identificador, nombre y tipo del llamante."""
    cliente, rutas, encabezados = _Montar()

    datos = cliente.get(_Ruta(rutas, "ruta_sesion"), headers=encabezados).json()

    assert set(datos) == {"identificador", "nombre_mostrable", "tipo"}


def TestOperacionDeTiposDePrincipalRetirada():
    """La operación de tipos de principal ya no existe (change `fronted-mejorado-seleccion`, tarea 5.7).

    La interfaz dejó de pedir el tipo de principal: el selector mixto ofrece los
    tres tipos a la vez, de modo que la operación quedó sin uso y se retira con
    su ruta de la configuración.
    """
    cliente, rutas, encabezados = _Montar()

    assert "ruta_tipos_principal" not in rutas
    assert cliente.get(f"{rutas['prefijo']}/tipos-principal", headers=encabezados).status_code == 404


def TestTiposDeObjetoConPlanoYContenedores():
    """Cada tipo de objeto informa su plano y los contenedores que exige."""
    cliente, rutas, encabezados = _Montar()

    tipos = cliente.get(_Ruta(rutas, "ruta_tipos_objeto"), headers=encabezados).json()["tipos"]
    por_tipo = {tipo["tipo"]: tipo for tipo in tipos}

    assert set(por_tipo) == {tipo.value for tipo in TipoObjeto}
    assert por_tipo["catalogo"] == {"tipo": "catalogo", "plano": "datos", "contenedores": []}
    assert por_tipo["esquema"]["contenedores"] == ["catalogo"]
    assert por_tipo["tabla_delta"]["contenedores"] == ["catalogo", "esquema"]
    assert por_tipo["volumen"]["contenedores"] == ["catalogo", "esquema"]
    assert por_tipo["sql_warehouse"] == {"tipo": "sql_warehouse", "plano": "control", "contenedores": []}


def TestPrivilegiosDelTipoSegunLaMatriz():
    """Los privilegios de un tipo son exactamente los de la matriz."""
    cliente, rutas, encabezados = _Montar()
    consultora = ConsultoraMatrizPrivilegios()

    for tipo in (TipoObjeto.CATALOGO, TipoObjeto.SQL_WAREHOUSE, TipoObjeto.VOLUMEN):
        datos = cliente.get(
            _Ruta(rutas, "ruta_privilegios"), params={"tipo_objeto": tipo.value}, headers=encabezados
        ).json()
        assert datos == {
            "tipo_objeto": tipo.value,
            "privilegios": list(consultora.ListarOpcionesParaUi(tipo)),
        }


def TestPrivilegiosSinMezclarTipos():
    """Los privilegios de catálogo no incluyen los del plano de control."""
    cliente, rutas, encabezados = _Montar()

    privilegios = cliente.get(
        _Ruta(rutas, "ruta_privilegios"), params={"tipo_objeto": "catalogo"}, headers=encabezados
    ).json()["privilegios"]

    assert "CAN_USE" not in privilegios
    assert "SELECT" in privilegios


def TestPrivilegiosDeTipoInexistente():
    """Un tipo fuera de la enumeración se rechaza con la estructura uniforme."""
    cliente, rutas, encabezados = _Montar()

    respuesta = cliente.get(
        _Ruta(rutas, "ruta_privilegios"), params={"tipo_objeto": "tabla"}, headers=encabezados
    )

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "entrada_no_valida"


def TestCatalogosExigenIdentidad():
    """Estas operaciones exigen identidad como el resto."""
    cliente, rutas, _ = _Montar()

    assert cliente.get(_Ruta(rutas, "ruta_tipos_objeto")).status_code == 401
    assert cliente.get(_Ruta(rutas, "ruta_privilegios"), params={"tipo_objeto": "catalogo"}).status_code == 401
