"""Pruebas funcionales del API de revocación (change `fronted-mejorado-revocar`, tarea 6.3).

Design.md D6 y D7: clasificar (solo lectura) y confirmar (modifica permisos,
uso único) un lote de revocación sobre el mismo almacén de confirmaciones
que el otorgamiento, con una huella propia de revocación.
"""

import sys
from pathlib import Path

from _soporte_api import TOKEN_ANA, TOKEN_BETO, MontarApi

_UNITARIAS = str(Path(__file__).resolve().parents[1] / "unitarias")
if _UNITARIAS not in sys.path:
    sys.path.insert(0, _UNITARIAS)

from _soporte_revocacion import Canales, CrearPreFlight, RegistradorEventos  # noqa: E402

from control_accesos.api.almacen_previsualizaciones import AlmacenPrevisualizaciones  # noqa: E402
from control_accesos.canales.simulados.canales_simulados import EscenarioSimulacion  # noqa: E402
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal  # noqa: E402
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal  # noqa: E402
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion  # noqa: E402

ANA = Principal("ana@empresa.com", TipoPrincipal.USUARIO)
LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
TABLA = ObjetoSecurable("ventas.core.clientes", TipoObjeto.TABLA_DELTA)
WH = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
WH_AJENO = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)


def _Item(principal, privilegio, objeto):
    return {
        "principal": {"tipo": principal.tipo.value, "identificador": principal.identificador},
        "privilegio": privilegio,
        "objeto": {"tipo": objeto.tipo.value, "identificador": objeto.identificador},
    }


SELECT_TABLA = _Item(LUIS, "SELECT", TABLA)
USO_WH = _Item(LUIS, "CAN_USE", WH)
USO_WH_AJENO = _Item(LUIS, "CAN_USE", WH_AJENO)


class Mundo:
    """Estado compartido entre peticiones: canales, bitácora e inventario espía."""

    def __init__(self):
        self.canal_datos, self.canal_control = Canales(
            datos={TABLA: [ItemGrant(LUIS, "SELECT", TABLA), ItemGrant(LUIS, "MODIFY", TABLA)]},
            control={
                WH: [ItemGrant(ANA, "CAN_MANAGE", WH), ItemGrant(LUIS, "CAN_USE", WH)],
                WH_AJENO: [ItemGrant(LUIS, "CAN_USE", WH_AJENO)],
            },
        )
        self.eventos = RegistradorEventos()
        self.invalidados = []

    def Pipeline(self, token):
        return PipelineRevocacion(
            canal_datos=self.canal_datos,
            canal_control=self.canal_control,
            pre_flight=CrearPreFlight(self.canal_datos, self.canal_control),
            registrador_eventos=self.eventos,
            limite_items_por_lote=3,
        )

    def Inventario(self, token):
        mundo = self

        class InventarioEspia:
            def InvalidarObjeto(self, objeto):
                mundo.invalidados.append(objeto)

        return InventarioEspia()


def _Api(reloj=None):
    mundo = Mundo()
    opciones = {}
    if reloj is not None:
        opciones["almacen_previsualizaciones"] = AlmacenPrevisualizaciones(15, 5, reloj=reloj)
    entorno = MontarApi(fabrica_revocacion=mundo.Pipeline, fabrica_inventario=mundo.Inventario, **opciones)
    return entorno, mundo


def _Clasificar(entorno, items, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_clasificacion_revocacion"), json={"items": items}, headers=entorno.Encabezados(token)
    )


def _Confirmar(entorno, identificador, items, token=TOKEN_ANA, escritura=True):
    return entorno.cliente.post(
        entorno.Ruta("ruta_confirmacion_revocacion"),
        json={"id_confirmacion": identificador, "items": items},
        headers=entorno.Encabezados(token, escritura=escritura),
    )


def _Ejecutables(clasificacion):
    return [
        {k: fila[k] for k in ("principal", "privilegio", "objeto")} for fila in clasificacion["items"] if fila["ejecutable"]
    ]


class TestLotes:
    def TestLoteDeUno(self):
        entorno, mundo = _Api()
        clasificacion = _Clasificar(entorno, [USO_WH]).json()
        assert clasificacion["id_confirmacion"] and clasificacion["totales"] == {"ejecutables": 1, "bloqueados": 0}
        respuesta = _Confirmar(entorno, clasificacion["id_confirmacion"], [USO_WH])
        assert respuesta.status_code == 200
        cuerpo = respuesta.json()
        assert [l["estado"] for l in cuerpo["lineas"]] == ["revocado"]
        assert cuerpo["totales"]["revocado"] == 1
        assert ItemGrant(LUIS, "CAN_USE", WH) not in mundo.canal_control.ListarGrantsVigentes(WH)

    def TestLoteDeVariosConBloqueadoYResultadoParcial(self):
        entorno, mundo = _Api()
        mundo.canal_datos.ConfigurarEscenario(ItemGrant(LUIS, "SELECT", TABLA), EscenarioSimulacion.PERMISO_DENEGADO)
        clasificacion = _Clasificar(entorno, [SELECT_TABLA, USO_WH, USO_WH_AJENO]).json()
        bloqueado = next(f for f in clasificacion["items"] if f["objeto"]["identificador"] == "wh-2")
        assert bloqueado["ejecutable"] is False and bloqueado["motivo"] == "sin_autoridad" and bloqueado["detalle"]
        ejecutables = _Ejecutables(clasificacion)
        assert len(ejecutables) == 2
        cuerpo = _Confirmar(entorno, clasificacion["id_confirmacion"], ejecutables).json()
        estados = {l["objeto"]["identificador"]: l["estado"] for l in cuerpo["lineas"]}
        assert estados == {"ventas.core.clientes": "privilegios_insuficientes", "wh-1": "revocado"}
        assert next(l for l in cuerpo["lineas"] if l["estado"] != "revocado")["detalle"]

    def TestPrivilegioPropioSeSenala(self):
        entorno, _ = _Api()
        clasificacion = _Clasificar(entorno, [_Item(ANA, "CAN_MANAGE", WH)]).json()
        assert clasificacion["items"][0]["es_propio"] is True

    def TestSinEjecutablesNoHayConfirmacion(self):
        entorno, _ = _Api()
        clasificacion = _Clasificar(entorno, [USO_WH_AJENO]).json()
        assert clasificacion["id_confirmacion"] is None

    def TestInvalidaElInventarioDeLosObjetosAfectados(self):
        entorno, mundo = _Api()
        clasificacion = _Clasificar(entorno, [USO_WH]).json()
        _Confirmar(entorno, clasificacion["id_confirmacion"], [USO_WH])
        assert mundo.invalidados == [WH]


class TestConfirmacion:
    def TestUsoUnicoYConfirmacionRepetida(self):
        entorno, _ = _Api()
        identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
        assert _Confirmar(entorno, identificador, [USO_WH]).status_code == 200
        repetida = _Confirmar(entorno, identificador, [USO_WH])
        assert repetida.status_code == 409 and repetida.json()["codigo"] == "confirmacion_no_vigente"

    def TestDeOtroLlamante(self):
        entorno, mundo = _Api()
        identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
        assert _Confirmar(entorno, identificador, [USO_WH], token=TOKEN_BETO).status_code == 409
        assert ItemGrant(LUIS, "CAN_USE", WH) in mundo.canal_control.ListarGrantsVigentes(WH)

    def TestCaducada(self):
        instante = [0.0]
        entorno, _ = _Api(reloj=lambda: instante[0])
        identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
        instante[0] = 16 * 60
        assert _Confirmar(entorno, identificador, [USO_WH]).status_code == 409

    def TestConjuntoDistintoDelConfirmado(self):
        entorno, mundo = _Api()
        identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
        otro = _Item(LUIS, "MODIFY", TABLA)
        assert _Confirmar(entorno, identificador, [USO_WH, otro]).status_code == 409
        assert ItemGrant(LUIS, "MODIFY", TABLA) in mundo.canal_datos.ListarGrantsVigentes(TABLA)

    def TestElOrdenNoCambiaLaHuella(self):
        entorno, _ = _Api()
        identificador = _Clasificar(entorno, [SELECT_TABLA, USO_WH]).json()["id_confirmacion"]
        assert _Confirmar(entorno, identificador, [USO_WH, SELECT_TABLA]).status_code == 200

    def TestAutoridadPerdidaEnUnItemAntesDeConfirmar(self):
        entorno, mundo = _Api()
        identificador = _Clasificar(entorno, [SELECT_TABLA, USO_WH]).json()["id_confirmacion"]
        mundo.canal_control.ConfigurarGrantsVigentes(WH, [ItemGrant(LUIS, "CAN_USE", WH)])
        cuerpo = _Confirmar(entorno, identificador, [SELECT_TABLA, USO_WH]).json()
        estados = {l["objeto"]["identificador"]: l["estado"] for l in cuerpo["lineas"]}
        assert estados == {"ventas.core.clientes": "revocado", "wh-1": "privilegios_insuficientes"}
        assert ItemGrant(LUIS, "CAN_USE", WH) in mundo.canal_control.ListarGrantsVigentes(WH)

    def TestOtorgamientoYRevocacionNoSeIntercambian(self):
        entorno, _ = _Api()
        id_revocacion = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
        seleccion = {"principales": [{"tipo": "usuario", "identificador": "luis@empresa.com"}], "objetos": [{"tipo": "sql_warehouse", "identificador": "abc123"}], "privilegios": ["CAN_USE"]}
        id_otorgamiento = entorno.cliente.post(
            entorno.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=entorno.Encabezados()
        ).json()["id_previsualizacion"]
        otorgar_con_revocacion = entorno.cliente.post(
            entorno.Ruta("ruta_confirmacion"),
            json={"id_previsualizacion": id_revocacion, "seleccion": seleccion},
            headers=entorno.Encabezados(escritura=True),
        )
        assert otorgar_con_revocacion.status_code == 409
        assert _Confirmar(entorno, id_otorgamiento, [USO_WH]).status_code == 409
        assert entorno.ejecucion.solicitudes == []
        assert _Confirmar(entorno, id_revocacion, [USO_WH]).status_code == 200

    def TestTopeCompartidoConLasPrevisualizaciones(self):
        entorno, _ = _Api()
        seleccion = {"principales": [{"tipo": "usuario", "identificador": "luis@empresa.com"}], "objetos": [{"tipo": "sql_warehouse", "identificador": "abc123"}], "privilegios": ["CAN_USE"]}
        id_otorgamiento = entorno.cliente.post(
            entorno.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=entorno.Encabezados()
        ).json()["id_previsualizacion"]
        maximo = entorno.configuracion.ObtenerAtributo("maximo_previsualizaciones_por_llamante")
        for _ in range(maximo):
            _Clasificar(entorno, [USO_WH])
        respuesta = entorno.cliente.post(
            entorno.Ruta("ruta_confirmacion"),
            json={"id_previsualizacion": id_otorgamiento, "seleccion": seleccion},
            headers=entorno.Encabezados(escritura=True),
        )
        assert respuesta.status_code == 409


class TestValidacionYProteccion:
    def TestLotePorEncimaDelMaximo(self):
        entorno, _ = _Api()
        items = [_Item(LUIS, p, TABLA) for p in ("SELECT", "MODIFY", "READ VOLUME", "EXECUTE")]
        respuesta = _Clasificar(entorno, items)
        assert respuesta.status_code == 422 and "3" in respuesta.json()["mensaje"]

    def TestLoteVacioYCamposDeMas(self):
        entorno, _ = _Api()
        assert _Clasificar(entorno, []).status_code == 422
        malo = {**USO_WH, "extra": True}
        assert _Clasificar(entorno, [malo]).status_code == 422

    def TestConfirmacionDesdeOtroOrigenSeRechaza(self):
        entorno, mundo = _Api()
        identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
        respuesta = _Confirmar(entorno, identificador, [USO_WH], escritura=False)
        assert respuesta.status_code == 403
        assert ItemGrant(LUIS, "CAN_USE", WH) in mundo.canal_control.ListarGrantsVigentes(WH)

    def TestClasificarEsSoloLectura(self):
        entorno, mundo = _Api()
        assert _Clasificar(entorno, [USO_WH, SELECT_TABLA]).status_code == 200
        assert mundo.canal_control.operaciones_ejecutadas == [] and mundo.canal_datos.operaciones_ejecutadas == []
        assert mundo.eventos.eventos == []


class TestInventarioTrasEscribir:
    """Tarea 6.4: la consulta posterior refleja la revocación pese a la caché."""

    def _Api(self):
        import time

        from _soporte_inventario_api import DescubridorFijo, DetectorFijo, IndiceFijo, SesionInventarioFalsa

        from control_accesos.canales.simulados.canales_simulados import CanalDatosSimulado
        from control_accesos.inventario.lector_control import LectorPermisosControl
        from control_accesos.inventario.lector_uc import LectorPrivilegiosUc
        from control_accesos.inventario.servicio import ServicioInventarioPrivilegios
        from control_accesos.resolucion.politicas import PoliticaAdministracion

        mundo = Mundo()
        servicio = ServicioInventarioPrivilegios(
            lector_uc=LectorPrivilegiosUc(
                sesion=SesionInventarioFalsa(), canal_datos=CanalDatosSimulado(), maximo_objetos_consulta_por_objeto=10
            ),
            lector_control=LectorPermisosControl(
                canal_control=mundo.canal_control,
                descubridor=DescubridorFijo([WH, WH_AJENO]),
                politica=PoliticaAdministracion(["CAN_MANAGE", "IS_OWNER"], "admins"),
                maximo_lecturas_concurrentes=2,
                segundos_vigencia_cache=3600,
                reloj=time.monotonic,
            ),
            indice=IndiceFijo(),
            detector=DetectorFijo(False),
        )
        entorno = MontarApi(fabrica_revocacion=mundo.Pipeline, fabrica_inventario=lambda token: servicio)
        return entorno, mundo

    def _Entradas(self, entorno):
        respuesta = entorno.cliente.post(
            entorno.Ruta("ruta_inventario"),
            json={"principal": {"tipo": "usuario", "identificador": "luis@empresa.com"}, "planos": ["control"]},
            headers=entorno.Encabezados(),
        )
        return {(e["privilegio"], e["objeto"]["identificador"]) for e in respuesta.json()["entradas"]}

    def TestConsultaPosteriorAUnaRevocacion(self):
        entorno, _ = self._Api()
        assert ("CAN_USE", "wh-1") in self._Entradas(entorno)
        identificador = _Clasificar(entorno, [USO_WH]).json()["id_confirmacion"]
        assert _Confirmar(entorno, identificador, [USO_WH]).status_code == 200
        assert ("CAN_USE", "wh-1") not in self._Entradas(entorno)


def TestOtorgarInvalidaElInventarioDelObjeto():
    entorno, mundo = _Api()
    seleccion = {
        "principales": [{"tipo": "usuario", "identificador": "luis@empresa.com"}],
        "objetos": [{"tipo": "sql_warehouse", "identificador": "abc123"}],
        "privilegios": ["CAN_USE"],
    }
    identificador = entorno.cliente.post(
        entorno.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=entorno.Encabezados()
    ).json()["id_previsualizacion"]
    respuesta = entorno.cliente.post(
        entorno.Ruta("ruta_confirmacion"),
        json={"id_previsualizacion": identificador, "seleccion": seleccion},
        headers=entorno.Encabezados(escritura=True),
    )
    assert respuesta.status_code == 200
    assert mundo.invalidados == [ObjetoSecurable("abc123", TipoObjeto.SQL_WAREHOUSE)]
