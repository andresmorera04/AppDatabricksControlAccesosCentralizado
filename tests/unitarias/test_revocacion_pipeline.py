"""Fases por ítem del pipeline de revocación (change `fronted-mejorado-revocar`, tarea 4.3).

Spec `grant-revocation`: la revocación va por el canal del plano del objeto,
se verifica que el privilegio directo desapareció (`revocado`) o se reporta la
discrepancia (`fallido`), y todo resultado no revocado lleva un motivo en
español; ningún error del sistema externo se propaga como excepción.
"""

from _soporte_revocacion import (
    ANA,
    APP,
    DESARROLLADOR,
    LUIS,
    TABLA,
    WAREHOUSE,
    CanalDatos,
    Canales,
    CrearPreFlight,
    Identidad,
    Item,
)

from control_accesos.canales.errores import ErrorCanal
from control_accesos.canales.simulados.canales_simulados import EscenarioSimulacion
from control_accesos.dominio.enumeraciones import EstadoItem, Plano, TipoObjeto
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion

ADMIN = Identidad(grupos=["admins"])


def _Pipeline(datos, control, **opciones):
    return PipelineRevocacion(
        canal_datos=datos,
        canal_control=control,
        pre_flight=CrearPreFlight(datos, control),
        **opciones,
    )


def TestRevocacionEnElPlanoDeDatosConservaLosDemasPrivilegios():
    select, modify = Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA)
    datos, control = Canales(datos={TABLA: [select, modify]})
    linea = _Pipeline(datos, control).Revocar(select, ADMIN)
    assert linea.estado is EstadoItem.REVOCADO
    assert [op.item for op in datos.operaciones_ejecutadas] == [select]
    assert datos.ListarGrantsVigentes(TABLA) == [modify]
    assert control.operaciones_ejecutadas == []


def TestRevocacionEnElPlanoDeControlUsaSuCanal():
    item = Item(DESARROLLADOR, "CAN_USE", WAREHOUSE)
    otro = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item, otro]})
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.estado is EstadoItem.REVOCADO
    assert [op.item for op in control.operaciones_ejecutadas] == [item]
    assert control.ListarGrantsVigentes(WAREHOUSE) == [otro]


class CanalQueNoRetira(CanalDatos):
    """Acepta la revocación sin error pero el privilegio sigue vigente."""

    def _EliminarGrantVigente(self, item):
        return None


def TestDiscrepanciaTrasRevocarEsFallido():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales()
    datos = CanalQueNoRetira()
    datos.ConfigurarGrantsVigentes(TABLA, [item])
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.estado is EstadoItem.FALLIDO
    assert "sigue vigente" in linea.detalle
    assert "control.produccion.ventas" in linea.detalle


class CanalQueFallaAlVerificar(CanalDatos):
    """La lectura posterior a la revocación falla."""

    def EjecutarRevocacion(self, item):
        super().EjecutarRevocacion(item)
        self.FallarLectura(item.objeto, ErrorCanal("timeout leyendo SHOW GRANTS"))


def TestVerificacionQueNoPuedeLeerseEsFallidoSinAfirmarQueSigue():
    item = Item(LUIS, "SELECT", TABLA)
    datos = CanalQueFallaAlVerificar()
    datos.ConfigurarGrantsVigentes(TABLA, [item])
    _, control = Canales()
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.estado is EstadoItem.FALLIDO
    assert "no se pudo verificar" in linea.detalle
    assert "timeout" in linea.detalle


def TestObjetoInexistenteAlEjecutarEsFallidoNombrandoElObjeto():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    datos.ConfigurarEscenario(item, EscenarioSimulacion.OBJETO_INEXISTENTE)
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.estado is EstadoItem.FALLIDO
    assert "control.produccion.ventas" in linea.detalle
    assert linea.detalle.startswith("No se pudo revocar")


class CanalPrincipalInexistente(CanalDatos):
    def EjecutarRevocacion(self, item):
        raise ErrorCanal("[PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name luis@empresa.com.")


def TestPrincipalInexistenteEsFallidoNombrandoElPrincipal():
    item = Item(LUIS, "SELECT", TABLA)
    datos = CanalPrincipalInexistente()
    datos.ConfigurarGrantsVigentes(TABLA, [item])
    _, control = Canales()
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.estado is EstadoItem.FALLIDO
    assert "luis@empresa.com" in linea.detalle
    assert "no existe" in linea.detalle


def TestRechazoDeUnityCatalogEsPrivilegiosInsuficientes():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    datos.ConfigurarEscenario(item, EscenarioSimulacion.PERMISO_DENEGADO)
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert linea.detalle
    assert datos.ListarGrantsVigentes(TABLA) == [item]


class CanalQueExplota(CanalDatos):
    def EjecutarRevocacion(self, item):
        raise KeyError("respuesta inesperada")


def TestErrorNoPrevistoNoSePropagaYTieneMotivoLegible():
    item = Item(LUIS, "SELECT", TABLA)
    datos = CanalQueExplota()
    datos.ConfigurarGrantsVigentes(TABLA, [item])
    _, control = Canales()
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.estado is EstadoItem.FALLIDO
    assert linea.detalle.startswith("No se pudo revocar SELECT a 'luis@empresa.com'")


def TestItemBloqueadoEnPreFlightNoSeEjecuta():
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    linea = _Pipeline(datos, control).Revocar(item, Identidad(grupos=["Desarrollador"]))
    assert linea.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert control.operaciones_ejecutadas == []
    assert linea.identidad_ejecucion is None


def TestItemQueYaNoEstaVigenteSeInformaComoTal():
    item = Item(LUIS, "SELECT", TABLA)
    # El llamante tiene MANAGE (ve todas las filas): la ausencia es «ya no vigente».
    datos, control = Canales(datos={TABLA: [Item(ANA, "MANAGE", TABLA)]})
    linea = _Pipeline(datos, control).Revocar(item, ADMIN)
    assert linea.ya_no_vigente
    assert datos.operaciones_ejecutadas == []


class TestIdentidadDeEjecucion:
    def TestModoBrokerEnControlEsLaApp(self):
        item = Item(LUIS, "CAN_USE", WAREHOUSE)
        datos, control = Canales(control={WAREHOUSE: [item]})
        linea = _Pipeline(datos, control, identidad_ejecucion="app").Revocar(item, ADMIN)
        assert linea.identidad_ejecucion == "app"

    def TestDatosEsElLlamanteAunEnModoBroker(self):
        item = Item(LUIS, "SELECT", TABLA)
        datos, control = Canales(datos={TABLA: [item]})
        linea = _Pipeline(datos, control, identidad_ejecucion="app").Revocar(item, ADMIN)
        assert linea.identidad_ejecucion == "llamante"

    def TestDatabricksAppsUsaLaCredencialDelLlamante(self):
        item = Item(LUIS, "CAN_USE", APP)
        datos, control = Canales(control={APP: [item]})
        pipeline = _Pipeline(
            datos,
            control,
            identidad_ejecucion="app",
            usa_credencial_llamante=lambda objeto: objeto.plano is Plano.DATOS
            or objeto.tipo is TipoObjeto.DATABRICK_APP,
        )
        assert pipeline.Revocar(item, ADMIN).identidad_ejecucion == "llamante"

    def TestSinModoBrokerTodoEsElLlamante(self):
        item = Item(LUIS, "CAN_USE", WAREHOUSE)
        datos, control = Canales(control={WAREHOUSE: [item]})
        assert _Pipeline(datos, control).Revocar(item, ADMIN).identidad_ejecucion == "llamante"


class TestOrigenDelPrivilegio:
    def TestOrigenInformadoPorElIndice(self):
        item = Item(LUIS, "SELECT", TABLA)
        datos, control = Canales(datos={TABLA: [item]})
        linea = _Pipeline(datos, control, origen_de=lambda i: "app").Revocar(item, ADMIN)
        assert linea.origen == "app"

    def TestIndiceQueFallaDejaElOrigenSinDeterminar(self):
        def Falla(item):
            raise RuntimeError("bitácora no consultable")

        item = Item(LUIS, "SELECT", TABLA)
        datos, control = Canales(datos={TABLA: [item]})
        linea = _Pipeline(datos, control, origen_de=Falla).Revocar(item, ADMIN)
        assert linea.estado is EstadoItem.REVOCADO
        assert linea.origen is None

    def TestSinIndiceElOrigenQuedaSinDeterminar(self):
        item = Item(ANA, "SELECT", TABLA)
        datos, control = Canales(datos={TABLA: [item]})
        assert _Pipeline(datos, control).Revocar(item, ADMIN).origen is None
