"""Pruebas funcionales del API del inventario (change `fronted-mejorado-revocar`, tarea 6.1).

Spec `direct-grants-inventory` y design.md D7: inventario por principal, por
objetos o por ambos, con carga por plano, el alcance aplicado al llamante y
los avisos en la respuesta; objetos candidatos que no revelan lo no visible;
fallo parcial distinto de ausencia; solo lectura (sin protección de
escritura y sin ninguna escritura de permisos).
"""

from _soporte_api import TOKEN_ANA, TOKEN_BETO, MontarApi
from _soporte_inventario_api import ComponerInventario, FilaCatalogo, FilaEsquema, FilaTabla, IndiceFijo, Permiso

from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal

ANA = Principal("ana@empresa.com", TipoPrincipal.USUARIO)
LUIS = Principal("luis@empresa.com", TipoPrincipal.USUARIO)
VENTAS = ObjetoSecurable("ventas.core.clientes", TipoObjeto.TABLA_DELTA)
WH = ObjetoSecurable("wh-1", TipoObjeto.SQL_WAREHOUSE)
WH_AJENO = ObjetoSecurable("wh-2", TipoObjeto.SQL_WAREHOUSE)

PRIVILEGIOS = {
    "table_privileges": [
        FilaTabla("luis@empresa.com", "SELECT", "ventas.core.clientes"),  # Ana es propietaria de la tabla
        FilaTabla("luis@empresa.com", "SELECT", "ventas.core.pedidos"),  # Ana es propietaria del esquema
        FilaTabla("luis@empresa.com", "SELECT", "ventas.core.facturas"),
        FilaTabla("luis@empresa.com", "MODIFY", "costos.core.gastos"),  # Ana tiene MANAGE en el catálogo
        FilaTabla("luis@empresa.com", "SELECT", "otro.core.ajena"),  # Ana solo la otorgó
        FilaTabla("Equipo", "SELECT", "ventas.core.clientes"),
        FilaTabla("luis@empresa.com", "MODIFY", "ventas.core.clientes", heredado="SCHEMA"),
    ],
    "catalog_privileges": [FilaCatalogo("ana@empresa.com", "MANAGE", "costos")],
    "schema_privileges": [],
}
PROPIETARIOS = {
    "tables": [
        {"table_catalog": "ventas", "table_schema": "core", "table_name": "clientes", "table_owner": "ana@empresa.com"},
        {"table_catalog": "ventas", "table_schema": "core", "table_name": "pedidos", "table_owner": "otro@empresa.com"},
        {"table_catalog": "ventas", "table_schema": "core", "table_name": "facturas", "table_owner": "otro@empresa.com"},
        {"table_catalog": "costos", "table_schema": "core", "table_name": "gastos", "table_owner": "otro@empresa.com"},
        {"table_catalog": "otro", "table_schema": "core", "table_name": "ajena", "table_owner": "otro@empresa.com"},
    ],
    "schemata": [{"catalog_name": "ventas", "schema_name": "core", "schema_owner": "ana@empresa.com"}],
    "catalogs": [],
}
ACLS = {
    WH: [Permiso(ANA, "CAN_MANAGE", WH), Permiso(LUIS, "CAN_USE", WH)],
    WH_AJENO: [Permiso(LUIS, "CAN_USE", WH_AJENO)],
}


def _Api(es_admin_beto=False, **inventario):
    servicios = {}

    def Fabrica(token):
        if token not in servicios:
            servicios[token] = ComponerInventario(
                PRIVILEGIOS, PROPIETARIOS, ACLS, es_admin=(token == TOKEN_BETO and es_admin_beto), **inventario
            )
        return servicios[token][0]

    entorno = MontarApi(fabrica_inventario=Fabrica)
    return entorno, servicios


def _Consultar(entorno, cuerpo, token=TOKEN_ANA):
    return entorno.cliente.post(entorno.Ruta("ruta_inventario"), json=cuerpo, headers=entorno.Encabezados(token))


def _Ternas(respuesta):
    return {
        (e["principal"]["identificador"], e["privilegio"], e["objeto"]["identificador"]) for e in respuesta.json()["entradas"]
    }


PRINCIPAL_LUIS = {"tipo": "usuario", "identificador": "luis@empresa.com"}


class TestConsultas:
    def TestPorPrincipalConAlcanceYPlanos(self):
        entorno, _ = _Api()
        respuesta = _Consultar(entorno, {"principal": PRINCIPAL_LUIS})
        assert respuesta.status_code == 200
        assert _Ternas(respuesta) == {
            ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
            ("luis@empresa.com", "SELECT", "ventas.core.pedidos"),
            ("luis@empresa.com", "SELECT", "ventas.core.facturas"),
            ("luis@empresa.com", "MODIFY", "costos.core.gastos"),
            ("luis@empresa.com", "CAN_USE", "wh-1"),
        }, "Propietario, propietario del contenedor y MANAGE ven; haber otorgado no basta."
        cuerpo = respuesta.json()
        assert cuerpo["alcance_datos"] == "posee_o_administra"
        entrada = next(e for e in cuerpo["entradas"] if e["objeto"]["identificador"] == "wh-1")
        assert entrada["plano"] == "control" and entrada["origen"] == "externo" and entrada["revocable"] is True
        assert entrada["objeto"]["tipo"] == "sql_warehouse" and entrada["principal"]["tipo"] == "usuario"

    def TestAdministradorDelMetastoreFrenteAOtroLlamante(self):
        entorno, _ = _Api(es_admin_beto=True)
        beto = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["datos"]}, token=TOKEN_BETO)
        ana = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["datos"]})
        assert ("luis@empresa.com", "SELECT", "otro.core.ajena") in _Ternas(beto)
        assert ("luis@empresa.com", "SELECT", "otro.core.ajena") not in _Ternas(ana)
        assert beto.json()["alcance_datos"] == "todo"

    def TestPorObjetosTodosLosPrincipals(self):
        entorno, _ = _Api()
        respuesta = _Consultar(entorno, {"objetos": [{"tipo": "tabla_delta", "identificador": "ventas.core.clientes"}]})
        assert _Ternas(respuesta) == {
            ("luis@empresa.com", "SELECT", "ventas.core.clientes"),
            ("Equipo", "SELECT", "ventas.core.clientes"),
        }

    def TestPrincipalYObjetos(self):
        entorno, _ = _Api()
        respuesta = _Consultar(
            entorno,
            {
                "principal": PRINCIPAL_LUIS,
                "objetos": [
                    {"tipo": "tabla_delta", "identificador": "ventas.core.clientes"},
                    {"tipo": "sql_warehouse", "identificador": "wh-2"},
                ],
            },
        )
        assert _Ternas(respuesta) == {("luis@empresa.com", "SELECT", "ventas.core.clientes")}

    def TestCargaPorPlano(self):
        entorno, servicios = _Api()
        datos = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["datos"]})
        assert {e["plano"] for e in datos.json()["entradas"]} == {"datos"}
        assert servicios[TOKEN_ANA][2].lecturas == []
        control = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["control"]})
        assert _Ternas(control) == {("luis@empresa.com", "CAN_USE", "wh-1")}


class TestAvisos:
    def TestFalloParcialDistintoDeAusencia(self):
        entorno, _ = _Api(vistas_con_error={"table_privileges"})
        cuerpo = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["datos"]}).json()
        assert cuerpo["fuentes_fallidas"] and cuerpo["vacio"] is False
        assert "tabla_delta" in cuerpo["tipos_no_consultados"]
        assert cuerpo["posiblemente_incompleto"] is True

    def TestSinPrivilegiosEsVacio(self):
        entorno, _ = _Api()
        cuerpo = _Consultar(entorno, {"principal": {"tipo": "usuario", "identificador": "nadie@empresa.com"}}).json()
        assert cuerpo["entradas"] == [] and cuerpo["vacio"] is True and cuerpo["fuentes_fallidas"] == []

    def TestOrigenNoDeterminado(self):
        entorno, _ = _Api(indice=IndiceFijo(fallar=True))
        cuerpo = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["control"]}).json()
        assert cuerpo["origen_no_determinado"] is True
        assert {e["origen"] for e in cuerpo["entradas"]} == {"no_determinado"}

    def TestOrigenApp(self):
        entorno, _ = _Api(indice=IndiceFijo(de_la_app={ItemGrant(LUIS, "CAN_USE", WH)}))
        cuerpo = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["control"]}).json()
        assert [e["origen"] for e in cuerpo["entradas"]] == ["app"]


class TestValidacion:
    def TestSinPrincipalNiObjetos(self):
        entorno, _ = _Api()
        assert _Consultar(entorno, {}).status_code == 422

    def TestTipoInvalidoYCamposDeMas(self):
        entorno, _ = _Api()
        assert _Consultar(entorno, {"principal": {"tipo": "otro", "identificador": "x"}}).status_code == 422
        assert _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "extra": 1}).status_code == 422
        assert _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["todo"]}).status_code == 422

    def TestMaximoDeObjetos(self):
        entorno, _ = _Api()
        maximo = entorno.configuracion.ObtenerAtributo("limites_entrada")["maximo_elementos_por_lista"]
        objetos = [{"tipo": "catalogo", "identificador": f"c{n}"} for n in range(maximo + 1)]
        assert _Consultar(entorno, {"objetos": objetos}).status_code == 422

    def TestSinIdentidad(self):
        entorno, _ = _Api()
        respuesta = entorno.cliente.post(entorno.Ruta("ruta_inventario"), json={"principal": PRINCIPAL_LUIS})
        assert respuesta.status_code == 401


class TestSoloLectura:
    def TestSinProteccionDeEscrituraYSoloConsultas(self):
        entorno, servicios = _Api()
        respuesta = _Consultar(entorno, {"principal": PRINCIPAL_LUIS})
        assert respuesta.status_code == 200
        sentencias = [s for s, _ in servicios[TOKEN_ANA][1].consultas]
        assert sentencias and all(s.lstrip().upper().startswith("SELECT") for s in sentencias)
        assert entorno.ejecucion.solicitudes == []


class TestObjetosCandidatos:
    def TestConPrincipalSonLosDeSusEntradasVisibles(self):
        entorno, _ = _Api()
        respuesta = entorno.cliente.get(
            entorno.Ruta("ruta_objetos_candidatos"),
            params={"principal_tipo": "usuario", "principal_identificador": "luis@empresa.com"},
            headers=entorno.Encabezados(),
        )
        assert respuesta.status_code == 200
        identificadores = {o["identificador"] for o in respuesta.json()["objetos"]}
        assert "otro.core.ajena" not in identificadores and {"ventas.core.clientes", "wh-1"} <= identificadores

    def TestSinPrincipalNoRevelaLoNoVisible(self):
        indice = IndiceFijo(candidatos={None: [VENTAS, ObjetoSecurable("otro.core.ajena", TipoObjeto.TABLA_DELTA), WH, WH_AJENO]})
        entorno, _ = _Api(indice=indice, visibles_uc=lambda objetos: [o for o in objetos if o == VENTAS])
        respuesta = entorno.cliente.get(entorno.Ruta("ruta_objetos_candidatos"), headers=entorno.Encabezados())
        assert [o["identificador"] for o in respuesta.json()["objetos"]] == ["ventas.core.clientes", "wh-1"]

    def TestPrincipalIncompletoSeRechaza(self):
        entorno, _ = _Api()
        respuesta = entorno.cliente.get(
            entorno.Ruta("ruta_objetos_candidatos"), params={"principal_tipo": "usuario"}, headers=entorno.Encabezados()
        )
        assert respuesta.status_code == 422


class TestNombresDeObjetos:
    """Tarea 7.11: cada objeto serializado lleva `nombre` (legible en el plano de control, null en el de datos)."""

    NOMBRES = {WH: "Serverless Starter Warehouse", WH_AJENO: "Almacén ajeno"}

    def TestLasEntradasLlevanElNombre(self):
        entorno, _ = _Api(nombres_control=self.NOMBRES)
        entradas = _Consultar(entorno, {"principal": PRINCIPAL_LUIS}).json()["entradas"]
        warehouse = next(e for e in entradas if e["objeto"]["identificador"] == "wh-1")
        assert warehouse["objeto"] == {"tipo": "sql_warehouse", "identificador": "wh-1", "nombre": "Serverless Starter Warehouse"}
        tabla = next(e for e in entradas if e["objeto"]["identificador"] == "ventas.core.clientes")
        assert tabla["objeto"] == {"tipo": "tabla_delta", "identificador": "ventas.core.clientes", "nombre": None}

    def TestSinNombreConocidoEsNull(self):
        entorno, _ = _Api()
        entradas = _Consultar(entorno, {"principal": PRINCIPAL_LUIS, "planos": ["control"]}).json()["entradas"]
        assert entradas and all(e["objeto"]["nombre"] is None for e in entradas)

    def TestPorObjetosSeAceptaEIgnoraElNombreEnviado(self):
        entorno, _ = _Api(nombres_control=self.NOMBRES)
        respuesta = _Consultar(entorno, {"objetos": [{"tipo": "sql_warehouse", "identificador": "wh-1", "nombre": "otro"}]})
        assert respuesta.status_code == 200
        assert {e["objeto"]["nombre"] for e in respuesta.json()["entradas"]} == {"Serverless Starter Warehouse"}

    def TestLosCandidatosLlevanElNombre(self):
        indice = IndiceFijo(candidatos={None: [VENTAS, WH]})
        entorno, _ = _Api(nombres_control=self.NOMBRES, indice=indice, visibles_uc=lambda objetos: list(objetos))
        sin_principal = entorno.cliente.get(entorno.Ruta("ruta_objetos_candidatos"), headers=entorno.Encabezados()).json()
        assert sin_principal["objetos"] == [
            {"tipo": "tabla_delta", "identificador": "ventas.core.clientes", "nombre": None},
            {"tipo": "sql_warehouse", "identificador": "wh-1", "nombre": "Serverless Starter Warehouse"},
        ]
        con_principal = entorno.cliente.get(
            entorno.Ruta("ruta_objetos_candidatos"),
            params={"principal_tipo": "usuario", "principal_identificador": "luis@empresa.com"},
            headers=entorno.Encabezados(),
        ).json()
        warehouse = next(o for o in con_principal["objetos"] if o["identificador"] == "wh-1")
        assert warehouse["nombre"] == "Serverless Starter Warehouse"
