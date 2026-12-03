"""Lote N a M real sobre tablas y vistas contra `andresFree` (change `fronted-mejorado-seleccion`, tarea 8.2).

Por el API construido en local sobre la composición de producción, con la
credencial del perfil CLI como llamante (`ApiLocal`): dos principals reales de
tipos distintos (el grupo y el usuario aprobados por el humano) reciben `SELECT`
sobre una tabla delta, una vista SQL y, si Free Edition la crea, una vista
materializada del grupo «Tablas / Vistas». Cada ítem se previsualiza y se
ejecuta con el tipo real de su objeto; después se verifica cada grant en Unity
Catalog, se revoca todo lo otorgado y se destruye lo creado.

Residuos: el catálogo efímero se elimina en `finally` (arrastra objetos y
grants) y la prueba comprueba que no quedan grants antes de eliminarlo ni el
catálogo después.
"""

import shutil

import pytest

import soporte_ui_integral as soporte
from test_grants_batch_andresfree import USUARIO_AUTORIZADO_NA1

pytestmark = pytest.mark.free

ENTORNO = soporte.ENTORNO_FREE
PRIVILEGIO = "SELECT"


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


def TestLoteNAMSobreTablasYVistasConPrincipalsMixtos(monkeypatch):
    """N principals × M objetos de variantes distintas: un ítem otorgado por combinación."""
    api = soporte.ApiLocal(monkeypatch, ENTORNO)
    principales = [{"tipo": "grupo", "identificador": ENTORNO.grupo}, {"tipo": "usuario", "identificador": USUARIO_AUTORIZADO_NA1}]
    with soporte.TablasVistasTemporales(ENTORNO) as (sesion, nombres):
        objetos = [{"tipo": "tabla_delta", "identificador": nombres["tabla"]}, {"tipo": "vista_sql", "identificador": nombres["vista"]}]
        if nombres["vista_materializada"]:
            objetos.append({"tipo": "vista_materializada", "identificador": nombres["vista_materializada"]})
        seleccion = {"principales": principales, "objetos": objetos, "privilegios": [PRIVILEGIO]}
        combinaciones = len(principales) * len(objetos)
        try:
            previa = api.Previsualizar(seleccion)
            assert soporte.Estados(previa["filas"]) == ["ejecutable"] * combinaciones, previa["filas"]
            assert {(f["objeto_identificador"], f["objeto_tipo"]) for f in previa["filas"]} == {
                (o["identificador"], o["tipo"]) for o in objetos
            }

            respuesta = api.Confirmar(previa["id_previsualizacion"], seleccion)

            assert respuesta.status_code == 200, respuesta.text
            cuerpo = respuesta.json()
            assert soporte.Estados(cuerpo["filas"]) == ["otorgado"] * combinaciones, cuerpo["filas"]
            assert cuerpo["totales"]["total_items"] == combinaciones, cuerpo["totales"]
            for objeto in objetos:
                for principal in principales:
                    assert soporte.TieneSelect(sesion, objeto["identificador"], principal["identificador"]), (objeto, principal)
        finally:
            for objeto in objetos:
                for principal in principales:
                    soporte.RevocarSelect(sesion, objeto["identificador"], principal["identificador"])
        for objeto in objetos:
            for principal in principales:
                assert not soporte.TieneSelect(sesion, objeto["identificador"], principal["identificador"]), (objeto, principal)
    assert not soporte.CatalogoExiste(sesion, nombres["catalogo"]), f"Quedó el catálogo de pruebas {nombres['catalogo']}."
    if not nombres["vista_materializada"]:
        pytest.skip(f"Lote sin vista materializada en Free Edition: {nombres['motivo_sin_mv']}")
