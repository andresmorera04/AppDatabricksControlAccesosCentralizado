"""Ejecución 1 a 1 por el API de la App en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4/H.5 (ejecución); migrada al
API por `fronted-mejorado-base` (tarea 11.4), con los mismos casos que su gemelo
de Free: un GRANT real verificado, con su evento por ítem en la bitácora, y
revocado; y un objeto inexistente que el API rechaza al confirmar sin efectos.
"""

import shutil

import pytest

import soporte_ui_integral as soporte

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE
PRIVILEGIO_VALIDO = "SELECT"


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


def TestEjecucion1A1OtorgaVerificaYRevoca(monkeypatch, objetos_uc):
    """Cascada, previsualización, confirmación, verificación con SHOW GRANTS y revocación."""
    soporte.CasoDatosEnCascada(monkeypatch, ENTORNO, objetos_uc)


def TestEventoPorItemEnLaBitacora(objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    api = soporte.ApiDesplegada(ENTORNO)
    seleccion = soporte.Seleccion("tabla_delta", [tabla], [PRIVILEGIO_VALIDO], [ENTORNO.grupo])
    try:
        previa = api.Previsualizar(seleccion)
        respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

        assert respuesta.status_code == 200, respuesta.text
        assert soporte.Estados(respuesta.json()["filas"]) == ["otorgado"]
        eventos = api.Eventos()
        assert any(
            e["detalle"].startswith(f"{ENTORNO.grupo} - {PRIVILEGIO_VALIDO} - {tabla} - otorgado") for e in eventos
        ), [e["detalle"] for e in eventos]
    finally:
        soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


def TestObjetoInexistenteSeRechazaAlConfirmarSinEfectos(objetos_uc):
    _, nombres = objetos_uc
    inexistente = f"{nombres['catalogo']}.{nombres['esquema']}.no_existe"
    api = soporte.ApiDesplegada(ENTORNO)
    seleccion = soporte.Seleccion("tabla_delta", [inexistente], ["SELECT"], [ENTORNO.grupo])
    previa = api.Previsualizar(seleccion)
    assert previa["id_previsualizacion"], previa

    respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["codigo"] == "objeto_no_disponible"
    assert inexistente in respuesta.json()["mensaje"]
    assert api.Eventos() == []
