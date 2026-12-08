"""Pruebas de aceptación del capability `channel-adapters`.

Trazabilidad 1:1 con los escenarios del spec
`openspec/specs/channel-adapters/spec.md`:

- Contrato unificado de ejecución por canal:
  - Otorgamiento exitoso por contrato
    -> TestEscenarioOtorgamientoExitosoPorContrato
  - Fallo reportado por contrato -> TestEscenarioFalloReportadoPorContrato
- Canal SQL para el plano de datos:
  - Instrucción de otorgamiento SQL
    -> TestEscenarioInstruccionDeOtorgamientoSql
  - Consulta de grants vigentes -> TestEscenarioConsultaDeGrantsVigentes
- Canal SDK/REST para el plano de control:
  - Permiso sobre objeto del plano de control
    -> TestEscenarioPermisoSobreObjetoDelPlanoDeControl
- Errores de privilegios insuficientes identificables:
  - Permiso denegado del sistema externo
    -> TestEscenarioPermisoDenegadoDelSistemaExterno
  - Error no relacionado con privilegios
    -> TestEscenarioErrorNoRelacionadoConPrivilegios
- Implementaciones simulables para testing:
  - Canal simulado que responde éxito
    -> TestEscenarioCanalSimuladoQueRespondeExito
  - Canal simulado que responde permiso denegado
    -> TestEscenarioCanalSimuladoQueRespondePermisoDenegado
- En este change no se ejecutan operaciones externas reales:
  - Ejecución de grant real fuera de alcance
    -> TestEscenarioEjecucionDeGrantRealFueraDeAlcance

- Contrato de revocación por canal (delta del change `fronted-mejorado-revocar`,
  `openspec/changes/fronted-mejorado-revocar/specs/channel-adapters/spec.md`):
  - Revocación exitosa por contrato -> TestEscenarioRevocacionExitosaPorContrato
  - Fallo de revocación reportado por contrato
    -> TestEscenarioFalloDeRevocacionReportadoPorContrato
  - Permiso denegado al revocar -> TestEscenarioPermisoDenegadoAlRevocar
  - Otros permisos intactos en el plano de control
    -> TestEscenarioOtrosPermisosIntactosEnElPlanoDeControl
  - Canal simulado de revocación -> TestEscenarioCanalSimuladoDeRevocacion
- Privilegios directos distinguibles de los heredados (mismo delta):
  - Listado del plano de datos con herencia
    -> TestEscenarioListadoDelPlanoDeDatosConHerencia
  - Listado del plano de control con herencia
    -> TestEscenarioListadoDelPlanoDeControlConHerencia

En este change los canales son contratos + implementaciones simuladas: las
instrucciones SQL y las llamadas a la Permissions API reales se verifican en
las pruebas integrales de C4 en adelante (spec: "En este change no se ejecutan
operaciones externas reales").
"""

import json
import subprocess
import sys
from pathlib import Path

from control_accesos.canales.contratos import CanalControl, CanalDatos
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
    EscenarioSimulacion,
)
from control_accesos.dominio.enumeraciones import (
    EstadoItem,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.modelos import (
    ItemGrant,
    ObjetoSecurable,
    Principal,
    SolicitudGrant,
)
from control_accesos.pipeline.pipeline_grants import PipelineGrants

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
SEGUNDOS_MAXIMOS_DEL_FLUJO = 60

# Solicitud completa del pipeline con canales simulados; imprime cuántos ítems
# reportó y qué bibliotecas de conexión quedaron cargadas.
FLUJO_CON_CANALES_SIMULADOS = """
import json
import sys

from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import (
    ObjetoSecurable,
    Principal,
    SolicitudGrant,
)
from control_accesos.pipeline.pipeline_grants import PipelineGrants

pipeline = PipelineGrants(
    canal_datos=CanalDatosSimulado(), canal_control=CanalControlSimulado()
)
reporte = pipeline.Procesar(
    SolicitudGrant.Crear(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["SELECT", "CAN_USE"],
        objeto=ObjetoSecurable(
            identificador="control.produccion.ventas",
            tipo=TipoObjeto.TABLA_DELTA,
        ),
    )
)
print(json.dumps({
    "items_reportados": len(reporte.lineas),
    "modulos_de_conexion": sorted(
        nombre
        for nombre in sys.modules
        if nombre.startswith(("databricks", "requests", "urllib3"))
    ),
}))
"""


def CrearItemDeDatos(privilegio="SELECT"):
    """Construye un ítem del plano de datos para las pruebas de aceptación."""
    return ItemGrant(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegio=privilegio,
        objeto=ObjetoSecurable(
            identificador="control.produccion.ventas",
            tipo=TipoObjeto.TABLA_DELTA,
        ),
    )


def CrearItemDeControl(privilegio="CAN_USE"):
    """Construye un ítem del plano de control para las pruebas de aceptación."""
    return ItemGrant(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegio=privilegio,
        objeto=ObjetoSecurable(
            identificador="a1b2c3d4e5f6", tipo=TipoObjeto.SQL_WAREHOUSE
        ),
    )


def TestEscenarioOtorgamientoExitosoPorContrato():
    """Escenario: Otorgamiento exitoso por contrato.

    WHEN un canal recibe un ítem válido y lo otorga sin errores
    THEN el canal devuelve un resultado por ítem con estado `otorgado`.
    """
    canal = CanalDatosSimulado()
    item = CrearItemDeDatos()

    resultado = canal.Otorgar(item)

    assert resultado.estado is EstadoItem.OTORGADO
    assert resultado.item == item


def TestEscenarioFalloReportadoPorContrato():
    """Escenario: Fallo reportado por contrato.

    WHEN un canal recibe un ítem válido pero la ejecución falla (por ejemplo,
         el objeto no existe)
    THEN el canal devuelve un resultado por ítem con estado `fallido` y el
         detalle del error, sin propagar la excepción al llamador.
    """
    canal = CanalDatosSimulado(
        escenario_por_defecto=EscenarioSimulacion.OBJETO_INEXISTENTE
    )

    # No se propaga ninguna excepción al llamador: solo el resultado.
    resultado = canal.Otorgar(CrearItemDeDatos())

    assert resultado.estado is EstadoItem.FALLIDO
    assert "no existe" in resultado.detalle


def TestEscenarioInstruccionDeOtorgamientoSql():
    """Escenario: Instrucción de otorgamiento SQL.

    WHEN el canal SQL recibe un ítem cuyo objeto pertenece al plano de datos
    THEN el canal construye una instrucción de otorgamiento para ese objeto y
         la ejecuta por su mecanismo SQL.

    En C1 el mecanismo SQL es la implementación simulada (no se ejecutan
    operaciones externas reales); la construcción de la instrucción GRANT real
    se verifica en las pruebas integrales de C4.
    """
    canal = CanalDatosSimulado()
    item = CrearItemDeDatos()

    resultado = canal.Otorgar(item)

    # El ítem pasó por el mecanismo del canal de datos (contrato CanalDatos).
    assert isinstance(canal, CanalDatos)
    assert resultado.estado is EstadoItem.OTORGADO
    assert canal.operaciones_ejecutadas[0].operacion == "otorgar"
    assert canal.operaciones_ejecutadas[0].item == item


def TestEscenarioConsultaDeGrantsVigentes():
    """Escenario: Consulta de grants vigentes.

    WHEN se solicita al canal SQL los grants vigentes de un objeto
    THEN el canal devuelve la lista de grants vigentes del objeto tal como el
         sistema los reporta.
    """
    canal = CanalDatosSimulado()
    item_otorgado = CrearItemDeDatos()
    canal.Otorgar(item_otorgado)

    grants_vigentes = canal.ListarGrantsVigentes(item_otorgado.objeto)

    assert grants_vigentes == [item_otorgado]


def TestEscenarioPermisoSobreObjetoDelPlanoDeControl():
    """Escenario: Permiso sobre objeto del plano de control.

    WHEN el canal SDK o REST recibe un ítem cuyo objeto pertenece al plano de
         control
    THEN el canal otorga el permiso mediante la Permissions API y devuelve el
         resultado por ítem correspondiente.

    En C1 la Permissions API es simulada (spec: sin operaciones externas
    reales); la llamada real se verifica en las pruebas integrales de C7.
    """
    canal = CanalControlSimulado()
    item = CrearItemDeControl()

    resultado = canal.Otorgar(item)

    assert isinstance(canal, CanalControl)
    assert resultado.estado is EstadoItem.OTORGADO
    assert canal.ListarGrantsVigentes(item.objeto) == [item]


def TestEscenarioPermisoDenegadoDelSistemaExterno():
    """Escenario: Permiso denegado del sistema externo.

    WHEN un canal ejecuta un otorgamiento y el sistema externo responde con un
         error de permiso denegado para el ejecutor
    THEN el canal devuelve el resultado del ítem con la marca de privilegios
         insuficientes, distinguible de un fallo genérico.
    """
    canal_denegado = CanalDatosSimulado(
        escenario_por_defecto=EscenarioSimulacion.PERMISO_DENEGADO
    )
    canal_generico = CanalDatosSimulado(
        escenario_por_defecto=EscenarioSimulacion.OBJETO_INEXISTENTE
    )
    item = CrearItemDeDatos()

    resultado_denegado = canal_denegado.Otorgar(item)
    resultado_generico = canal_generico.Otorgar(item)

    assert resultado_denegado.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    # Distinguible del fallo genérico.
    assert resultado_generico.estado is EstadoItem.FALLIDO
    assert resultado_denegado.estado is not resultado_generico.estado


def TestEscenarioErrorNoRelacionadoConPrivilegios():
    """Escenario: Error no relacionado con privilegios.

    WHEN un canal ejecuta un otorgamiento y ocurre un error distinto a permiso
         denegado (por ejemplo, objeto inexistente)
    THEN el canal devuelve el resultado del ítem como `fallido`, sin la marca
         de privilegios insuficientes.
    """
    canal = CanalDatosSimulado(
        escenario_por_defecto=EscenarioSimulacion.OBJETO_INEXISTENTE
    )

    resultado = canal.Otorgar(CrearItemDeDatos())

    assert resultado.estado is EstadoItem.FALLIDO
    assert resultado.estado is not EstadoItem.PRIVILEGIOS_INSUFICIENTES


def TestEscenarioCanalSimuladoQueRespondeExito():
    """Escenario: Canal simulado que responde éxito.

    WHEN el pipeline ejecuta un ítem contra una implementación simulada
         configurada para éxito
    THEN el ítem se procesa y reporta `otorgado` sin que exista conexión a
         sistema externo alguno.
    """
    pipeline = PipelineGrants(
        canal_datos=CanalDatosSimulado(
            escenario_por_defecto=EscenarioSimulacion.EXITO
        ),
        canal_control=CanalControlSimulado(),
    )

    reporte = pipeline.ProcesarDesdeEntradas(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["SELECT"],
        objeto=ObjetoSecurable(
            identificador="control.produccion.ventas",
            tipo=TipoObjeto.TABLA_DELTA,
        ),
    )

    assert reporte.lineas[0].estado is EstadoItem.OTORGADO


def TestEscenarioCanalSimuladoQueRespondePermisoDenegado():
    """Escenario: Canal simulado que responde permiso denegado.

    WHEN el pipeline ejecuta un ítem contra una implementación simulada
         configurada para responder permiso denegado
    THEN el ítem se procesa y reporta `privilegios_insuficientes` sin conexión
         a sistema externo alguno.
    """
    pipeline = PipelineGrants(
        canal_datos=CanalDatosSimulado(
            escenario_por_defecto=EscenarioSimulacion.PERMISO_DENEGADO
        ),
        canal_control=CanalControlSimulado(),
    )

    reporte = pipeline.ProcesarDesdeEntradas(
        principal=Principal(
            identificador="usuario_demo", tipo=TipoPrincipal.USUARIO
        ),
        privilegios=["SELECT"],
        objeto=ObjetoSecurable(
            identificador="control.produccion.ventas",
            tipo=TipoObjeto.TABLA_DELTA,
        ),
    )

    assert reporte.lineas[0].estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES


def TestEscenarioEjecucionDeGrantRealFueraDeAlcance():
    """Escenario: Ejecución de grant real fuera de alcance.

    WHEN se procesa una solicitud completa del pipeline con canales simulados
    THEN ninguna instrucción SQL, llamada SDK ni llamada REST es enviada a un
         workspace real.

    El flujo corre en un intérprete propio: así se mide solo lo que carga él y
    no lo que otras pruebas hayan importado en este proceso.
    """
    proceso = subprocess.run(
        [sys.executable, "-c", FLUJO_CON_CANALES_SIMULADOS],
        cwd=RAIZ_PROYECTO,
        capture_output=True,
        text=True,
        timeout=SEGUNDOS_MAXIMOS_DEL_FLUJO,
    )

    assert proceso.returncode == 0, proceso.stderr
    resultado = json.loads(proceso.stdout.splitlines()[-1])
    assert resultado["items_reportados"] == 2, "El flujo no procesó la solicitud."
    # Ninguna biblioteca de conexión externa fue cargada por el flujo: ni el
    # SDK de Databricks (llamadas SDK/REST) ni clientes HTTP.
    assert resultado["modulos_de_conexion"] == [], (
        "El flujo con canales simulados no debe cargar bibliotecas de "
        "conexión a sistemas externos"
    )


# ===================================================================== #
# Contrato de revocación por canal y privilegios directos distinguibles
# de los heredados (change fronted-mejorado-revocar). Tarea 8.1.
# Ejercitan los canales reales (`CanalSqlDatos`, `CanalControlComputo`)
# sobre sesiones/transportes en memoria y el pipeline real de revocación
# con canales simulados: sin conexión externa alguna.
# ===================================================================== #

from control_accesos.canales.reales.canal_control_computo import CanalControlComputo  # noqa: E402
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos  # noqa: E402
from control_accesos.canales.reales.entrada_acl import EntradaAcl, EntradaAclAutoridad  # noqa: E402
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio  # noqa: E402

if str(RAIZ_PROYECTO / "tests" / "unitarias") not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO / "tests" / "unitarias"))

from _soporte_revocacion import CrearPreFlight, Identidad  # noqa: E402

from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion  # noqa: E402


class SesionSqlEnMemoria:
    """Sesión SQL doble: registra las sentencias y falla con el error configurado."""

    def __init__(self, filas=(), error=None):
        self.filas = list(filas)
        self.error = error
        self.sentencias = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        if self.error is not None and sentencia.startswith("REVOKE"):
            raise self.error
        return self.filas


class TransporteAclEnMemoria:
    """Transporte de la Permissions API en memoria (ACL directa + heredadas)."""

    def __init__(self, entradas=(), heredadas=(), error_escritura=None):
        self.acl = list(entradas)
        self.heredadas = list(heredadas)
        self.error_escritura = error_escritura
        self.escrituras = []

    def LeerAcl(self, recurso, identificador):
        return tuple(self.acl)

    def LeerAclParaAutoridad(self, recurso, identificador):
        directas = [EntradaAclAutoridad(principal=e.principal, nivel=e.nivel) for e in self.acl]
        return tuple(directas + self.heredadas)

    def EscribirAcl(self, recurso, identificador, entradas):
        if self.error_escritura is not None:
            raise self.error_escritura
        self.acl = list(entradas)
        self.escrituras.append(list(entradas))


def TestEscenarioRevocacionExitosaPorContrato():
    """Scenario: Revocación exitosa por contrato.

    WHEN un canal recibe un ítem válido y lo revoca sin errores
    THEN el canal devuelve un resultado por ítem con estado `revocado`
    """
    item_datos = CrearItemDeDatos()
    item_control = CrearItemDeControl()
    sesion = SesionSqlEnMemoria()
    transporte = TransporteAclEnMemoria(entradas=[EntradaAcl(principal=item_control.principal, nivel="CAN_USE")])

    resultado_datos = CanalSqlDatos(sesion).Revocar(item_datos)
    resultado_control = CanalControlComputo(transporte).Revocar(item_control)

    assert resultado_datos.estado is EstadoItem.REVOCADO
    assert resultado_datos.item == item_datos
    assert sesion.sentencias == ["REVOKE SELECT ON TABLE `control`.`produccion`.`ventas` FROM `usuario_demo`"]
    assert resultado_control.estado is EstadoItem.REVOCADO
    assert resultado_control.item == item_control


def TestEscenarioFalloDeRevocacionReportadoPorContrato():
    """Scenario: Fallo de revocación reportado por contrato.

    WHEN un canal recibe un ítem válido pero la revocación falla (por ejemplo, el objeto no existe)
    THEN el canal devuelve un resultado por ítem con estado `fallido` y el detalle del error, sin propagar la excepción
    """
    sesion = SesionSqlEnMemoria(error=RuntimeError("[TABLE_OR_VIEW_NOT_FOUND] The table cannot be found."))
    transporte = TransporteAclEnMemoria(error_escritura=RuntimeError("RESOURCE_DOES_NOT_EXIST: warehouse no existe"))

    # No se propaga ninguna excepción al llamador: solo el resultado.
    resultado_datos = CanalSqlDatos(sesion).Revocar(CrearItemDeDatos())
    resultado_control = CanalControlComputo(transporte).Revocar(CrearItemDeControl())

    for resultado in (resultado_datos, resultado_control):
        assert resultado.estado is EstadoItem.FALLIDO
        assert "no existe" in resultado.detalle


def TestEscenarioPermisoDenegadoAlRevocar():
    """Scenario: Permiso denegado al revocar.

    WHEN el sistema externo responde con permiso denegado para el ejecutor de la revocación
    THEN el canal devuelve el resultado con estado `privilegios_insuficientes`, distinguible de un fallo genérico
    """
    denegado = RuntimeError("PERMISSION_DENIED: User does not have MANAGE on Table")
    generico = RuntimeError("[TABLE_OR_VIEW_NOT_FOUND] The table cannot be found.")

    resultado_datos = CanalSqlDatos(SesionSqlEnMemoria(error=denegado)).Revocar(CrearItemDeDatos())
    resultado_control = CanalControlComputo(TransporteAclEnMemoria(error_escritura=denegado)).Revocar(
        CrearItemDeControl()
    )
    resultado_generico = CanalSqlDatos(SesionSqlEnMemoria(error=generico)).Revocar(CrearItemDeDatos())

    assert resultado_datos.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert resultado_control.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert resultado_generico.estado is EstadoItem.FALLIDO
    assert resultado_datos.estado is not resultado_generico.estado


def TestEscenarioOtrosPermisosIntactosEnElPlanoDeControl():
    """Scenario: Otros permisos intactos en el plano de control.

    WHEN se revoca el permiso de un principal sobre un objeto del plano de control que tiene permisos de otros principals
    THEN los permisos de los demás principals permanecen sin cambios
    """
    item = CrearItemDeControl()
    otros = [
        EntradaAcl(principal=Principal(identificador="Operadores", tipo=TipoPrincipal.GRUPO), nivel="CAN_MANAGE"),
        EntradaAcl(principal=Principal(identificador="luis@empresa.com", tipo=TipoPrincipal.USUARIO), nivel="CAN_USE"),
    ]
    transporte = TransporteAclEnMemoria(entradas=[EntradaAcl(principal=item.principal, nivel="CAN_USE"), *otros])
    canal = CanalControlComputo(transporte)

    resultado = canal.Revocar(item)

    assert resultado.estado is EstadoItem.REVOCADO
    (escritas,) = transporte.escrituras
    assert all(entrada.principal != item.principal for entrada in escritas)
    for entrada in otros:
        assert entrada in escritas
    assert [(g.principal.identificador, g.privilegio) for g in canal.ListarGrantsDirectos(item.objeto)] == [
        ("Operadores", "CAN_MANAGE"),
        ("luis@empresa.com", "CAN_USE"),
    ]


def TestEscenarioCanalSimuladoDeRevocacion():
    """Scenario: Canal simulado de revocación.

    WHEN el flujo de revocación se ejecuta contra una implementación simulada configurada para éxito o para permiso denegado
    THEN el ítem reporta `revocado` o `privilegios_insuficientes` sin conexión a sistema externo alguno
    """
    item = CrearItemDeDatos()
    estados = {}
    for escenario in (EscenarioSimulacion.EXITO, EscenarioSimulacion.PERMISO_DENEGADO):
        canal_datos = CanalDatosSimulado(escenario_por_defecto=escenario)
        canal_control = CanalControlSimulado()
        canal_datos.ConfigurarGrantsVigentes(item.objeto, [item])
        pipeline = PipelineRevocacion(
            canal_datos=canal_datos,
            canal_control=canal_control,
            pre_flight=CrearPreFlight(canal_datos, canal_control),
        )

        reporte = pipeline.ProcesarLote([item], Identidad(grupos=["admins"]))

        estados[escenario] = reporte.lineas[0].estado
        # La revocación pasó por la implementación simulada en memoria.
        assert [operacion.operacion for operacion in canal_datos.operaciones_ejecutadas] == ["revocar"]

    assert estados == {
        EscenarioSimulacion.EXITO: EstadoItem.REVOCADO,
        EscenarioSimulacion.PERMISO_DENEGADO: EstadoItem.PRIVILEGIOS_INSUFICIENTES,
    }


def TestEscenarioListadoDelPlanoDeDatosConHerencia():
    """Scenario: Listado del plano de datos con herencia.

    WHEN se listan los privilegios vigentes de una tabla que hereda un otorgamiento del catálogo
    THEN el listado permite distinguir el privilegio heredado de los otorgados directamente en la tabla
    """
    tabla = CrearItemDeDatos().objeto
    filas_show_grants = [
        ["usuario_demo", "SELECT", "TABLE", "control.produccion.ventas"],
        ["Desarrollador", "USE CATALOG", "CATALOG", "control"],
        ["Desarrollador", "MODIFY", "TABLE", "control.produccion.ventas"],
    ]
    canal = CanalSqlDatos(SesionSqlEnMemoria(filas=filas_show_grants))

    vigentes = canal.ListarGrantsVigentes(tabla)
    directos = canal.ListarGrantsDirectos(tabla)

    heredados = [grant for grant in vigentes if grant.objeto != tabla]
    assert [(g.principal.identificador, g.privilegio, g.objeto.tipo) for g in heredados] == [
        ("Desarrollador", "USE CATALOG", TipoObjeto.CATALOGO)
    ]
    assert [(g.principal.identificador, g.privilegio) for g in directos] == [
        ("usuario_demo", "SELECT"),
        ("Desarrollador", "MODIFY"),
    ]
    assert all(grant.objeto == tabla for grant in directos)


def TestEscenarioListadoDelPlanoDeControlConHerencia():
    """Scenario: Listado del plano de control con herencia.

    WHEN se listan los permisos de un SQL warehouse que tiene entradas heredadas
    THEN el listado permite distinguir las entradas heredadas de las directas
    """
    warehouse = CrearItemDeControl().objeto
    admins = Principal(identificador="admins", tipo=TipoPrincipal.GRUPO)
    transporte = TransporteAclEnMemoria(
        entradas=[EntradaAcl(principal=Principal(identificador="usuario_demo", tipo=TipoPrincipal.USUARIO), nivel="CAN_USE")],
        heredadas=[
            EntradaAclAutoridad(principal=admins, nivel="CAN_MANAGE", heredado=True, heredado_de="/sql/warehouses")
        ],
    )
    canal = CanalControlComputo(transporte)

    completo = canal.ListarGrantsParaAutoridad(warehouse)
    directos = canal.ListarGrantsDirectos(warehouse)

    assert [(g.principal.identificador, g.privilegio, g.origen) for g in completo] == [
        ("usuario_demo", "CAN_USE", OrigenPrivilegio.DIRECTO),
        ("admins", "CAN_MANAGE", OrigenPrivilegio.HEREDADO),
    ]
    assert [(g.principal.identificador, g.privilegio) for g in directos] == [("usuario_demo", "CAN_USE")]
