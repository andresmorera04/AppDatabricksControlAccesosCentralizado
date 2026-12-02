"""Pruebas unitarias del contrato del API de otorgamiento (tarea 6.1).

Change `fronted-mejorado-base`, capability `app-web-api`, requisitos
«Validación de las entradas en el servidor» y «Estabilidad del contrato para
la interfaz»; design.md D3 y D11.

El contrato usa campos en snake_case y en español. La validación del servidor
es autoritativa: rechaza campos de más, tipos fuera de las enumeraciones del
dominio, listas vacías e identificadores vacíos, y aplica los límites
configurados de tamaño y cantidad.
"""

import pytest
from pydantic import ValidationError

from control_accesos.api.esquemas import (
    FilaSalida,
    LimitesEntrada,
    ObjetoEntrada,
    PrincipalEntrada,
    SeleccionGrant,
    SolicitudConfirmacion,
    SolicitudPrevisualizacion,
    ValidarLimites,
)
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal

SELECCION_VALIDA = {
    "principales": [{"tipo": "usuario", "identificador": "ana@empresa.com"}],
    "objetos": [{"tipo": "tabla_delta", "identificador": "ventas.core.clientes"}],
    "privilegios": ["SELECT"],
}


def _Seleccion(**cambios):
    return {**SELECCION_VALIDA, **cambios}


def TestSeleccionValida():
    """Una selección completa se acepta y conserva sus valores."""
    seleccion = SeleccionGrant.model_validate(SELECCION_VALIDA)

    assert seleccion.principales[0].tipo == "usuario"
    assert seleccion.objetos[0].identificador == "ventas.core.clientes"
    assert seleccion.privilegios == ["SELECT"]


def TestSeleccionSeConvierteAlDominio():
    """La selección produce principals, objetos y privilegios del dominio."""
    seleccion = SeleccionGrant.model_validate(SELECCION_VALIDA)

    principales, objetos, privilegios = seleccion.ADominio()

    assert principales == (Principal(identificador="ana@empresa.com", tipo=TipoPrincipal.USUARIO),)
    assert objetos == (
        ObjetoSecurable(identificador="ventas.core.clientes", tipo=TipoObjeto.TABLA_DELTA),
    )
    assert privilegios == ("SELECT",)


@pytest.mark.parametrize("conjunto", ["principales", "objetos", "privilegios"])
def TestConjuntoObligatorioVacio(conjunto):
    """Cada conjunto obligatorio exige al menos un elemento."""
    with pytest.raises(ValidationError):
        SeleccionGrant.model_validate(_Seleccion(**{conjunto: []}))


@pytest.mark.parametrize("conjunto", ["principales", "objetos", "privilegios"])
def TestConjuntoObligatorioAusente(conjunto):
    """Cada conjunto obligatorio es obligatorio."""
    datos = {clave: valor for clave, valor in SELECCION_VALIDA.items() if clave != conjunto}

    with pytest.raises(ValidationError):
        SeleccionGrant.model_validate(datos)


def TestTipoDePrincipalFueraDeLaEnumeracion():
    """El tipo de principal debe ser uno del dominio."""
    with pytest.raises(ValidationError):
        PrincipalEntrada.model_validate({"tipo": "robot", "identificador": "x"})


def TestTipoDeObjetoFueraDeLaEnumeracion():
    """El tipo de objeto debe ser uno del dominio."""
    with pytest.raises(ValidationError):
        ObjetoEntrada.model_validate({"tipo": "tabla", "identificador": "x"})


@pytest.mark.parametrize("identificador", ["", "   "])
def TestIdentificadorVacio(identificador):
    """Un identificador vacío o en blanco es inválido."""
    with pytest.raises(ValidationError):
        PrincipalEntrada.model_validate({"tipo": "usuario", "identificador": identificador})
    with pytest.raises(ValidationError):
        ObjetoEntrada.model_validate({"tipo": "catalogo", "identificador": identificador})


@pytest.mark.parametrize("privilegio", ["", "   "])
def TestPrivilegioVacio(privilegio):
    """Un privilegio vacío es inválido."""
    with pytest.raises(ValidationError):
        SeleccionGrant.model_validate(_Seleccion(privilegios=[privilegio]))


def TestCamposDeMasSeRechazan():
    """El contrato no admite campos desconocidos."""
    with pytest.raises(ValidationError):
        SeleccionGrant.model_validate(_Seleccion(sobrante=True))
    with pytest.raises(ValidationError):
        PrincipalEntrada.model_validate({"tipo": "usuario", "identificador": "x", "token": "y"})


def TestTiposIncorrectos():
    """Listas y textos deben tener su tipo."""
    with pytest.raises(ValidationError):
        SeleccionGrant.model_validate(_Seleccion(privilegios="SELECT"))
    with pytest.raises(ValidationError):
        PrincipalEntrada.model_validate({"tipo": "usuario", "identificador": 7})


def TestSolicitudDePrevisualizacion():
    """La previsualización recibe la selección."""
    solicitud = SolicitudPrevisualizacion.model_validate({"seleccion": SELECCION_VALIDA})

    assert solicitud.seleccion.privilegios == ["SELECT"]


def TestSolicitudDeConfirmacionExigeElIdentificador():
    """La confirmación exige el identificador de la previsualización y la selección."""
    solicitud = SolicitudConfirmacion.model_validate(
        {"id_previsualizacion": "abc123", "seleccion": SELECCION_VALIDA}
    )
    assert solicitud.id_previsualizacion == "abc123"

    with pytest.raises(ValidationError):
        SolicitudConfirmacion.model_validate({"seleccion": SELECCION_VALIDA})
    with pytest.raises(ValidationError):
        SolicitudConfirmacion.model_validate({"id_previsualizacion": "", "seleccion": SELECCION_VALIDA})


# --------------------------------------------------------------------------
# Límites configurados
# --------------------------------------------------------------------------


def _Limites(longitud=20, maximo=2):
    return LimitesEntrada(longitud_maxima_identificador=longitud, maximo_elementos_por_lista=maximo)


def TestLimitesDentroDelMaximo():
    """Una selección dentro de los límites no produce errores."""
    assert ValidarLimites(SeleccionGrant.model_validate(SELECCION_VALIDA), _Limites(longitud=100)) == []


def TestLimiteDeElementosPorLista():
    """Una lista con más elementos que el máximo se rechaza indicando el límite y lo recibido."""
    seleccion = SeleccionGrant.model_validate(
        _Seleccion(privilegios=["SELECT", "MODIFY", "READ VOLUME"])
    )

    errores = ValidarLimites(seleccion, _Limites(longitud=100, maximo=2))

    assert errores == [{"campo": "privilegios", "motivo": "debe tener como máximo 2 elementos y se recibieron 3"}]


def TestLimiteDeLongitudDelIdentificador():
    """Un identificador más largo que el máximo configurado se rechaza."""
    seleccion = SeleccionGrant.model_validate(
        _Seleccion(objetos=[{"tipo": "tabla_delta", "identificador": "x" * 30}])
    )

    errores = ValidarLimites(seleccion, _Limites(longitud=20))

    assert errores == [
        {"campo": "objetos.0.identificador", "motivo": "debe tener como máximo 20 caracteres"}
    ]


def TestLimitesDesdeLaConfiguracion():
    """Los límites salen del archivo de propiedades."""
    configuracion = ConfiguracionApp.Cargar()
    limites = LimitesEntrada.DesdeConfiguracion(configuracion)
    esperado = configuracion.ObtenerAtributo("limites_entrada")

    assert limites.longitud_maxima_identificador == esperado["longitud_maxima_identificador"]
    assert limites.maximo_elementos_por_lista == esperado["maximo_elementos_por_lista"]


# --------------------------------------------------------------------------
# Salida
# --------------------------------------------------------------------------


def TestFilaDeSalidaConservaLosCamposDelPresentador():
    """La fila de salida expone en snake_case los campos de la presentación."""
    fila = FilaSalida.model_validate(
        {
            "principal_identificador": "ana@empresa.com",
            "principal_tipo": "usuario",
            "privilegio": "SELECT",
            "objeto_identificador": "ventas.core.clientes",
            "objeto_tipo": "tabla_delta",
            "estado": "ejecutable",
            "detalle": None,
            "trazabilidad": ["planificado", "pre-flight"],
            "privilegio_requerido": None,
            "privilegio_faltante": None,
            "indicacion": "no determinada; decide Unity Catalog",
            "motivo": None,
        }
    )

    assert fila.model_dump()["indicacion"] == "no determinada; decide Unity Catalog"
    assert fila.trazabilidad == ["planificado", "pre-flight"]
