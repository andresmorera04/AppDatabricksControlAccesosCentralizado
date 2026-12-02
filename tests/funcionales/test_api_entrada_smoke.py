"""Prueba de humo de la entrada FastAPI de la App (tarea 9.2).

Change `fronted-mejorado-base`. Destinos de los casos migrados de
`test_ui_entrada_smoke.py` (ver la trazabilidad de la tarea 6.7):

- importar `app` no arranca ningún servidor;
- ni la entrada ni el paquete importan Streamlit;
- la composición del API no arrastra `pyspark` (el contenedor de la App no lo
  instala, hallazgo H4 de C9);
- la App sirve el frontend compilado en la raíz sin romper los errores
  uniformes del API.
"""

import subprocess
import sys

from fastapi.testclient import TestClient


def TestImportarLaEntradaNoArrancaElServidor(monkeypatch):
    """`import app` define `Ejecutar` sin llamar a uvicorn."""
    import uvicorn

    llamadas = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **o: llamadas.append(o))

    import app

    assert callable(app.Ejecutar)
    assert llamadas == []


def TestLaEntradaNoImportaStreamlit():
    """La entrada y la composición del API no importan Streamlit."""
    codigo = (
        "import sys, importlib.abc\n"
        "class Bloqueo(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, nombre, ruta, objetivo=None):\n"
        "        if nombre.split('.')[0] == 'streamlit': raise ImportError('streamlit bloqueado')\n"
        "sys.meta_path.insert(0, Bloqueo())\n"
        "import app\n"
        "from control_accesos.api.aplicacion import CrearAplicacionDesdeConfiguracion\n"
        "CrearAplicacionDesdeConfiguracion()\n"
    )
    resultado = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True)

    assert resultado.returncode == 0, resultado.stderr


def TestLaComposicionDelApiNoImportaPyspark():
    """Ningún módulo alcanzable desde la App importa `pyspark`."""
    codigo = (
        "import sys, importlib.abc\n"
        "class Bloqueo(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, nombre, ruta, objetivo=None):\n"
        "        if nombre.split('.')[0] == 'pyspark': raise ImportError('pyspark bloqueado')\n"
        "sys.meta_path.insert(0, Bloqueo())\n"
        "import app\n"
        "import control_accesos.api.composicion\n"
        "import control_accesos.ui.composicion\n"
        "from control_accesos.api.aplicacion import CrearAplicacionDesdeConfiguracion\n"
        "CrearAplicacionDesdeConfiguracion()\n"
    )
    resultado = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True)

    assert resultado.returncode == 0, resultado.stderr


def TestSirveElFrontendCompiladoEnLaRaiz(tmp_path):
    """La raíz entrega el frontend compilado y el API conserva sus errores uniformes."""
    from control_accesos.api import CrearAplicacion
    from control_accesos.configuracion import ConfiguracionApp

    (tmp_path / "index.html").write_text("<!doctype html><title>SecurityManager</title>", encoding="utf-8")
    cliente = TestClient(CrearAplicacion(ConfiguracionApp.Cargar(), directorio_estaticos=tmp_path))

    pagina = cliente.get("/")
    inexistente = cliente.get("/api/no-existe")
    salud = cliente.get("/api/salud")

    assert pagina.status_code == 200 and "SecurityManager" in pagina.text
    assert inexistente.status_code == 404
    assert inexistente.json()["codigo"] == "operacion_inexistente"
    assert salud.json() == {"estado": "operativo"}


def TestSinFrontendCompiladoSoloSirveElApi(tmp_path):
    """Si el directorio de estáticos no existe, la App arranca solo con el API."""
    from control_accesos.api import CrearAplicacion
    from control_accesos.configuracion import ConfiguracionApp

    cliente = TestClient(CrearAplicacion(ConfiguracionApp.Cargar(), directorio_estaticos=tmp_path / "no-existe"))

    assert cliente.get("/api/salud").status_code == 200
    assert cliente.get("/").status_code == 404
