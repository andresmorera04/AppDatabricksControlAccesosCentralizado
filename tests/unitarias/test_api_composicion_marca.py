"""Pruebas unitarias de la composición de producción de la marca (tarea 4.7).

Change `fronted-mejorado-base`. Verifican que la composición de producción:

- se puede importar y construir la App sin credenciales del workspace cuando
  el logo es remoto (servidor local de las pruebas de navegador);
- solo crea el cliente con la identidad de la App cuando el logo es local;
- nunca detiene la App por un fallo de la bitácora de errores.
"""

from control_accesos.api.aplicacion import CrearAplicacionDesdeConfiguracion
from control_accesos.api.composicion import (
    CrearServicioMarcaProduccion,
    RegistradorErroresDiferido,
    ResolverIdWarehouseApp,
)
from control_accesos.configuracion import ConfiguracionApp


class ConfiguracionFalsa:
    """Configuración mínima con los atributos que usa la composición."""

    def __init__(self, atributos):
        self._atributos = atributos

    def ObtenerAtributo(self, nombre):
        return self._atributos[nombre]


def _MarcaConLogo(referencia):
    return {
        "nombre_aplicacion": "SecurityManager",
        "paleta_colores": [{"rol": "primario", "color": "#1F5F8B"}],
        "tipografia": [{"rol": "cuerpo", "familia": "Inter"}],
        "logo": {"referencia": referencia, "tamano_maximo_bytes": 1024},
    }


def _Configuracion(referencia, id_warehouse=""):
    return ConfiguracionFalsa(
        {
            "marca_visual": _MarcaConLogo(referencia),
            "id_warehouse": id_warehouse,
            "variable_entorno_id_warehouse": "ID_WAREHOUSE_PRUEBA",
        }
    )


class FabricaContadora:
    """Fábrica de clientes que cuenta sus llamadas y puede fallar."""

    def __init__(self, error=None):
        self.llamadas = 0
        self._error = error

    def __call__(self):
        self.llamadas += 1
        if self._error is not None:
            raise self._error
        return type("Cliente", (), {"statement_execution": object(), "files": object()})()


def TestAplicacionDeProduccionSeConstruyeSinCredenciales():
    """Con el archivo distribuido (logo remoto) la App arranca sin workspace."""
    aplicacion = CrearAplicacionDesdeConfiguracion()

    assert aplicacion is not None


def TestLogoRemotoNoCreaClienteDeLaApp():
    """Un logo remoto no necesita la identidad de la App."""
    fabrica = FabricaContadora()

    CrearServicioMarcaProduccion(
        _Configuracion("https://www.ejemplo.com/logo.svg"), fabrica_cliente=fabrica, entorno={}
    )

    assert fabrica.llamadas == 0


def TestLogoEnVolumenCreaClienteDeLaApp():
    """Un logo en Volumes crea el cliente con la identidad de la App."""
    fabrica = FabricaContadora()

    CrearServicioMarcaProduccion(
        _Configuracion("/Volumes/c/e/v/logo.png"), fabrica_cliente=fabrica, entorno={}
    )

    assert fabrica.llamadas == 1


def TestIdWarehouseDesdeConfiguracionOEntorno():
    """El warehouse sale de la propiedad y, si está vacía, de su variable."""
    assert ResolverIdWarehouseApp(_Configuracion("https://x.y/l.svg", "abc"), {}) == "abc"
    assert ResolverIdWarehouseApp(
        _Configuracion("https://x.y/l.svg"), {"ID_WAREHOUSE_PRUEBA": "def"}
    ) == "def"
    assert ResolverIdWarehouseApp(_Configuracion("https://x.y/l.svg"), {}) is None


def TestRegistradorSinWarehouseEscribeEnLaSalidaLocal(capsys):
    """Sin warehouse configurado ni descubrible, el error va a la salida local.

    El cliente de la App se crea una vez para intentar descubrir un warehouse
    serverless (último recurso); como no hay ninguno, la App continúa.
    """
    fabrica = FabricaContadora()
    registrador = RegistradorErroresDiferido(
        _Configuracion("https://x.y/l.svg"), fabrica_cliente=fabrica, entorno={}
    )

    registrador.Registrar(RuntimeError("fallo de prueba"), "modulo.prueba")

    registrador.Registrar(RuntimeError("otro fallo"), "modulo.prueba")

    salida = capsys.readouterr().err
    assert "fallo de prueba" in salida and "otro fallo" in salida
    assert fabrica.llamadas == 1


def TestRegistradorConClienteQueFallaNoDetieneLaApp(capsys):
    """Si el cliente no puede crearse, el error queda en la salida local."""
    fabrica = FabricaContadora(error=RuntimeError("sin credenciales"))
    registrador = RegistradorErroresDiferido(
        _Configuracion("https://x.y/l.svg", "abc"), fabrica_cliente=fabrica, entorno={}
    )

    registrador.Registrar(RuntimeError("primero"), "modulo.prueba")
    registrador.Registrar(RuntimeError("segundo"), "modulo.prueba")

    salida = capsys.readouterr().err
    assert "primero" in salida and "segundo" in salida
    assert fabrica.llamadas == 1


def TestArchivoDistribuidoUsaLaConfiguracionReal():
    """La composición acepta la configuración real del proyecto."""
    servicio = CrearServicioMarcaProduccion(ConfiguracionApp.Cargar(), entorno={})

    assert servicio.Tema()["colores"]["primario"]["base"] == "#1F5F8B"


def TestRegistradorDescubreUnWarehouseServerlessComoUltimoRecurso(capsys):
    """Sin warehouse configurado, la bitácora usa el primer warehouse serverless de la App."""
    from types import SimpleNamespace

    import control_accesos.api.composicion as composicion

    escrituras = []

    class BitacoraFalsa:
        def __init__(self, sesion, configuracion):
            escrituras.append(("creada", sesion._warehouse_id))

        def Registrar(self, excepcion, modulo, usuario=None, contexto="", marca_tiempo=None):
            escrituras.append(("registrado", str(excepcion)))

    cliente = SimpleNamespace(
        statement_execution=SimpleNamespace(execute_statement=lambda **k: None, get_statement=lambda *a: None),
        warehouses=SimpleNamespace(
            list=lambda: [SimpleNamespace(id="clasico", enable_serverless_compute=False),
                          SimpleNamespace(id="serverless-1", enable_serverless_compute=True)]
        ),
    )
    original = composicion.BitacoraErroresRemota
    composicion.BitacoraErroresRemota = BitacoraFalsa
    try:
        registrador = RegistradorErroresDiferido(
            _Configuracion("https://x.y/l.svg"), fabrica_cliente=lambda: cliente, entorno={}
        )
        registrador.Registrar(RuntimeError("fallo"), "modulo.prueba")
    finally:
        composicion.BitacoraErroresRemota = original

    assert escrituras == [("creada", "serverless-1"), ("registrado", "fallo")]


def TestManifiestoNoExigeUnRecursoDeWarehouse():
    """El manifiesto no exige un recurso que la App desplegada no tiene (paridad con C9)."""
    from pathlib import Path

    import yaml

    manifiesto = yaml.safe_load((Path(__file__).resolve().parents[2] / "app.yaml").read_text(encoding="utf-8"))

    assert not [entrada for entrada in (manifiesto.get("env") or []) if "valueFrom" in entrada]
