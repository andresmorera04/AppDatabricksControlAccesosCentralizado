"""Pruebas del bundle de despliegue con el frontend compilado (tarea 9.3).

Change `fronted-mejorado-base`, design.md D10; estrategia de build vía A,
aprobada por el humano el 2026-12-01 (tarea 2.8): el frontend se compila en la
Mac y `frontend/dist` viaja con `databricks bundle sync`.

- `frontend/dist` está ignorado por git y el bundle respeta `.gitignore`, así
  que se incluye de forma explícita;
- las fuentes del frontend, sus dependencias y su configuración de Node no
  viajan: si llegara el `package.json`, la plataforma compilaría por su cuenta
  (lo mostró el spike), en contra de la vía elegida;
- el spike y los artefactos de pruebas no se despliegan; la entrada, la configuración y el paquete de producción sí.
"""

from pathlib import Path

import yaml

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_BUNDLE = RAIZ_PROYECTO / "databricks.yml"

INCLUSION_FRONTEND_COMPILADO = "frontend/dist/**"
EXCLUSIONES_OBLIGATORIAS = (
    "frontend/src/**",
    "frontend/e2e/**",
    "frontend/node_modules/**",
    "frontend/package.json",
    "frontend/package-lock.json",
    "spikes/**",
    "tests/**",
)
NO_EXCLUIDOS = ("app.py", "app.yaml", "requirements.txt", "config/**", "control_accesos/**", "frontend/dist/**")


def _Sincronizacion():
    datos = yaml.safe_load(RUTA_BUNDLE.read_text(encoding="utf-8"))
    return datos.get("sync") or {}


def TestIncluyeElFrontendCompilado():
    """`frontend/dist` se incluye aunque git lo ignore."""
    assert INCLUSION_FRONTEND_COMPILADO in (_Sincronizacion().get("include") or [])


def TestExcluyeFuentesYConfiguracionDeNode():
    """Las fuentes del frontend y la configuración de Node no viajan al workspace."""
    exclusiones = set(_Sincronizacion().get("exclude") or [])

    faltantes = [patron for patron in EXCLUSIONES_OBLIGATORIAS if patron not in exclusiones]

    assert faltantes == []


def TestNoExcluyeLoQueLaAppNecesita():
    """La entrada, el manifiesto, la configuración y el paquete sí viajan."""
    exclusiones = set(_Sincronizacion().get("exclude") or [])

    assert not exclusiones.intersection(NO_EXCLUIDOS)


def TestExcluyeTodaLaConfiguracionDeNodeDelFrontend():
    """Ningún archivo de configuración de Node o de pruebas del frontend viaja."""
    exclusiones = set(_Sincronizacion().get("exclude") or [])
    configuracion_frontend = [
        ruta.name
        for ruta in (RAIZ_PROYECTO / "frontend").glob("*")
        if ruta.is_file()
    ]

    def Excluido(nombre):
        return f"frontend/{nombre}" in exclusiones or any(
            patron.startswith("frontend/*") and nombre.endswith(patron.split("*")[-1]) for patron in exclusiones
        )

    assert [nombre for nombre in configuracion_frontend if not Excluido(nombre)] == []


def TestLaAppTieneUnaSolaEntrada():
    """Tras retirar la interfaz anterior (tarea 10.4) solo queda `app.py` como entrada."""
    entradas = sorted(ruta.name for ruta in RAIZ_PROYECTO.glob("app*.py"))

    assert entradas == ["app.py"]
    assert not [p for p in (_Sincronizacion().get("exclude") or []) if p.startswith("app_")]
