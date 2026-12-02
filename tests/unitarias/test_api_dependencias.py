"""Prueba unitaria de las dependencias del runtime FastAPI de la App.

Change `fronted-mejorado-base`, design.md D10 y D12 (tarea 1.2).

El frontend de la App pasa de Streamlit a una SPA servida por FastAPI. Esta
prueba fija el contrato de dependencias que lo hace posible:

- ``requirements.txt`` (runtime del contenedor) declara ``fastapi``,
  ``pydantic``, ``uvicorn`` y ``databricks-sdk`` con pin exacto y con las
  versiones acordadas con el humano en la tarea 1.1.
- El runtime sigue sin declarar dependencias de la suite local (``pytest``,
  ``pyspark``, ``delta-spark``) ni ``databricks-connect``: la App no ejecuta
  Spark (hallazgo H4 de C9).
- ``requirements-dev.txt`` declara ``httpx``, que exige el cliente de pruebas
  de FastAPI, y todo paquete presente en ambos archivos lleva exactamente el
  mismo pin: lo que se prueba localmente es lo que se despliega.

El framework de la interfaz anterior se retiró en la tarea 10.4; su ausencia
en ambos archivos la verifica ``test_ui_dependencias.py``.

El parsing es propio y mínimo, igual que en ``test_ui_dependencias.py``.
"""

from pathlib import Path

# Raíz del proyecto calculada desde este archivo (tests/unitarias/ -> raíz),
# para no escribir rutas a mano.
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]

# Artefactos de dependencias del proyecto.
RUTA_ARCHIVO_RUNTIME = RAIZ_PROYECTO / "requirements.txt"
RUTA_ARCHIVO_DESARROLLO = RAIZ_PROYECTO / "requirements-dev.txt"

# Versiones exactas fijadas con el humano en la tarea 1.1 (design.md D12).
# Son el contrato que el contenedor despliega.
PINES_RUNTIME_ESPERADOS = {
    "fastapi": "0.165.0",
    "pydantic": "2.14.4",
    "uvicorn": "0.55.0",
    "databricks-sdk": "0.170.0",
}

# Dependencias exclusivas de desarrollo exigidas por este change (design.md
# D12): el cliente de pruebas de FastAPI necesita httpx.
PINES_DESARROLLO_ESPERADOS = {
    "httpx": "0.29.0",
}

# Paquetes que nunca deben llegar al contenedor de la App (design.md D10).
PAQUETES_PROHIBIDOS_RUNTIME = (
    "pytest",
    "pyspark",
    "delta-spark",
    "databricks-connect",
    "httpx",
)

# Separador del pin exacto exigido para la reproducibilidad.
SEPARADOR_PIN_EXACTO = "=="


def _NormalizarNombrePaquete(nombre):
    """Normaliza un nombre de distribución según PEP 503.

    Args:
        nombre (str): nombre tal como aparece en el archivo de requisitos.

    Returns:
        str: nombre en minúsculas y con guiones en lugar de guiones bajos.
    """
    return nombre.strip().lower().replace("_", "-")


def _ParsearArchivoRequisitos(ruta):
    """Parsea un archivo de requisitos a un dict nombre normalizado -> pin.

    Ignora comentarios, líneas vacías y opciones de pip. Un paquete sin pin
    exacto se registra con ``None``.

    Args:
        ruta (Path): archivo de requisitos a leer.

    Returns:
        dict[str, str | None]: paquetes declarados y su pin exacto.
    """
    assert ruta.is_file(), f"No existe el archivo de dependencias {ruta.name}."

    paquetes = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", maxsplit=1)[0].strip()
        if not linea or linea.startswith("-"):
            continue
        if SEPARADOR_PIN_EXACTO in linea:
            nombre, pin = linea.split(SEPARADOR_PIN_EXACTO, maxsplit=1)
            paquetes[_NormalizarNombrePaquete(nombre)] = pin.strip()
        else:
            paquetes[_NormalizarNombrePaquete(linea)] = None
    return paquetes


def TestRuntimeDeclaraElServidorWebConPinExacto():
    """El runtime declara FastAPI, Pydantic, Uvicorn y el SDK con su versión."""
    paquetes = _ParsearArchivoRequisitos(RUTA_ARCHIVO_RUNTIME)

    for nombre, pin_esperado in PINES_RUNTIME_ESPERADOS.items():
        assert nombre in paquetes, (
            f"requirements.txt debe declarar {nombre} (design.md D10)."
        )
        assert paquetes[nombre] == pin_esperado, (
            f"requirements.txt debe fijar {nombre}=={pin_esperado} "
            f"(tarea 1.1); encontrado: {paquetes[nombre]!r}."
        )


def TestRuntimeNoDeclaraDependenciasDeLaSuite():
    """El contenedor no recibe pruebas, Spark local, Connect ni httpx."""
    paquetes = _ParsearArchivoRequisitos(RUTA_ARCHIVO_RUNTIME)

    presentes = [nombre for nombre in PAQUETES_PROHIBIDOS_RUNTIME if nombre in paquetes]
    assert not presentes, (
        f"requirements.txt no debe declarar {presentes}: son dependencias de "
        f"la suite local o incompatibles con el runtime (design.md D10)."
    )


def TestDesarrolloDeclaraElClienteDePruebasDelApi():
    """El entorno de desarrollo declara httpx con su versión exacta."""
    paquetes = _ParsearArchivoRequisitos(RUTA_ARCHIVO_DESARROLLO)

    for nombre, pin_esperado in PINES_DESARROLLO_ESPERADOS.items():
        assert paquetes.get(nombre) == pin_esperado, (
            f"requirements-dev.txt debe fijar {nombre}=={pin_esperado} "
            f"(design.md D12); encontrado: {paquetes.get(nombre)!r}."
        )


def TestPinesCompartidosCoinciden():
    """Todo paquete de ambos archivos lleva exactamente el mismo pin."""
    runtime = _ParsearArchivoRequisitos(RUTA_ARCHIVO_RUNTIME)
    desarrollo = _ParsearArchivoRequisitos(RUTA_ARCHIVO_DESARROLLO)

    # Los paquetes del servidor web también deben estar en desarrollo: las
    # pruebas del API los importan.
    for nombre in PINES_RUNTIME_ESPERADOS:
        assert nombre in desarrollo, (
            f"requirements-dev.txt debe declarar {nombre} con el mismo pin que "
            f"el runtime: las pruebas importan el código de la App."
        )

    discrepancias = {
        nombre: (runtime[nombre], desarrollo[nombre])
        for nombre in runtime.keys() & desarrollo.keys()
        if runtime[nombre] != desarrollo[nombre]
    }
    assert not discrepancias, (
        f"Los pines compartidos deben coincidir (runtime, desarrollo): "
        f"{discrepancias}."
    )
