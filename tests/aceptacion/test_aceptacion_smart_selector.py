"""Aceptación 1:1 de la spec `smart-selector` (change `fronted-mejorado-seleccion`, tarea 7.1).

Los escenarios del selector son de presentación: se comprueban ejecutando las
suites del frontend (Vitest con Testing Library y Playwright contra el
servidor local simulado) y exigiendo que las pruebas que cubren cada escenario
existan y pasen. Los escenarios de separadores se comprueban además en Python
contra el archivo de casos compartido, que ambos separadores (servidor y
navegador) deben cumplir igual.
"""

import json
from pathlib import Path

import pytest

from _soporte_frontend import ExigirNavegador, ExigirVitest
from control_accesos.configuracion import ConfiguracionApp
from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.presentacion import PresentacionSelector
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.seleccion.separacion import SeparadorNombres

RAIZ = Path(__file__).resolve().parents[2]
ARCHIVO_CASOS = RAIZ / "tests" / "contratos" / "casos_separacion_nombres.json"
CASOS_POR_NOMBRE = {
    caso["nombre"]: caso for caso in json.loads(ARCHIVO_CASOS.read_text(encoding="utf-8"))["casos"]
}


def _ExigirCasoDeSeparacion(*nombres):
    """El caso compartido se cumple en el servidor y su prueba de Vitest pasó."""
    separador = SeparadorNombres(ReglasSeleccion.DesdeConfiguracion(ConfiguracionApp.Cargar()))
    for nombre in nombres:
        caso = CASOS_POR_NOMBRE[nombre]
        assert separador.Separar(caso["texto"]) == caso["esperado"], nombre
    ExigirVitest(*nombres)


# ===================================================================== #
# Selección múltiple por casillas
# ===================================================================== #


def TestEscenarioMarcarVariasOpciones():
    """Scenario: Marcar varias opciones.

    WHEN el usuario marca tres casillas de la lista
    THEN la selección contiene los tres elementos, mostrados como fichas, sin cerrar la lista.
    """
    ExigirVitest("marca tres casillas sin cerrar la lista y las muestra como fichas")


def TestEscenarioDesmarcarUnaOpcion():
    """Scenario: Desmarcar una opción.

    WHEN el usuario desmarca una casilla marcada
    THEN el elemento sale de la selección y su ficha desaparece.
    """
    ExigirVitest("desmarcar quita la ficha", "alternar añade y quita un elemento válido")


def TestEscenarioMarcarTodasLasVisibles():
    """Scenario: Marcar todas las visibles.

    WHEN el usuario filtra y pulsa «Marcar visibles»
    THEN se marcan exactamente las opciones visibles.
    """
    ExigirVitest("marca exactamente las opciones visibles tras filtrar y limpia la selección")


# ===================================================================== #
# Búsqueda textual sobre las opciones
# ===================================================================== #


def TestEscenarioFiltroMientrasSeEscribe():
    """Scenario: Filtro mientras se escribe."""
    ExigirVitest(
        "marca exactamente las opciones visibles tras filtrar y limpia la selección",
        "sin recorte filtra en el navegador sin consultar al servidor",
    )


def TestEscenarioElementoFueraDeLasOpcionesCargadas():
    """Scenario: Elemento fuera de las opciones cargadas.

    WHEN el listado está recortado y el usuario busca un elemento que no figura en él
    THEN el selector lo busca en el workspace y lo ofrece.
    """
    ExigirVitest(
        "con el listado truncado busca en el servidor y ofrece lo encontrado",
        "con el listado truncado busca en el servidor",
    )


def TestEscenarioSinCoincidencias():
    """Scenario: Sin coincidencias."""
    ExigirVitest("sin coincidencias lo indica sin opción ficticia")


# ===================================================================== #
# Entrada por texto y pegado desde el portapapeles
# ===================================================================== #


def TestEscenarioPegadoDeVariosNombres():
    """Scenario: Pegado de varios nombres."""
    ExigirVitest("pegar cuatro nombres crea cuatro fichas validando y las valida en una sola consulta")
    ExigirNavegador(
        "pegar desde el portapapeles con el atajo valida cada nombre con su tipo",
        "pegar por el menú contextual crea fichas con su estado",
    )


def TestEscenarioNombreEscritoYConfirmado():
    """Scenario: Nombre escrito y confirmado."""
    ExigirVitest("escribir un nombre y confirmarlo con Intro crea su ficha")


def TestEscenarioNombresRepetidosEnElPegado():
    """Scenario: Nombres repetidos en el pegado."""
    _ExigirCasoDeSeparacion("repetidos_con_distinta_escritura")
    ExigirVitest("los repetidos con distinta escritura dan una sola ficha y no se duplica lo ya elegido")


def TestEscenarioPegadoDeUnElementoYaSeleccionado():
    """Scenario: Pegado de un elemento ya seleccionado."""
    ExigirVitest(
        "los repetidos con distinta escritura dan una sola ficha y no se duplica lo ya elegido",
        "crea una ficha validando por nombre, sin duplicar las existentes",
        "un válido que duplica un elemento ya elegido no crea otra ficha",
    )


# ===================================================================== #
# Separadores de elementos
# ===================================================================== #


def TestEscenarioSeparadoresMezclados():
    """Scenario: Separadores mezclados."""
    _ExigirCasoDeSeparacion("separadores_mezclados")


def TestEscenarioColumnaCopiadaDeUnaHojaDeCalculo():
    """Scenario: Columna copiada de una hoja de cálculo."""
    _ExigirCasoDeSeparacion(
        "columna_de_hoja_de_calculo_con_saltos_de_linea", "fila_de_hoja_de_calculo_con_tabulaciones"
    )


def TestEscenarioElPuntoNoSepara():
    """Scenario: El punto no separa."""
    _ExigirCasoDeSeparacion("el_punto_no_separa")


def TestEscenarioCorreoConPuntos():
    """Scenario: Correo con puntos."""
    _ExigirCasoDeSeparacion("correo_con_puntos")


def TestEscenarioNombreConEspacios():
    """Scenario: Nombre con espacios."""
    _ExigirCasoDeSeparacion("nombres_con_espacios")


def TestEscenarioSeparadoresConsecutivos():
    """Scenario: Separadores consecutivos."""
    _ExigirCasoDeSeparacion("separadores_consecutivos_y_final", "solo_separadores_y_espacios")


# ===================================================================== #
# Fichas con estado de validación
# ===================================================================== #


def TestEscenarioFichaValida():
    """Scenario: Ficha válida."""
    ExigirVitest("cada ficha termina en su propio estado", "escribir un nombre y confirmarlo con Intro crea su ficha")


def TestEscenarioFichaConErrorPorNombreInexistente():
    """Scenario: Ficha con error por nombre inexistente."""
    ExigirVitest(
        "cada ficha termina en su propio estado",
        "pegar cuatro nombres crea cuatro fichas validando y las valida en una sola consulta",
    )


def TestEscenarioFichaConErrorPorFormato():
    """Scenario: Ficha con error por formato."""
    ExigirVitest("formato inválido es un error y ambiguo conserva sus candidatos")


def TestEscenarioEstadoNoDependienteSoloDelColor():
    """Scenario: Estado no dependiente solo del color."""
    ExigirVitest("el estado se distingue por icono y texto, y la no verificable no dice «no existe»")


def TestEscenarioValidacionQueNoPuedeCompletarse():
    """Scenario: Validación que no puede completarse."""
    ExigirVitest(
        "el estado se distingue por icono y texto, y la no verificable no dice «no existe»",
        "un fallo de comunicación deja las fichas como no verificables",
        "no verificable es distinto de error",
        "una ficha no verificable se reintenta",
    )


# ===================================================================== #
# Validación posterior al pegado y en lote
# ===================================================================== #


def TestEscenarioFichasInmediatas():
    """Scenario: Fichas inmediatas."""
    ExigirVitest("pegar cuatro nombres crea cuatro fichas validando y las valida en una sola consulta")


def TestEscenarioResultadoMixto():
    """Scenario: Resultado mixto."""
    ExigirVitest(
        "pegar cuatro nombres crea cuatro fichas validando y las valida en una sola consulta",
        "cada ficha termina en su propio estado",
    )


# ===================================================================== #
# Corrección y limpieza de fichas
# ===================================================================== #


def TestEscenarioCorreccionDeUnNombre():
    """Scenario: Corrección de un nombre."""
    ExigirVitest(
        "corregir una ficha con error la valida de nuevo",
        "editar una ficha con error la vuelve a validar con el nuevo texto",
    )
    ExigirNavegador("una ficha con error se corrige en línea")


def TestEscenarioQuitarLasFichasConError():
    """Scenario: Quitar las fichas con error."""
    ExigirVitest(
        "muestra el recuento y quita de una vez las fichas con error",
        "quitar las fichas con error conserva las válidas",
    )


def TestEscenarioRecuentoVisible():
    """Scenario: Recuento visible."""
    ExigirVitest("muestra el recuento y quita de una vez las fichas con error", "recuento de válidas y con error")


# ===================================================================== #
# Selección única o múltiple según el uso
# ===================================================================== #


def TestEscenarioSustitucionEnModoDeUnSoloElemento():
    """Scenario: Sustitución en modo de un solo elemento."""
    ExigirVitest(
        "en modo de un solo elemento elegir otro sustituye al anterior",
        "en modo de un solo elemento el nuevo sustituye al anterior",
        "en modo de un solo elemento un nombre sustituye la selección",
    )


def TestEscenarioPegadoMultipleEnModoDeUnSoloElemento():
    """Scenario: Pegado múltiple en modo de un solo elemento."""
    ExigirVitest(
        "en modo de un solo elemento un pegado múltiple se rechaza",
        "en modo de un solo elemento rechaza varios nombres sin cambiar la selección",
    )


# ===================================================================== #
# Modos de selección de objetos
# ===================================================================== #


def TestEscenarioModoInicial():
    """Scenario: Modo inicial."""
    ExigirVitest(
        "empieza en «Explorar por catálogo» con la cascada y lista las variantes con su indicación",
        "empieza vacía, sin trabajo en curso y en el modo de exploración",
    )


def TestEscenarioCambioAutomaticoAlPegarNombresCompletos():
    """Scenario: Cambio automático al pegar nombres completos."""
    ExigirVitest("pegar nombres completos cambia al modo de nombres, lo avisa y combina con lo explorado")
    ExigirNavegador("pegar nombres completos explorando cambia de modo, lo avisa y combina lo elegido")


def TestEscenarioCambioManualDeModo():
    """Scenario: Cambio manual de modo."""
    ExigirVitest(
        "pegar nombres completos cambia al modo de nombres, lo avisa y combina con lo explorado",
        "cambiar de modo conserva los objetos ya elegidos",
    )


def TestEscenarioSeleccionCombinadaDeAmbosModos():
    """Scenario: Selección combinada de ambos modos."""
    ExigirVitest("pegar nombres completos cambia al modo de nombres, lo avisa y combina con lo explorado")
    ExigirNavegador("pegar nombres completos explorando cambia de modo, lo avisa y combina lo elegido")


def TestEscenarioTipoSinContenedor():
    """Scenario: Tipo sin contenedor."""
    ExigirVitest("un tipo sin contenedor no muestra el conmutador y lista directamente")


# ===================================================================== #
# Uso con teclado y tecnologías de apoyo
# ===================================================================== #


def TestEscenarioSeleccionSoloConTeclado():
    """Scenario: Selección solo con teclado."""
    ExigirVitest("se elige una opción solo con el teclado")
    ExigirNavegador("recorrido solo con teclado: elegir con casillas y quitar una ficha")


def TestEscenarioQuitarUnaFichaConElTeclado():
    """Scenario: Quitar una ficha con el teclado."""
    ExigirVitest("una ficha enfocada se quita con la tecla de borrado")
    ExigirNavegador("recorrido solo con teclado: elegir con casillas y quitar una ficha")


def TestEscenarioAnuncioDelResultadoDeLaValidacion():
    """Scenario: Anuncio del resultado de la validación."""
    ExigirVitest("anuncia cuántas fichas son válidas y cuántas tienen error")


# ===================================================================== #
# Listas extensas sin pérdida de fluidez
# ===================================================================== #


def TestEscenarioCientosDeOpciones():
    """Scenario: Cientos de opciones."""
    ExigirVitest("virtualiza cientos de fichas")
    ExigirNavegador("un listado de cientos de opciones se virtualiza y se filtra sin bloquear")


def TestEscenarioPegadoPorEncimaDelMaximo():
    """Scenario: Pegado por encima del máximo."""
    reglas = ReglasSeleccion.DesdeConfiguracion(ConfiguracionApp.Cargar())
    exceso = ", ".join(f"a.b.c{indice}" for indice in range(reglas.maximo_nombres_por_pegado + 1))
    with pytest.raises(ErrorSeleccionNombres) as error:
        SeparadorNombres(reglas).Separar(exceso)
    assert str(reglas.maximo_nombres_por_pegado) in str(error.value)
    assert str(reglas.maximo_nombres_por_pegado + 1) in str(error.value)
    ExigirVitest(
        "un pegado por encima del máximo no añade nada e indica máximo y cantidad",
        "informa el exceso con la cantidad recibida y sin fichas",
    )


# ===================================================================== #
# Área de fichas con desplazamiento propio (incremento D13, 2026-12-03)
# ===================================================================== #


def TestEscenarioHastaElMaximoDeFichasNoHayDesplazamiento():
    """Scenario: Hasta el máximo de fichas no hay desplazamiento."""
    ExigirVitest("con el máximo de fichas o menos no fija altura ni se desplaza")
    ExigirNavegador("con más de 10 fichas cada área muestra 10 y se desplaza sin alargar la página")


def TestEscenarioPorEncimaDelMaximoApareceElDesplazamiento():
    """Scenario: Por encima del máximo aparece el desplazamiento."""
    ExigirVitest(
        "por encima del máximo limita la altura a las primeras fichas y se desplaza",
        "con fichas virtualizadas el área tiene la altura del máximo de fichas",
    )
    ExigirNavegador("con más de 10 fichas cada área muestra 10 y se desplaza sin alargar la página")


def TestEscenarioRecuentoSiempreVisible():
    """Scenario: Recuento siempre visible."""
    ExigirVitest("el recuento y «Quitar inválidos» quedan fuera del área desplazable")


def TestEscenarioFocoConTecladoSobreUnaFichaOculta():
    """Scenario: Foco con teclado sobre una ficha oculta."""
    ExigirVitest("al enfocar una ficha oculta la desplaza hasta hacerla visible")


def TestEscenarioVolverPorDebajoDelMaximo():
    """Scenario: Volver por debajo del máximo."""
    ExigirVitest("al volver al máximo o por debajo libera la altura")


def TestEscenarioMaximoTomadoDeLaConfiguracion():
    """Scenario: Máximo tomado de la configuración."""
    configuracion = ConfiguracionApp.Cargar()
    presentacion = PresentacionSelector.DesdeConfiguracion(configuracion)
    declarado = configuracion.ObtenerAtributo("presentacion_selector")["fichas_visibles_sin_desplazamiento"]
    assert presentacion.fichas_visibles_sin_desplazamiento == declarado
    ExigirVitest(
        "toma el máximo de la propiedad, que llega de las reglas servidas",
        "el máximo de fichas visibles llega desde las reglas servidas a principals y objetos",
    )
