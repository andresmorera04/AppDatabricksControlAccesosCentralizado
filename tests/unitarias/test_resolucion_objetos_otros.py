"""Pruebas unitarias de la resolución de modelos, objetos externos y plano de control.

Change `fronted-mejorado-seleccion`, tarea 3.3 (design.md D4). Spec
`name-resolution`:

- modelos de ML: con la credencial OBO, listando los modelos de cada esquema
  pedido (un esquema que no existe deja sus nombres inexistentes);
- external locations y connections: contra el listado completo OBO;
- tipos del plano de control: contra el listado del descubridor de control
  **sin tope**, por nombre o por id; dos objetos con el mismo nombre dejan el
  nombre ambiguo con ambos candidatos.

Ninguna comprobación depende del límite de los listados de la interfaz: los
listados de la resolución se piden sin tope, de modo que nunca quedan
truncados.
"""

from types import SimpleNamespace

from control_accesos.canales.reales.descubrimiento_control import (
    ErrorListadoControl,
    ObjetoControlDescubierto,
)
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos
from control_accesos.seleccion.resultados import EstadoResolucion
from _soporte_resolucion import ClienteUcFalso, Reglas, RegistradorErroresFalso, SesionSqlFalsa


class _DescubridorControlFalso:
    """Doble del `DescubridorControl` (construido sin límite por la composición)."""

    def __init__(self, objetos=(), error=None):
        self._objetos = tuple(objetos)
        self._error = error
        self.llamadas = []

    def _Listar(self, tipo):
        self.llamadas.append(tipo)
        if self._error is not None:
            raise self._error
        return tuple(objeto for objeto in self._objetos if objeto.tipo is tipo)

    def ListarClusters(self):
        return self._Listar(TipoObjeto.COMPUTO_CLASICO)

    def ListarServerless(self):
        return self._Listar(TipoObjeto.COMPUTO_SERVERLESS)

    def ListarWarehouses(self):
        return self._Listar(TipoObjeto.SQL_WAREHOUSE)

    def ListarApps(self):
        return self._Listar(TipoObjeto.DATABRICK_APP)

    def ListarUsoTokens(self):
        return self._Listar(TipoObjeto.USO_TOKEN)


WAREHOUSES = (
    ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, "a1b2c3", "Warehouse Principal"),
    ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, "d4e5f6", "Analitica"),
    ObjetoControlDescubierto(TipoObjeto.SQL_WAREHOUSE, "g7h8i9", "Analitica"),
)


def _Resolutor(cliente=None, sesion=None, descubridor=None, registrador=None):
    return ResolutorObjetos(
        reglas=Reglas(),
        cliente_obo=cliente or ClienteUcFalso(catalogos=("ventas",)),
        sesion_sql=sesion or SesionSqlFalsa(),
        descubridor_control=descubridor or _DescubridorControlFalso(WAREHOUSES),
        registrador_errores=registrador,
        usuario="ana@example.com",
    )


class TestModelosDeMl:
    def TestModeloExistenteEInexistente(self):
        cliente = ClienteUcFalso(catalogos=("ventas",), modelos=[("ventas", "ml", "churn")])
        resultados = _Resolutor(cliente=cliente).Resolver(
            ["Ventas.ML.Churn", "ventas.ml.otro", "otro.ml.churn"], GrupoTipoObjeto.MODELO_ML
        )
        assert [resultado.estado for resultado in resultados] == [
            EstadoResolucion.VALIDO,
            EstadoResolucion.INEXISTENTE,
            EstadoResolucion.INEXISTENTE,
        ]
        assert resultados[0].elemento.tipo is TipoObjeto.MODELO_ML
        assert resultados[0].elemento.identificador == "ventas.ml.churn"

    def TestUnListadoPorEsquemaSinTope(self):
        cliente = ClienteUcFalso(
            catalogos=("ventas",), modelos=[("ventas", "ml", f"m{indice}") for indice in range(800)]
        )
        resultados = _Resolutor(cliente=cliente).Resolver(
            ["ventas.ml.m799", "ventas.ml.m1"], GrupoTipoObjeto.MODELO_ML
        )
        assert all(resultado.estado is EstadoResolucion.VALIDO for resultado in resultados)
        assert cliente.registered_models.llamadas == [{"catalog_name": "ventas", "schema_name": "ml"}]

    def TestEsquemaInexistenteDejaLosNombresInexistentes(self):
        """El SDK responde «no encontrado» para un esquema que no existe: no es un fallo."""

        class NotFound(Exception):
            error_code = "SCHEMA_DOES_NOT_EXIST"

        cliente = ClienteUcFalso(catalogos=("ventas",), error_modelos=NotFound("no existe"))
        (resultado,) = _Resolutor(cliente=cliente).Resolver(["ventas.nada.m"], GrupoTipoObjeto.MODELO_ML)
        assert resultado.estado is EstadoResolucion.INEXISTENTE


class TestObjetosExternos:
    def TestExternalLocationPorNombreSimple(self):
        sesion = SesionSqlFalsa(external_locations=["ubicacion.cruda", "Ubicacion_Oro"])
        resultados = _Resolutor(sesion=sesion).Resolver(
            ["ubicacion.cruda", "ubicacion_oro", "nada"], GrupoTipoObjeto.EXTERNAL_LOCATION
        )
        assert [resultado.estado for resultado in resultados] == [
            EstadoResolucion.VALIDO,
            EstadoResolucion.VALIDO,
            EstadoResolucion.INEXISTENTE,
        ]
        assert resultados[1].elemento.identificador == "ubicacion_oro"
        assert resultados[1].elemento.tipo is TipoObjeto.EXTERNAL_LOCATION

    def TestConnection(self):
        cliente = ClienteUcFalso(catalogos=(), conexiones=("conexion_sqlserver",))
        (resultado,) = _Resolutor(cliente=cliente).Resolver(["CONEXION_SQLSERVER"], GrupoTipoObjeto.CONNECTION)
        assert resultado.estado is EstadoResolucion.VALIDO
        assert resultado.elemento.tipo is TipoObjeto.CONNECTION


class TestPlanoDeControl:
    def TestWarehousePorNombreYPorId(self):
        resultados = _Resolutor().Resolver(["warehouse principal", "d4e5f6"], GrupoTipoObjeto.SQL_WAREHOUSE)
        assert [resultado.estado for resultado in resultados] == [EstadoResolucion.VALIDO, EstadoResolucion.VALIDO]
        assert resultados[0].elemento.identificador == "a1b2c3"
        assert resultados[0].elemento.tipo is TipoObjeto.SQL_WAREHOUSE
        assert resultados[0].etiqueta == "Warehouse Principal"
        assert resultados[1].etiqueta == "Analitica"

    def TestNombreCompartidoPorDosWarehousesEsAmbiguo(self):
        (resultado,) = _Resolutor().Resolver(["Analitica"], GrupoTipoObjeto.SQL_WAREHOUSE)
        assert resultado.estado is EstadoResolucion.AMBIGUO
        assert [candidato.elemento.identificador for candidato in resultado.candidatos] == ["d4e5f6", "g7h8i9"]
        assert all("Analitica" in candidato.etiqueta for candidato in resultado.candidatos)

    def TestWarehouseInexistente(self):
        (resultado,) = _Resolutor().Resolver(["nada"], GrupoTipoObjeto.SQL_WAREHOUSE)
        assert resultado.estado is EstadoResolucion.INEXISTENTE

    def TestUnSoloListadoPorOperacion(self):
        descubridor = _DescubridorControlFalso(WAREHOUSES)
        _Resolutor(descubridor=descubridor).Resolver(["a1b2c3", "d4e5f6", "nada"], GrupoTipoObjeto.SQL_WAREHOUSE)
        assert descubridor.llamadas == [TipoObjeto.SQL_WAREHOUSE]

    def TestUsoDeTokensPorIdentificadorLogico(self):
        descubridor = _DescubridorControlFalso([ObjetoControlDescubierto(TipoObjeto.USO_TOKEN, "workspace", None)])
        (resultado,) = _Resolutor(descubridor=descubridor).Resolver(["workspace"], GrupoTipoObjeto.USO_TOKEN)
        assert resultado.estado is EstadoResolucion.VALIDO
        assert resultado.etiqueta == "workspace"

    def TestCadaTipoDeControlUsaSuListado(self):
        objetos = (
            ObjetoControlDescubierto(TipoObjeto.COMPUTO_CLASICO, "0101-abc", "cluster-etl"),
            ObjetoControlDescubierto(TipoObjeto.COMPUTO_SERVERLESS, "srv-1", "Default Interactive Compute"),
            ObjetoControlDescubierto(TipoObjeto.DATABRICK_APP, "securitymanager", "securitymanager"),
        )
        resolutor = _Resolutor(descubridor=_DescubridorControlFalso(objetos))
        assert resolutor.Resolver(["cluster-etl"], GrupoTipoObjeto.COMPUTO_CLASICO)[0].estado is EstadoResolucion.VALIDO
        assert (
            resolutor.Resolver(["Default Interactive Compute"], GrupoTipoObjeto.COMPUTO_SERVERLESS)[0].estado
            is EstadoResolucion.VALIDO
        )
        assert resolutor.Resolver(["securitymanager"], GrupoTipoObjeto.DATABRICK_APP)[0].estado is EstadoResolucion.VALIDO

    def TestFalloDelListadoDejaNoVerificablesYSeRegistra(self):
        registrador = RegistradorErroresFalso()
        descubridor = _DescubridorControlFalso(error=ErrorListadoControl("PERMISSION_DENIED"))
        resultados = _Resolutor(descubridor=descubridor, registrador=registrador).Resolver(
            ["a", "b"], GrupoTipoObjeto.SQL_WAREHOUSE
        )
        assert [resultado.estado for resultado in resultados] == [EstadoResolucion.NO_VERIFICABLE] * 2
        assert registrador.errores and registrador.errores[0]["usuario"] == "ana@example.com"

    def TestSinDescubridorDeControlEsNoVerificable(self):
        resolutor = ResolutorObjetos(
            reglas=Reglas(), cliente_obo=ClienteUcFalso(catalogos=()), sesion_sql=SesionSqlFalsa()
        )
        (resultado,) = resolutor.Resolver(["a1b2c3"], GrupoTipoObjeto.SQL_WAREHOUSE)
        assert resultado.estado is EstadoResolucion.NO_VERIFICABLE
