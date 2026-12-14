"""Prueba unitaria del cargador de configuración del spike de extensión de capacidades.

Change `spikes-extension-capacidades`, tarea 1.1 (design.md D2): todas las
sondas leen sus parámetros de `spikes/extension_capacidades/configuracion_spike.json`
y ninguno se embebe en el código. La prueba verifica que:

- el archivo real del repositorio carga y expone cada atributo obligatorio;
- un atributo obligatorio ausente (de primer nivel o anidado) falla con un
  mensaje claro que nombra la ruta completa del atributo y el archivo;
- un archivo inexistente o con JSON inválido falla con un mensaje claro;
- la configuración cargada es de solo lectura.
"""

import json
from pathlib import Path

import pytest

from spikes.extension_capacidades.configuracion import (
    ATRIBUTOS_OBLIGATORIOS,
    ConfiguracionSpikeExtension,
    ErrorConfiguracionSpike,
)

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_CONFIGURACION_REAL = RAIZ_PROYECTO / "spikes" / "extension_capacidades" / "configuracion_spike.json"


def _ConfiguracionReal():
    """Diccionario del archivo real, para derivar variantes defectuosas."""
    return json.loads(RUTA_CONFIGURACION_REAL.read_text(encoding="utf-8"))


def _EliminarRuta(diccionario, ruta):
    """Elimina el atributo indicado por una ruta con puntos (`s1.margen_corte`)."""
    partes = ruta.split(".")
    actual = diccionario
    for parte in partes[:-1]:
        actual = actual[parte]
    del actual[partes[-1]]


def _Escribir(tmp_path, contenido):
    ruta = tmp_path / "configuracion_spike.json"
    ruta.write_text(contenido if isinstance(contenido, str) else json.dumps(contenido), encoding="utf-8")
    return ruta


class TestConfiguracionSpikeExtension:
    """Carga y validación de `configuracion_spike.json`."""

    def TestArchivoRealCargaTodosLosAtributosObligatorios(self):
        configuracion = ConfiguracionSpikeExtension.Cargar(RUTA_CONFIGURACION_REAL)

        for ruta in ATRIBUTOS_OBLIGATORIOS:
            assert configuracion.Obtener(ruta) is not None, ruta

    def TestLaRutaPorDefectoEsElArchivoDelSpike(self):
        configuracion = ConfiguracionSpikeExtension.Cargar()

        assert configuracion.ruta == RUTA_CONFIGURACION_REAL

    @pytest.mark.parametrize("ruta_atributo", ATRIBUTOS_OBLIGATORIOS)
    def TestAtributoAusenteFallaConMensajeClaro(self, tmp_path, ruta_atributo):
        contenido = _ConfiguracionReal()
        _EliminarRuta(contenido, ruta_atributo)
        ruta = _Escribir(tmp_path, contenido)

        with pytest.raises(ErrorConfiguracionSpike) as error:
            ConfiguracionSpikeExtension.Cargar(ruta)

        mensaje = str(error.value)
        assert f"'{ruta_atributo}'" in mensaje
        assert str(ruta) in mensaje

    def TestArchivoInexistenteFallaConMensajeClaro(self, tmp_path):
        ruta = tmp_path / "no_existe.json"

        with pytest.raises(ErrorConfiguracionSpike, match="No existe el archivo de configuración"):
            ConfiguracionSpikeExtension.Cargar(ruta)

    def TestJsonInvalidoFallaConMensajeClaro(self, tmp_path):
        ruta = _Escribir(tmp_path, "{ no es json")

        with pytest.raises(ErrorConfiguracionSpike, match="no es un JSON válido"):
            ConfiguracionSpikeExtension.Cargar(ruta)

    def TestAtributoInexistenteAlLeerFallaConMensajeClaro(self):
        configuracion = ConfiguracionSpikeExtension.Cargar(RUTA_CONFIGURACION_REAL)

        with pytest.raises(ErrorConfiguracionSpike, match="'s1.no_existe'"):
            configuracion.Obtener("s1.no_existe")

    def TestLaConfiguracionEsDeSoloLectura(self):
        configuracion = ConfiguracionSpikeExtension.Cargar(RUTA_CONFIGURACION_REAL)
        valor_original = configuracion.Obtener("s1.margen_corte")

        seccion = configuracion.Obtener("s1")
        with pytest.raises(TypeError):
            seccion["margen_corte"] = 0

        assert configuracion.Obtener("s1.margen_corte") == valor_original
