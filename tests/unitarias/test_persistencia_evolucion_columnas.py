"""Evolución idempotente de columnas (change `fronted-mejorado-revocar`, tarea 3.1).

Delta de `app-persistence` «Evolución idempotente de columnas» (design.md
D5): al inicializar la persistencia se añaden, como anulables, solo las
columnas declaradas que faltan en una tabla existente; con todas presentes no
se modifica la tabla, y un fallo es un error explícito que nombra la tabla.
"""

import pytest

from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.persistencia.ddl import (
    COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS,
    DEFINICION_BITACORA_EVENTOS,
    Columna,
    ConstructorDdl,
    DefinicionTabla,
    NombresDeColumnasDescritas,
)
from control_accesos.persistencia.errores import ErrorInicializacionPersistencia
from control_accesos.persistencia.inicializador import InicializadorPersistencia

TABLA = DefinicionTabla(
    nombre="tabla_demo",
    columnas=(
        Columna("id", "STRING", nullable=False),
        Columna("nombre", "STRING"),
        Columna("operacion", "STRING"),
        Columna("privilegio", "STRING"),
    ),
    cluster_por=("id",),
    comentario="demo",
    claves_primarias=("id",),
)


def _Describir(*nombres):
    """Filas de DESCRIBE TABLE como las devuelve la Statement Execution API."""
    filas = [[nombre, "string", None] for nombre in nombres]
    return filas + [["", "", ""], ["# Clustering Information", "", ""], ["# col_name", "data_type", "comment"], ["id", "string", None]]


class SesionDescribe:
    """Sesión doble: responde DESCRIBE con columnas fijas y registra todo."""

    def __init__(self, columnas_por_tabla, fallar_alter=False):
        self.columnas_por_tabla = columnas_por_tabla
        self.fallar_alter = fallar_alter
        self.sentencias = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        if sentencia.startswith("DESCRIBE TABLE"):
            nombre = sentencia.split()[-1].split(".")[-1]
            return _Describir(*self.columnas_por_tabla.get(nombre, ()))
        if sentencia.startswith("ALTER TABLE") and self.fallar_alter:
            raise RuntimeError("PERMISSION_DENIED: User does not have MODIFY on Table")
        return []


def _Configuracion(tmp_path):
    ruta = tmp_path / "app_properties.json"
    ruta.write_text('{"catalogo": "control"}', encoding="utf-8")
    return ConfiguracionApp.Cargar(ruta_archivo=ruta)


def TestNombresDeColumnasIgnoraLasSeccionesDeDescribe():
    assert NombresDeColumnasDescritas(_Describir("id", "nombre")) == ("id", "nombre")


def TestSentenciaAgregaSoloLasColumnasFaltantes():
    sentencia = ConstructorDdl("control").DdlAgregarColumnas(TABLA, ("id", "nombre"))
    assert sentencia == (
        "ALTER TABLE control.control_acceso_app.tabla_demo ADD COLUMNS (operacion STRING, privilegio STRING)"
    )


def TestSinColumnasFaltantesNoHaySentencia():
    assert ConstructorDdl("control").DdlAgregarColumnas(TABLA, ("id", "nombre", "operacion", "privilegio")) is None


def TestColumnaPresenteSinDistinguirMayusculas():
    assert ConstructorDdl("control").DdlAgregarColumnas(TABLA, ("ID", "Nombre", "OPERACION", "privilegio")) is None


def TestColumnaFaltanteNoAnulableSeRechaza():
    """La evolución solo añade columnas anulables (los registros previos quedan sin valor)."""
    with pytest.raises(ValueError, match="anulable"):
        ConstructorDdl("control").DdlAgregarColumnas(TABLA, ("nombre", "operacion", "privilegio"))


def TestBitacoraEventosDeclaraLasColumnasEstructuradasAnulables():
    nombres = [columna.nombre for columna in COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS]
    assert nombres == [
        "operacion",
        "principal",
        "tipo_principal",
        "objeto",
        "tipo_objeto",
        "privilegio",
        "identidad_ejecucion",
        "origen_privilegio",
    ]
    assert all(columna.nullable and columna.tipo == "STRING" for columna in COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS)
    assert DEFINICION_BITACORA_EVENTOS.columnas[-len(nombres):] == COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS


def TestInicializadorAgregaLasFaltantes(tmp_path):
    sesion = SesionDescribe({"tabla_demo": ("id", "nombre")})
    InicializadorPersistencia(sesion, _Configuracion(tmp_path), definiciones=(TABLA,)).Inicializar()
    assert sesion.sentencias[-1].startswith("ALTER TABLE control.control_acceso_app.tabla_demo ADD COLUMNS")


def TestInicializadorIdempotenteConColumnasPresentes(tmp_path):
    sesion = SesionDescribe({"tabla_demo": ("id", "nombre", "operacion", "privilegio")})
    InicializadorPersistencia(sesion, _Configuracion(tmp_path), definiciones=(TABLA,)).Inicializar()
    assert not any(s.startswith("ALTER") for s in sesion.sentencias)


def TestInicializadorSinDescripcionNoAlteraNada(tmp_path):
    """Si DESCRIBE no devuelve columnas, no se altera la tabla a ciegas."""
    sesion = SesionDescribe({})
    InicializadorPersistencia(sesion, _Configuracion(tmp_path), definiciones=(TABLA,)).Inicializar()
    assert not any(s.startswith("ALTER") for s in sesion.sentencias)


def TestFalloAlEvolucionarEsExplicito(tmp_path):
    sesion = SesionDescribe({"tabla_demo": ("id", "nombre")}, fallar_alter=True)
    with pytest.raises(ErrorInicializacionPersistencia) as error:
        InicializadorPersistencia(sesion, _Configuracion(tmp_path), definiciones=(TABLA,)).Inicializar()
    assert "control.control_acceso_app.tabla_demo" in str(error.value)
    assert "PERMISSION_DENIED" in str(error.value)
