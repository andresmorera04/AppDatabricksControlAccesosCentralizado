"""Pruebas funcionales de previsualizar y confirmar (tarea 6.6).

Change `fronted-mejorado-base`, requisito modificado de `grant-management-ui`
«Confirmación explícita y revalidación al ejecutar» (sus nueve escenarios),
más «Aviso de un objeto previsualizado que deja de estar disponible» y
«Validación de la solicitud antes de previsualizar»; design.md D3 y D5.

- Previsualizar es de solo lectura y devuelve un identificador opaco cuando
  hay al menos un ítem ejecutable.
- Confirmar exige la protección de escritura, consume la previsualización una
  sola vez y ejecuta la selección, que el pipeline vuelve a clasificar.
"""

from _soporte_api import TOKEN_ANA, TOKEN_BETO, MontarApi

from control_accesos.api.almacen_previsualizaciones import AlmacenPrevisualizaciones
from control_accesos.dominio.enumeraciones import EstadoItem
from control_accesos.dominio.modelos import ItemGrant
from control_accesos.pipeline.pre_flight import ClasificacionPreFlight
from control_accesos.pipeline.reportador import TRAZABILIDAD_ITINERARIO_COMPLETO, LineaReporte, ReporteGrant

SELECCION = {
    "principales": [{"tipo": "usuario", "identificador": "ana@empresa.com"}],
    "objetos": [{"tipo": "catalogo", "identificador": "ventas"}],
    "privilegios": ["SELECT", "USE CATALOG"],
}
OTRA_SELECCION = {**SELECCION, "privilegios": ["SELECT"]}


class RelojFalso:
    def __init__(self):
        self.segundos = 0.0

    def __call__(self):
        return self.segundos


def _Previsualizar(entorno, seleccion=SELECCION, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=entorno.Encabezados(token)
    )


def _Confirmar(entorno, id_previsualizacion, seleccion=SELECCION, token=TOKEN_ANA):
    return entorno.cliente.post(
        entorno.Ruta("ruta_confirmacion"),
        json={"id_previsualizacion": id_previsualizacion, "seleccion": seleccion},
        headers=entorno.Encabezados(token, escritura=True),
    )


# --------------------------------------------------------------------------
# Previsualización
# --------------------------------------------------------------------------


def TestPrevisualizacionDevuelveFilasYIdentificador():
    """La previsualización devuelve las filas, los totales y un identificador opaco."""
    entorno = MontarApi()

    datos = _Previsualizar(entorno).json()

    assert datos["id_previsualizacion"]
    assert [(f["privilegio"], f["estado"]) for f in datos["filas"]] == [
        ("SELECT", "ejecutable"),
        ("USE CATALOG", "ejecutable"),
    ]
    assert datos["totales"] == {"ejecutables": 2, "bloqueados": 0}
    assert entorno.ejecucion.solicitudes == []


def TestPrevisualizacionTodoBloqueadoSinIdentificador():
    """Sin ítems ejecutables no hay previsualización confirmable."""
    entorno = MontarApi()

    def Bloquear(solicitud, identidad):
        from control_accesos.dominio.modelos import ResultadoItem

        item = ItemGrant(principal=solicitud.principal, privilegio="SELECT", objeto=solicitud.objeto)
        return ClasificacionPreFlight(
            items_ejecutables=(),
            items_bloqueados=(ResultadoItem.PrivilegiosInsuficientes(item, causa="sin autoridad"),),
            mensajes_por_item={},
        )

    entorno.previsualizacion.Previsualizar = Bloquear
    datos = _Previsualizar(entorno, OTRA_SELECCION).json()

    assert datos["id_previsualizacion"] is None
    assert datos["totales"] == {"ejecutables": 0, "bloqueados": 1}


def TestPrevisualizacionDeSeleccionNoValida():
    """Una selección que el dominio rechaza responde con el motivo en español."""
    entorno = MontarApi()

    respuesta = _Previsualizar(entorno, {**SELECCION, "privilegios": ["CAN_USE"]})

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "solicitud_no_valida"
    assert respuesta.json()["mensaje"]
    assert entorno.previsualizacion.solicitudes == []


def TestPrevisualizacionAplicaLosLimitesConfigurados():
    """Una lista por encima del máximo configurado se rechaza antes de previsualizar."""
    entorno = MontarApi()
    maximo = entorno.configuracion.ObtenerAtributo("limites_entrada")["maximo_elementos_por_lista"]

    respuesta = _Previsualizar(entorno, {**SELECCION, "privilegios": ["SELECT"] * (maximo + 1)})

    assert respuesta.status_code == 422
    assert entorno.previsualizacion.solicitudes == []


# --------------------------------------------------------------------------
# Los nueve escenarios del requisito modificado
# --------------------------------------------------------------------------


def TestEjecucionConfirmadaPorElUsuario():
    """Escenario 1: confirmar una previsualización vigente ejecuta una vez y reporta."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    respuesta = _Confirmar(entorno, identificador)

    assert respuesta.status_code == 200
    assert [f["estado"] for f in respuesta.json()["filas"]] == ["otorgado", "otorgado"]
    assert len(entorno.ejecucion.solicitudes) == 1


def TestFormularioModificadoTrasPrevisualizar():
    """Escenario 2: si la selección cambió, no se ejecuta y hay que previsualizar."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    respuesta = _Confirmar(entorno, identificador, OTRA_SELECCION)

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "previsualizacion_no_vigente"
    assert entorno.ejecucion.solicitudes == []


def TestPrivilegiosModificadosEntreRevisionYEjecucion():
    """Escenario 3: al confirmar se vuelve a clasificar; el reporte refleja lo vigente."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    def EjecutarSinAutoridad(solicitud, identidad_llamante=None):
        entorno.ejecucion.solicitudes.append(solicitud)
        return ReporteGrant(
            lineas=tuple(
                LineaReporte(
                    item=ItemGrant(principal=solicitud.principal, privilegio=p, objeto=solicitud.objeto),
                    estado=EstadoItem.PRIVILEGIOS_INSUFICIENTES,
                    detalle="El llamante ya no tiene autoridad.",
                    trazabilidad=TRAZABILIDAD_ITINERARIO_COMPLETO,
                )
                for p in solicitud.privilegios
            )
        )

    entorno.ejecucion.Ejecutar = EjecutarSinAutoridad
    respuesta = _Confirmar(entorno, identificador)

    assert {f["estado"] for f in respuesta.json()["filas"]} == {"privilegios_insuficientes"}


def TestConfirmacionEnUnaInteraccionPosterior():
    """Escenario 4: confirmar en otra petición, sin cambios, ejecuta una vez."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]
    entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados())

    assert _Confirmar(entorno, identificador).status_code == 200
    assert len(entorno.ejecucion.solicitudes) == 1


def TestConfirmacionRepetida():
    """Escenario 5: la segunda confirmación no ejecuta e indica previsualizar de nuevo."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    primera = _Confirmar(entorno, identificador)
    segunda = _Confirmar(entorno, identificador)

    assert primera.status_code == 200
    assert segunda.status_code == 409
    assert "previsualiza" in segunda.json()["mensaje"].lower()
    assert len(entorno.ejecucion.solicitudes) == 1


def TestPrevisualizacionCaducada():
    """Escenario 6: vencida la vigencia, no se ejecuta."""
    reloj = RelojFalso()
    almacen = AlmacenPrevisualizaciones(minutos_vigencia=1, maximo_por_llamante=5, reloj=reloj)
    entorno = MontarApi(almacen_previsualizaciones=almacen)
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    reloj.segundos = 61
    respuesta = _Confirmar(entorno, identificador)

    assert respuesta.status_code == 409
    assert entorno.ejecucion.solicitudes == []


def TestReinicioEntreRevisionYConfirmacion():
    """Escenario 7: tras un reinicio (otra instancia de la App) no se ejecuta."""
    antes = MontarApi()
    identificador = _Previsualizar(antes).json()["id_previsualizacion"]
    despues = MontarApi()

    respuesta = _Confirmar(despues, identificador)

    assert respuesta.status_code == 409
    assert despues.ejecucion.solicitudes == []


def TestPrevisualizacionDeOtroLlamante():
    """Escenario 8: otro usuario no puede confirmar la previsualización ajena."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno, token=TOKEN_ANA).json()["id_previsualizacion"]

    de_beto = _Confirmar(entorno, identificador, token=TOKEN_BETO)
    de_ana = _Confirmar(entorno, identificador, token=TOKEN_ANA)

    assert de_beto.status_code == 409
    assert de_ana.status_code == 200
    assert len(entorno.ejecucion.solicitudes) == 1


def TestDosPestanasDelMismoUsuario():
    """Escenario 9: dos previsualizaciones conviven; confirmar una deja la otra vigente."""
    entorno = MontarApi()
    pestana_uno = _Previsualizar(entorno, SELECCION).json()["id_previsualizacion"]
    pestana_dos = _Previsualizar(entorno, OTRA_SELECCION).json()["id_previsualizacion"]

    assert _Confirmar(entorno, pestana_uno, SELECCION).status_code == 200
    assert len(entorno.ejecucion.solicitudes) == 1
    assert _Confirmar(entorno, pestana_dos, OTRA_SELECCION).status_code == 200
    assert len(entorno.ejecucion.solicitudes) == 2


# --------------------------------------------------------------------------
# Objeto no disponible, protección y totales
# --------------------------------------------------------------------------


def TestObjetoEliminadoAntesDeConfirmar():
    """Si un objeto previsualizado ya no existe, no se ejecuta y se avisa nombrándolo."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]
    entorno.descubrimiento.catalogos = ()

    respuesta = _Confirmar(entorno, identificador)

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "objeto_no_disponible"
    assert "ventas" in respuesta.json()["mensaje"]
    assert entorno.ejecucion.solicitudes == []
    # La previsualización quedó invalidada.
    entorno.descubrimiento.catalogos = (type(entorno.descubrimiento)().catalogos[0],)
    assert _Confirmar(entorno, identificador).status_code == 409


def TestFalloDelListadoNoProduceElAviso():
    """Si el listado falla, no se afirma que el objeto desapareció ni se ejecuta nada."""
    from _soporte_api import ErrorDeDescubrimiento

    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]
    entorno.descubrimiento.fallo = ErrorDeDescubrimiento()

    respuesta = _Confirmar(entorno, identificador)

    assert respuesta.status_code == 503
    assert respuesta.json()["codigo"] == "descubrimiento_fallido"
    assert "ya no está disponible" not in respuesta.text
    assert entorno.ejecucion.solicitudes == []


def TestConfirmarExigeLaProteccionDeEscritura():
    """Sin la marca de la interfaz, la confirmación se rechaza sin ejecutar."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]

    respuesta = entorno.cliente.post(
        entorno.Ruta("ruta_confirmacion"),
        json={"id_previsualizacion": identificador, "seleccion": SELECCION},
        headers=entorno.Encabezados(),
    )

    assert respuesta.status_code == 403
    assert entorno.ejecucion.solicitudes == []


def TestTotalesDeUnLote():
    """Una solicitud por lote devuelve los totales por estado."""
    entorno = MontarApi()
    lote = {**SELECCION, "principales": SELECCION["principales"] + [{"tipo": "grupo", "identificador": "analistas"}],
            "privilegios": ["SELECT"]}

    from control_accesos.pipeline.reporte_lote import ReporteLoteGrant

    original = entorno.ejecucion.Ejecutar

    def EjecutarLote(solicitud, identidad_llamante=None):
        reporte = original(solicitud, identidad_llamante)
        return ReporteLoteGrant(
            lineas=reporte.lineas,
            total_items=len(reporte.lineas),
            totales_por_estado={EstadoItem.OTORGADO: len(reporte.lineas)},
        )

    entorno.ejecucion.Ejecutar = EjecutarLote
    identificador = _Previsualizar(entorno, lote).json()["id_previsualizacion"]
    datos = _Confirmar(entorno, identificador, lote).json()

    assert datos["totales"] == {
        "total_items": 2,
        "totales_por_estado": {"otorgado": 2, "fallido": 0, "privilegios_insuficientes": 0},
    }


# --------------------------------------------------------------------------
# Casos de C9 migrados (antes test_ui_confirmacion_streamlit.py y
# test_ui_reporte_streamlit.py)
# --------------------------------------------------------------------------


def TestPrevisualizacionMixtaConMotivos():
    """Una previsualización mixta presenta ejecutables y bloqueados con su motivo."""
    from control_accesos.dominio.enumeraciones import Plano
    from control_accesos.dominio.modelos import ResultadoItem
    from control_accesos.resolucion.modelos import MensajePrivilegiosInsuficientes

    entorno = MontarApi()

    def Mixta(solicitud, identidad):
        ejecutable = ItemGrant(principal=solicitud.principal, privilegio="SELECT", objeto=solicitud.objeto)
        bloqueado = ItemGrant(principal=solicitud.principal, privilegio="USE CATALOG", objeto=solicitud.objeto)
        motivo = MensajePrivilegiosInsuficientes(
            objeto=solicitud.objeto, plano=Plano.DATOS,
            privilegio_requerido="USE CATALOG", privilegio_faltante="MANAGE",
        )
        return ClasificacionPreFlight(
            items_ejecutables=(ejecutable,),
            items_bloqueados=(ResultadoItem.PrivilegiosInsuficientes(bloqueado, causa=motivo.ComoTexto()),),
            mensajes_por_item={bloqueado: motivo},
        )

    entorno.previsualizacion.Previsualizar = Mixta
    datos = _Previsualizar(entorno).json()

    assert [f["estado"] for f in datos["filas"]] == ["ejecutable", "privilegios_insuficientes"]
    bloqueada = datos["filas"][1]
    assert bloqueada["privilegio_requerido"] == "USE CATALOG"
    assert bloqueada["privilegio_faltante"] == "MANAGE"
    assert datos["id_previsualizacion"]
    assert datos["totales"] == {"ejecutables": 1, "bloqueados": 1}


def TestReporteConTresEstados():
    """El reporte presenta otorgado, fallido y privilegios insuficientes con su detalle."""
    entorno = MontarApi()
    identificador = _Previsualizar(entorno).json()["id_previsualizacion"]
    estados = (EstadoItem.OTORGADO, EstadoItem.FALLIDO, EstadoItem.PRIVILEGIOS_INSUFICIENTES)

    def EjecutarMixto(solicitud, identidad_llamante=None):
        entorno.ejecucion.solicitudes.append(solicitud)
        privilegios = ("SELECT", "USE CATALOG", "MODIFY")
        return ReporteGrant(
            lineas=tuple(
                LineaReporte(
                    item=ItemGrant(principal=solicitud.principal, privilegio=p, objeto=solicitud.objeto),
                    estado=estado,
                    detalle=None if estado is EstadoItem.OTORGADO else f"Detalle de {p}",
                    trazabilidad=TRAZABILIDAD_ITINERARIO_COMPLETO,
                )
                for p, estado in zip(privilegios, estados)
            )
        )

    entorno.ejecucion.Ejecutar = EjecutarMixto
    filas = _Confirmar(entorno, identificador).json()["filas"]

    assert [f["estado"] for f in filas] == ["otorgado", "fallido", "privilegios_insuficientes"]
    assert filas[1]["detalle"] == "Detalle de USE CATALOG"


# --------------------------------------------------------------------------
# Change `fronted-mejorado-seleccion`, tarea 5.4: principals de tipos mixtos,
# objetos con su tipo real dentro de un grupo, rechazo de tipos mezclados y
# del exceso de ítems (design.md D9).
# --------------------------------------------------------------------------

PRINCIPALES_MIXTOS = [
    {"tipo": "usuario", "identificador": "ana@empresa.com"},
    {"tipo": "grupo", "identificador": "analistas"},
    {"tipo": "service_principal", "identificador": "app-1"},
]
TABLAS_Y_VISTAS = [
    {"tipo": "tabla_delta", "identificador": "ventas.core.clientes"},
    {"tipo": "vista_sql", "identificador": "ventas.core.resumen"},
]


def TestPrincipalsDeTiposMixtosYObjetosDelMismoGrupo():
    """N a M: tres principals de tipos distintos por dos objetos de «Tablas / Vistas»."""
    entorno = MontarApi()
    seleccion = {"principales": PRINCIPALES_MIXTOS, "objetos": TABLAS_Y_VISTAS, "privilegios": ["SELECT"]}

    respuesta = _Previsualizar(entorno, seleccion)

    assert respuesta.status_code == 200
    assert len(respuesta.json()["filas"]) == 6
    assert {f["principal_tipo"] for f in respuesta.json()["filas"]} == {"usuario", "grupo", "service_principal"}
    assert {f["objeto_tipo"] for f in respuesta.json()["filas"]} == {"tabla_delta", "vista_sql"}


def TestConfirmacionDeUnaSeleccionNaM():
    entorno = MontarApi()
    seleccion = {"principales": PRINCIPALES_MIXTOS[:2], "objetos": TABLAS_Y_VISTAS, "privilegios": ["SELECT"]}
    identificador = _Previsualizar(entorno, seleccion).json()["id_previsualizacion"]

    respuesta = _Confirmar(entorno, identificador, seleccion=seleccion)

    assert respuesta.status_code == 200
    assert len(respuesta.json()["filas"]) == 4


def TestTiposDeObjetoMezcladosSeRechazanNombrandoLosTipos():
    entorno = MontarApi()
    for principales in (PRINCIPALES_MIXTOS[:1], PRINCIPALES_MIXTOS):
        seleccion = {
            "principales": principales,
            "objetos": [{"tipo": "catalogo", "identificador": "ventas"}, TABLAS_Y_VISTAS[0]],
            "privilegios": ["SELECT"],
        }
        respuesta = _Previsualizar(entorno, seleccion)
        assert respuesta.status_code == 422
        assert respuesta.json()["codigo"] == "solicitud_no_valida"
        assert "catalogo" in respuesta.json()["mensaje"] and "tabla_delta" in respuesta.json()["mensaje"]
    assert entorno.previsualizacion.solicitudes == []


def TestExcesoDeItemsSeRechazaAntesDePrevisualizar():
    entorno = MontarApi()
    limite = entorno.configuracion.ObtenerAtributo("limite_items_por_lote")
    cantidad = int(limite**0.5) + 1
    seleccion = {
        "principales": [{"tipo": "usuario", "identificador": f"u{i}@empresa.com"} for i in range(cantidad)],
        "objetos": [{"tipo": "tabla_delta", "identificador": f"ventas.core.t{i}"} for i in range(cantidad)],
        "privilegios": ["SELECT"],
    }

    respuesta = _Previsualizar(entorno, seleccion)

    assert respuesta.status_code == 422
    assert str(limite) in respuesta.json()["mensaje"]
    assert str(cantidad * cantidad) in respuesta.json()["mensaje"]
    assert entorno.previsualizacion.solicitudes == []
