"""Pruebas unitarias del almacén de previsualizaciones (tarea 5.2).

Change `fronted-mejorado-base`, design.md D5 (decisión del humano: opción A,
memoria del servidor). Requisito modificado de `grant-management-ui`,
«Confirmación explícita y revalidación al ejecutar».

El almacén conserva en memoria, por llamante, las previsualizaciones vigentes
entre la petición que previsualiza y la que confirma:

- cada previsualización tiene un identificador opaco y aleatorio;
- solo la confirma el llamante que la obtuvo;
- caduca a los minutos configurados;
- es de un solo uso, también ante confirmaciones simultáneas;
- hay un tope por llamante: al superarlo se descarta la más antigua;
- las vencidas se purgan.

No guarda credenciales: solo huella, identidad y clasificación.
"""

import threading
from dataclasses import dataclass

import pytest

from control_accesos.api.almacen_previsualizaciones import AlmacenPrevisualizaciones
from control_accesos.configuracion import ConfiguracionApp

LLAMANTE_A = "ana@empresa.com"
LLAMANTE_B = "beto@empresa.com"
HUELLA = "usuario:grupo-a|tabla_delta:ventas.core.clientes|SELECT"
OTRA_HUELLA = "usuario:grupo-a|tabla_delta:ventas.core.pedidos|SELECT"


@dataclass(frozen=True)
class ClasificacionFalsa:
    """Clasificación de pre-flight con ítems ejecutables y bloqueados."""

    items_ejecutables: tuple = ("item-1",)
    items_bloqueados: tuple = ()


class RelojFalso:
    """Reloj monotónico controlable (segundos)."""

    def __init__(self):
        self.segundos = 1000.0

    def __call__(self):
        return self.segundos

    def Avanzar(self, segundos):
        self.segundos += segundos


def _Almacen(minutos=15, maximo=5, reloj=None):
    return AlmacenPrevisualizaciones(
        minutos_vigencia=minutos, maximo_por_llamante=maximo, reloj=reloj or RelojFalso()
    )


def TestGuardarDevuelveIdentificadorOpacoYAleatorio():
    """Cada previsualización recibe un identificador distinto y no predecible."""
    almacen = _Almacen()

    identificadores = {almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa()) for _ in range(5)}

    assert len(identificadores) == 5
    for identificador in identificadores:
        assert len(identificador) >= 22
        assert HUELLA not in identificador and LLAMANTE_A not in identificador


def TestConfirmacionValidaUnaSolaVez():
    """La primera confirmación vigente devuelve la clasificación; la segunda no."""
    almacen = _Almacen()
    clasificacion = ClasificacionFalsa()
    identificador = almacen.Guardar(LLAMANTE_A, HUELLA, clasificacion)

    assert almacen.Confirmar(LLAMANTE_A, identificador, HUELLA) is clasificacion
    assert almacen.Confirmar(LLAMANTE_A, identificador, HUELLA) is None


def TestConfirmacionDeOtroLlamante():
    """Una previsualización solo la confirma el llamante que la obtuvo."""
    almacen = _Almacen()
    identificador = almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())

    assert almacen.Confirmar(LLAMANTE_B, identificador, HUELLA) is None
    # Y sigue vigente para su dueño.
    assert almacen.Confirmar(LLAMANTE_A, identificador, HUELLA) is not None


def TestConfirmacionConHuellaDistinta():
    """Si la selección cambió, la previsualización no se confirma."""
    almacen = _Almacen()
    identificador = almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())

    assert almacen.Confirmar(LLAMANTE_A, identificador, OTRA_HUELLA) is None


def TestIdentificadorDesconocido():
    """Un identificador inexistente (por ejemplo, tras un reinicio) no confirma."""
    almacen = _Almacen()

    assert almacen.Confirmar(LLAMANTE_A, "inventado", HUELLA) is None


def TestSinItemsEjecutablesNoSeConfirma():
    """Una previsualización con todo bloqueado no se puede confirmar."""
    almacen = _Almacen()
    identificador = almacen.Guardar(
        LLAMANTE_A, HUELLA, ClasificacionFalsa(items_ejecutables=(), items_bloqueados=("b",))
    )

    assert almacen.Confirmar(LLAMANTE_A, identificador, HUELLA) is None


def TestCaducidadConfigurable():
    """Una previsualización caduca al superar los minutos de vigencia."""
    reloj = RelojFalso()
    almacen = _Almacen(minutos=10, reloj=reloj)
    vigente = almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())
    caducada = almacen.Guardar(LLAMANTE_A, OTRA_HUELLA, ClasificacionFalsa())

    reloj.Avanzar(9 * 60)
    assert almacen.Confirmar(LLAMANTE_A, vigente, HUELLA) is not None

    reloj.Avanzar(2 * 60)
    assert almacen.Confirmar(LLAMANTE_A, caducada, OTRA_HUELLA) is None


def TestDosPestanasDelMismoLlamante():
    """Dos previsualizaciones del mismo llamante conviven y se confirman por separado."""
    almacen = _Almacen()
    pestana_uno = almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())
    pestana_dos = almacen.Guardar(LLAMANTE_A, OTRA_HUELLA, ClasificacionFalsa())

    assert almacen.Confirmar(LLAMANTE_A, pestana_uno, HUELLA) is not None
    assert almacen.Confirmar(LLAMANTE_A, pestana_dos, OTRA_HUELLA) is not None


def TestConfirmacionesSimultaneasEjecutanUnaVez():
    """Muchas confirmaciones simultáneas de la misma previsualización: una gana."""
    almacen = _Almacen()
    identificador = almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())
    barrera = threading.Barrier(16)
    resultados = []

    def Confirmar():
        barrera.wait()
        resultados.append(almacen.Confirmar(LLAMANTE_A, identificador, HUELLA))

    hilos = [threading.Thread(target=Confirmar) for _ in range(16)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    assert sum(resultado is not None for resultado in resultados) == 1


def TestTopePorLlamanteDescartaLaMasAntigua():
    """Al superar el tope por llamante se descarta la previsualización más antigua."""
    reloj = RelojFalso()
    almacen = _Almacen(maximo=3, reloj=reloj)
    identificadores = []
    for indice in range(4):
        identificadores.append(almacen.Guardar(LLAMANTE_A, f"{HUELLA}-{indice}", ClasificacionFalsa()))
        reloj.Avanzar(1)

    assert almacen.Confirmar(LLAMANTE_A, identificadores[0], f"{HUELLA}-0") is None
    for indice in (1, 2, 3):
        assert almacen.Confirmar(LLAMANTE_A, identificadores[indice], f"{HUELLA}-{indice}") is not None


def TestTopeNoAfectaAOtrosLlamantes():
    """El tope se cuenta por llamante."""
    almacen = _Almacen(maximo=1)
    de_a = almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())
    almacen.Guardar(LLAMANTE_B, HUELLA, ClasificacionFalsa())

    assert almacen.Confirmar(LLAMANTE_A, de_a, HUELLA) is not None


def TestPurgaDeVencidas():
    """Las previsualizaciones vencidas se eliminan de la memoria."""
    reloj = RelojFalso()
    almacen = _Almacen(minutos=1, reloj=reloj)
    almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())
    almacen.Guardar(LLAMANTE_B, HUELLA, ClasificacionFalsa())

    reloj.Avanzar(61)
    almacen.Purgar()

    assert almacen.Cantidad() == 0


def TestGuardarPurgaLasVencidas():
    """Guardar también purga, para que la memoria no crezca sin límite."""
    reloj = RelojFalso()
    almacen = _Almacen(minutos=1, reloj=reloj)
    almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())
    reloj.Avanzar(61)

    almacen.Guardar(LLAMANTE_B, HUELLA, ClasificacionFalsa())

    assert almacen.Cantidad() == 1


def TestNoGuardaCredenciales():
    """El almacén no expone tokens: solo recibe identidad, huella y clasificación."""
    almacen = _Almacen()
    almacen.Guardar(LLAMANTE_A, HUELLA, ClasificacionFalsa())

    assert "token" not in repr(vars(almacen)).lower()


@pytest.mark.parametrize(("minutos", "maximo"), [(0, 5), (-1, 5), (15, 0), ("15", 5), (15, True)])
def TestParametrosInvalidos(minutos, maximo):
    """Vigencia y tope deben ser enteros positivos."""
    with pytest.raises(ValueError):
        AlmacenPrevisualizaciones(minutos_vigencia=minutos, maximo_por_llamante=maximo)


def TestDesdeConfiguracion():
    """El almacén toma vigencia y tope del archivo de propiedades."""
    configuracion = ConfiguracionApp.Cargar()

    almacen = AlmacenPrevisualizaciones.DesdeConfiguracion(configuracion)

    assert almacen.minutos_vigencia == configuracion.ObtenerAtributo("minutos_vigencia_previsualizacion")
    assert almacen.maximo_por_llamante == configuracion.ObtenerAtributo(
        "maximo_previsualizaciones_por_llamante"
    )
