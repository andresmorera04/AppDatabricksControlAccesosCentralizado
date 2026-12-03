"""Pruebas de la presentación del selector (change `fronted-mejorado-seleccion`, design.md D13).

El máximo de fichas visibles sin desplazamiento vive en el atributo
`presentacion_selector` del archivo de propiedades y se valida como entero
positivo al leerlo.
"""

import pytest

from control_accesos.configuracion import ConfiguracionApp
from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.presentacion import PresentacionSelector


class _ConfiguracionFalsa:
    """Configuración mínima con `ObtenerAtributo` para aislar la validación."""

    def __init__(self, atributos):
        self._atributos = atributos

    def ObtenerAtributo(self, nombre_atributo):
        return self._atributos[nombre_atributo]


def TestElMaximoSaleDelArchivoDePropiedades():
    configuracion = ConfiguracionApp.Cargar()
    esperado = configuracion.ObtenerAtributo("presentacion_selector")["fichas_visibles_sin_desplazamiento"]

    presentacion = PresentacionSelector.DesdeConfiguracion(configuracion)

    assert presentacion.fichas_visibles_sin_desplazamiento == esperado


def TestElValorDeclaradoEsDiez():
    configuracion = ConfiguracionApp.Cargar()
    assert configuracion.ObtenerAtributo("presentacion_selector")["fichas_visibles_sin_desplazamiento"] == 10


@pytest.mark.parametrize("valor", [0, -1, 2.5, "10", True, None])
def TestUnMaximoQueNoEsEnteroPositivoSeRechaza(valor):
    configuracion = _ConfiguracionFalsa({"presentacion_selector": {"fichas_visibles_sin_desplazamiento": valor}})
    with pytest.raises(ErrorSeleccionNombres, match="fichas_visibles_sin_desplazamiento"):
        PresentacionSelector.DesdeConfiguracion(configuracion)


def TestUnAtributoQueNoEsObjetoSeRechaza():
    configuracion = _ConfiguracionFalsa({"presentacion_selector": [10]})
    with pytest.raises(ErrorSeleccionNombres, match="presentacion_selector"):
        PresentacionSelector.DesdeConfiguracion(configuracion)
