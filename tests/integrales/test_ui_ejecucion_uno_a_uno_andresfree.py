"""Integral `free` de ejecución 1 a 1 con restauración (C9 7.3).

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`; migrada por
`ui-uso-real` (tarea H.2) y por `fronted-mejorado-base` (tarea 10.2) al API de
la App desplegada.

Verifica contra `andresFree`:

- un GRANT real 1 a 1, previsualizado y confirmado en dos peticiones, se
  reporta `otorgado`, es verificable con `SHOW GRANTS` y la bitácora real
  registra el evento del ítem (principal, privilegio, objeto y estado, tarea
  10.9) y que usó la credencial del llamante;
- un privilegio incompatible con la matriz se rechaza con un error de entrada
  y no llega a la ejecución;
- los objetos son efímeros y el grant se revoca en `finally`.

Sin CLI o sin la App en ejecución, el módulo se SALTA con motivo.
"""

import shutil

import pytest

import soporte_ui_integral as soporte

pytestmark = pytest.mark.free

ENTORNO = soporte.ENTORNO_FREE
PRIVILEGIO_VALIDO = "SELECT"
PRIVILEGIO_INVALIDO = "CAN_USE"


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


def TestEjecucion1A1OtorgaVerificaYRevoca(objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    api = soporte.ApiDesplegada(ENTORNO)
    seleccion = soporte.Seleccion("tabla_delta", [tabla], [PRIVILEGIO_VALIDO], [ENTORNO.grupo])
    try:
        previa = api.Previsualizar(seleccion)

        respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

        assert respuesta.status_code == 200, respuesta.text
        (fila,) = respuesta.json()["filas"]
        assert fila["estado"] == "otorgado", fila["detalle"]
        assert respuesta.json()["totales"] is None, "Un ítem es 1 a 1: sin totales de lote."
        assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
        eventos = api.Eventos()
        assert any("ejecución: credencial del llamante" in e["detalle"] for e in eventos)
        # Tarea 10.9 (delta `audit-logging`): el 1 a 1 registra también el evento del ítem.
        assert any(
            e["detalle"].startswith(f"{ENTORNO.grupo} - {PRIVILEGIO_VALIDO} - {tabla} - otorgado") for e in eventos
        ), [e["detalle"] for e in eventos]
    finally:
        soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


def TestItemIncompatibleConLaMatrizSeBloqueaSinGrant(objetos_uc):
    sesion, nombres = objetos_uc
    consulta = f"SHOW GRANTS ON TABLE {nombres['tabla']}"
    antes = sesion.sql(consulta)
    api = soporte.ApiDesplegada(ENTORNO)

    respuesta = api.PrevisualizarRespuesta(
        soporte.Seleccion("tabla_delta", [nombres["tabla"]], [PRIVILEGIO_INVALIDO], [ENTORNO.grupo])
    )

    assert respuesta.status_code == 422, respuesta.text
    assert respuesta.json()["codigo"] == "solicitud_no_valida"
    assert PRIVILEGIO_INVALIDO in respuesta.json()["mensaje"]
    assert api.Eventos() == []
    assert sesion.sql(consulta) == antes
