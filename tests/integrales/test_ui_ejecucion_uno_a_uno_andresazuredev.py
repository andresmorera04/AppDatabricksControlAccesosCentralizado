"""Ejecución 1 a 1 desde la App corregida en `andresAzureDev`.

Change `ui-uso-real`, tareas 6.3 (escritura) y H.4/H.5 (ejecución). Un GRANT
real verificado y revocado, y un objeto inexistente que falla sin efectos.
"""

import shutil

import pytest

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


def TestEjecucion1A1OtorgaVerificaYRevoca(monkeypatch, objetos_uc):
    soporte.CasoDatosEnCascada(monkeypatch, ENTORNO, objetos_uc)


def TestObjetoInexistenteFallaSinEfectos(monkeypatch, objetos_uc):
    _, nombres = objetos_uc
    soporte.Componer(monkeypatch, ENTORNO)
    vertical = soporte.composicion.CrearVerticalUi(
        soporte.ConfiguracionApp.Cargar()
    )
    controlador = vertical.controlador
    inexistente = f"{nombres['catalogo']}.{nombres['esquema']}.no_existe"
    controlador.SeleccionarObjetos(
        [ObjetoSecurable(inexistente, TipoObjeto.TABLA_DELTA)]
    )
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales(
        [Principal(ENTORNO.grupo, TipoPrincipal.GRUPO)]
    )
    controlador.Previsualizar(vertical.identidad)

    (fila,) = controlador.ConfirmarYEejecutar(vertical.identidad)

    assert fila.estado == "fallido", fila.detalle
    assert inexistente in fila.motivo
