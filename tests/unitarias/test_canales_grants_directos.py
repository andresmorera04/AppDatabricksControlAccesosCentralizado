"""`ListarGrantsDirectos` por canal (change `fronted-mejorado-revocar`, tarea 2.4).

Delta de `channel-adapters` «Privilegios directos distinguibles de los
heredados» (design.md D3): la verificación de la revocación y el inventario
operan solo sobre los privilegios otorgados directamente sobre el objeto
consultado. `ListarGrantsVigentes` conserva su comportamiento.
"""

from control_accesos.canales.reales.canal_control_computo import CanalControlComputo
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos
from control_accesos.canales.reales.entrada_acl import EntradaAcl
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.resolucion.autorizador_broker import CanalControlBroker

TABLA = ObjetoSecurable(identificador="control.produccion.ventas", tipo=TipoObjeto.TABLA_DELTA)
WAREHOUSE = ObjetoSecurable(identificador="abc123", tipo=TipoObjeto.SQL_WAREHOUSE)
GRUPO = Principal(identificador="Desarrollador", tipo=TipoPrincipal.GRUPO)


class SesionFilas:
    """Sesión SQL doble que devuelve filas fijas de SHOW GRANTS."""

    def __init__(self, filas):
        self.filas = filas
        self.sentencias = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        return self.filas


# Filas como las del spike 1.2: la propia, la heredada del esquema y la del catálogo.
FILAS_SHOW_GRANTS = [
    ["Desarrollador", "SELECT", "TABLE", "control.produccion.ventas"],
    ["1738687d-4838-49ef-83fd-521f935a9ec2", "SELECT", "SCHEMA", "control.produccion"],
    ["Desarrollador", "MODIFY", "CATALOG", "control"],
    ["1738687d-4838-49ef-83fd-521f935a9ec2", "MODIFY", "TABLE", "control.produccion.ventas"],
]


def TestCanalSqlExcluyeHeredadosDelContenedor():
    canal = CanalSqlDatos(SesionFilas(FILAS_SHOW_GRANTS))
    directos = canal.ListarGrantsDirectos(TABLA)
    assert [(g.principal.identificador, g.privilegio) for g in directos] == [
        ("Desarrollador", "SELECT"),
        ("1738687d-4838-49ef-83fd-521f935a9ec2", "MODIFY"),
    ]
    assert all(g.objeto == TABLA for g in directos)


def TestCanalSqlVigentesConservaSuComportamiento():
    """`ListarGrantsVigentes` sigue devolviendo también las filas de los contenedores."""
    vigentes = CanalSqlDatos(SesionFilas(FILAS_SHOW_GRANTS)).ListarGrantsVigentes(TABLA)
    assert len(vigentes) == 4
    assert {g.objeto.tipo for g in vigentes} == {
        TipoObjeto.TABLA_DELTA,
        TipoObjeto.ESQUEMA,
        TipoObjeto.CATALOGO,
    }


class TransporteAcl:
    """Transporte con entradas directas y una heredada (solo visible para autoridad)."""

    def __init__(self):
        self.directas = (
            EntradaAcl(principal=GRUPO, nivel="CAN_USE"),
            EntradaAcl(
                principal=Principal(identificador="ana@empresa.com", tipo=TipoPrincipal.USUARIO),
                nivel="IS_OWNER",
            ),
        )

    def LeerAcl(self, recurso, identificador):
        return self.directas

    def EscribirAcl(self, recurso, identificador, entradas):  # pragma: no cover - solo lectura
        raise AssertionError("ListarGrantsDirectos no escribe.")

    def LeerAclParaAutoridad(self, recurso, identificador):  # pragma: no cover - no se usa aquí
        raise AssertionError("ListarGrantsDirectos no debe leer las entradas heredadas.")


def TestCanalControlExcluyeHeredadosDeLaAcl():
    directos = CanalControlComputo(TransporteAcl()).ListarGrantsDirectos(WAREHOUSE)
    assert [(g.principal.identificador, g.privilegio) for g in directos] == [
        ("Desarrollador", "CAN_USE"),
        ("ana@empresa.com", "IS_OWNER"),
    ]
    assert all(g.objeto == WAREHOUSE for g in directos)


def TestCanalBrokerDelegaLaLecturaDeDirectos():
    lectura = CanalControlComputo(TransporteAcl())
    broker = CanalControlBroker(autorizador=object(), canal_lectura=lectura, identidad_llamante=None)
    assert broker.ListarGrantsDirectos(WAREHOUSE) == lectura.ListarGrantsDirectos(WAREHOUSE)


def TestCanalSimuladoDistingueDirectosDeHeredados():
    canal = CanalDatosSimulado()
    directo = ItemGrant(principal=GRUPO, privilegio="SELECT", objeto=TABLA)
    heredado = ItemGrant(
        principal=GRUPO,
        privilegio="MODIFY",
        objeto=ObjetoSecurable(identificador="control.produccion", tipo=TipoObjeto.ESQUEMA),
    )
    canal.ConfigurarGrantsVigentes(TABLA, [directo, heredado])
    assert canal.ListarGrantsVigentes(TABLA) == [directo, heredado]
    assert canal.ListarGrantsDirectos(TABLA) == [directo]


def TestCanalControlSimuladoDirectos():
    canal = CanalControlSimulado()
    item = ItemGrant(principal=GRUPO, privilegio="CAN_USE", objeto=WAREHOUSE)
    canal.Otorgar(item)
    assert canal.ListarGrantsDirectos(WAREHOUSE) == [item]
    canal.Revocar(item)
    assert canal.ListarGrantsDirectos(WAREHOUSE) == []
