"""Pruebas funcionales del servidor local en modo de canales simulados (tarea 6.8).

Change `fronted-mejorado-base`, design.md D13. Con `modo_canales_simulados`
activo, la App compone por petición una vertical simulada: identidad
simulada, descubrimiento con datos de demostración fijos y el pipeline real
sobre los canales simulados. Así las pruebas de navegador recorren la
interfaz completa sin conexión a ningún workspace.

- El flujo selección -> previsualización -> confirmación -> reporte funciona
  sin red.
- El archivo de propiedades distribuido tiene el modo desactivado.
- Con el modo inactivo no se usa ninguna pieza simulada.
"""

import pytest
from fastapi.testclient import TestClient

import control_accesos.api.composicion as composicion
import control_accesos.ui.composicion as composicion_ui
from control_accesos.api.servidor_local import CrearAplicacionLocalSimulada
from control_accesos.configuracion import ConfiguracionApp


@pytest.fixture
def SinRed(monkeypatch):
    """Hace fallar cualquier intento de crear un cliente real del workspace."""

    def Prohibido(*argumentos, **opciones):
        raise AssertionError("El modo simulado no debe crear clientes del workspace.")

    import databricks.sdk

    monkeypatch.setattr(databricks.sdk, "WorkspaceClient", Prohibido)
    monkeypatch.setattr(composicion, "CrearClienteWorkspaceSp", Prohibido)
    monkeypatch.setattr(composicion_ui, "FabricaContextoLlamante", Prohibido)
    monkeypatch.setattr(composicion_ui, "FabricaContextoBroker", Prohibido)


def _Api():
    configuracion = ConfiguracionApp.Cargar()
    rutas = configuracion.ObtenerAtributo("api")
    marca = configuracion.ObtenerAtributo("marca_peticion_interfaz")
    encabezado_obo = configuracion.ObtenerAtributo("nombre_encabezado_token_obo")
    cliente = TestClient(CrearAplicacionLocalSimulada(), raise_server_exceptions=False)

    def Ruta(nombre):
        return f"{rutas['prefijo']}{rutas[nombre]}"

    lectura = {encabezado_obo: "token-local"}
    escritura = {**lectura, marca["encabezado"]: marca["valor"], "Content-Type": "application/json"}
    return cliente, Ruta, lectura, escritura


def TestFlujoCompletoSinRed(SinRed):
    """Se elige, se previsualiza, se confirma y se obtiene el reporte sin red."""
    cliente, Ruta, lectura, escritura = _Api()

    usuarios = cliente.get(Ruta("ruta_principales"), params={"tipo_principal": "usuario"}, headers=lectura).json()
    catalogos = cliente.get(Ruta("ruta_catalogos"), headers=lectura).json()["opciones"]
    esquemas = cliente.get(Ruta("ruta_esquemas"), params={"catalogo": catalogos[0]}, headers=lectura).json()["opciones"]
    tablas = cliente.get(
        Ruta("ruta_objetos"),
        params={"tipo_objeto": "tabla_delta", "catalogo": catalogos[0], "esquema": esquemas[0]},
        headers=lectura,
    ).json()["opciones"]
    seleccion = {
        "principales": [{"tipo": "usuario", "identificador": usuarios["opciones"][0]["identificador"]}],
        "objetos": [{"tipo": "tabla_delta", "identificador": tablas[0]["identificador"]}],
        "privilegios": ["SELECT"],
    }

    previsualizacion = cliente.post(Ruta("ruta_previsualizacion"), json={"seleccion": seleccion}, headers=lectura).json()
    reporte = cliente.post(
        Ruta("ruta_confirmacion"),
        json={"id_previsualizacion": previsualizacion["id_previsualizacion"], "seleccion": seleccion},
        headers=escritura,
    )

    assert [f["estado"] for f in previsualizacion["filas"]] == ["ejecutable"]
    assert reporte.status_code == 200, reporte.text
    assert [f["estado"] for f in reporte.json()["filas"]] == ["otorgado"]


def TestDatosDeDemostracionCubrenTodosLosTipos(SinRed):
    """El descubrimiento simulado ofrece opciones para cada tipo de objeto."""
    cliente, Ruta, lectura, _ = _Api()
    tipos = cliente.get(Ruta("ruta_tipos_objeto"), headers=lectura).json()["tipos"]

    for tipo in tipos:
        parametros = {"tipo_objeto": tipo["tipo"]}
        if "catalogo" in tipo["contenedores"]:
            parametros["catalogo"] = "ventas"
        if "esquema" in tipo["contenedores"]:
            parametros["esquema"] = "core"
        opciones = cliente.get(Ruta("ruta_objetos"), params=parametros, headers=lectura).json()["opciones"]
        assert opciones, tipo["tipo"]


def TestEsquemaConCientosDeTablasParaListasExtensas(SinRed):
    """Un esquema de demostración tiene cientos de tablas (prueba de listas virtualizadas)."""
    cliente, Ruta, lectura, _ = _Api()

    tablas = cliente.get(
        Ruta("ruta_objetos"),
        params={"tipo_objeto": "tabla_delta", "catalogo": "ventas", "esquema": "historico"},
        headers=lectura,
    ).json()["opciones"]

    assert len(tablas) >= 300


def TestArchivoDistribuidoConModoDesactivado():
    """El archivo de propiedades distribuido no activa el modo simulado."""
    assert ConfiguracionApp.Cargar().ObtenerAtributo("modo_canales_simulados") is False


def TestModoInactivoNoUsaPiezasSimuladas():
    """Con el modo desactivado, ninguna dependencia es simulada."""
    dependencias = composicion.CrearDependenciasAplicacion(ConfiguracionApp.Cargar(), entorno={})

    nombres = {type(valor).__name__ for valor in dependencias.values()}
    assert not any("Simulad" in nombre for nombre in nombres)
    assert "fabrica_vertical" not in dependencias or dependencias["fabrica_vertical"] is None


# --------------------------------------------------------------------------
# Change `fronted-mejorado-seleccion`, tarea 5.6: contraparte simulada de las
# operaciones nuevas (listado mixto truncado, resolución, búsqueda remota).
# --------------------------------------------------------------------------


def TestListadoMixtoDePrincipalsTruncadoConEtiquetas(SinRed):
    cliente, Ruta, lectura, _ = _Api()
    datos = cliente.get(Ruta("ruta_principales"), headers=lectura).json()
    assert {o["tipo"] for o in datos["opciones"]} == {"usuario", "grupo", "service_principal"}
    assert datos["truncado"] is True
    assert datos["tipos_fallidos"] == []
    assert "11111111-2222-3333-4444-555555555555 (SP-Databricks-Jobs)" in [o["etiqueta"] for o in datos["opciones"]]


def TestResolucionDePrincipalsConLosCuatroEstados(SinRed):
    cliente, Ruta, lectura, _ = _Api()
    resultados = cliente.post(
        Ruta("ruta_resolucion_principales"),
        json={"nombres": ["ana.mora@empresa.com", "nadie@empresa.com", "Robot ETL", "dario.paz@empresa.com"]},
        headers=lectura,
    ).json()["resultados"]
    assert [r["estado"] for r in resultados] == ["valido", "inexistente", "ambiguo", "valido"]
    assert len(resultados[2]["candidatos"]) == 2


def TestResolucionDeObjetosConNoVerificable(SinRed):
    cliente, Ruta, lectura, _ = _Api()
    resultados = cliente.post(
        Ruta("ruta_resolucion_objetos"),
        json={
            "grupo": "tablas_vistas",
            "nombres": ["ventas.core.clientes", "ventas.core.nada", "inestable.core.t", "Ventas/Core/Resumen_Mensual"],
        },
        headers=lectura,
    ).json()["resultados"]
    assert [r["estado"] for r in resultados] == ["valido", "inexistente", "no_verificable", "valido"]
    assert resultados[3]["elemento"] == {"tipo": "vista_materializada", "identificador": "ventas.core.resumen_mensual"}


def TestResolucionDeObjetosDelPlanoDeControl(SinRed):
    cliente, Ruta, lectura, _ = _Api()
    (resultado,) = cliente.post(
        Ruta("ruta_resolucion_objetos"), json={"grupo": "sql_warehouse", "nombres": ["Warehouse de ventas"]}, headers=lectura
    ).json()["resultados"]
    assert resultado["elemento"] == {"tipo": "sql_warehouse", "identificador": "abc123def456"}


def TestBusquedaRemotaSimulada(SinRed):
    cliente, Ruta, lectura, _ = _Api()
    principales = cliente.get(Ruta("ruta_busqueda_principales"), params={"texto": "dario"}, headers=lectura).json()
    assert [o["identificador"] for o in principales["opciones"]] == ["dario.paz@empresa.com"]
    objetos = cliente.get(
        Ruta("ruta_busqueda_objetos"),
        params={"grupo": "tablas_vistas", "texto": "pedi", "catalogo": "ventas", "esquema": "core"},
        headers=lectura,
    ).json()
    assert [o["identificador"] for o in objetos["opciones"]] == ["ventas.core.pedidos"]


def TestListadoPorGrupoTablasVistasSimulado(SinRed):
    cliente, Ruta, lectura, _ = _Api()
    opciones = cliente.get(
        Ruta("ruta_objetos"), params={"grupo": "tablas_vistas", "catalogo": "ventas", "esquema": "core"}, headers=lectura
    ).json()["opciones"]
    assert {o["tipo"] for o in opciones} == {"tabla_delta", "streaming_table", "vista_materializada", "vista_sql"}
