"""Lotes 1 a N y N a 1 desde la App corregida en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4/H.5 (ejecución). Totales,
resultados parciales y restauración de grants.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal

pytestmark = pytest.mark.azure_approval

ENTORNO = soporte.ENTORNO_AZURE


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


def _Ejecutar(monkeypatch, principales, identificadores):
    soporte.Componer(monkeypatch, ENTORNO)
    vertical = soporte.composicion.CrearVerticalUi(
        soporte.ConfiguracionApp.Cargar()
    )
    controlador = vertical.controlador
    controlador.SeleccionarObjetos(
        [ObjetoSecurable(i, TipoObjeto.TABLA_DELTA) for i in identificadores]
    )
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales(principales)
    controlador.Previsualizar(vertical.identidad)
    filas = controlador.ConfirmarYEejecutar(vertical.identidad)
    return filas, controlador.TotalesDelUltimoReporte()


def _Grupo():
    return Principal(ENTORNO.grupo, TipoPrincipal.GRUPO)


def TestUnoANConResultadoParcial(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    inexistente = f"{nombres['catalogo']}.{nombres['esquema']}.no_existe"
    tablas = [nombres["tabla"], nombres["otra_tabla"]]
    try:
        filas, totales = _Ejecutar(
            monkeypatch, [_Grupo()], tablas + [inexistente]
        )

        assert [f.estado for f in filas] == ["otorgado", "otorgado", "fallido"]
        assert totales["total_items"] == 3
        assert totales["totales_por_estado"]["otorgado"] == 2
        for tabla in tablas:
            assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
    finally:
        for tabla in tablas:
            soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)


def TestNAUnoSobreUnaTabla(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    # Segundo principal aprobado: el service principal de pruebas de Azure.
    servicio = Principal(
        fixtures_computo.APP_ID_SP_AZURE, TipoPrincipal.SERVICE_PRINCIPAL
    )
    principales = [_Grupo(), servicio]
    try:
        filas, totales = _Ejecutar(monkeypatch, principales, [tabla])

        assert [f.estado for f in filas] == ["otorgado"] * 2
        assert totales["totales_por_estado"]["otorgado"] == 2
    finally:
        for principal in principales:
            soporte.RevocarSelect(sesion, tabla, principal.identificador)
    for principal in principales:
        assert not soporte.TieneSelect(sesion, tabla, principal.identificador)
