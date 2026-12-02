"""Lotes 1 a N y N a 1 por el API de la App en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4/H.5 (ejecución); migrada al
API por `fronted-mejorado-base` (tarea 11.4) con los mismos criterios que su
gemelo de Free: totales, resultado parcial real con un principal inexistente,
rechazo al confirmar de un objeto que no existe y revocación de los grants.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE
PRINCIPAL_INEXISTENTE = "no-existe-uso-real@example.invalid"


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


@pytest.fixture(scope="module")
def objetos_uc():
    """Objetos efímeros de Unity Catalog; se eliminan siempre."""
    with soporte.ObjetosUcTemporales(ENTORNO) as objetos:
        yield objetos


def _Confirmada(api, seleccion):
    previa = api.Previsualizar(seleccion)
    assert previa["id_previsualizacion"], previa
    return api.Confirmar(previa["id_previsualizacion"], seleccion)


def TestUnoANSobreDosTablas(objetos_uc):
    sesion, nombres = objetos_uc
    tablas = [nombres["tabla"], nombres["otra_tabla"]]
    api = soporte.ApiDesplegada(ENTORNO)
    try:
        respuesta = _Confirmada(api, soporte.Seleccion("tabla_delta", tablas, ["SELECT"], [ENTORNO.grupo]))

        assert respuesta.status_code == 200, respuesta.text
        assert soporte.Estados(respuesta.json()["filas"]) == ["otorgado"] * 2
        totales = respuesta.json()["totales"]
        assert totales["total_items"] == 2 and totales["totales_por_estado"]["otorgado"] == 2
        for tabla in tablas:
            assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
    finally:
        for tabla in tablas:
            soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    for tabla in tablas:
        assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


def TestUnaTablaInexistenteSeRechazaAlConfirmarSinOtorgarNada(objetos_uc):
    sesion, nombres = objetos_uc
    viva = nombres["tabla"]
    inexistente = f"{nombres['catalogo']}.{nombres['esquema']}.no_existe"
    api = soporte.ApiDesplegada(ENTORNO)

    respuesta = _Confirmada(api, soporte.Seleccion("tabla_delta", [viva, inexistente], ["SELECT"], [ENTORNO.grupo]))

    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["codigo"] == "objeto_no_disponible"
    assert inexistente in respuesta.json()["mensaje"] and viva not in respuesta.json()["mensaje"]
    assert not soporte.TieneSelect(sesion, viva, ENTORNO.grupo)


def TestNAUnoSobreUnaTabla(objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    # Segundo principal aprobado: el service principal de pruebas de Azure.
    servicio = fixtures_computo.APP_ID_SP_AZURE
    seleccion = {
        "principales": [
            {"tipo": "grupo", "identificador": ENTORNO.grupo},
            {"tipo": "service_principal", "identificador": servicio},
        ],
        "objetos": [{"tipo": "tabla_delta", "identificador": tabla}],
        "privilegios": ["SELECT"],
    }
    api = soporte.ApiDesplegada(ENTORNO)
    try:
        respuesta = _Confirmada(api, seleccion)

        assert respuesta.status_code == 200, respuesta.text
        assert soporte.Estados(respuesta.json()["filas"]) == ["otorgado"] * 2
        assert respuesta.json()["totales"]["totales_por_estado"]["otorgado"] == 2
    finally:
        for principal in (ENTORNO.grupo, servicio):
            soporte.RevocarSelect(sesion, tabla, principal)
    for principal in (ENTORNO.grupo, servicio):
        assert not soporte.TieneSelect(sesion, tabla, principal)


def TestNAUnoParcialConUnPrincipalInexistente(objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    seleccion = {
        "principales": [
            {"tipo": "grupo", "identificador": ENTORNO.grupo},
            {"tipo": "usuario", "identificador": PRINCIPAL_INEXISTENTE},
        ],
        "objetos": [{"tipo": "tabla_delta", "identificador": tabla}],
        "privilegios": ["SELECT"],
    }
    api = soporte.ApiDesplegada(ENTORNO)
    try:
        respuesta = _Confirmada(api, seleccion)

        assert respuesta.status_code == 200, respuesta.text
        filas = respuesta.json()["filas"]
        assert soporte.Estados(filas) == ["otorgado", "fallido"], filas
        assert PRINCIPAL_INEXISTENTE in filas[1]["motivo"]
        assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
    finally:
        soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
