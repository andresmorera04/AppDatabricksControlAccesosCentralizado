"""Pruebas unitarias de la separación y normalización de nombres (change `fronted-mejorado-seleccion`).

Tareas 2.1 y 2.2 (design.md D2). Specs:

- `smart-selector` - «Separadores de elementos» y «Entrada por texto y pegado
  desde el portapapeles» (repetidos) y «Listas extensas sin pérdida de
  fluidez» (máximo de nombres por pegado);
- `name-resolution` - «Normalización de los nombres recibidos».

Los casos de separación se leen del archivo común
`tests/contratos/casos_separacion_nombres.json`, que también evalúa el
separador del frontend (prueba de contrato, tarea 5.5).
"""

import json
from pathlib import Path

import pytest

from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.seleccion.separacion import NormalizadorNombres, SeparadorNombres

RUTA_CASOS = Path(__file__).resolve().parents[1] / "contratos" / "casos_separacion_nombres.json"
CASOS = json.loads(RUTA_CASOS.read_text(encoding="utf-8"))["casos"]


class _ConfiguracionFalsa:
    """Doble de `ConfiguracionApp` con el atributo `seleccion_por_nombres`."""

    def __init__(self, seleccion):
        self._seleccion = seleccion

    def ObtenerAtributo(self, nombre):
        assert nombre == "seleccion_por_nombres"
        return self._seleccion


SELECCION_PRUEBA = {
    "separadores_de_elementos": [",", ";", "|", "\n", "\t"],
    "separadores_de_partes": [".", "/"],
    "maximo_nombres_por_pegado": 5,
    "tamano_lote_resolucion": 50,
}


@pytest.fixture
def reglas():
    return ReglasSeleccion.DesdeConfiguracion(_ConfiguracionFalsa(SELECCION_PRUEBA))


class TestSeparacion:
    """`SeparadorNombres.Separar` sobre los casos comunes y los límites."""

    @pytest.mark.parametrize("caso", CASOS, ids=[caso["nombre"] for caso in CASOS])
    def TestCasoComun(self, caso):
        reglas_sin_tope = ReglasSeleccion.DesdeConfiguracion(
            _ConfiguracionFalsa({**SELECCION_PRUEBA, "maximo_nombres_por_pegado": 200})
        )
        assert SeparadorNombres(reglas_sin_tope).Separar(caso["texto"]) == caso["esperado"]

    def TestPegadoIgualAlMaximoSeAcepta(self, reglas):
        texto = ",".join(f"ventas.core.t{indice}" for indice in range(5))
        assert len(SeparadorNombres(reglas).Separar(texto)) == 5

    def TestPegadoPorEncimaDelMaximoSeRechazaConMaximoYCantidad(self, reglas):
        """Scenario: Pegado por encima del máximo; indica máximo y cantidad recibida."""
        texto = ",".join(f"ventas.core.t{indice}" for indice in range(7))
        with pytest.raises(ErrorSeleccionNombres) as error:
            SeparadorNombres(reglas).Separar(texto)
        assert "5" in str(error.value) and "7" in str(error.value)

    def TestLosRepetidosNoCuentanParaElMaximo(self, reglas):
        texto = ",".join(["ventas.core.t1"] * 10)
        assert SeparadorNombres(reglas).Separar(texto) == ["ventas.core.t1"]

    def TestAcentoGraveSinCerrarNoPierdeTexto(self, reglas):
        """Un acento grave sin cerrar protege hasta el final: no se pierde ni inventa texto."""
        assert SeparadorNombres(reglas).Separar("`ventas.core.a, b") == ["`ventas.core.a, b"]

    def TestTextoNuloEquivaleAVacio(self, reglas):
        assert SeparadorNombres(reglas).Separar(None) == []

    def TestLosSeparadoresSalenDeLaConfiguracion(self):
        """Con otra configuración, cambia la separación sin tocar el código."""
        solo_coma = ReglasSeleccion.DesdeConfiguracion(
            _ConfiguracionFalsa({**SELECCION_PRUEBA, "separadores_de_elementos": [","]})
        )
        assert SeparadorNombres(solo_coma).Separar("a;b,c") == ["a;b", "c"]


class TestNormalizacionDeObjetos:
    """`NormalizadorNombres.NormalizarObjeto` (spec `name-resolution`)."""

    def TestBarraInclinadaSeConvierteEnPunto(self, reglas):
        """Scenario: Barra inclinada entre partes (`ventas/core/facturas`)."""
        nombre = NormalizadorNombres(reglas).NormalizarObjeto("ventas/core/facturas", partes_esperadas=3)
        assert nombre.partes == ("ventas", "core", "facturas")
        assert nombre.texto == "ventas.core.facturas"

    def TestBarraInclinadaNoSeInterpretaEnUnNombreDeUnaParte(self, reglas):
        """En los tipos de una sola parte la barra inclinada es parte del nombre."""
        nombre = NormalizadorNombres(reglas).NormalizarObjeto("abfss/ruta", partes_esperadas=1)
        assert nombre.partes == ("abfss/ruta",)

    def TestEspaciosExterioresSeRecortan(self, reglas):
        """Scenario: Espacios exteriores."""
        nombre = NormalizadorNombres(reglas).NormalizarObjeto("  ventas . core . clientes  ", partes_esperadas=3)
        assert nombre.partes == ("ventas", "core", "clientes")

    def TestPartesEntreAcentosGravesSinDelimitadores(self, reglas):
        """Scenario: Partes entre acentos graves; se comprueban sin los delimitadores."""
        nombre = NormalizadorNombres(reglas).NormalizarObjeto("`ventas`.`core`.`tabla,rara`", partes_esperadas=3)
        assert nombre.partes == ("ventas", "core", "tabla,rara")

    def TestPuntoDentroDeAcentosGravesNoSeparaPartes(self, reglas):
        nombre = NormalizadorNombres(reglas).NormalizarObjeto("ventas.core.`a.b`", partes_esperadas=3)
        assert nombre.partes == ("ventas", "core", "a.b")
        # El texto conserva la delimitación de la parte que contiene un punto.
        assert nombre.texto == "ventas.core.`a.b`"

    def TestAcentoGraveDobleDentroDeUnaParteEsUnAcentoGraveLiteral(self, reglas):
        """`` `raro``cat` `` es la parte «raro`cat» (escape de Databricks SQL)."""
        nombre = NormalizadorNombres(reglas).NormalizarObjeto("`raro``cat`.core.t", partes_esperadas=3)
        assert nombre.partes == ("raro`cat", "core", "t")
        assert nombre.texto == "`raro``cat`.core.t"

    def TestClaveSinDistinguirMayusculas(self, reglas):
        """Scenario: Distinta escritura de mayúsculas; misma clave de comparación."""
        normalizador = NormalizadorNombres(reglas)
        assert (
            normalizador.NormalizarObjeto("Ventas.Core.Clientes", partes_esperadas=3).clave
            == normalizador.NormalizarObjeto("ventas.core.clientes", partes_esperadas=3).clave
        )

    def TestParteVaciaSeConserva(self, reglas):
        """Una parte vacía se conserva para que el validador de formato la rechace."""
        nombre = NormalizadorNombres(reglas).NormalizarObjeto("ventas..clientes", partes_esperadas=3)
        assert nombre.partes == ("ventas", "", "clientes")

    def TestOriginalSeConserva(self, reglas):
        nombre = NormalizadorNombres(reglas).NormalizarObjeto(" Ventas/Core/X ", partes_esperadas=3)
        assert nombre.original == " Ventas/Core/X "


class TestNormalizacionDePrincipals:
    """Los principals no se separan por partes: el nombre se toma completo."""

    def TestCorreoConPuntosNoSeParte(self, reglas):
        nombre = NormalizadorNombres(reglas).NormalizarPrincipal("  Ana.Mora@Empresa.com ")
        assert nombre.texto == "Ana.Mora@Empresa.com"
        assert nombre.partes == ("Ana.Mora@Empresa.com",)
        assert nombre.clave == "ana.mora@empresa.com"

    def TestNombreDeGrupoConEspaciosYBarra(self, reglas):
        nombre = NormalizadorNombres(reglas).NormalizarPrincipal("Equipo de Datos/BI")
        assert nombre.texto == "Equipo de Datos/BI"


class TestReglasDesdeConfiguracion:
    """Las reglas se validan al leerlas de la configuración."""

    @pytest.mark.parametrize(
        "cambio",
        [
            {"separadores_de_elementos": []},
            {"separadores_de_elementos": [".", ","]},
            {"separadores_de_elementos": [" "]},
            {"maximo_nombres_por_pegado": 0},
            {"tamano_lote_resolucion": "50"},
            {"separadores_de_partes": []},
        ],
    )
    def TestReglasInvalidasSeRechazan(self, cambio):
        with pytest.raises(ErrorSeleccionNombres):
            ReglasSeleccion.DesdeConfiguracion(_ConfiguracionFalsa({**SELECCION_PRUEBA, **cambio}))

    def TestReglasDelArchivoDePropiedadesDelProyecto(self):
        """El archivo de propiedades real declara las reglas aprobadas (design.md D2)."""
        from control_accesos.configuracion.configuracion_app import ConfiguracionApp

        reglas = ReglasSeleccion.DesdeConfiguracion(ConfiguracionApp.Cargar())
        assert reglas.separadores_de_elementos == (",", ";", "|", "\n", "\t")
        assert reglas.separadores_de_partes == (".", "/")
        assert reglas.maximo_nombres_por_pegado > 0
        assert reglas.tamano_lote_resolucion > 0
