"""Pruebas de aceptación de la capability `app-token-grants` (requisito modificado).

Trazabilidad 1:1 con los escenarios del requisito «Cardinalidades y resultados
parciales sobre estos objetos» del spec delta
`openspec/changes/fronted-mejorado-seleccion/specs/app-token-grants/spec.md`:

- Lote 1 a N sobre varias Databricks Apps -> TestEscenarioLote1aNSobreVariasDatabricksApps
- Lote N a 1 sobre uso de tokens -> TestEscenarioLoteNa1SobreUsoDeTokens
- Fallo puntual no aborta el lote -> TestEscenarioFalloPuntualNoAbortaElLote
- Lote N a M sobre varias Databricks Apps -> TestEscenarioLoteNaMSobreVariasDatabricksApps
- Cardinalidad N a M rechazada -> TestEscenarioCardinalidadNaMRechazada

Usan el pipeline real con el canal real `CanalControlComputo` sobre un
transporte que imita la Permissions API (sin conexión externa).
"""

import pytest

from control_accesos.canales.reales.canal_control_computo import CanalControlComputo
from control_accesos.canales.simulados.canales_simulados import CanalDatosSimulado
from control_accesos.dominio.enumeraciones import EstadoItem, TipoObjeto, TipoPrincipal
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.pipeline.pipeline_grants import PipelineGrants

PRIVILEGIO_USO = "CAN_USE"


class TransportePermisosFalso:
    """Transporte que imita la Permissions API: guarda ACL por recurso y registra llamadas."""

    def __init__(self, errores_por_recurso=None):
        self._acl = {}
        self._errores = errores_por_recurso or {}
        self.lecturas = []
        self.escrituras = []

    def LeerAcl(self, recurso, identificador):
        self.lecturas.append((recurso, identificador))
        if (recurso, identificador) in self._errores:
            raise self._errores[(recurso, identificador)]
        return tuple(self._acl.get((recurso, identificador), []))

    def EscribirAcl(self, recurso, identificador, entradas):
        self.escrituras.append((recurso, identificador, list(entradas)))
        self._acl[(recurso, identificador)] = list(entradas)


def _Pipeline(transporte):
    return PipelineGrants(canal_datos=CanalDatosSimulado(), canal_control=CanalControlComputo(transporte))


def _Principal(nombre, tipo=TipoPrincipal.SERVICE_PRINCIPAL):
    return Principal(identificador=nombre, tipo=tipo)


def _App(identificador):
    return ObjetoSecurable(identificador=identificador, tipo=TipoObjeto.DATABRICK_APP)


def _UsoToken():
    return ObjetoSecurable(identificador="workspace", tipo=TipoObjeto.USO_TOKEN)


def _Recurso(tipo):
    return CanalControlComputo.RecursoDeTipo(tipo)


def TestEscenarioLote1aNSobreVariasDatabricksApps():
    """Escenario: Lote 1 a N sobre varias Databricks Apps.

    WHEN un principal solicita permisos sobre varias Databricks Apps en un solo lote
    THEN el lote se normaliza a ítems atómicos, cada uno se ejecuta y se verifica
         por separado y el reporte entrega un resultado por ítem.
    """
    transporte = TransportePermisosFalso()
    apps = [_App("app-1"), _App("app-2"), _App("app-3")]

    reporte = _Pipeline(transporte).ProcesarLoteDesdeEntradas(
        principales=[_Principal("sp-uno")], privilegios=[PRIVILEGIO_USO], objetos=apps
    )

    assert [linea.item.objeto.identificador for linea in reporte.lineas] == ["app-1", "app-2", "app-3"]
    assert all(linea.estado is EstadoItem.OTORGADO for linea in reporte.lineas)
    assert len(transporte.escrituras) == 3
    for app in apps:
        assert transporte.lecturas.count((_Recurso(TipoObjeto.DATABRICK_APP), app.identificador)) >= 2


def TestEscenarioLoteNa1SobreUsoDeTokens():
    """Escenario: Lote N a 1 sobre uso de tokens.

    WHEN varios principals reciben `CAN_USE` sobre el objeto `USO_TOKEN` del
         workspace en un solo lote
    THEN el lote se normaliza a ítems atómicos, cada uno se ejecuta y se verifica
         por separado y el reporte entrega un resultado por ítem.
    """
    transporte = TransportePermisosFalso()
    principales = [_Principal("sp-uno"), _Principal("analistas", TipoPrincipal.GRUPO)]

    reporte = _Pipeline(transporte).ProcesarLoteDesdeEntradas(
        principales=principales, privilegios=[PRIVILEGIO_USO], objetos=[_UsoToken()]
    )

    assert [linea.item.principal.identificador for linea in reporte.lineas] == ["sp-uno", "analistas"]
    assert all(linea.estado is EstadoItem.OTORGADO for linea in reporte.lineas)
    assert len(transporte.escrituras) == 2
    assert {recurso for recurso, _, _ in transporte.escrituras} == {_Recurso(TipoObjeto.USO_TOKEN)}


def TestEscenarioFalloPuntualNoAbortaElLote():
    """Escenario: Fallo puntual no aborta el lote.

    WHEN de varios ítems ejecutables de un lote uno falla durante la ejecución real
    THEN los demás ítems se ejecutan y se reportan, y el fallo queda en su
         resultado por ítem sin cancelar el resto.
    """
    recurso = _Recurso(TipoObjeto.DATABRICK_APP)
    transporte = TransportePermisosFalso(
        errores_por_recurso={(recurso, "app-inexistente"): Exception("RESOURCE_DOES_NOT_EXIST: no existe")}
    )

    reporte = _Pipeline(transporte).ProcesarLoteDesdeEntradas(
        principales=[_Principal("sp-uno")],
        privilegios=[PRIVILEGIO_USO],
        objetos=[_App("app-ok"), _App("app-inexistente"), _App("app-ok-2")],
    )

    estados = {linea.item.objeto.identificador: linea.estado for linea in reporte.lineas}
    assert estados == {
        "app-ok": EstadoItem.OTORGADO,
        "app-inexistente": EstadoItem.FALLIDO,
        "app-ok-2": EstadoItem.OTORGADO,
    }


def TestEscenarioLoteNaMSobreVariasDatabricksApps():
    """Escenario: Lote N a M sobre varias Databricks Apps.

    WHEN una solicitud incluye varios principals y varias Databricks Apps a la vez
    THEN el lote se normaliza a un ítem por cada combinación principal, objeto y
         privilegio, y cada ítem se ejecuta y se verifica por separado.
    """
    transporte = TransportePermisosFalso()
    principales = [_Principal("sp-uno"), _Principal("sp-dos")]
    apps = [_App("app-1"), _App("app-2")]

    reporte = _Pipeline(transporte).ProcesarLoteDesdeEntradas(
        principales=principales, privilegios=[PRIVILEGIO_USO], objetos=apps
    )

    combinaciones = {(l.item.principal.identificador, l.item.objeto.identificador) for l in reporte.lineas}
    assert combinaciones == {(p.identificador, a.identificador) for p in principales for a in apps}
    assert all(linea.estado is EstadoItem.OTORGADO for linea in reporte.lineas)
    assert len(transporte.escrituras) == 4


def TestEscenarioCardinalidadNaMRechazada():
    """Escenario: Cardinalidad N a M rechazada.

    WHEN una solicitud incluye varios principals y, a la vez, Databricks Apps y el
         objeto `USO_TOKEN`
    THEN la solicitud se rechaza con un mensaje explícito que nombra los tipos
         mezclados y no se envía llamada alguna al workspace.
    """
    transporte = TransportePermisosFalso()

    with pytest.raises(ErrorDominio) as error:
        _Pipeline(transporte).ProcesarLoteDesdeEntradas(
            principales=[_Principal("sp-uno"), _Principal("sp-dos")],
            privilegios=[PRIVILEGIO_USO],
            objetos=[_App("app-1"), _UsoToken()],
        )

    assert TipoObjeto.DATABRICK_APP.value in str(error.value)
    assert TipoObjeto.USO_TOKEN.value in str(error.value)
    assert transporte.lecturas == []
    assert transporte.escrituras == []
