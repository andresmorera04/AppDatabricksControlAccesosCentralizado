"""Flujo de revocación con canales simulados y Spark local (change `fronted-mejorado-revocar`, tarea 4.8).

Revoca un ítem y un lote en ambos planos, un privilegio externo y uno
otorgado por la App, y comprueba que los eventos por ítem y el consolidado
quedan en la tabla delta `bitacora_eventos`, consultables por sus campos
estructurados.
"""

import json
import uuid

import pytest

from control_accesos.autenticacion.modelos import Grupo, IdentidadLlamante
from control_accesos.bitacora.escritores import BitacoraErrores, BitacoraEventos
from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import EstadoItem, Plano, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ItemGrant, ObjetoSecurable, Principal
from control_accesos.persistencia.capa_persistencia import CapaPersistencia
from control_accesos.persistencia.ddl import ESQUEMA_APLICACION
from control_accesos.persistencia.inicializador import InicializadorPersistencia
from control_accesos.pipeline.pipeline_revocacion import (
    ACCION_PROCESAR_LOTE_REVOCACION,
    PipelineRevocacion,
)
from control_accesos.pipeline.pre_flight_revocacion import PreFlightRevocacion
from control_accesos.resolucion.politicas import (
    PoliticaAdministracion,
    PoliticaDecisionDelegada,
    PoliticasAutoridad,
)
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos

CATALOGO_LOCAL = "spark_catalog"
TABLA_EVENTOS = f"{CATALOGO_LOCAL}.{ESQUEMA_APLICACION}.bitacora_eventos"

LLAMANTE = IdentidadLlamante(
    principal=Principal("ana@empresa.com", TipoPrincipal.USUARIO),
    grupos=(Grupo(identificador="id-admins", nombre="admins"),),
)


@pytest.fixture
def entorno(sesion_spark, tmp_path):
    """Persistencia local, canales simulados y un sufijo único por prueba."""
    ruta = tmp_path / "app_properties.json"
    ruta.write_text(json.dumps({"catalogo": CATALOGO_LOCAL}), encoding="utf-8")
    configuracion = ConfiguracionApp.Cargar(ruta_archivo=ruta)
    InicializadorPersistencia(sesion=sesion_spark, configuracion=configuracion).Inicializar()
    capa = CapaPersistencia(sesion=sesion_spark, configuracion=configuracion)
    sufijo = uuid.uuid4().hex[:8]
    return {
        "sesion": sesion_spark,
        "eventos": BitacoraEventos(sesion=sesion_spark, capa=capa),
        "errores": BitacoraErrores(sesion=sesion_spark, capa=capa),
        "datos": CanalDatosSimulado(),
        "control": CanalControlSimulado(),
        "tabla": ObjetoSecurable(f"control.prod.ventas_{sufijo}", TipoObjeto.TABLA_DELTA),
        "warehouse": ObjetoSecurable(f"wh-{sufijo}", TipoObjeto.SQL_WAREHOUSE),
        "sufijo": sufijo,
    }


def _Pipeline(entorno, otorgados_por_app=()):
    datos, control = entorno["datos"], entorno["control"]
    politicas = PoliticasAutoridad(
        {
            Plano.DATOS: PoliticaDecisionDelegada(["MANAGE"]),
            Plano.CONTROL: PoliticaAdministracion(["CAN_MANAGE"], "admins"),
        }
    )
    pre_flight = PreFlightRevocacion(
        canal_datos=datos,
        canal_control=control,
        resolutor_privilegios=ResolutorPrivilegiosEfectivos(canal_datos=datos, canal_control=control),
        politicas=politicas,
    )
    return PipelineRevocacion(
        canal_datos=datos,
        canal_control=control,
        pre_flight=pre_flight,
        registrador_eventos=entorno["eventos"],
        registrador_errores=entorno["errores"],
        identidad_ejecucion="app",
        origen_de=lambda item: "app" if item in otorgados_por_app else "externo",
        limite_items_por_lote=10,
    )


def _Eventos(entorno, condicion):
    return entorno["sesion"].sql(f"SELECT * FROM {TABLA_EVENTOS} WHERE {condicion}").collect()


def TestRevocacionDeUnItemExternoEnElPlanoDeDatos(entorno):
    principal = Principal(f"luis_{entorno['sufijo']}@empresa.com", TipoPrincipal.USUARIO)
    item = ItemGrant(principal, "SELECT", entorno["tabla"])
    entorno["datos"].ConfigurarGrantsVigentes(entorno["tabla"], [item])

    reporte = _Pipeline(entorno).ProcesarLote([item], LLAMANTE)

    assert reporte.lineas[0].estado is EstadoItem.REVOCADO
    (evento,) = _Eventos(entorno, f"principal = '{principal.identificador}' AND operacion = 'revocar'")
    assert evento["usuario"] == "ana@empresa.com"
    assert (evento["objeto"], evento["tipo_objeto"], evento["privilegio"]) == (
        entorno["tabla"].identificador,
        "tabla_delta",
        "SELECT",
    )
    assert (evento["identidad_ejecucion"], evento["origen_privilegio"], evento["resultado"]) == (
        "llamante",
        "externo",
        "revocado",
    )
    consolidados = _Eventos(
        entorno,
        f"accion = '{ACCION_PROCESAR_LOTE_REVOCACION}' AND principal IS NULL "
        f"AND marca_tiempo >= TIMESTAMP '{evento['marca_tiempo']}'",
    )
    assert any(fila["resultado"] == "revocado" for fila in consolidados)


def TestLoteEnAmbosPlanosConPrivilegioDeLaAppYUnFallo(entorno):
    sufijo = entorno["sufijo"]
    grupo = Principal(f"Equipo_{sufijo}", TipoPrincipal.GRUPO)
    usuario = Principal(f"eva_{sufijo}@empresa.com", TipoPrincipal.USUARIO)
    de_la_app = ItemGrant(grupo, "CAN_USE", entorno["warehouse"])
    externo = ItemGrant(usuario, "MODIFY", entorno["tabla"])
    ya_retirado = ItemGrant(usuario, "SELECT", entorno["tabla"])
    entorno["control"].ConfigurarGrantsVigentes(entorno["warehouse"], [de_la_app])
    entorno["datos"].ConfigurarGrantsVigentes(entorno["tabla"], [externo])

    reporte = _Pipeline(entorno, otorgados_por_app=(de_la_app,)).ProcesarLote(
        [de_la_app, externo, ya_retirado], LLAMANTE
    )

    assert [linea.estado for linea in reporte.lineas[:2]] == [EstadoItem.REVOCADO, EstadoItem.REVOCADO]
    assert reporte.lineas[2].ya_no_vigente
    filas = _Eventos(entorno, f"operacion = 'revocar' AND principal IN ('{grupo.identificador}', '{usuario.identificador}')")
    por_privilegio = {fila["privilegio"]: fila for fila in filas}
    assert set(por_privilegio) == {"CAN_USE", "MODIFY"}, "El ítem ya no vigente no se registra."
    assert por_privilegio["CAN_USE"]["identidad_ejecucion"] == "app"
    assert por_privilegio["CAN_USE"]["origen_privilegio"] == "app"
    assert por_privilegio["CAN_USE"]["tipo_principal"] == "grupo"
    assert por_privilegio["MODIFY"]["identidad_ejecucion"] == "llamante"
    assert por_privilegio["MODIFY"]["origen_privilegio"] == "externo"
    assert entorno["control"].ListarGrantsVigentes(entorno["warehouse"]) == []
    assert entorno["datos"].ListarGrantsVigentes(entorno["tabla"]) == []
