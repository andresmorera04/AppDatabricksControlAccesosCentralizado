"""Paridad de las integrales `free` con sus gemelos de Azure (change `fronted-mejorado-base`, tarea 10.6).

Regla del proyecto (aprobada el 2026-11-30): primero se prueba en
`andresFree` y después las **mismas** pruebas en `andresAzureDev`. Cada módulo
integral `free` declarado aquí debe tener su gemelo `*_andresazuredev.py`
marcado con `azure_approval`. Los changes siguientes amplían la lista.

El gemelo del spike de arquitectura se creó en la tarea 11.2; hasta entonces
su caso fue `xfail` estricto, retirado al aparecer el gemelo.
"""

import ast
from pathlib import Path

import pytest

INTEGRALES = Path(__file__).resolve().parents[1] / "integrales"
SUFIJO_FREE = "_andresfree.py"
SUFIJO_AZURE = "_andresazuredev.py"

MODULOS_FREE_DEL_CHANGE = (
    "test_ui_despliegue_andresfree.py",
    "test_ui_descubrimiento_previsualizacion_andresfree.py",
    "test_ui_ejecucion_uno_a_uno_andresfree.py",
    "test_ui_ejecucion_lotes_andresfree.py",
    "test_ui_uso_real_andresfree.py",
    "test_api_spike_arquitectura_andresfree.py",
    # Change `fronted-mejorado-seleccion` (tarea 8.5): sus gemelos de Azure se
    # crean en la tarea 9.2; hasta entonces su caso queda en rojo a propósito
    # (decisión del humano del 2026-12-03).
    "test_ui_resolucion_nombres_andresfree.py",
    "test_ui_lote_n_a_m_andresfree.py",
    # Change `fronted-mejorado-revocar` (tarea 9.6): sus gemelos de Azure se
    # crean en la tarea 10.4; hasta entonces su caso queda en rojo a propósito.
    "test_revocar_spike_fuentes_andresfree.py",
    "test_revocar_inventario_andresfree.py",
    "test_revocar_ejecucion_andresfree.py",
)


def _Gemelo(modulo_free):
    return INTEGRALES / modulo_free.replace(SUFIJO_FREE, SUFIJO_AZURE)


def _MarcasDelModulo(ruta):
    """Nombres de las marcas asignadas a `pytestmark` en el módulo."""
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    marcas = set()
    for nodo in arbol.body:
        if isinstance(nodo, ast.Assign) and any(
            isinstance(destino, ast.Name) and destino.id == "pytestmark" for destino in nodo.targets
        ):
            for parte in ast.walk(nodo.value):
                if isinstance(parte, ast.Attribute) and isinstance(parte.value, ast.Attribute):
                    if parte.value.attr == "mark":
                        marcas.add(parte.attr)
    return marcas


@pytest.mark.parametrize("modulo_free", MODULOS_FREE_DEL_CHANGE)
def TestModuloFreeTieneGemeloDeAzure(modulo_free):
    """Cada módulo `free` del change tiene su gemelo de Azure con `azure_approval`."""
    free = INTEGRALES / modulo_free
    assert free.exists(), f"El módulo declarado {modulo_free} no existe."
    assert "free" in _MarcasDelModulo(free), f"{modulo_free} no está marcado con `free`."

    gemelo = _Gemelo(modulo_free)

    assert gemelo.exists(), f"Falta el gemelo de Azure {gemelo.name}."
    assert "azure_approval" in _MarcasDelModulo(gemelo), f"{gemelo.name} no está marcado con `azure_approval`."


def TestLaListaCubreLosModulosFreeDeLaUi():
    """Ningún módulo integral `free` de la UI queda fuera de la lista declarada."""
    declarados = set(MODULOS_FREE_DEL_CHANGE)
    # Los spikes de C9 y de ui-uso-real son históricos y no tienen gemelo (cerrados en sus changes).
    historicos = {"test_ui_spike_obo_andresfree.py", "test_ui_spike_uso_real_andresfree.py"}

    presentes = {ruta.name for ruta in INTEGRALES.glob(f"test_ui_*{SUFIJO_FREE}")} - historicos

    assert presentes <= declarados, presentes - declarados
