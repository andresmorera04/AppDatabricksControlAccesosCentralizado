"""Casos de uso real migrados de las pruebas de pantalla de Streamlit (tarea 6.7).

Change `fronted-mejorado-base`. Reescribe como pruebas del API los casos de
comportamiento de `tests/funcionales/test_uso_real_*_streamlit.py` (change
`ui-uso-real`) y de `test_ui_*_streamlit.py` (C9). Usan la vertical REAL
(`CrearVerticalUi`) por petición, con los mismos dobles de borde: solo se
sustituyen los extremos que hablan con el workspace.

La correspondencia caso antiguo -> caso nuevo está en
`results/fronted-mejorado-base/trazabilidad_pruebas_migradas.md`.
"""

import pytest
from _soporte_vertical_api import (
    ClientePermisos,
    Descubrimiento,
    DescubrimientoReal,
    EntradaSdk,
    Identidad,
    MontarApiReal,
    SesionSqlFalsa,
)

import control_accesos.ui.composicion as composicion
from control_accesos.canales.reales.canal_sql_datos import CanalSqlDatos
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.dominio.modelos import ObjetoSecurable

DESTINO = "destino@example.com"
SEGUNDO = "segundo@example.com"


def _Seleccion(tipo_objeto, objetos, privilegios, principales=(DESTINO,), tipo_principal="usuario"):
    return {
        "principales": [{"tipo": tipo_principal, "identificador": p} for p in principales],
        "objetos": [{"tipo": tipo_objeto, "identificador": o} for o in objetos],
        "privilegios": list(privilegios),
    }


def _Opciones(api, ruta, **parametros):
    respuesta = api.cliente.get(api.Ruta(ruta), params=parametros, headers=api.Encabezados())
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["opciones"]


# --------------------------------------------------------------------------
# Flujos de H5 (antes test_uso_real_flujo_streamlit.py)
# --------------------------------------------------------------------------


def _ApiFlujo(monkeypatch, identidad, sesion=None):
    return MontarApiReal(
        monkeypatch,
        identidad,
        cliente=ClientePermisos([EntradaSdk("admins")]),
        canal_datos=CanalSqlDatos(sesion or SesionSqlFalsa()),
        descubrimiento=DescubrimientoReal(),
    )


def TestPropietarioSinGrantVisibleNoQuedaBloqueado(monkeypatch):
    """Una tabla sin otorgamiento visible queda ejecutable y se otorga (obs. 2)."""
    sesion = SesionSqlFalsa()
    api = _ApiFlujo(monkeypatch, Identidad(), sesion)
    seleccion = _Seleccion("tabla_delta", ["ventas.oro.t1"], ["SELECT"])

    previsualizacion = api.Previsualizar(seleccion).json()
    assert [f["estado"] for f in previsualizacion["filas"]] == ["ejecutable"]
    assert [f["indicacion"] for f in previsualizacion["filas"]] == ["no determinada; decide Unity Catalog"]

    reporte = api.Confirmar(previsualizacion["id_previsualizacion"], seleccion).json()
    assert [f["estado"] for f in reporte["filas"]] == ["otorgado"]
    assert any(sentencia.startswith("GRANT") for sentencia in sesion.sentencias)


@pytest.mark.parametrize(
    ("tipo", "identificador"),
    [
        ("computo_serverless", "id-int"),
        ("computo_serverless", "id-aut"),
        ("databricks_app", "mi-app"),
        ("uso_token", "workspace"),
    ],
)
def TestAdministradorNoQuedaBloqueadoEnControl(monkeypatch, tipo, identificador):
    """Un administrador del workspace otorga en el plano de control (obs. 3)."""
    api = _ApiFlujo(monkeypatch, Identidad("admins"))
    seleccion = _Seleccion(tipo, [identificador], ["CAN_USE"])

    previsualizacion = api.Previsualizar(seleccion).json()
    assert [f["estado"] for f in previsualizacion["filas"]] == ["ejecutable"]

    reporte = api.Confirmar(previsualizacion["id_previsualizacion"], seleccion).json()
    assert [f["estado"] for f in reporte["filas"]] == ["otorgado"]
    assert len(api.extremos.cliente.escrituras) == 1


def TestSeOfrecenAmbosComputosServerlessConSuNombre(monkeypatch):
    """Se ofrecen el cómputo serverless interactivo y el automatizado, con su nombre (obs. 6)."""
    api = _ApiFlujo(monkeypatch, Identidad("admins"))

    etiquetas = [o["etiqueta"] for o in _Opciones(api, "ruta_objetos", tipo_objeto="computo_serverless")]

    assert etiquetas == ["Interactivo (id-int)", "Automatizado (id-aut)"]


def TestSeListanLosVolumenesDelEsquema(monkeypatch):
    """Los volúmenes de un esquema se listan (obs. 5)."""
    api = _ApiFlujo(monkeypatch, Identidad())

    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="volumen", catalogo="ventas", esquema="oro")

    assert [o["identificador"] for o in opciones] == ["ventas.oro.archivos"]


def TestSeListanLasExternalLocations(monkeypatch):
    """Las external locations se listan (obs. 5)."""
    api = _ApiFlujo(monkeypatch, Identidad())

    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="external_location")

    assert [o["identificador"] for o in opciones] == ["zona_externa"]


# --------------------------------------------------------------------------
# Confirmación y motivos (antes test_uso_real_motivos_streamlit.py)
# --------------------------------------------------------------------------

SELECCION_WAREHOUSE = _Seleccion("sql_warehouse", ["wh-1"], ["CAN_USE"], principales=(SEGUNDO,))


def _ApiMotivos(monkeypatch, identidad=None, cliente=None, descubrimiento=None):
    return MontarApiReal(
        monkeypatch,
        identidad or Identidad("admins"),
        cliente=cliente,
        descubrimiento=descubrimiento or Descubrimiento(),
    )


def TestConfirmarEnLaInteraccionSiguienteEjecutaUnaVez(monkeypatch):
    """La confirmación ejecuta una sola vez y deja evento en la bitácora (obs. 7)."""
    api = _ApiMotivos(monkeypatch)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]

    reporte = api.Confirmar(identificador, SELECCION_WAREHOUSE)
    repetida = api.Confirmar(identificador, SELECCION_WAREHOUSE)

    assert [f["estado"] for f in reporte.json()["filas"]] == ["otorgado"]
    assert api.extremos.bitacora.eventos
    assert repetida.status_code == 409
    assert len(api.extremos.cliente.escrituras) == 1


def TestCambiarLaSeleccionInvalidaLaPrevisualizacion(monkeypatch):
    """Con otra selección, la previsualización no se confirma ni escribe nada."""
    api = _ApiMotivos(monkeypatch)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]
    otra = _Seleccion("sql_warehouse", ["wh-1"], ["CAN_USE"], principales=("primero@example.com",))

    assert api.Confirmar(identificador, otra).status_code == 409
    assert api.extremos.cliente.escrituras == []


def TestLaPrevisualizacionGuardadaNoContieneCredenciales(monkeypatch):
    """El almacén de previsualizaciones no guarda tokens ni credenciales."""
    api = _ApiMotivos(monkeypatch)
    api.Previsualizar(SELECCION_WAREHOUSE)

    rutas = [ruta for ruta in api.cliente.app.routes if getattr(ruta, "endpoint", None)]
    previsualizar = next(r for r in rutas if r.path == api.Ruta("ruta_previsualizacion"))
    almacen = next(
        celda.cell_contents
        for celda in previsualizar.endpoint.__closure__
        if type(celda.cell_contents).__name__ == "AlmacenPrevisualizaciones"
    )
    volcado = repr(vars(almacen)).lower() + "".join(
        repr(vars(entrada.estado)).lower()
        for entradas in almacen._entradas.values()
        for entrada in entradas.values()
    )
    assert almacen.Cantidad() == 1
    assert not any(marca in volcado for marca in ("token", "bearer", "secret", "dapi"))


def TestSeleccionIncompletaSeExplicaEnEspanol(monkeypatch):
    """Una selección sin principals se rechaza identificando el conjunto faltante."""
    api = _ApiMotivos(monkeypatch)

    respuesta = api.Previsualizar({**SELECCION_WAREHOUSE, "principales": []})

    assert respuesta.status_code == 422
    assert respuesta.json()["errores"][0]["campo"] == "seleccion.principales"
    assert "Error" not in respuesta.text


def TestElFalloDeComposicionMuestraElMotivo(monkeypatch):
    """Si la operación no puede prepararse, se explica el motivo sin secretos."""
    api = _ApiMotivos(monkeypatch)

    def Fallar(**_):
        raise RuntimeError("No llegó la credencial del usuario. Bearer abc123")

    monkeypatch.setattr(composicion, "FabricaContextoLlamante", Fallar)
    respuesta = api.Previsualizar(SELECCION_WAREHOUSE)

    assert respuesta.status_code == 503
    assert "No llegó la credencial del usuario" in respuesta.json()["mensaje"]
    assert "RuntimeError" not in respuesta.text and "abc123" not in respuesta.text


def TestElFalloTecnicoIdentificaObjetoOperacionYCausa(monkeypatch):
    """Un fallo técnico al escribir identifica objeto, operación y causa."""
    cliente = ClientePermisos([EntradaSdk("admins")])

    def Rechazar(*args, **kwargs):
        raise RuntimeError("[INVALID_PARAMETER_VALUE] exactly one owner required")

    cliente.api_client.do = Rechazar
    api = _ApiMotivos(monkeypatch, cliente=cliente)
    identificador = api.Previsualizar(SELECCION_WAREHOUSE).json()["id_previsualizacion"]

    (fila,) = api.Confirmar(identificador, SELECCION_WAREHOUSE).json()["filas"]

    for fragmento in ("Fallo técnico", "CAN_USE", "wh-1", SEGUNDO, "exactly one owner required"):
        assert fragmento in fila["motivo"]


def TestElRechazoPorAutoridadSeDistingue(monkeypatch):
    """Sin autoridad, el ítem queda bloqueado con un motivo de autoridad y no es confirmable."""
    api = _ApiMotivos(
        monkeypatch, identidad=Identidad("equipo"), cliente=ClientePermisos([EntradaSdk("admins")])
    )

    datos = api.Previsualizar(SELECCION_WAREHOUSE).json()

    (fila,) = datos["filas"]
    assert fila["motivo"].startswith("Rechazo por autoridad")
    assert "ni directo ni heredado" in fila["motivo"]
    assert datos["id_previsualizacion"] is None


def TestUnFalloDeListadoNoQuedaOculto(monkeypatch):
    """Un listado denegado responde su fallo; no aparece como lista vacía."""

    class SinPrincipales(Descubrimiento):
        def DescubrirUsuarios(self):
            raise RuntimeError("listado denegado")

    api = _ApiMotivos(monkeypatch, descubrimiento=SinPrincipales())

    respuesta = api.cliente.get(
        api.Ruta("ruta_principales"), params={"tipo_principal": "usuario"}, headers=api.Encabezados()
    )
    otra = api.cliente.get(
        api.Ruta("ruta_objetos"), params={"tipo_objeto": "sql_warehouse"}, headers=api.Encabezados()
    )

    assert respuesta.status_code == 503
    assert "listado denegado" in respuesta.json()["mensaje"]
    assert otra.status_code == 200


# --------------------------------------------------------------------------
# Objeto que desaparece (antes test_uso_real_objeto_desaparecido_streamlit.py)
# --------------------------------------------------------------------------

T1 = "ventas.oro.t1"
T2 = "ventas.oro.t2"
SELECCION_TABLAS = _Seleccion("tabla_delta", [T1, T2], ["SELECT"], principales=(SEGUNDO,))


class Cambiante(Descubrimiento):
    """Descubrimiento cuyo contenido cambia entre peticiones."""

    def __init__(self):
        self.tablas = ["t1", "t2"]
        self.esquemas = ["oro", "plata"]
        self.falla = False

    def DescubrirEsquemas(self, catalogo):
        return tuple(ObjetoSecurable(f"{catalogo}.{n}", TipoObjeto.ESQUEMA) for n in self.esquemas)

    def DescubrirTablas(self, catalogo, esquema):
        if self.falla:
            raise PermissionError("listado denegado")
        return tuple(ObjetoSecurable(f"{catalogo}.{esquema}.{n}", TipoObjeto.TABLA_DELTA) for n in self.tablas)


def _Previsualizado(monkeypatch):
    descubrimiento, sesion = Cambiante(), SesionSqlFalsa()
    api = MontarApiReal(
        monkeypatch, Identidad(), descubrimiento=descubrimiento, canal_datos=CanalSqlDatos(sesion)
    )
    identificador = api.Previsualizar(SELECCION_TABLAS).json()["id_previsualizacion"]
    assert identificador
    return api, descubrimiento, sesion, identificador


def _SinGrants(sesion):
    return not [s for s in sesion.sentencias if s.startswith("GRANT")]


def TestElObjetoEliminadoSeNombraYNoSeEjecutaNada(monkeypatch):
    """Si un objeto previsualizado desaparece, se nombra y no se ejecuta nada."""
    api, descubrimiento, sesion, identificador = _Previsualizado(monkeypatch)
    descubrimiento.tablas = ["t1"]

    respuesta = api.Confirmar(identificador, SELECCION_TABLAS)

    assert respuesta.status_code == 409
    mensaje = respuesta.json()["mensaje"]
    assert T2 in mensaje and T1 not in mensaje
    assert "No se ejecutó nada" in mensaje
    assert _SinGrants(sesion)


def TestSiDesaparecenTodosTambienSeAvisa(monkeypatch):
    """Si desaparecen todos, el aviso los nombra a todos."""
    api, descubrimiento, sesion, identificador = _Previsualizado(monkeypatch)
    descubrimiento.tablas = []

    mensaje = api.Confirmar(identificador, SELECCION_TABLAS).json()["mensaje"]

    assert T1 in mensaje and T2 in mensaje
    assert _SinGrants(sesion)


def TestElEsquemaEliminadoNombraSusObjetos(monkeypatch):
    """Si desaparece el esquema, el aviso nombra sus objetos."""
    api, descubrimiento, sesion, identificador = _Previsualizado(monkeypatch)
    descubrimiento.esquemas = ["plata"]

    mensaje = api.Confirmar(identificador, SELECCION_TABLAS).json()["mensaje"]

    assert T1 in mensaje and T2 in mensaje
    assert _SinGrants(sesion)


def TestElAvisoNoSeRepiteEnLaSiguienteInteraccion(monkeypatch):
    """Tras el aviso, la previsualización quedó invalidada: no se repite el aviso."""
    api, descubrimiento, _, identificador = _Previsualizado(monkeypatch)
    descubrimiento.tablas = ["t1"]
    api.Confirmar(identificador, SELECCION_TABLAS)

    siguiente = api.Confirmar(identificador, SELECCION_TABLAS)

    assert siguiente.json()["codigo"] == "previsualizacion_no_vigente"


def TestQuitarUnObjetoNoAvisa(monkeypatch):
    """Si el usuario cambia la selección, no se muestra el aviso de desaparición."""
    api, _, sesion, identificador = _Previsualizado(monkeypatch)

    respuesta = api.Confirmar(identificador, _Seleccion("tabla_delta", [T1], ["SELECT"], principales=(SEGUNDO,)))

    assert respuesta.json()["codigo"] == "previsualizacion_no_vigente"
    assert _SinGrants(sesion)


def TestUnFalloDeListadoNoSeConfundeConUnaDesaparicion(monkeypatch):
    """Si el listado falla, se informa el fallo y no se ejecuta nada."""
    api, descubrimiento, sesion, identificador = _Previsualizado(monkeypatch)
    descubrimiento.falla = True

    respuesta = api.Confirmar(identificador, SELECCION_TABLAS)

    assert respuesta.status_code == 503
    assert "denegado" in respuesta.json()["mensaje"]
    assert "ya no está disponible" not in respuesta.text
    assert _SinGrants(sesion)


# --------------------------------------------------------------------------
# Selección (antes test_uso_real_seleccion_streamlit.py y test_ui_*_streamlit.py)
# --------------------------------------------------------------------------


def TestElTipoEsquemaOfreceLosEsquemasDelCatalogo(monkeypatch):
    """El tipo esquema lista los esquemas del catálogo elegido."""
    api = MontarApiReal(monkeypatch, Identidad(), descubrimiento=Descubrimiento())

    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="esquema", catalogo="ventas")

    assert [o["identificador"] for o in opciones] == ["ventas.oro", "ventas.plata"]


def TestUnTipoSinContenedorListaDirectamente(monkeypatch):
    """Un tipo sin contenedor se lista sin catálogo ni esquema."""
    api = MontarApiReal(monkeypatch, Identidad(), descubrimiento=Descubrimiento())

    opciones = _Opciones(api, "ruta_objetos", tipo_objeto="sql_warehouse")

    assert [o["identificador"] for o in opciones] == ["wh-1"]


def TestUnContenedorVacioDevuelveListaVacia(monkeypatch):
    """Un contenedor sin opciones responde una lista vacía, sin opción ficticia."""
    api = MontarApiReal(monkeypatch, Identidad(), descubrimiento=Descubrimiento())

    assert _Opciones(api, "ruta_esquemas", catalogo="vacio") == []


def TestLosPrincipalesSeFiltranPorTipo(monkeypatch):
    """La lista de principals contiene solo los del tipo pedido."""
    api = MontarApiReal(monkeypatch, Identidad(), descubrimiento=Descubrimiento())

    grupos = _Opciones(api, "ruta_principales", tipo_principal="grupo")

    assert [(o["tipo"], o["identificador"]) for o in grupos] == [("grupo", "equipo")]


def TestUnTipoDePrincipalSinOpcionesDevuelveListaVacia(monkeypatch):
    """Un tipo de principal sin opciones responde una lista vacía."""
    api = MontarApiReal(monkeypatch, Identidad(), descubrimiento=Descubrimiento())

    assert _Opciones(api, "ruta_principales", tipo_principal="service_principal") == []


def TestElPrincipalElegidoSeUsaEnTodosLosItems(monkeypatch):
    """Todos los ítems usan el principal elegido, aunque no sea el primero de la lista."""
    api = MontarApiReal(monkeypatch, Identidad("admins"), descubrimiento=Descubrimiento())
    seleccion = _Seleccion("sql_warehouse", ["wh-1"], ["CAN_USE", "CAN_MONITOR"], principales=(SEGUNDO,))

    filas = api.Previsualizar(seleccion).json()["filas"]

    assert {f["principal_identificador"] for f in filas} == {SEGUNDO}
    assert len(filas) == 2
