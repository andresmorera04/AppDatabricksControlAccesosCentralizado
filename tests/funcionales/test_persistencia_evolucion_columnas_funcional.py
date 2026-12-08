"""Evolución de columnas sobre una tabla delta real con Spark local (tarea 3.1).

Escenarios del delta de `app-persistence`: una tabla existente con datos gana
las columnas declaradas que le faltan, sus registros previos siguen
consultables con las columnas nuevas sin valor, la re-ejecución no la
modifica y sus propiedades delta se conservan.
"""

import json
import uuid

from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.persistencia.ddl import (
    PROPIEDADES_DELTA_OBLIGATORIAS,
    Columna,
    ConstructorDdl,
    DefinicionTabla,
)
from control_accesos.persistencia.inicializador import InicializadorPersistencia

CATALOGO_LOCAL = "spark_catalog"


def _Definicion(nombre, con_nuevas):
    columnas = [Columna("id", "STRING", nullable=False), Columna("accion", "STRING")]
    if con_nuevas:
        columnas += [Columna("operacion", "STRING"), Columna("privilegio", "STRING")]
    return DefinicionTabla(
        nombre=nombre,
        columnas=tuple(columnas),
        cluster_por=("id",),
        comentario="Tabla de prueba de evolucion",
        claves_primarias=("id",),
    )


def _Configuracion(tmp_path):
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps({"catalogo": CATALOGO_LOCAL}), encoding="utf-8")
    return ConfiguracionApp.Cargar(ruta_archivo=ruta)


def TestTablaConDatosGanaLasColumnasYConservaRegistrosYPropiedades(sesion_spark, tmp_path):
    configuracion = _Configuracion(tmp_path)
    nombre = f"evolucion_{uuid.uuid4().hex[:8]}"
    original = _Definicion(nombre, con_nuevas=False)
    InicializadorPersistencia(sesion_spark, configuracion, definiciones=(original,)).Inicializar()
    calificado = ConstructorDdl(CATALOGO_LOCAL).NombreTablaCalificado(original)
    sesion_spark.sql(f"INSERT INTO {calificado} VALUES ('e1', 'otorgar_privilegios')")

    evolucionada = _Definicion(nombre, con_nuevas=True)
    InicializadorPersistencia(sesion_spark, configuracion, definiciones=(evolucionada,)).Inicializar()

    tabla = sesion_spark.table(calificado)
    assert tabla.columns == ["id", "accion", "operacion", "privilegio"]
    fila = tabla.collect()[0]
    assert (fila["id"], fila["accion"], fila["operacion"], fila["privilegio"]) == (
        "e1",
        "otorgar_privilegios",
        None,
        None,
    )
    propiedades = {
        fila["key"]: fila["value"] for fila in sesion_spark.sql(f"SHOW TBLPROPERTIES {calificado}").collect()
    }
    for clave, valor in PROPIEDADES_DELTA_OBLIGATORIAS:
        assert propiedades.get(clave) == valor
    detalle = sesion_spark.sql(f"DESCRIBE DETAIL {calificado}").collect()[0]
    assert list(detalle["clusteringColumns"]) == ["id"]

    # Re-ejecución con las columnas ya presentes: sin error y sin cambios.
    version_antes = sesion_spark.sql(f"DESCRIBE HISTORY {calificado}").count()
    InicializadorPersistencia(sesion_spark, configuracion, definiciones=(evolucionada,)).Inicializar()
    assert sesion_spark.sql(f"DESCRIBE HISTORY {calificado}").count() == version_antes
