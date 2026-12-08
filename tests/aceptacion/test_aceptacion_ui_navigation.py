"""Prueba de aceptación de `ui-navigation` (change `fronted-mejorado-base`, tarea 10.1).

Cada test está trazable 1:1 a un `Scenario` del delta
`openspec/changes/fronted-mejorado-base/specs/ui-navigation/spec.md` (el nombre
del escenario va en el docstring). Los escenarios son de presentación: se
aceptan cuando las pruebas del frontend que los cubren (Vitest en un DOM y
Playwright en Chromium contra el servidor local simulado) existen y pasan; ver
`_soporte_frontend`. Donde el escenario depende también del servidor (identidad
on-behalf-of), se comprueba además por el API. Cambiar el delta exige
actualizar esta suite en el mismo paso.

El change `fronted-mejorado-revocar` (tarea 8.1) añade el requisito «Función
Revocar accesos en la navegación» (delta
`openspec/changes/fronted-mejorado-revocar/specs/ui-navigation/spec.md`), con
sus tres escenarios al final de este archivo.
"""

import json
import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[2]
for ruta in (RAIZ / "tests" / "aceptacion", RAIZ / "tests" / "funcionales"):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

from _soporte_frontend import ExigirNavegador, ExigirVitest  # noqa: E402
from _soporte_api import TOKEN_ANA, ContextoDe  # noqa: E402
from control_accesos.api import CrearAplicacion  # noqa: E402
from control_accesos.api.simulados import FabricaIdentidadSimulada  # noqa: E402
from control_accesos.configuracion import ConfiguracionApp  # noqa: E402

CATALOGO_TEXTOS = RAIZ / "frontend" / "src" / "textos" / "es.ts"
PALABRAS_INGLES = re.compile(r"\b(Home|Menu|Grant|Revoke|Back|Cancel|Close|Open|Loading|Settings)\b")


def _Api():
    configuracion = ConfiguracionApp.Cargar()
    aplicacion = CrearAplicacion(
        configuracion,
        fabrica_servicio_identidad=FabricaIdentidadSimulada(
            contextos={TOKEN_ANA: ContextoDe("ana@empresa.com")}, configuracion=configuracion
        ),
    )
    rutas = configuracion.ObtenerAtributo("api")
    encabezado = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    return TestClient(aplicacion), rutas, encabezado


# ===================================================================== #
# Menú principal con descripción y funciones
# ===================================================================== #


def TestEscenarioEntradaALaAplicacion():
    """Scenario: Entrada a la aplicación."""
    propiedades = json.loads((RAIZ / "config" / "app_properties.json").read_text(encoding="utf-8"))
    assert propiedades["marca_visual"]["descripcion_aplicacion"].strip()

    ExigirVitest(
        "con identidad válida muestra el menú principal y la identidad",
        "presenta el nombre, la descripción y el título de las funciones",
        "ofrece Otorgar accesos con su explicación",
        "muestra el logo remoto con su texto alternativo",
    )
    ExigirNavegador(
        "menú principal sin desborde y con las funciones alcanzables",
        "el encabezado muestra el logo o, en su defecto, el nombre de la aplicación",
    )


def TestEscenarioAccesoAUnaFuncion():
    """Scenario: Acceso a una función."""
    ExigirVitest("al elegir una función, navega a su pantalla")
    ExigirNavegador("el menú de hamburguesa lleva a la función y vuelve al inicio")


# ===================================================================== #
# Menú de hamburguesa
# ===================================================================== #


def TestEscenarioAperturaYNavegacion():
    """Scenario: Apertura y navegación."""
    ExigirVitest("al abrirse lista el inicio y las funciones", "al elegir un destino navega y se cierra")
    ExigirNavegador("el menú de hamburguesa lleva a la función y vuelve al inicio")


def TestEscenarioPantallaActualIdentificada():
    """Scenario: Pantalla actual identificada."""
    ExigirVitest("destaca la pantalla actual")


def TestEscenarioUsoConTeclado():
    """Scenario: Uso con teclado."""
    ExigirVitest("se abre y se recorre con el teclado, y escape lo cierra devolviendo el foco")
    ExigirNavegador("el menú de hamburguesa se usa con el teclado y escape devuelve el foco")


# ===================================================================== #
# Identidad del llamante siempre visible
# ===================================================================== #


def TestEscenarioIdentidadResuelta():
    """Scenario: Identidad resuelta."""
    cliente, rutas, encabezado = _Api()

    sesion = cliente.get(f"{rutas['prefijo']}{rutas['ruta_sesion']}", headers={encabezado: TOKEN_ANA})

    assert sesion.status_code == 200 and sesion.json()["identificador"] == "ana@empresa.com"
    ExigirVitest(
        "muestra la identidad resuelta del llamante",
        "con identidad válida muestra el menú principal y la identidad",
    )


def TestEscenarioSinIdentidadValida():
    """Scenario: Sin identidad válida."""
    cliente, rutas, _ = _Api()

    sesion = cliente.get(f"{rutas['prefijo']}{rutas['ruta_sesion']}")

    assert sesion.status_code == 401 and sesion.json()["codigo"] == "no_autenticado"
    ExigirVitest(
        "sin identidad válida explica la situación y no ofrece las funciones",
        "sin identidad válida no ofrece acceso a las funciones",
        "explica la situación y permite reintentar",
    )


# ===================================================================== #
# Navegación sin pérdida de trabajo no advertida
# ===================================================================== #


def TestEscenarioSalidaConSeleccionEnCurso():
    """Scenario: Salida con selección en curso."""
    ExigirVitest(
        "hay trabajo en curso en cuanto hay una ficha de principal",
        "registra el trabajo en curso para el aviso de descarte",
        "con trabajo en curso pide confirmar y no navega si se cancela",
        "con trabajo en curso navega solo si se confirma el descarte",
    )
    ExigirNavegador("salir con una selección en curso pide confirmar el descarte")


def TestEscenarioRecargaDeUnaPantalla():
    """Scenario: Recarga de una pantalla."""
    ExigirVitest(
        "toma la ruta de la dirección, de modo que recargar conserva la pantalla",
        "abre directamente la pantalla de la dirección (recarga)",
        "empieza vacía, sin trabajo en curso y en el modo de exploración",
    )
    ExigirNavegador("recargar en la pantalla de otorgamiento la vuelve a mostrar sin error")


# ===================================================================== #
# Adaptación al ancho de la pantalla
# ===================================================================== #


def TestEscenarioPantallaAncha():
    """Scenario: Pantalla ancha."""
    ExigirNavegador("el contenido queda centrado con márgenes simétricos en escritorio")


def TestEscenarioPantallaEstrecha():
    """Scenario: Pantalla estrecha."""
    # Se ejecuta en cada ancho declarado en e2e/navegacion.spec.ts, tableta incluida.
    especificacion = (RAIZ / "frontend" / "e2e" / "navegacion.spec.ts").read_text(encoding="utf-8")
    assert "tableta" in especificacion.lower()
    ExigirNavegador(
        "menú principal sin desborde y con las funciones alcanzables",
        "el menú de hamburguesa lleva a la función y vuelve al inicio",
    )


def TestEscenarioResultadoEnUnTelefono():
    """Scenario: Resultado en un teléfono."""
    ExigirVitest("cada celda de las tablas lleva el nombre de su columna para la vista de teléfono")
    ExigirNavegador("en un teléfono cada fila es una tarjeta legible sin desplazamiento horizontal")


# ===================================================================== #
# Navegación y textos en español
# ===================================================================== #


def TestEscenarioMenuEnEspanol():
    """Scenario: Menú en español."""
    textos = CATALOGO_TEXTOS.read_text(encoding="utf-8")
    cadenas = re.findall(r'"([^"]+)"', textos)

    assert cadenas, "El catálogo de textos no tiene entradas."
    assert not [c for c in cadenas if PALABRAS_INGLES.search(c)], "Hay textos de navegación en inglés."
    ExigirVitest(
        "los textos de cada entrada provienen del catálogo",
        "al abrirse lista el inicio y las funciones",
    )
    ExigirNavegador("los mensajes de la pantalla están en español")


# ===================================================================== #
# Función Revocar accesos en la navegación (change fronted-mejorado-revocar)
# ===================================================================== #


def TestEscenarioDosFuncionesEnElMenuPrincipal():
    """Scenario: Dos funciones en el menú principal.

    WHEN un usuario autenticado abre la aplicación
    THEN el menú principal ofrece Otorgar accesos y Revocar accesos, cada una con su explicación
    """
    ExigirVitest(
        "ofrece Revocar accesos junto a Otorgar accesos (fronted-mejorado-revocar)",
        "ofrece Otorgar accesos con su explicación",
        "ofrece Revocar accesos con su explicación (fronted-mejorado-revocar)",
    )


def TestEscenarioAccesoALaPantallaDeRevocacion():
    """Scenario: Acceso a la pantalla de revocación.

    WHEN el usuario elige Revocar accesos en el menú principal o en el menú de hamburguesa
    THEN la aplicación muestra la pantalla de revocación
    """
    ExigirVitest(
        "ofrece Revocar accesos con su explicación (fronted-mejorado-revocar)",
        "la dirección de Revocar accesos muestra la pantalla de revocación (fronted-mejorado-revocar)",
    )
    ExigirNavegador("acceso desde el menú principal y desde el de hamburguesa, con la entrada destacada")


def TestEscenarioPantallaActualDestacada():
    """Scenario: Pantalla actual destacada.

    WHEN el usuario abre el menú de hamburguesa desde la pantalla de revocación
    THEN la entrada Revocar accesos aparece destacada
    """
    ExigirVitest("destaca Revocar accesos desde la pantalla de revocación (fronted-mejorado-revocar)")
    ExigirNavegador("acceso desde el menú principal y desde el de hamburguesa, con la entrada destacada")
