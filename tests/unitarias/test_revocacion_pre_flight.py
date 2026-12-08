"""Pre-flight de la revocación (change `fronted-mejorado-revocar`, tarea 4.1).

Spec `grant-revocation`: solo se revocan privilegios directos y revocables;
la autoridad del llamante se valida con las mismas reglas que al otorgar; un
privilegio que ya no está vigente no se ejecuta; la clasificación es de solo
lectura e indica si el privilegio es propio.
"""

from _soporte_revocacion import (
    ANA,
    DESARROLLADOR,
    ESQUEMA,
    LUIS,
    OPERADORES,
    TABLA,
    WAREHOUSE,
    Canales,
    CrearPreFlight,
    Identidad,
    Item,
)

from control_accesos.canales.errores import ErrorCanal
from control_accesos.dominio.enumeraciones import EstadoItem
from control_accesos.pipeline.pre_flight_revocacion import MotivoBloqueoRevocacion
from control_accesos.resolucion.politicas import BaseAutoridad


def _Unico(clasificacion):
    assert len(clasificacion.items) == 1
    return clasificacion.items[0]


def _SinEscrituras(*canales):
    return all(canal.operaciones_ejecutadas == [] for canal in canales)


def TestPrivilegioDirectoVigentePasa():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert clasificado.ejecutable
    assert clasificado.motivo is None
    assert clasificado.decision.base is BaseAutoridad.DECIDE_UNITY_CATALOG


def TestPrivilegioQueYaNoEstaVigenteNoSeEjecuta():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(LUIS, "MODIFY", TABLA)]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert not clasificado.ejecutable
    assert clasificado.motivo is MotivoBloqueoRevocacion.NO_VIGENTE
    assert clasificado.resultado.estado is EstadoItem.FALLIDO
    assert "ya no" in clasificado.resultado.detalle and "vigente" in clasificado.resultado.detalle
    assert _SinEscrituras(datos, control)


def TestHeredadoDeUnContenedorSeRechazaNombrandoloSinEjecutar():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(LUIS, "SELECT", ESQUEMA)]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert clasificado.motivo is MotivoBloqueoRevocacion.HEREDADO_CONTENEDOR
    assert "control.produccion" in clasificado.resultado.detalle
    assert _SinEscrituras(datos, control)


def TestHeredadoDeUnGrupoSeRechazaNombrandoElGrupo():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(DESARROLLADOR, "SELECT", TABLA)]})
    grupos = {LUIS: ["Desarrollador"]}
    pre_flight = CrearPreFlight(datos, control, grupos_de_principal=lambda p: grupos.get(p, []))
    clasificado = _Unico(pre_flight.Clasificar([item], Identidad()))
    assert clasificado.motivo is MotivoBloqueoRevocacion.HEREDADO_GRUPO
    assert "Desarrollador" in clasificado.resultado.detalle
    assert _SinEscrituras(datos, control)


def TestHeredadoDeGrupoDelPropioLlamanteSinConsultaDeGrupos():
    """Los grupos del llamante se conocen por su identidad aunque no haya consulta inyectada."""
    item = Item(ANA, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(DESARROLLADOR, "SELECT", TABLA)]})
    clasificado = _Unico(
        CrearPreFlight(datos, control).Clasificar([item], Identidad(grupos=["Desarrollador"]))
    )
    assert clasificado.motivo is MotivoBloqueoRevocacion.HEREDADO_GRUPO


def TestLaPropiedadNoSeRevoca():
    item = Item(LUIS, "IS_OWNER", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad(grupos=["admins"])))
    assert clasificado.motivo is MotivoBloqueoRevocacion.NO_REVOCABLE
    assert "propiedad" in clasificado.resultado.detalle
    assert _SinEscrituras(datos, control)


def TestSinAutoridadEnControlQuedaPrivilegiosInsuficientesSinEjecutar():
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad(grupos=["Desarrollador"])))
    assert clasificado.motivo is MotivoBloqueoRevocacion.SIN_AUTORIDAD
    assert clasificado.resultado.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    assert "CAN_MANAGE" in clasificado.resultado.detalle
    assert _SinEscrituras(datos, control)


def TestConNivelDeAdministracionEnControlEsEjecutable():
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item, Item(ANA, "CAN_MANAGE", WAREHOUSE)]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert clasificado.ejecutable
    assert clasificado.decision.base is BaseAutoridad.ADMINISTRACION_DIRECTA


def TestAdministradorDelWorkspaceEsEjecutableEnControl():
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad(grupos=["admins"])))
    assert clasificado.ejecutable
    assert clasificado.decision.base is BaseAutoridad.GRUPO_ADMINISTRADORES


def TestSinIdentidadNadaEsEjecutable():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [item]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], None))
    assert clasificado.motivo is MotivoBloqueoRevocacion.SIN_AUTORIDAD
    assert clasificado.resultado.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES


def TestObjetoInexistenteFallaNombrandoElObjeto():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales()
    datos.FallarLectura(TABLA, ErrorCanal("[TABLE_OR_VIEW_NOT_FOUND] The table cannot be found."))
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert clasificado.motivo is MotivoBloqueoRevocacion.ERROR_CONSULTA
    assert clasificado.resultado.estado is EstadoItem.FALLIDO
    detalle = clasificado.resultado.detalle
    assert "control.produccion.ventas" in detalle and "no existe" in detalle


def TestPrivilegioConEspacioOGuionBajoCoincide():
    """`SHOW GRANTS` escribe `APPLY TAG`; las vistas, `APPLY_TAG`."""
    item = Item(LUIS, "APPLY_TAG", TABLA)
    datos, control = Canales(datos={TABLA: [Item(LUIS, "APPLY TAG", TABLA)]})
    assert _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad())).ejecutable


def TestIdentificadorDelPrincipalSinDistinguirMayusculas():
    item = Item(LUIS, "SELECT", TABLA)
    vigente = Item(type(LUIS)("Luis@Empresa.com", LUIS.tipo), "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [vigente]})
    assert _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad())).ejecutable


def TestLasLecturasNoCrecenConLosItemsDelMismoObjeto():
    """Una lectura de vigencia y una de autoridad por objeto, no por ítem."""
    items = [Item(LUIS, "SELECT", TABLA), Item(LUIS, "MODIFY", TABLA), Item(ANA, "SELECT", TABLA)]
    datos, control = Canales(datos={TABLA: items})
    CrearPreFlight(datos, control).Clasificar(items[:1], Identidad())
    lecturas_con_uno = len(datos.lecturas)
    datos.lecturas.clear()
    CrearPreFlight(datos, control).Clasificar(items, Identidad())
    assert len(datos.lecturas) == lecturas_con_uno <= 2
    assert set(datos.lecturas) == {TABLA}


def TestOrdenDeLosItemsSeConserva():
    items = [Item(LUIS, "CAN_USE", WAREHOUSE), Item(LUIS, "SELECT", TABLA), Item(ANA, "SELECT", TABLA)]
    datos, control = Canales(datos={TABLA: items[1:2]}, control={WAREHOUSE: items[:1]})
    clasificacion = CrearPreFlight(datos, control).Clasificar(items, Identidad(grupos=["admins"]))
    assert [c.item for c in clasificacion.items] == items
    assert clasificacion.ejecutables == tuple(items[:2])
    assert [c.item for c in clasificacion.bloqueados] == items[2:]


class TestPrivilegioPropio:
    def TestPrincipalIgualAlLlamante(self):
        item = Item(ANA, "SELECT", TABLA)
        datos, control = Canales(datos={TABLA: [item]})
        assert _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad())).es_propio

    def TestGrupoDelQueElLlamanteObtieneSuAutoridad(self):
        item = Item(OPERADORES, "CAN_MANAGE", WAREHOUSE)
        datos, control = Canales(control={WAREHOUSE: [item]})
        clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad(grupos=["Operadores"])))
        assert clasificado.ejecutable
        assert clasificado.es_propio

    def TestGrupoDelLlamanteQueNoLeDaAutoridadNoEsPropio(self):
        item = Item(DESARROLLADOR, "CAN_USE", WAREHOUSE)
        datos, control = Canales(control={WAREHOUSE: [item, Item(ANA, "CAN_MANAGE", WAREHOUSE)]})
        clasificado = _Unico(
            CrearPreFlight(datos, control).Clasificar([item], Identidad(grupos=["Desarrollador"]))
        )
        assert clasificado.ejecutable
        assert not clasificado.es_propio

    def TestOtroPrincipalNoEsPropio(self):
        item = Item(LUIS, "SELECT", TABLA)
        datos, control = Canales(datos={TABLA: [item]})
        assert not _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad())).es_propio


# --------------------------------------------------------------------- #
# Hallazgos de las integrales Free (9.2), aprobados el 2026-12-04.
# --------------------------------------------------------------------- #


def TestSinAutoridadEnControlNombraLaRevocacion():
    """El motivo identifica la operación revocar, no otorgar."""
    item = Item(LUIS, "CAN_USE", WAREHOUSE)
    datos, control = Canales(control={WAREHOUSE: [item]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    detalle = clasificado.resultado.detalle
    assert "no puede revocar CAN_USE" in detalle and "otorgar" not in detalle


def TestPrivilegioAjenoNoVisibleParaElLlamanteEsSinAutoridad():
    """Con la credencial del llamante solo se ven sus filas: no se afirma «ya no vigente»."""
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(ANA, "SELECT", TABLA)]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert clasificado.motivo is MotivoBloqueoRevocacion.SIN_AUTORIDAD
    assert clasificado.resultado.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES
    detalle = clasificado.resultado.detalle
    assert "vigente" not in detalle and "MANAGE" in detalle and "revocar" in detalle
    assert _SinEscrituras(datos, control)


def TestFilasDelGrupoDelLlamanteNoCompletanLaVista():
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(DESARROLLADOR, "SELECT", TABLA)]})
    identidad = Identidad(grupos=["Desarrollador"])
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], identidad))
    assert clasificado.motivo is MotivoBloqueoRevocacion.SIN_AUTORIDAD


def TestConManageConfirmadoElAusenteYaNoEstaVigente():
    """Quien tiene MANAGE ve todas las filas: la ausencia es «ya no vigente»."""
    item = Item(LUIS, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: [Item(ANA, "MANAGE", TABLA)]})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert clasificado.motivo is MotivoBloqueoRevocacion.NO_VIGENTE


def TestPrivilegioPropioAusenteYaNoEstaVigente():
    """El llamante siempre ve sus propias filas."""
    item = Item(ANA, "SELECT", TABLA)
    datos, control = Canales(datos={TABLA: []})
    clasificado = _Unico(CrearPreFlight(datos, control).Clasificar([item], Identidad()))
    assert clasificado.motivo is MotivoBloqueoRevocacion.NO_VIGENTE
