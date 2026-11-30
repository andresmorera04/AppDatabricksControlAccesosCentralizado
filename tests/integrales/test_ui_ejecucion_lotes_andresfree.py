"""Lotes 1 a N y N a 1 de la App corregida contra `andresFree`.

Change `ui-uso-real`, tarea H.1 (hereda C9 7.4, parte `free`). Flujos reales con
totales y resultados parciales, en el plano de datos y en el de control, sobre la
composición de producción (ver `soporte_ui_integral`).

Los lotes completos se recorren en `app.py`. Los parciales se ejecutan por el
controlador compuesto: la pantalla solo ofrece principals y objetos existentes, y
si uno desaparece antes de confirmar invalida la previsualización.

Residuos: cada prueba de datos usa su propio catálogo efímero (se elimina en
`finally`); las ACL de los serverless compute objects se restauran y se comparan
con su instantánea. Los beneficiarios son los aprobados por el humano.
"""

import shutil

import pytest

import fixtures_computo
import soporte_ui_integral as soporte
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from test_grants_batch_andresfree import USUARIO_AUTORIZADO_NA1

pytestmark = pytest.mark.free

ENTORNO = soporte.ENTORNO_FREE
RECURSO_SERVERLESS = "serverless-compute"
PRINCIPAL_INEXISTENTE = "no-existe-uso-real@example.invalid"


@pytest.fixture(scope="module", autouse=True)
def _ExigirCli():
    """Salta el módulo si no hay CLI de Databricks."""
    if shutil.which("databricks") is None:
        pytest.skip("El CLI de Databricks no está instalado.")


@pytest.fixture
def objetos_uc():
    """Objetos efímeros propios de cada prueba: algunas eliminan tablas."""
    with soporte.ObjetosUcTemporales(ENTORNO) as objetos:
        yield objetos


def _Totales(pantalla, total, otorgados, fallidos=0):
    """Comprueba el pie de totales que muestra la App."""
    (pie,) = [c.value for c in pantalla.caption if "Total de ítems" in c.value]
    assert f"Total de ítems: {total}" in pie, pie
    assert f"'otorgado': {otorgados}" in pie, pie
    assert f"'fallido': {fallidos}" in pie, pie
    assert "'privilegios_insuficientes': 0" in pie, pie


def _PrevisualizarDosTablas(monkeypatch, objetos_uc):
    _, nombres = objetos_uc
    tablas = [nombres["tabla"], nombres["otra_tabla"]]
    pantalla, bitacora = soporte.Abrir(monkeypatch, ENTORNO)
    soporte.ElegirGrupo(pantalla, ENTORNO)
    clave = soporte.ElegirEnEsquema(pantalla, nombres, "tabla_delta")
    previa = soporte.Previsualizar(
        pantalla, clave, tablas, "tabla_delta", "SELECT"
    )
    assert list(previa["estado"]) == ["ejecutable"] * 2
    return pantalla, bitacora, tablas


def _Grupo():
    return Principal(ENTORNO.grupo, TipoPrincipal.GRUPO)


def _Controlador(monkeypatch):
    """Controlador de la composición de la App, con su identidad y bitácora."""
    bitacora = soporte.Componer(monkeypatch, ENTORNO)
    vertical = soporte.composicion.CrearVerticalUi(
        soporte.ConfiguracionApp.Cargar()
    )
    return vertical.controlador, vertical.identidad, bitacora


def _TotalesDelControlador(controlador, otorgados, fallidos):
    totales = controlador.TotalesDelUltimoReporte()
    assert totales["total_items"] == otorgados + fallidos
    assert totales["totales_por_estado"] == {
        "otorgado": otorgados,
        "fallido": fallidos,
        "privilegios_insuficientes": 0,
    }


# --------------------------------------------------------------------- #
# Plano de datos.
# --------------------------------------------------------------------- #


def TestUnoANSobreDosTablas(monkeypatch, objetos_uc):
    sesion, _ = objetos_uc
    pantalla, bitacora, tablas = _PrevisualizarDosTablas(monkeypatch, objetos_uc)
    try:
        reporte = soporte.Confirmar(pantalla)

        assert list(reporte["objeto_identificador"]) == tablas
        assert list(reporte["estado"]) == ["otorgado"] * 2
        _Totales(pantalla, total=2, otorgados=2)
        for tabla in tablas:
            assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
        # Un evento por ítem más el consolidado.
        assert len(bitacora.eventos) == 3
        assert all(
            "ejecución: credencial del llamante" in e["detalle"]
            for e in bitacora.eventos
        )
    finally:
        for tabla in tablas:
            soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    for tabla in tablas:
        assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


def TestUnObjetoQueDesapareceObligaAPrevisualizarDeNuevo(monkeypatch, objetos_uc):
    """Una tabla elegida se elimina antes de confirmar: no se ejecuta nada."""
    sesion, _ = objetos_uc
    pantalla, bitacora, (viva, eliminada) = _PrevisualizarDosTablas(
        monkeypatch, objetos_uc
    )
    sesion.sql(f"DROP TABLE {eliminada}")

    pantalla.button(key="confirmar").click().run()

    soporte.SinFallos(pantalla)
    (aviso,) = [w.value for w in pantalla.warning]
    assert eliminada in aviso and viva not in aviso, aviso
    assert "confirmar" not in [b.key for b in pantalla.button]
    assert len(pantalla.dataframe) == 0
    assert bitacora.eventos == []
    assert not soporte.TieneSelect(sesion, viva, ENTORNO.grupo)


def TestUnoANParcialConUnaTablaInexistente(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    viva = nombres["tabla"]
    inexistente = f"{nombres['catalogo']}.{nombres['esquema']}.no_existe"
    controlador, identidad, bitacora = _Controlador(monkeypatch)
    controlador.SeleccionarObjetos(
        [ObjetoSecurable(t, TipoObjeto.TABLA_DELTA) for t in (viva, inexistente)]
    )
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales([_Grupo()])
    try:
        controlador.Previsualizar(identidad)

        filas = controlador.ConfirmarYEejecutar(identidad)

        assert [f.estado for f in filas] == ["otorgado", "fallido"]
        assert inexistente in filas[1].motivo
        assert "Fallo técnico" in filas[1].motivo
        _TotalesDelControlador(controlador, otorgados=1, fallidos=1)
        assert soporte.TieneSelect(sesion, viva, ENTORNO.grupo)
        assert bitacora.eventos[-1]["resultado"] == "parcial"
    finally:
        soporte.RevocarSelect(sesion, viva, ENTORNO.grupo)
    assert not soporte.TieneSelect(sesion, viva, ENTORNO.grupo)


def TestNAUnoConDosUsuarios(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    llamante = soporte.Cliente(ENTORNO).current_user.me().user_name
    usuarios = [llamante, USUARIO_AUTORIZADO_NA1]
    assert llamante != USUARIO_AUTORIZADO_NA1, "N a 1 exige dos principals."
    pantalla, _ = soporte.Abrir(monkeypatch, ENTORNO)
    soporte.Elegir(pantalla, "multiselect", "principales::usuario", usuarios)
    clave = soporte.ElegirEnEsquema(pantalla, nombres, "tabla_delta")
    try:
        soporte.Previsualizar(pantalla, clave, [tabla], "tabla_delta", "SELECT")

        reporte = soporte.Confirmar(pantalla)

        assert list(reporte["principal_identificador"]) == usuarios
        assert list(reporte["estado"]) == ["otorgado"] * 2
        _Totales(pantalla, total=2, otorgados=2)
        for usuario in usuarios:
            assert soporte.TieneSelect(sesion, tabla, usuario)
    finally:
        for usuario in usuarios:
            soporte.RevocarSelect(sesion, tabla, usuario)
    for usuario in usuarios:
        assert not soporte.TieneSelect(sesion, tabla, usuario)


def TestNAUnoParcialConUnPrincipalInexistente(monkeypatch, objetos_uc):
    sesion, nombres = objetos_uc
    tabla = nombres["tabla"]
    controlador, identidad, _ = _Controlador(monkeypatch)
    controlador.SeleccionarObjetos(
        [ObjetoSecurable(tabla, TipoObjeto.TABLA_DELTA)]
    )
    controlador.SeleccionarPrivilegios(["SELECT"])
    controlador.SeleccionarPrincipales(
        [_Grupo(), Principal(PRINCIPAL_INEXISTENTE, TipoPrincipal.USUARIO)]
    )
    try:
        controlador.Previsualizar(identidad)

        filas = controlador.ConfirmarYEejecutar(identidad)

        assert [f.estado for f in filas] == ["otorgado", "fallido"]
        assert PRINCIPAL_INEXISTENTE in filas[1].motivo
        _TotalesDelControlador(controlador, otorgados=1, fallidos=1)
        assert soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)
    finally:
        soporte.RevocarSelect(sesion, tabla, ENTORNO.grupo)
    assert not soporte.TieneSelect(sesion, tabla, ENTORNO.grupo)


# --------------------------------------------------------------------- #
# Plano de control: restauración de ACL.
# --------------------------------------------------------------------- #


def _Serverless():
    """Ids de los dos serverless compute objects, descubiertos por API."""
    cliente = soporte.Cliente(ENTORNO)
    interactivo = fixtures_computo.DescubrirServerlessDefaultId(ENTORNO.perfil)
    automatizados = [
        politica.compute_policy_id
        for politica in cliente.serverless_compute_service.list_compute_policies()
        if politica.display_name == soporte.NOMBRES_SERVERLESS[1]
    ]
    return [interactivo, *automatizados]


def TestUnoANEnControlOtorgaYRestauraLasAcl(monkeypatch):
    canal = fixtures_computo.CanalParaPerfil(ENTORNO.perfil)
    objetos = _Serverless()
    assert len(objetos) == 2, objetos

    def Instantaneas():
        return [
            soporte.InstantaneaAcl(canal, RECURSO_SERVERLESS, o)
            for o in objetos
        ]

    antes = Instantaneas()
    assert all(ENTORNO.grupo not in [p for p, _ in acl] for acl in antes), (
        "El grupo de pruebas ya figura en una ACL: el caso no es representativo."
    )

    with fixtures_computo.ACLRestaurada(canal, RECURSO_SERVERLESS, objetos[0]):
        with fixtures_computo.ACLRestaurada(
            canal, RECURSO_SERVERLESS, objetos[1]
        ):
            pantalla, bitacora = soporte.Abrir(monkeypatch, ENTORNO)
            soporte.ElegirGrupo(pantalla, ENTORNO)
            soporte.Elegir(
                pantalla, "selectbox", "tipo_objeto", "computo_serverless"
            )
            soporte.Previsualizar(
                pantalla, "objetos::computo_serverless::None::None", objetos,
                "computo_serverless", "CAN_USE",
            )

            reporte = soporte.Confirmar(pantalla)

            assert list(reporte["estado"]) == ["otorgado"] * 2, list(
                reporte["motivo"]
            )
            _Totales(pantalla, total=2, otorgados=2)
            assert Instantaneas() == [
                sorted(acl + [(ENTORNO.grupo, "CAN_USE")]) for acl in antes
            ]
            assert all(
                "ejecución: identidad de la App" in e["detalle"]
                for e in bitacora.eventos
            )

    assert Instantaneas() == antes, "Alguna ACL quedó distinta."


def TestUnoANEnControlParcialConUnObjetoInexistente(monkeypatch):
    canal = fixtures_computo.CanalParaPerfil(ENTORNO.perfil)
    real = _Serverless()[0]
    inexistente = fixtures_computo.IDENTIFICADOR_INEXISTENTE
    antes = soporte.InstantaneaAcl(canal, RECURSO_SERVERLESS, real)

    with fixtures_computo.ACLRestaurada(canal, RECURSO_SERVERLESS, real):
        controlador, identidad, _ = _Controlador(monkeypatch)
        controlador.SeleccionarObjetos(
            [
                ObjetoSecurable(i, TipoObjeto.COMPUTO_SERVERLESS)
                for i in (real, inexistente)
            ]
        )
        controlador.SeleccionarPrivilegios(["CAN_USE"])
        controlador.SeleccionarPrincipales([_Grupo()])
        controlador.Previsualizar(identidad)

        filas = controlador.ConfirmarYEejecutar(identidad)

        assert [f.estado for f in filas] == ["otorgado", "fallido"], [
            f.detalle for f in filas
        ]
        assert inexistente in filas[1].motivo
        _TotalesDelControlador(controlador, otorgados=1, fallidos=1)

    assert soporte.InstantaneaAcl(canal, RECURSO_SERVERLESS, real) == antes
