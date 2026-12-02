"""Lotes 1 a N y N a 1 de la App contra `andresFree`, por su API.

Change `ui-uso-real`, tarea H.1 (hereda C9 7.4, parte `free`); migrada por
`fronted-mejorado-base` (tarea 10.2) al API de la App desplegada. Flujos reales
con totales y resultados parciales, en el plano de datos y en el de control.

Cambio respecto de la pantalla de Streamlit: al confirmar, el API comprueba que
cada objeto previsualizado (y sus contenedores) siga en los listados actuales.
Un objeto inexistente ya no produce un lote parcial: la confirmación se rechaza
con `409 objeto_no_disponible` y no se otorga nada (spec `app-web-api`). El
resultado parcial real se conserva con un principal inexistente.

Residuos: cada prueba de datos usa su propio catálogo efímero (se elimina en
`finally`); las ACL de los serverless compute objects se restauran y se comparan
con su instantánea. Los beneficiarios son los aprobados por el humano.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte
from test_grants_batch_andresfree import USUARIO_AUTORIZADO_NA1

pytestmark = pytest.mark.free

ENTORNO = soporte.ENTORNO_FREE
RECURSO_SERVERLESS = "serverless-compute"
PRINCIPAL_INEXISTENTE = "no-existe-uso-real@example.invalid"


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


@pytest.fixture
def objetos_uc():
    """Objetos efímeros propios de cada prueba: algunas eliminan tablas."""
    with soporte.ObjetosUcTemporales(ENTORNO) as objetos:
        yield objetos


def _Totales(respuesta, otorgados, fallidos=0):
    """Comprueba los totales del lote que devuelve el API."""
    totales = respuesta.json()["totales"]
    assert totales["total_items"] == otorgados + fallidos, totales
    assert totales["totales_por_estado"] == {
        "otorgado": otorgados,
        "fallido": fallidos,
        "privilegios_insuficientes": 0,
    }, totales


def _Confirmada(api, seleccion):
    """Previsualiza y confirma; devuelve la respuesta de la confirmación."""
    previa = api.Previsualizar(seleccion)
    assert previa["id_previsualizacion"], previa
    return api.Confirmar(previa["id_previsualizacion"], seleccion)


def _ConflictoObjetoNoDisponible(respuesta, faltante, disponible=None):
    assert respuesta.status_code == 409, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "objeto_no_disponible"
    assert faltante in cuerpo["mensaje"]
    if disponible:
        assert disponible not in cuerpo["mensaje"], cuerpo["mensaje"]


# --------------------------------------------------------------------- #
# Plano de datos.
# --------------------------------------------------------------------- #


def TestUnoANSobreDosTablas(objetos_uc):
    sesion, nombres = objetos_uc
    tablas = [nombres["tabla"], nombres["otra_tabla"]]
    api = soporte.ApiDesplegada(ENTORNO)
    seleccion = soporte.Seleccion("tabla_delta", tablas, ["SELECT"], [ENTORNO.grupo])
    try:
        respuesta = _Confirmada(api, seleccion)

        assert respuesta.status_code == 200, respuesta.text
        filas = respuesta.json()["filas"]
        assert [f["objeto_identificador"] for f in filas] == tablas
        assert soporte.Estados(filas) == ["otorgado"] * 2
        _Totales(respuesta, otorgados=2)
        for tabla in tablas:
            assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
        # Un evento por ítem más el consolidado, todos con la credencial del llamante.
        eventos = api.Eventos()
        assert len(eventos) == 3, eventos
        assert all("ejecución: credencial del llamante" in e["detalle"] for e in eventos)
    finally:
        for tabla in tablas:
            soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    for tabla in tablas:
        assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


def TestUnObjetoQueDesapareceObligaAPrevisualizarDeNuevo(objetos_uc):
    """Una tabla elegida se elimina antes de confirmar: no se ejecuta nada."""
    sesion, nombres = objetos_uc
    viva, eliminada = nombres["tabla"], nombres["otra_tabla"]
    api = soporte.ApiDesplegada(ENTORNO)
    seleccion = soporte.Seleccion("tabla_delta", [viva, eliminada], ["SELECT"], [ENTORNO.grupo])
    previa = api.Previsualizar(seleccion)
    assert soporte.Estados(previa["filas"]) == ["ejecutable"] * 2
    sesion.sql(f"DROP TABLE {eliminada}")

    respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

    _ConflictoObjetoNoDisponible(respuesta, eliminada, viva)
    # La previsualización quedó consumida: confirmar de nuevo exige otra.
    repetida = api.Confirmar(previa["id_previsualizacion"], seleccion)
    assert repetida.status_code == 409 and repetida.json()["codigo"] == "previsualizacion_no_vigente"
    assert api.Eventos() == []
    assert not soporte.TieneSelect(sesion, viva, ENTORNO.grupo)


def TestUnaTablaInexistenteSeRechazaAlConfirmarSinOtorgarNada(objetos_uc):
    sesion, nombres = objetos_uc
    viva = nombres["tabla"]
    inexistente = f"{nombres['catalogo']}.{nombres['esquema']}.no_existe"
    api = soporte.ApiDesplegada(ENTORNO)

    respuesta = _Confirmada(
        api, soporte.Seleccion("tabla_delta", [viva, inexistente], ["SELECT"], [ENTORNO.grupo])
    )

    _ConflictoObjetoNoDisponible(respuesta, inexistente, viva)
    assert api.Eventos() == []
    assert not soporte.TieneSelect(sesion, viva, ENTORNO.grupo)


def TestNAUnoConDosUsuarios(objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    api = soporte.ApiDesplegada(ENTORNO)
    usuarios = [api.usuario, USUARIO_AUTORIZADO_NA1]
    assert api.usuario != USUARIO_AUTORIZADO_NA1, "N a 1 exige dos principals."
    nombres_usuarios = [o["identificador"] for o in api.Opciones("ruta_principales", tipo_principal="usuario")]
    assert set(usuarios) <= set(nombres_usuarios), "El API debe ofrecer ambos usuarios."
    seleccion = soporte.Seleccion("tabla_delta", [tabla], ["SELECT"], usuarios, tipo_principal="usuario")
    try:
        respuesta = _Confirmada(api, seleccion)

        assert respuesta.status_code == 200, respuesta.text
        filas = respuesta.json()["filas"]
        assert [f["principal_identificador"] for f in filas] == usuarios
        assert soporte.Estados(filas) == ["otorgado"] * 2
        _Totales(respuesta, otorgados=2)
        for usuario in usuarios:
            assert soporte.TieneSelect(sesion, tabla, usuario)
    finally:
        for usuario in usuarios:
            soporte.RevocarSelect(sesion, tabla, usuario)
    for usuario in usuarios:
        assert not soporte.TieneSelect(sesion, tabla, usuario)


def TestNAUnoParcialConUnPrincipalInexistente(objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    api = soporte.ApiDesplegada(ENTORNO)
    seleccion = {
        "principales": [
            {"tipo": "grupo", "identificador": ENTORNO.grupo},
            {"tipo": "usuario", "identificador": PRINCIPAL_INEXISTENTE},
        ],
        "objetos": [{"tipo": "tabla_delta", "identificador": tabla}],
        "privilegios": ["SELECT"],
    }
    try:
        respuesta = _Confirmada(api, seleccion)

        assert respuesta.status_code == 200, respuesta.text
        filas = respuesta.json()["filas"]
        assert soporte.Estados(filas) == ["otorgado", "fallido"], filas
        assert PRINCIPAL_INEXISTENTE in filas[1]["motivo"]
        _Totales(respuesta, otorgados=1, fallidos=1)
        assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
        assert api.Eventos()[-1]["resultado"] == "parcial"
    finally:
        soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


# --------------------------------------------------------------------- #
# Plano de control: restauración de ACL.
# --------------------------------------------------------------------- #


def _Serverless():
    """Ids de los dos serverless compute objects, descubiertos por API."""
    cliente = soporte.Cliente(ENTORNO)
    interactivo = fixtures_computo.DescubrirServerlessDefaultId(ENTORNO.perfil)
    automatizados = [
        politica.compute_policy_id
        for politica in cliente.serverless_compute_service.list_compute_policies()
        if politica.display_name == soporte.NOMBRES_SERVERLESS[1]
    ]
    return [interactivo, *automatizados]


def TestUnoANEnControlOtorgaYRestauraLasAcl():
    canal = fixtures_computo.CanalParaPerfil(ENTORNO.perfil)
    objetos = _Serverless()
    assert len(objetos) == 2, objetos

    def Instantaneas():
        return [soporte.InstantaneaAcl(canal, RECURSO_SERVERLESS, o) for o in objetos]

    antes = Instantaneas()
    assert all(ENTORNO.grupo not in [p for p, _ in acl] for acl in antes), (
        "El grupo de pruebas ya figura en una ACL: el caso no es representativo."
    )

    with fixtures_computo.ACLRestaurada(canal, RECURSO_SERVERLESS, objetos[0]):
        with fixtures_computo.ACLRestaurada(canal, RECURSO_SERVERLESS, objetos[1]):
            api = soporte.ApiDesplegada(ENTORNO)

            respuesta = _Confirmada(
                api, soporte.Seleccion("computo_serverless", objetos, ["CAN_USE"], [ENTORNO.grupo])
            )

            assert respuesta.status_code == 200, respuesta.text
            assert soporte.Estados(respuesta.json()["filas"]) == ["otorgado"] * 2, respuesta.text
            _Totales(respuesta, otorgados=2)
            assert Instantaneas() == [sorted(acl + [(ENTORNO.grupo, "CAN_USE")]) for acl in antes]
            assert all("ejecución: identidad de la App" in e["detalle"] for e in api.Eventos())

    assert Instantaneas() == antes, "Alguna ACL quedó distinta."


def TestUnObjetoDeControlInexistenteSeRechazaAlConfirmarSinTocarLaAcl():
    canal = fixtures_computo.CanalParaPerfil(ENTORNO.perfil)
    real = _Serverless()[0]
    inexistente = fixtures_computo.IDENTIFICADOR_INEXISTENTE
    antes = soporte.InstantaneaAcl(canal, RECURSO_SERVERLESS, real)

    with fixtures_computo.ACLRestaurada(canal, RECURSO_SERVERLESS, real):
        api = soporte.ApiDesplegada(ENTORNO)
        seleccion = soporte.Seleccion("computo_serverless", [real, inexistente], ["CAN_USE"], [ENTORNO.grupo])
        respuesta = _Confirmada(api, seleccion)

        _ConflictoObjetoNoDisponible(respuesta, inexistente, real)
        assert api.Eventos() == []
        assert soporte.InstantaneaAcl(canal, RECURSO_SERVERLESS, real) == antes

    assert soporte.InstantaneaAcl(canal, RECURSO_SERVERLESS, real) == antes
