"""Pruebas de aceptación del capability `audit-logging`.

Trazabilidad 1:1 con los escenarios del spec
`openspec/changes/persistencia-bitacora/specs/audit-logging/spec.md`:

- Registro de eventos generales con usuario:
  - Evento con usuario identificado -> TestEscenarioEventoConUsuarioIdentificado
  - Evento sin identidad de usuario disponible -> TestEscenarioEventoSinIdentidadDeUsuarioDisponible
  - Actividad completa consultable -> TestEscenarioActividadCompletaConsultable
- Registro de errores con detalle estructurado:
  - Error controlado registrado con detalle estructurado -> TestEscenarioErrorControladoRegistradoConDetalleEstructurado
  - Detalle del error consultable por campos -> TestEscenarioDetalleDelErrorConsultablePorCampos
- Bitácoras como tablas delta del esquema dedicado:
  - Creación idempotente de las bitácoras -> TestEscenarioCreacionIdempotenteDeLasBitacoras
  - Escritura masiva de eventos -> TestEscenarioEscrituraMasivaDeEventos
- Degradación controlada ante fallo de la propia bitácora:
  - Fallo al escribir la bitácora de errores -> TestEscenarioFalloAlEscribirLaBitacoraDeErrores

- Detalle por ítem en las solicitudes 1 a 1 (delta del change
  `fronted-mejorado-base`, `openspec/changes/fronted-mejorado-base/specs/audit-logging/spec.md`):
  - Solicitud 1 a 1 con varios privilegios -> TestEscenarioSolicitud1A1ConVariosPrivilegios
  - Ítem bloqueado o fallido en una solicitud 1 a 1 -> TestEscenarioItemBloqueadoOFallidoEnUnaSolicitud1A1
  - Solicitud 1 a 1 sin identidad de usuario -> TestEscenarioSolicitud1A1SinIdentidadDeUsuario

- Delta del change `fronted-mejorado-revocar`
  (`openspec/changes/fronted-mejorado-revocar/specs/audit-logging/spec.md`):
  - Registro estructurado de otorgamientos y revocaciones:
    - Revocación registrada -> TestEscenarioRevocacionRegistrada
    - Otorgamiento registrado con datos estructurados -> TestEscenarioOtorgamientoRegistradoConDatosEstructurados
    - Consulta por principal -> TestEscenarioConsultaPorPrincipal
    - Eventos anteriores intactos -> TestEscenarioEventosAnterioresIntactos
  - El usuario llamante como otorgante registrado:
    - Otorgamiento en el plano de control con la identidad de la App
      -> TestEscenarioOtorgamientoEnElPlanoDeControlConLaIdentidadDeLaApp
    - Revocación en el plano de control con la identidad de la App
      -> TestEscenarioRevocacionEnElPlanoDeControlConLaIdentidadDeLaApp
    - Operación en el plano de datos -> TestEscenarioOperacionEnElPlanoDeDatos
    - Consulta de quién otorgó en el plano de control -> TestEscenarioConsultaDeQuienOtorgoEnElPlanoDeControl
  - Origen del privilegio revocado:
    - Revocación de un privilegio externo -> TestEscenarioRevocacionDeUnPrivilegioExterno
    - Revocación de un privilegio otorgado por la App -> TestEscenarioRevocacionDeUnPrivilegioOtorgadoPorLaApp
  - Revocaciones no completadas registradas con su resultado:
    - Revocación rechazada por falta de autoridad -> TestEscenarioRevocacionRechazadaPorFaltaDeAutoridad
    - Privilegio que ya no estaba vigente -> TestEscenarioPrivilegioQueYaNoEstabaVigente
    - Ítem bloqueado en la clasificación previa -> TestEscenarioItemBloqueadoEnLaClasificacionPrevia
    - Fallo de bitácora tras revocar -> TestEscenarioFalloDeBitacoraTrasRevocar
  - Evento consolidado del lote de revocación:
    - Lote con resultado mixto -> TestEscenarioLoteConResultadoMixto
    - Revocación de un solo ítem -> TestEscenarioRevocacionDeUnSoloItem

Las pruebas con escritura corren contra Spark local con Delta (fixture
`sesion_spark`) sobre el catálogo local `spark_catalog`; el escenario de
degradación usa destino simulado y no requiere Spark.
"""

import json
from datetime import datetime

import pytest
from pyspark.sql.types import StringType, StructField, StructType, TimestampType

from control_accesos.bitacora.escritores import (
    BitacoraErrores,
    BitacoraEventos,
)
from control_accesos.bitacora.modelos import EventoBitacora
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.persistencia.capa_persistencia import CapaPersistencia
from control_accesos.persistencia.ddl import ESQUEMA_APLICACION
from control_accesos.persistencia.errores import ErrorEscrituraPersistencia
from control_accesos.persistencia.inicializador import InicializadorPersistencia

# Catálogo local y tablas calificadas de las bitácoras.
CATALOGO_LOCAL = "spark_catalog"
TABLA_EVENTOS = f"{CATALOGO_LOCAL}.{ESQUEMA_APLICACION}.bitacora_eventos"
TABLA_ERRORES = f"{CATALOGO_LOCAL}.{ESQUEMA_APLICACION}.bitacora_errores"

# Esquema simulado de la bitácora de errores para el escenario de degradación
# (pyspark.sql.types es Python puro: no requiere JVM ni sesión Spark).
ESQUEMA_ERRORES_SIMULADO = StructType(
    [
        StructField("id_error", StringType(), False),
        StructField("marca_tiempo", TimestampType(), False),
        StructField("usuario", StringType(), True),
        StructField("modulo", StringType(), False),
        StructField("detalle", StringType(), False),
    ]
)


def CrearConfiguracionLocal(tmp_path):
    """Crea una configuración de aceptación apuntando al catálogo local.

    Args:
        tmp_path (Path): directorio temporal de la prueba.

    Returns:
        ConfiguracionApp: configuración con `catalogo = spark_catalog`.
    """
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(
        json.dumps({"catalogo": CATALOGO_LOCAL}), encoding="utf-8"
    )
    return ConfiguracionApp.Cargar(ruta_archivo=ruta)


def PrepararBitacoras(sesion_spark, tmp_path):
    """Inicializa la persistencia y devuelve los dos escritores de bitácora.

    Args:
        sesion_spark: sesión Spark local de la corrida.
        tmp_path (Path): directorio temporal de la prueba.

    Returns:
        tuple: (bitacora_eventos, bitacora_errores, inicializador).
    """
    configuracion = CrearConfiguracionLocal(tmp_path)
    inicializador = InicializadorPersistencia(
        sesion=sesion_spark, configuracion=configuracion
    )
    inicializador.Inicializar()
    capa = CapaPersistencia(sesion=sesion_spark, configuracion=configuracion)
    return (
        BitacoraEventos(sesion=sesion_spark, capa=capa),
        BitacoraErrores(sesion=sesion_spark, capa=capa),
        inicializador,
    )


def OperacionQueFalla():
    """Operación de aceptación que siempre falla con un error reconocible.

    Raises:
        PermissionError: error provocado con mensaje reconocible, lanzado de
            verdad (con traza real generada por el intérprete).
    """
    raise PermissionError("privilegios insuficientes sobre el catalogo")


def TestEscenarioEventoConUsuarioIdentificado(sesion_spark, tmp_path):
    """Escenario: Evento con usuario identificado.

    WHEN ocurre un evento provocado por un usuario cuya identidad está
         disponible
    THEN el sistema registra el evento con ese usuario, la acción, el detalle,
         el resultado y su marca de tiempo.
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)

    evento = bitacora_eventos.Registrar(
        accion="otorgar_select",
        usuario="andresmorera04@gmail.com",
        detalle="grant 1 a 1 sobre tabla del catalogo control",
        resultado="otorgado",
        marca_tiempo=datetime(2026, 5, 1, 9, 0, 0),
    )

    fila = sesion_spark.sql(
        f"SELECT * FROM {TABLA_EVENTOS} WHERE id_evento = '{evento.id_evento}'"
    ).collect()[0]
    assert fila.usuario == "andresmorera04@gmail.com"
    assert fila.accion == "otorgar_select"
    assert fila.detalle == "grant 1 a 1 sobre tabla del catalogo control"
    assert fila.resultado == "otorgado"
    assert fila.marca_tiempo == datetime(2026, 5, 1, 9, 0, 0)


def TestEscenarioEventoSinIdentidadDeUsuarioDisponible(sesion_spark, tmp_path):
    """Escenario: Evento sin identidad de usuario disponible.

    WHEN ocurre un evento antes de que exista identidad on-behalf-of
    THEN el sistema registra el evento con el campo de usuario explícitamente
         sin valor, sin rechazar el evento.
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)

    # Sin usuario: la identidad OBO llega en C3; el evento NO se rechaza.
    evento = bitacora_eventos.Registrar(
        accion="inicializar_persistencia", resultado="ok"
    )

    fila = sesion_spark.sql(
        f"SELECT usuario FROM {TABLA_EVENTOS} "
        f"WHERE id_evento = '{evento.id_evento}'"
    ).collect()[0]
    assert fila.usuario is None, (
        "El usuario debe quedar explícitamente sin valor (nulo), nunca con un "
        "marcador hardcodeado"
    )


def TestEscenarioActividadCompletaConsultable(sesion_spark, tmp_path):
    """Escenario: Actividad completa consultable.

    WHEN se consulta la bitácora tras varias acciones de la aplicación
    THEN cada acción figura como un evento con su usuario, acción, detalle,
         resultado y marca de tiempo, ordenables cronológicamente.
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)

    # Tres acciones registradas fuera de orden cronológico.
    acciones = [
        ("accion_tardia", datetime(2026, 5, 2, 12, 0, 0)),
        ("accion_temprana", datetime(2026, 5, 2, 8, 0, 0)),
        ("accion_media", datetime(2026, 5, 2, 10, 0, 0)),
    ]
    eventos = [
        bitacora_eventos.Registrar(
            accion=accion,
            usuario="usuario_demo",
            detalle=f"detalle de {accion}",
            resultado="ok",
            marca_tiempo=marca,
        )
        for accion, marca in acciones
    ]

    lista_ids = ", ".join(f"'{e.id_evento}'" for e in eventos)
    filas = sesion_spark.sql(
        f"SELECT accion, usuario, detalle, resultado, marca_tiempo "
        f"FROM {TABLA_EVENTOS} WHERE id_evento IN ({lista_ids}) "
        f"ORDER BY marca_tiempo ASC"
    ).collect()

    assert [fila.accion for fila in filas] == [
        "accion_temprana",
        "accion_media",
        "accion_tardia",
    ]
    for fila in filas:
        assert fila.usuario == "usuario_demo"
        assert fila.resultado == "ok"
        assert fila.detalle == f"detalle de {fila.accion}"


def TestEscenarioErrorControladoRegistradoConDetalleEstructurado(
    sesion_spark, tmp_path
):
    """Escenario: Error controlado registrado con detalle estructurado.

    WHEN una operación falla y el error es capturado por try/except
    THEN el sistema lo registra con el detalle STRUCT poblado con tipo de
         excepción, mensaje, traza y contexto.
    """
    _, bitacora_errores, _ = PrepararBitacoras(sesion_spark, tmp_path)

    try:
        OperacionQueFalla()
    except PermissionError as excepcion:
        registro = bitacora_errores.Registrar(
            excepcion=excepcion,
            modulo="canal_datos",
            usuario="usuario_demo",
            contexto="otorgando SELECT sobre tabla del catalogo control",
            marca_tiempo=datetime(2026, 5, 3, 15, 30, 0),
        )

    fila = sesion_spark.sql(
        f"SELECT * FROM {TABLA_ERRORES} WHERE id_error = '{registro.id_error}'"
    ).collect()[0]
    assert fila.modulo == "canal_datos"
    assert fila.usuario == "usuario_demo"
    assert fila.detalle.tipo_excepcion == "PermissionError"
    assert fila.detalle.mensaje == "privilegios insuficientes sobre el catalogo"
    assert "OperacionQueFalla" in fila.detalle.traza
    assert fila.detalle.contexto == (
        "otorgando SELECT sobre tabla del catalogo control"
    )


def TestEscenarioDetalleDelErrorConsultablePorCampos(sesion_spark, tmp_path):
    """Escenario: Detalle del error consultable por campos.

    WHEN se consulta el detalle de un error registrado
    THEN cada componente del STRUCT es accesible de forma independiente.
    """
    _, bitacora_errores, _ = PrepararBitacoras(sesion_spark, tmp_path)

    try:
        OperacionQueFalla()
    except PermissionError as excepcion:
        registro = bitacora_errores.Registrar(
            excepcion=excepcion, modulo="pre_flight", contexto="validando"
        )

    fila = sesion_spark.sql(
        f"SELECT detalle.tipo_excepcion AS tipo, detalle.mensaje AS mensaje, "
        f"detalle.traza AS traza, detalle.contexto AS contexto "
        f"FROM {TABLA_ERRORES} WHERE id_error = '{registro.id_error}'"
    ).collect()[0]

    assert fila.tipo == "PermissionError"
    assert fila.mensaje == "privilegios insuficientes sobre el catalogo"
    assert "OperacionQueFalla" in fila.traza
    assert fila.contexto == "validando"


def TestEscenarioCreacionIdempotenteDeLasBitacoras(sesion_spark, tmp_path):
    """Escenario: Creación idempotente de las bitácoras.

    WHEN se inicializa la persistencia y las tablas de bitácora ya existen
    THEN la inicialización completa sin error y los registros históricos
         permanecen intactos.
    """
    bitacora_eventos, _, inicializador = PrepararBitacoras(
        sesion_spark, tmp_path
    )

    # Registro histórico previo a la re-inicialización.
    evento = bitacora_eventos.Registrar(
        accion="historico_previo", resultado="ok"
    )

    # Re-inicialización con las bitácoras ya creadas y con datos.
    inicializador.Inicializar()

    presentes = sesion_spark.sql(
        f"SELECT COUNT(*) FROM {TABLA_EVENTOS} "
        f"WHERE id_evento = '{evento.id_evento}'"
    ).collect()[0][0]
    assert presentes == 1, "Los registros históricos deben permanecer intactos"


def TestEscenarioEscrituraMasivaDeEventos(sesion_spark, tmp_path):
    """Escenario: Escritura masiva de eventos.

    WHEN se solicita registrar un lote de varios eventos
    THEN el sistema los escribe en una operación masiva, sin ciclos por fila.
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)

    lote = tuple(
        EventoBitacora(
            accion=f"accion_masiva_{indice}",
            usuario="usuario_demo",
            resultado="ok",
            marca_tiempo=datetime(2026, 5, 4, 8, 0, indice),
        )
        for indice in range(10)
    )

    registrados = bitacora_eventos.RegistrarLote(lote)

    assert len(registrados) == 10
    lista_ids = ", ".join(f"'{e.id_evento}'" for e in registrados)
    escritos = sesion_spark.sql(
        f"SELECT COUNT(*) FROM {TABLA_EVENTOS} WHERE id_evento IN ({lista_ids})"
    ).collect()[0][0]
    assert escritos == 10, "El lote completo debe escribirse en la operación"


class TablaSimulada:
    """Tabla simulada que solo expone su esquema (escenario de degradación)."""

    def __init__(self, esquema):
        self.schema = esquema


class SesionSimulada:
    """Sesión simulada para el escenario de degradación (sin Spark real)."""

    def table(self, nombre_calificado):
        return TablaSimulada(ESQUEMA_ERRORES_SIMULADO)

    def createDataFrame(self, filas, esquema):
        return object()


class CapaSimuladaCaida:
    """Capa de persistencia simulada cuya escritura falla siempre."""

    def __init__(self):
        self.intentos = 0

    def NombreTablaCalificado(self, nombre_tabla):
        return f"simulado.{ESQUEMA_APLICACION}.{nombre_tabla}"

    def EscribirConIntegridad(self, marco, nombre_tabla, claves_primarias=()):
        self.intentos += 1
        raise ErrorEscrituraPersistencia("tabla de errores inaccesible")


def TestEscenarioFalloAlEscribirLaBitacoraDeErrores(capsys):
    """Escenario: Fallo al escribir la bitácora de errores.

    WHEN el registro de un error en la bitácora de errores falla por causa
         externa
    THEN el sistema deja constancia visible del fallo en la salida local y la
         ejecución continúa sin excepción no controlada ni reintentos
         recursivos.
    """
    capa_caida = CapaSimuladaCaida()
    bitacora_errores = BitacoraErrores(
        sesion=SesionSimulada(), capa=capa_caida
    )

    try:
        OperacionQueFalla()
    except PermissionError as excepcion:
        # NO debe propagar excepción: la ejecución principal continúa.
        registro = bitacora_errores.Registrar(
            excepcion=excepcion, modulo="canal_datos", contexto="otorgando"
        )

    assert registro.detalle.tipo_excepcion == "PermissionError"
    salida_local = capsys.readouterr().err
    assert "tabla de errores inaccesible" in salida_local, (
        "El fallo debe quedar visible en la salida local (stderr)"
    )
    assert capa_caida.intentos == 1, (
        "No debe haber reintentos recursivos: exactamente un intento de "
        "escritura fallido"
    )


# ===================================================================== #
# Detalle por ítem en las solicitudes 1 a 1 (AÑADIDO por el change
# `fronted-mejorado-base`, tarea 10.9; hallazgo 3 de la prueba de uso real).
# Recorre el pipeline real con canales simulados y un escritor espía.
# ===================================================================== #

from control_accesos.canales.simulados.canales_simulados import (  # noqa: E402
    CanalControlSimulado,
    CanalDatosSimulado,
    EscenarioSimulacion,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal  # noqa: E402
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal  # noqa: E402
from control_accesos.pipeline.pipeline_grants import PipelineGrants  # noqa: E402

GRUPO_1A1 = Principal("Desarrollador", TipoPrincipal.GRUPO)
VISTA_1A1 = ObjetoSecurable("oro.lab1.resumen_integral_cliente", TipoObjeto.VISTA_MATERIALIZADA)


class _EscritorEventosEspia:
    def __init__(self):
        self.eventos = []

    def Registrar(self, accion, usuario=None, detalle=None, resultado=None):
        self.eventos.append({"accion": accion, "usuario": usuario, "detalle": detalle, "resultado": resultado})


class _Llamante:
    usuario_bitacora = "ana@empresa.com"


def _Otorgar1A1(privilegios, identidad=_Llamante(), canal_datos=None):
    escritor = _EscritorEventosEspia()
    reporte = PipelineGrants(
        canal_datos=canal_datos or CanalDatosSimulado(),
        canal_control=CanalControlSimulado(),
        identidad_llamante=identidad,
        registrador_eventos=escritor,
    ).ProcesarDesdeEntradas(principal=GRUPO_1A1, privilegios=privilegios, objeto=VISTA_1A1)
    return reporte, escritor.eventos


def TestEscenarioSolicitud1A1ConVariosPrivilegios():
    """Scenario: Solicitud 1 a 1 con varios privilegios."""
    privilegios = ["READ METADATA", "SELECT", "REFRESH"]

    _, eventos = _Otorgar1A1(privilegios)

    *por_item, consolidado = eventos
    assert [e["detalle"].split(" - ")[:4] for e in por_item] == [
        ["Desarrollador", privilegio, VISTA_1A1.identificador, "otorgado"] for privilegio in privilegios
    ]
    assert all(e["usuario"] == "ana@empresa.com" for e in eventos)
    assert consolidado["detalle"].startswith("3 ítem(s) procesado(s): otorgado=3")


def TestEscenarioItemBloqueadoOFallidoEnUnaSolicitud1A1():
    """Scenario: Ítem bloqueado o fallido en una solicitud 1 a 1."""
    canal = CanalDatosSimulado()
    canal.ConfigurarEscenario(ItemGrant(GRUPO_1A1, "SELECT", VISTA_1A1), EscenarioSimulacion.OBJETO_INEXISTENTE)

    reporte, eventos = _Otorgar1A1(["READ METADATA", "SELECT"], canal_datos=canal)

    *por_item, consolidado = eventos
    assert [e["resultado"] for e in por_item] == [linea.estado.value for linea in reporte.lineas]
    assert [e["resultado"] for e in por_item] == ["otorgado", "fallido"]
    assert "fallido=1" in consolidado["detalle"] and "otorgado=1" in consolidado["detalle"]


def TestEscenarioSolicitud1A1SinIdentidadDeUsuario():
    """Scenario: Solicitud 1 a 1 sin identidad de usuario."""
    _, eventos = _Otorgar1A1(["SELECT"], identidad=None)

    assert len(eventos) == 2
    assert all(evento["usuario"] is None for evento in eventos)



# ===================================================================== #
# Registro estructurado de otorgamientos y revocaciones, usuario llamante
# como otorgante, origen del privilegio, revocaciones no completadas y
# evento consolidado (change fronted-mejorado-revocar)
# Delta `openspec/changes/fronted-mejorado-revocar/specs/audit-logging/spec.md`
# (tarea 8.1). Recorren los pipelines reales de otorgamiento y revocación con
# canales simulados; los escenarios de consulta escriben con `BitacoraEventos`
# en Spark local y leen la tabla por sus campos estructurados.
# ===================================================================== #

import re  # noqa: E402
import sys  # noqa: E402
import uuid  # noqa: E402
from dataclasses import replace  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "tests" / "unitarias") not in sys.path:
    sys.path.insert(0, str(RAIZ / "tests" / "unitarias"))

from pyspark.sql.functions import col, lit  # noqa: E402

from _soporte_revocacion import (  # noqa: E402
    ANA,
    DESARROLLADOR,
    LUIS,
    TABLA,
    WAREHOUSE,
    Canales,
    CrearPreFlight,
    Identidad,
    Item,
    RegistradorErrores,
    RegistradorEventos,
)

from control_accesos.canales.reales.canal_sql_datos import SesionSparkSql  # noqa: E402
from control_accesos.dominio.enumeraciones import EstadoItem  # noqa: E402
from control_accesos.inventario.indice_bitacora import IndiceBitacora, OrigenDeItem  # noqa: E402
from control_accesos.persistencia.ddl import (  # noqa: E402
    COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS,
    DEFINICION_BITACORA_EVENTOS,
    ConstructorDdl,
)
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion  # noqa: E402

# Llamante con autoridad en ambos planos (grupo administrador del plano de control).
ANA_ADMIN = Identidad(grupos=["admins"])
USUARIO_LLAMANTE = "ana@empresa.com"
COMPUTO = ObjetoSecurable("0101-abc", TipoObjeto.COMPUTO_CLASICO)
CAMPOS_ESTRUCTURADOS = [columna.nombre for columna in COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS]


def _Unico(prefijo):
    """Identificador único por prueba (la tabla de eventos es compartida en la sesión)."""
    return f"{prefijo}_{uuid.uuid4().hex[:8]}"


def _PipelineRevocacion(canal_datos, canal_control, bitacora, identidad_ejecucion="app", **opciones):
    """Pipeline real de revocación en modo broker (plano de control con la App)."""
    return PipelineRevocacion(
        canal_datos=canal_datos,
        canal_control=canal_control,
        pre_flight=CrearPreFlight(canal_datos, canal_control),
        registrador_eventos=bitacora,
        identidad_ejecucion=identidad_ejecucion,
        **opciones,
    )


def _PipelineOtorgamiento(canal_datos, canal_control, bitacora, identidad_ejecucion="app"):
    """Pipeline real de otorgamiento en modo broker."""
    return PipelineGrants(
        canal_datos=canal_datos,
        canal_control=canal_control,
        registrador_eventos=bitacora,
        identidad_ejecucion=identidad_ejecucion,
    )


def _PorItem(eventos):
    return [evento for evento in eventos if evento["principal"] is not None]


def _Consolidados(eventos):
    return [evento for evento in eventos if evento["principal"] is None]


def _Filas(sesion_spark, **campos):
    """Eventos de la tabla filtrados SOLO por campos estructurados (sin leer el detalle).

    Usa filtros de DataFrame: en el Spark local con Delta de la suite, las
    consultas con parámetros con nombre (`spark.sql(..., args=...)`) no se
    enlazan (`UNBOUND_SQL_PARAMETER`), limitación del entorno local.
    """
    marco = sesion_spark.table(TABLA_EVENTOS).where(col("objeto").isNotNull())
    for campo, valor in campos.items():
        marco = marco.where(col(campo) == lit(valor))
    return marco.orderBy("marca_tiempo").collect()


class _SesionSqlLocalParametrizada:
    """Sesión SQL de la App sobre el Spark local, con `EjecutarParametrizado`.

    `IndiceBitacora` consulta la bitácora con parámetros con nombre. En el
    Spark local con Delta de la suite esos parámetros no se enlazan
    (`UNBOUND_SQL_PARAMETER`, limitación del entorno local, no del código de
    la App), así que este doble los sustituye por literales de texto escapados
    antes de delegar en `SesionSparkSql`. La consulta y su interpretación
    siguen siendo las reales del índice.
    """

    def __init__(self, sesion_spark):
        self._sesion = SesionSparkSql(sesion_spark)

    def sql(self, sentencia):
        return self._sesion.sql(sentencia)

    def EjecutarParametrizado(self, sentencia, parametros):
        for nombre in sorted(parametros, key=len, reverse=True):
            literal = "'" + str(parametros[nombre]).replace("\\", "\\\\").replace("'", "\\'") + "'"
            sentencia = re.sub(rf":{re.escape(nombre)}\b", lambda _: literal, sentencia)
        return self._sesion.sql(sentencia)


def _OrigenDesdeLaBitacora(sesion_spark):
    """Origen real del privilegio (`OrigenDeItem` + `IndiceBitacora`) sobre la bitácora local."""
    return OrigenDeItem(IndiceBitacora(sesion=_SesionSqlLocalParametrizada(sesion_spark), catalogo=CATALOGO_LOCAL))


def TestEscenarioRevocacionRegistrada(sesion_spark, tmp_path):
    """Scenario: Revocación registrada.

    WHEN se completa una revocación
    THEN la bitácora registra un evento con la operación revocar, el principal, el objeto, el privilegio, el usuario llamante, la identidad de ejecución, el resultado y la marca de tiempo
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)
    grupo = Principal(_Unico("grupo_revocado"), TipoPrincipal.GRUPO)
    item = Item(grupo, "CAN_USE", WAREHOUSE)
    canal_datos, canal_control = Canales(control={WAREHOUSE: [item]})

    reporte = _PipelineRevocacion(canal_datos, canal_control, bitacora_eventos).ProcesarLote([item], ANA_ADMIN)

    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    (fila,) = _Filas(sesion_spark, principal=grupo.identificador)
    assert fila.operacion == "revocar"
    assert fila.principal == grupo.identificador
    assert fila.tipo_principal == "grupo"
    assert fila.objeto == "wh-1"
    assert fila.tipo_objeto == "sql_warehouse"
    assert fila.privilegio == "CAN_USE"
    assert fila.usuario == USUARIO_LLAMANTE
    assert fila.identidad_ejecucion == "app"
    assert fila.resultado == "revocado"
    assert fila.marca_tiempo is not None


def TestEscenarioOtorgamientoRegistradoConDatosEstructurados(sesion_spark, tmp_path):
    """Scenario: Otorgamiento registrado con datos estructurados.

    WHEN se completa un otorgamiento de un ítem, sea de una solicitud 1 a 1 o de un lote
    THEN la bitácora registra un evento con la operación otorgar y el principal, el objeto y el privilegio en campos propios
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)
    grupo_1a1 = Principal(_Unico("grupo_1a1"), TipoPrincipal.GRUPO)
    grupo_lote = Principal(_Unico("grupo_lote"), TipoPrincipal.GRUPO)
    canal_datos, canal_control = Canales()
    pipeline = _PipelineOtorgamiento(canal_datos, canal_control, bitacora_eventos)

    pipeline.ProcesarDesdeEntradas(
        principal=grupo_1a1, privilegios=["SELECT"], objeto=TABLA, identidad_llamante=ANA_ADMIN
    )
    pipeline.ProcesarLoteDesdeEntradas(
        principales=[grupo_lote], privilegios=["SELECT", "MODIFY"], objetos=[TABLA], identidad_llamante=ANA_ADMIN
    )

    for grupo, privilegios in ((grupo_1a1, ["SELECT"]), (grupo_lote, ["SELECT", "MODIFY"])):
        filas = _Filas(sesion_spark, principal=grupo.identificador)
        assert sorted(fila.privilegio for fila in filas) == sorted(privilegios)
        for fila in filas:
            assert fila.operacion == "otorgar"
            assert fila.objeto == TABLA.identificador
            assert fila.tipo_objeto == "tabla_delta"
            assert fila.tipo_principal == "grupo"
            assert fila.resultado == "otorgado"


def TestEscenarioConsultaPorPrincipal(sesion_spark, tmp_path):
    """Scenario: Consulta por principal.

    WHEN se consultan los eventos de un principal
    THEN pueden obtenerse filtrando por el campo de principal, sin interpretar el texto del detalle
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)
    buscado = Principal(_Unico("grupo_buscado"), TipoPrincipal.GRUPO)
    otro = Principal(_Unico("grupo_otro"), TipoPrincipal.GRUPO)
    canal_datos, canal_control = Canales()
    _PipelineOtorgamiento(canal_datos, canal_control, bitacora_eventos).ProcesarLoteDesdeEntradas(
        principales=[buscado, otro], privilegios=["SELECT"], objetos=[TABLA], identidad_llamante=ANA_ADMIN
    )
    item_revocado = Item(buscado, "SELECT", TABLA)
    _PipelineRevocacion(canal_datos, canal_control, bitacora_eventos).ProcesarLote([item_revocado], ANA_ADMIN)

    filas = _Filas(sesion_spark, principal=buscado.identificador)

    assert [(fila.operacion, fila.privilegio, fila.resultado) for fila in filas] == [
        ("otorgar", "SELECT", "otorgado"),
        ("revocar", "SELECT", "revocado"),
    ]
    assert all(fila.principal == buscado.identificador for fila in filas)


def TestEscenarioEventosAnterioresIntactos(sesion_spark, tmp_path):
    """Scenario: Eventos anteriores intactos.

    WHEN se consulta un evento registrado antes de existir los campos estructurados
    THEN el evento conserva su contenido original y sus campos estructurados aparecen sin valor
    """
    configuracion = CrearConfiguracionLocal(tmp_path)
    capa = CapaPersistencia(sesion=sesion_spark, configuracion=configuracion)
    # Tabla con la forma de `bitacora_eventos` ANTERIOR al change (nombre único).
    actual = replace(DEFINICION_BITACORA_EVENTOS, nombre=_Unico("eventos_previos"))
    previa = replace(
        actual, columnas=tuple(c for c in actual.columnas if c not in COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS)
    )
    InicializadorPersistencia(sesion_spark, configuracion, definiciones=(previa,)).Inicializar()
    # El escritor real, apuntando a la tabla previa, escribe solo las columnas de entonces.
    BitacoraPrevia = type("BitacoraPrevia", (BitacoraEventos,), {"definicion": previa})
    evento = BitacoraPrevia(sesion=sesion_spark, capa=capa).Registrar(
        accion="procesar_solicitud_grant",
        usuario=USUARIO_LLAMANTE,
        detalle="Desarrollador - SELECT - control.produccion.ventas - otorgado",
        resultado="otorgado",
        marca_tiempo=datetime(2026, 3, 1, 8, 30, 0),
    )

    # Arranque posterior: la inicialización añade los campos estructurados.
    InicializadorPersistencia(sesion_spark, configuracion, definiciones=(actual,)).Inicializar()

    calificado = ConstructorDdl(CATALOGO_LOCAL).NombreTablaCalificado(actual)
    (fila,) = sesion_spark.sql(f"SELECT * FROM {calificado} WHERE id_evento = '{evento.id_evento}'").collect()
    assert fila.accion == "procesar_solicitud_grant"
    assert fila.usuario == USUARIO_LLAMANTE
    assert fila.detalle == "Desarrollador - SELECT - control.produccion.ventas - otorgado"
    assert fila.resultado == "otorgado"
    assert fila.marca_tiempo == datetime(2026, 3, 1, 8, 30, 0)
    assert all(fila[campo] is None for campo in CAMPOS_ESTRUCTURADOS)


def TestEscenarioOtorgamientoEnElPlanoDeControlConLaIdentidadDeLaApp():
    """Scenario: Otorgamiento en el plano de control con la identidad de la App.

    WHEN un usuario otorga `CAN_USE` sobre un SQL warehouse a un grupo y la operación se ejecuta con la identidad de la App
    THEN el evento registra a ese usuario en el campo de usuario, al grupo como principal y la identidad de ejecución «app»
    """
    bitacora = RegistradorEventos()
    canal_datos, canal_control = Canales()

    reporte = _PipelineOtorgamiento(canal_datos, canal_control, bitacora).ProcesarDesdeEntradas(
        principal=DESARROLLADOR, privilegios=["CAN_USE"], objeto=WAREHOUSE, identidad_llamante=ANA_ADMIN
    )

    assert reporte.lineas[0].estado is EstadoItem.OTORGADO
    (evento,) = _PorItem(bitacora.eventos)
    assert evento["operacion"] == "otorgar"
    assert evento["usuario"] == USUARIO_LLAMANTE
    assert evento["principal"] == "Desarrollador"
    assert evento["tipo_principal"] == "grupo"
    assert evento["objeto"] == "wh-1" and evento["tipo_objeto"] == "sql_warehouse"
    assert evento["privilegio"] == "CAN_USE"
    assert evento["identidad_ejecucion"] == "app"


def TestEscenarioRevocacionEnElPlanoDeControlConLaIdentidadDeLaApp():
    """Scenario: Revocación en el plano de control con la identidad de la App.

    WHEN un usuario revoca un permiso sobre un cómputo y la operación se ejecuta con la identidad de la App
    THEN el evento registra a ese usuario en el campo de usuario y la identidad de ejecución «app», y no registra al service principal como quien revoca
    """
    item = Item(LUIS, "CAN_RESTART", COMPUTO)
    canal_datos, canal_control = Canales(control={COMPUTO: [item]})
    bitacora = RegistradorEventos()

    reporte = _PipelineRevocacion(canal_datos, canal_control, bitacora).ProcesarLote([item], ANA_ADMIN)

    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    (evento,) = _PorItem(bitacora.eventos)
    assert evento["operacion"] == "revocar"
    assert evento["usuario"] == USUARIO_LLAMANTE
    assert evento["identidad_ejecucion"] == "app"
    assert evento["objeto"] == "0101-abc" and evento["tipo_objeto"] == "computo_clasico"
    # Ni el evento por ítem ni el consolidado registran otra identidad como quien revoca.
    assert {e["usuario"] for e in bitacora.eventos} == {USUARIO_LLAMANTE}


def TestEscenarioOperacionEnElPlanoDeDatos():
    """Scenario: Operación en el plano de datos.

    WHEN un usuario otorga o revoca un privilegio de Unity Catalog
    THEN el evento registra a ese usuario en el campo de usuario y la identidad de ejecución «llamante»
    """
    canal_datos, canal_control = Canales()
    bitacora_otorgar, bitacora_revocar = RegistradorEventos(), RegistradorEventos()

    # Aun en modo broker, Unity Catalog se escribe con la credencial del llamante.
    _PipelineOtorgamiento(canal_datos, canal_control, bitacora_otorgar).ProcesarDesdeEntradas(
        principal=LUIS, privilegios=["SELECT"], objeto=TABLA, identidad_llamante=ANA_ADMIN
    )
    _PipelineRevocacion(canal_datos, canal_control, bitacora_revocar).ProcesarLote(
        [Item(LUIS, "SELECT", TABLA)], ANA_ADMIN
    )

    (otorgado,) = _PorItem(bitacora_otorgar.eventos)
    (revocado,) = _PorItem(bitacora_revocar.eventos)
    assert (otorgado["operacion"], otorgado["resultado"]) == ("otorgar", "otorgado")
    assert (revocado["operacion"], revocado["resultado"]) == ("revocar", "revocado")
    for evento in (otorgado, revocado):
        assert evento["usuario"] == USUARIO_LLAMANTE
        assert evento["identidad_ejecucion"] == "llamante"


def TestEscenarioConsultaDeQuienOtorgoEnElPlanoDeControl(sesion_spark, tmp_path):
    """Scenario: Consulta de quién otorgó en el plano de control.

    WHEN se necesita saber quién otorgó un permiso sobre un SQL warehouse a través de la App
    THEN puede obtenerse de la bitácora filtrando por objeto, principal y operación, y leyendo el campo de usuario
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)
    warehouse = ObjetoSecurable(_Unico("wh"), TipoObjeto.SQL_WAREHOUSE)
    canal_datos, canal_control = Canales()
    pipeline = _PipelineOtorgamiento(canal_datos, canal_control, bitacora_eventos)
    pipeline.ProcesarDesdeEntradas(
        principal=DESARROLLADOR, privilegios=["CAN_USE"], objeto=warehouse, identidad_llamante=ANA_ADMIN
    )
    # Otro usuario otorga a otro grupo sobre el mismo warehouse: no debe confundirse.
    pipeline.ProcesarDesdeEntradas(
        principal=Principal("Operadores", TipoPrincipal.GRUPO),
        privilegios=["CAN_USE"],
        objeto=warehouse,
        identidad_llamante=Identidad(principal=LUIS, grupos=["admins"]),
    )

    filas = _Filas(sesion_spark, objeto=warehouse.identificador, principal="Desarrollador", operacion="otorgar")

    assert [(fila.usuario, fila.identidad_ejecucion) for fila in filas] == [(USUARIO_LLAMANTE, "app")]


def TestEscenarioRevocacionDeUnPrivilegioExterno(sesion_spark, tmp_path):
    """Scenario: Revocación de un privilegio externo.

    WHEN se revoca un privilegio que no figuraba como otorgado por la App
    THEN el evento de revocación indica origen externo y registra principal, objeto y privilegio
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)
    grupo = Principal(_Unico("grupo_externo"), TipoPrincipal.GRUPO)
    # El privilegio está vigente en el workspace, pero la App nunca lo otorgó.
    item = Item(grupo, "SELECT", TABLA)
    canal_datos, canal_control = Canales(datos={TABLA: [item]})
    origen_de = _OrigenDesdeLaBitacora(sesion_spark)

    _PipelineRevocacion(canal_datos, canal_control, bitacora_eventos, origen_de=origen_de).ProcesarLote(
        [item], ANA_ADMIN
    )

    (fila,) = _Filas(sesion_spark, principal=grupo.identificador, operacion="revocar")
    assert fila.origen_privilegio == "externo"
    assert (fila.principal, fila.objeto, fila.privilegio) == (grupo.identificador, TABLA.identificador, "SELECT")
    assert fila.resultado == "revocado"


def TestEscenarioRevocacionDeUnPrivilegioOtorgadoPorLaApp(sesion_spark, tmp_path):
    """Scenario: Revocación de un privilegio otorgado por la App.

    WHEN se revoca un privilegio que la App había otorgado
    THEN el evento de revocación indica que el origen es la App
    """
    bitacora_eventos, _, _ = PrepararBitacoras(sesion_spark, tmp_path)
    grupo = Principal(_Unico("grupo_app"), TipoPrincipal.GRUPO)
    canal_datos, canal_control = Canales()
    # La App otorga el privilegio (queda en la bitácora y vigente en el canal).
    _PipelineOtorgamiento(canal_datos, canal_control, bitacora_eventos).ProcesarDesdeEntradas(
        principal=grupo, privilegios=["SELECT"], objeto=TABLA, identidad_llamante=ANA_ADMIN
    )
    origen_de = _OrigenDesdeLaBitacora(sesion_spark)

    _PipelineRevocacion(canal_datos, canal_control, bitacora_eventos, origen_de=origen_de).ProcesarLote(
        [Item(grupo, "SELECT", TABLA)], ANA_ADMIN
    )

    (fila,) = _Filas(sesion_spark, principal=grupo.identificador, operacion="revocar")
    assert fila.origen_privilegio == "app"
    assert fila.resultado == "revocado"


def TestEscenarioRevocacionRechazadaPorFaltaDeAutoridad():
    """Scenario: Revocación rechazada por falta de autoridad.

    WHEN una revocación termina con `privilegios_insuficientes`
    THEN la bitácora registra el intento con ese resultado y su motivo
    """
    item = Item(LUIS, "SELECT", TABLA)
    canal_datos, canal_control = Canales(datos={TABLA: [item]})
    canal_datos.ConfigurarEscenario(item, EscenarioSimulacion.PERMISO_DENEGADO)
    bitacora = RegistradorEventos()

    reporte = _PipelineRevocacion(canal_datos, canal_control, bitacora).ProcesarLote([item], ANA_ADMIN)

    (linea,) = reporte.lineas
    assert linea.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    (evento,) = _PorItem(bitacora.eventos)
    assert evento["operacion"] == "revocar"
    assert evento["resultado"] == "privilegios_insuficientes"
    assert linea.detalle and f"motivo: {linea.detalle}" in evento["detalle"]


def TestEscenarioPrivilegioQueYaNoEstabaVigente():
    """Scenario: Privilegio que ya no estaba vigente.

    WHEN se confirma la revocación de un privilegio que ya no estaba vigente
    THEN la bitácora no registra un evento de revocación completada
    """
    # Nadie tiene el privilegio vigente al confirmar (se retiró por otra vía); el
    # llamante tiene MANAGE, por lo que su lectura muestra todas las filas.
    canal_datos, canal_control = Canales(datos={TABLA: [Item(ANA, "MANAGE", TABLA)]})
    bitacora = RegistradorEventos()

    reporte = _PipelineRevocacion(canal_datos, canal_control, bitacora).ProcesarLote(
        [Item(LUIS, "SELECT", TABLA)], ANA_ADMIN
    )

    assert reporte.lineas[0].ya_no_vigente
    assert not [e for e in bitacora.eventos if e["resultado"] == "revocado"]
    assert bitacora.eventos == []
    assert canal_datos.operaciones_ejecutadas == [], "No se ejecutó ninguna revocación"


def TestEscenarioItemBloqueadoEnLaClasificacionPrevia():
    """Scenario: Ítem bloqueado en la clasificación previa.

    WHEN la clasificación previa bloquea un ítem y el usuario no llega a confirmarlo
    THEN la bitácora no registra ningún evento de revocación para ese ítem, porque no se intentó
    """
    propiedad = Item(LUIS, "IS_OWNER", WAREHOUSE)
    canal_datos, canal_control = Canales(control={WAREHOUSE: [propiedad]})
    bitacora = RegistradorEventos()

    clasificacion = _PipelineRevocacion(canal_datos, canal_control, bitacora).ClasificarLote([propiedad], ANA_ADMIN)

    (clasificado,) = clasificacion.items
    assert not clasificado.ejecutable
    assert bitacora.eventos == []
    assert canal_control.operaciones_ejecutadas == []


class _SesionEventosSimulada:
    """Sesión simulada que expone el esquema de `bitacora_eventos` (sin Spark real)."""

    def table(self, nombre_calificado):
        campos = [
            StructField(c.nombre, TimestampType() if c.tipo == "TIMESTAMP" else StringType(), c.nullable)
            for c in DEFINICION_BITACORA_EVENTOS.columnas
        ]
        return TablaSimulada(StructType(campos))

    def createDataFrame(self, filas, esquema):
        return object()


def TestEscenarioFalloDeBitacoraTrasRevocar(capsys):
    """Scenario: Fallo de bitácora tras revocar.

    WHEN la revocación se completó pero la escritura del evento falla
    THEN el usuario recibe el resultado de la revocación y el fallo de la bitácora queda reportado de forma controlada
    """
    item = Item(LUIS, "SELECT", TABLA)

    # 1) Escritor real de la bitácora con la tabla inaccesible: degrada en stderr.
    canal_datos, canal_control = Canales(datos={TABLA: [item]})
    capa_caida = CapaSimuladaCaida()
    escritor = BitacoraEventos(sesion=_SesionEventosSimulada(), capa=capa_caida)
    reporte = _PipelineRevocacion(canal_datos, canal_control, escritor).ProcesarLote([item], ANA_ADMIN)

    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    assert capa_caida.intentos == 2, "Un intento por el evento del ítem y otro por el consolidado"
    assert "tabla de errores inaccesible" in capsys.readouterr().err

    # 2) Registrador que lanza: el pipeline lo deja en la bitácora de errores.
    canal_datos, canal_control = Canales(datos={TABLA: [item]})
    errores = RegistradorErrores()
    reporte = _PipelineRevocacion(
        canal_datos, canal_control, RegistradorEventos(fallar=True), registrador_errores=errores
    ).ProcesarLote([item], ANA_ADMIN)

    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    assert len(errores.errores) == 2
    assert all(modulo == "pipeline.revocacion" for _, modulo, _ in errores.errores)


def TestEscenarioLoteConResultadoMixto():
    """Scenario: Lote con resultado mixto.

    WHEN un lote de cuatro revocaciones termina con tres revocadas y una fallida
    THEN la bitácora registra cuatro eventos por ítem con su resultado y un evento consolidado con cuatro ítems, tres revocados y uno fallido
    """
    items = [Item(LUIS, privilegio, TABLA) for privilegio in ("SELECT", "MODIFY", "READ VOLUME", "APPLY TAG")]
    canal_datos, canal_control = Canales(datos={TABLA: list(items)})
    canal_datos.ConfigurarEscenario(items[1], EscenarioSimulacion.OBJETO_INEXISTENTE)
    bitacora = RegistradorEventos()

    _PipelineRevocacion(canal_datos, canal_control, bitacora).ProcesarLote(items, ANA_ADMIN)

    por_item = _PorItem(bitacora.eventos)
    assert [(e["privilegio"], e["resultado"]) for e in por_item] == [
        ("SELECT", "revocado"),
        ("MODIFY", "fallido"),
        ("READ VOLUME", "revocado"),
        ("APPLY TAG", "revocado"),
    ]
    (consolidado,) = _Consolidados(bitacora.eventos)
    assert consolidado["usuario"] == USUARIO_LLAMANTE
    assert consolidado["operacion"] == "revocar"
    assert consolidado["detalle"].startswith("4 ítem(s) procesado(s)")
    assert "revocado=3" in consolidado["detalle"] and "fallido=1" in consolidado["detalle"]


def TestEscenarioRevocacionDeUnSoloItem():
    """Scenario: Revocación de un solo ítem.

    WHEN se confirma la revocación de un único privilegio
    THEN la bitácora registra el evento de ese ítem y un evento consolidado de un ítem
    """
    item = Item(LUIS, "SELECT", TABLA)
    canal_datos, canal_control = Canales(datos={TABLA: [item]})
    bitacora = RegistradorEventos()

    _PipelineRevocacion(canal_datos, canal_control, bitacora).ProcesarLote([item], ANA_ADMIN)

    assert len(bitacora.eventos) == 2
    (evento,) = _PorItem(bitacora.eventos)
    assert (evento["principal"], evento["privilegio"], evento["resultado"]) == ("luis@empresa.com", "SELECT", "revocado")
    (consolidado,) = _Consolidados(bitacora.eventos)
    assert consolidado["detalle"].startswith("1 ítem(s) procesado(s)")
    assert bitacora.eventos[-1] is consolidado
