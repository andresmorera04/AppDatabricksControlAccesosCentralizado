"""Composición de la vertical de la UI de grants (design.md D1/D2/D10, tarea 6.4).

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`.

Ensamblador de producción que construye, a partir de la configuración, ambos
contextos del modelo broker (`FabricaContextoLlamante` OBO y
`FabricaContextoBroker` SP) y cables todos los servicios del controlador:

- **disponibilidad/resolución** con el resolutor híbrido del design.md D2 broker:
  canal de datos OBO (SHOW GRANTS) + canal de control SP (lectura de ACL);
- **ejecución** con un transporte de permisos mixto (apps -> OBO; resto del
  plano de control -> SP), el agregador de lote en Python y la marca de
  identidad de ejecución `app` en la bitácora;
- **auditoría** con escritores remotos (INSERT vía Statement Execution) sobre la
  identidad del SP, sin sesión Spark (corrección F2);
- **descubrimiento** con los tres descubridores (SCIM-SP, UC-OBO y control SP/OBO).

La entrada delgada (`app.py`) llama a `CrearControladorGrantsUi` y solo renderiza.
"""

from control_accesos.bitacora.escritores_remotos import (
    BitacoraErroresRemota,
    BitacoraEventosRemota,
)
from control_accesos.canales.reales.canal_control_computo import (
    CanalControlComputo,
)
from control_accesos.canales.reales.cliente_permisos_sdk import ClientePermisosSdk
from control_accesos.canales.reales.descubrimiento_control import DescubridorControl
from control_accesos.canales.reales.descubrimiento_uc import DescubridorUc
from control_accesos.canales.reales.sesion_sql_remota import SesionSqlRemota
from control_accesos.canales.reales.transporte_permisos_mixto import (
    TransportePermisosMixto,
)
from control_accesos.dominio.enumeraciones import Plano
from control_accesos.matriz.consultora import ConsultoraMatrizPrivilegios
from control_accesos.inventario.indice_bitacora import IndiceBitacora, OrigenDeItem
from control_accesos.pipeline.pipeline_grants import PipelineGrants
from control_accesos.pipeline.pipeline_revocacion import PipelineRevocacion
from control_accesos.pipeline.pre_flight_revocacion import PreFlightRevocacion
from control_accesos.pipeline.planificador import Planificador
from control_accesos.pipeline.pre_flight import PreFlight
from control_accesos.pipeline.reporte_lote import AgregadorReporteLotePython
from control_accesos.resolucion.autorizador_broker import (
    AutorizadorBroker,
    CanalControlBroker,
)
from control_accesos.inventario.composicion import CrearServicioInventario, InventarioDiferido
from control_accesos.resolucion.politicas import CrearPoliticasAutoridad
from control_accesos.resolucion.resolutor import ResolutorPrivilegiosEfectivos
from control_accesos.ui.controlador import ControladorGrantsUi
from control_accesos.ui.fabrica_contexto import FabricaContextoLlamante
from control_accesos.ui.fabrica_contexto_broker import FabricaContextoBroker
from control_accesos.seleccion.busqueda import BuscadorObjetos, BuscadorPrincipales, ServicioBusquedaOpciones
from control_accesos.seleccion.etiquetas import EtiquetadorPrincipales
from control_accesos.seleccion.reglas import ReglasSeleccion
from control_accesos.seleccion.resolucion_objetos import ResolutorObjetos
from control_accesos.seleccion.resolucion_principales import ResolutorPrincipales
from control_accesos.seleccion.servicio_resolucion import ServicioResolucionNombres
from control_accesos.ui.presentador import PresentadorGrantsUi
from control_accesos.ui.redaccion import RedactorSecretos
from control_accesos.ui.servicio_descubrimiento import ServicioDescubrimientoUi
from control_accesos.ui.servicio_disponibilidad import (
    ServicioDisponibilidadOpciones,
)
from control_accesos.ui.servicio_ejecucion import ServicioEjecucionGrantsUi
from control_accesos.ui.servicio_previsualizacion import (
    ServicioPrevisualizacionGrants,
)
from control_accesos.ui.servicio_solicitud import ServicioSolicitudGrantsUi

from dataclasses import dataclass

# Identificador del módulo para trazas (convención del proyecto).
MODULO_COMPOSICION = "ui.composicion"

# Identidad de ejecución del modo broker en la bitácora (pipeline).
IDENTIDAD_EJECUCION_BROKER = "app"


@dataclass(frozen=True)
class VerticalUi:
    """Vertical ensamblada: controlador + identidad OBO resuelta del llamante.

    Attributes:
        controlador (ControladorGrantsUi): controlador con todos los servicios.
        identidad (IdentidadLlamante | None): identidad OBO resuelta (None si el
            token no pudo verificarse; el controlador deshabilita la ejecución).
        resolucion (ServicioResolucionNombres | None): resolución de nombres
            de principals y objetos de la petición; solo lectura.
    """

    controlador: "ControladorGrantsUi"
    identidad: object
    # Resolución de nombres de la petición (change `fronted-mejorado-seleccion`).
    resolucion: object = None
    # Búsqueda remota de opciones para listados truncados (design.md D6).
    busqueda: object = None
    # Inventario de privilegios directos (change `fronted-mejorado-revocar`, D4).
    inventario: object = None
    # Clasificación y ejecución de lotes de revocación (D1 y D6).
    revocacion: object = None
    # Etiquetas de los principals (service principals por su nombre, D8).
    etiquetador: object = None


# Atributo del archivo de propiedades con el límite de ítems de una solicitud
# (change `fronted-mejorado-seleccion`, design.md D9).
ATRIBUTO_LIMITE_ITEMS_POR_LOTE = "limite_items_por_lote"


def CrearVerticalUi(configuracion, estado_sesion=None, acceso_encabezados=None):
    """Construye la vertical completa (controlador + identidad OBO).

    Args:
        configuracion (ConfiguracionApp): configuración única del proyecto.
        estado_sesion (EstadoSesionGrantsUi | None): estado de confirmación
            que persiste entre interacciones; None crea uno efímero.
        acceso_encabezados (callable): acceso a los encabezados de la
            petición en curso (`CrearAccesoEncabezados`); obligatorio desde
            `fronted-mejorado-base` (tarea 5.1).

    Returns:
        VerticalUi: controlador listo para una petición del API y la
            identidad OBO resuelta.

    Raises:
        ErrorContextoLlamanteAusente / ErrorAutenticacionLlamante: si no hay
            token OBO o no se puede componer el contexto (la App lo muestra y
            deshabilita la ejecución).
    """
    # Primero las políticas: una configuración inválida impide clasificar.
    politicas = CrearPoliticasAutoridad(configuracion)
    limite_items_por_lote = configuracion.ObtenerAtributo(ATRIBUTO_LIMITE_ITEMS_POR_LOTE)
    contexto_llamante = FabricaContextoLlamante(
        configuracion=configuracion, acceso_encabezados=acceso_encabezados
    ).CrearContexto()
    contexto_broker = FabricaContextoBroker(configuracion=configuracion).CrearContexto()

    consultora = ConsultoraMatrizPrivilegios()

    # Auditoría con identidad de la App (INSERT vía Statement Execution).
    sesion_auditoria = SesionSqlRemota(
        api_ejecucion=contexto_broker.cliente_sp.statement_execution,
        warehouse_id=contexto_llamante.warehouse_id,
        token=None,
    )
    registrador_eventos = BitacoraEventosRemota(
        sesion=sesion_auditoria, configuracion=configuracion
    )
    registrador_errores = BitacoraErroresRemota(
        sesion=sesion_auditoria, configuracion=configuracion
    )

    # Resolutores: disponibilidad con canal de control SP (lectura de ACL) y
    # canal de datos OBO (design.md D2 broker).
    resolutor = ResolutorPrivilegiosEfectivos(
        canal_datos=contexto_llamante.canal_datos,
        canal_control=contexto_broker.canal_control,
        registrador_errores=registrador_errores,
    )

    # Ejecución: canal de control mixto (apps -> OBO, resto -> SP).
    transporte_mixto = TransportePermisosMixto(
        transporte_apps_obo=ClientePermisosSdk(
            contexto_llamante.cliente_workspace
        ),
        transporte_control_sp=ClientePermisosSdk(contexto_broker.cliente_sp),
    )

    canal_control_ejecucion = CanalControlComputo(
        transporte=transporte_mixto, registrador_errores=registrador_errores
    )
    # Cada escritura del plano de control revalida la autoridad del llamante.
    canal_control_broker = CanalControlBroker(
        autorizador=AutorizadorBroker(
            canal_control=canal_control_ejecucion,
            resolutor_privilegios=resolutor,
            registrador_errores=registrador_errores,
            politicas=politicas,
        ),
        canal_lectura=canal_control_ejecucion,
        identidad_llamante=contexto_llamante.identidad,
    )
    pipeline = PipelineGrants(
        canal_datos=contexto_llamante.canal_datos,
        canal_control=canal_control_broker,
        consultora=consultora,
        identidad_llamante=contexto_llamante.identidad,
        resolutor_privilegios=resolutor,
        registrador_eventos=registrador_eventos,
        registrador_errores=registrador_errores,
        agregador_lote=AgregadorReporteLotePython(),
        identidad_ejecucion=IDENTIDAD_EJECUCION_BROKER,
        politicas=politicas,
        limite_items_por_lote=limite_items_por_lote,
        usa_credencial_llamante=_CriterioDeEscritura(transporte_mixto),
    )

    # Descubrimiento: SCIM-SP, UC-OBO y control SP/OBO.
    identificador_logico_token = configuracion.ObtenerAtributo(
        "identificador_logico_uso_token"
    )
    descubrimiento = ServicioDescubrimientoUi(
        descubridor_principales=contexto_broker.descubridor_principales,
        descubridor_uc=DescubridorUc(
            cliente=contexto_llamante.cliente_workspace,
            sesion_sql=contexto_llamante.sesion_sql,
            limite=contexto_broker.limite_opciones,
        ),
        descubridor_control=DescubridorControl(
            cliente_sp=contexto_broker.cliente_sp,
            cliente_obo=contexto_llamante.cliente_workspace,
            limite=contexto_broker.limite_opciones,
            identificador_logico_token=identificador_logico_token,
        ),
    )

    previsualizacion = ServicioPrevisualizacionGrants(
        Planificador(limite_items_por_lote=limite_items_por_lote),
        PreFlight(
            consultora=consultora,
            resolutor_privilegios=resolutor,
            politicas=politicas,
        ),
    )

    etiquetador = EtiquetadorPrincipales(
        cliente_sp=contexto_broker.cliente_sp,
        tamano_lote=ReglasSeleccion.DesdeConfiguracion(configuracion).tamano_lote_resolucion,
        registrador_errores=registrador_errores,
    )
    controlador = ControladorGrantsUi(
        servicio_descubrimiento=descubrimiento,
        servicio_solicitud=ServicioSolicitudGrantsUi(
            consultora=consultora, limite_items_por_lote=limite_items_por_lote
        ),
        servicio_disponibilidad=ServicioDisponibilidadOpciones(
            resolutor, politicas=politicas
        ),
        servicio_previsualizacion=previsualizacion,
        servicio_ejecucion=ServicioEjecucionGrantsUi(pipeline),
        presentador=PresentadorGrantsUi(etiquetador_principales=etiquetador),
        consultora=consultora,
        estado=estado_sesion,
        redactor=RedactorSecretos(),
        registrador_errores=registrador_errores,
    )
    # Resolución de nombres (change `fronted-mejorado-seleccion`, D4 y D5):
    # objetos con la credencial OBO del llamante; principals con la App. Los
    # listados de la resolución se piden sin tope.
    reglas_seleccion = ReglasSeleccion.DesdeConfiguracion(configuracion)
    identidad = contexto_llamante.identidad
    usuario_llamante = identidad.principal.identificador if identidad is not None else None
    resolutor_objetos = ResolutorObjetos(
        reglas=reglas_seleccion,
        cliente_obo=contexto_llamante.cliente_workspace,
        sesion_sql=contexto_llamante.sesion_sql,
        descubridor_control=DescubridorControl(
            cliente_sp=contexto_broker.cliente_sp,
            cliente_obo=contexto_llamante.cliente_workspace,
            limite=None,
            identificador_logico_token=identificador_logico_token,
        ),
        registrador_errores=registrador_errores,
        usuario=usuario_llamante,
    )
    resolucion = ServicioResolucionNombres(
        resolutor_principales=ResolutorPrincipales(
            reglas=reglas_seleccion,
            cliente_sp=contexto_broker.cliente_sp,
            registrador_errores=registrador_errores,
            usuario=usuario_llamante,
        ),
        resolutor_objetos=resolutor_objetos,
        reglas=reglas_seleccion,
    )
    # Búsqueda remota para listados truncados (design.md D6), con el mismo
    # tope que los listados.
    busqueda = ServicioBusquedaOpciones(
        buscador_principales=BuscadorPrincipales(
            cliente_sp=contexto_broker.cliente_sp,
            limite=contexto_broker.limite_opciones,
            registrador_errores=registrador_errores,
            usuario=usuario_llamante,
        ),
        buscador_objetos=BuscadorObjetos(
            cliente_obo=contexto_llamante.cliente_workspace,
            sesion_sql=contexto_llamante.sesion_sql,
            descubridor_control=DescubridorControl(
                cliente_sp=contexto_broker.cliente_sp,
                cliente_obo=contexto_llamante.cliente_workspace,
                limite=None,
                identificador_logico_token=identificador_logico_token,
            ),
            limite=contexto_broker.limite_opciones,
            registrador_errores=registrador_errores,
            usuario=usuario_llamante,
        ),
    )
    # Revocación (change `fronted-mejorado-revocar`, D1 y D6): misma política y
    # mismo canal broker que el otorgamiento; el pre-flight lee con la App.
    revocacion = PipelineRevocacion(
        canal_datos=contexto_llamante.canal_datos,
        canal_control=canal_control_broker,
        pre_flight=PreFlightRevocacion(
            canal_datos=contexto_llamante.canal_datos,
            canal_control=contexto_broker.canal_control,
            resolutor_privilegios=resolutor,
            politicas=politicas,
        ),
        registrador_eventos=registrador_eventos,
        registrador_errores=registrador_errores,
        identidad_ejecucion=IDENTIDAD_EJECUCION_BROKER,
        usa_credencial_llamante=_CriterioDeEscritura(transporte_mixto),
        origen_de=OrigenDeItem(IndiceBitacora(sesion=sesion_auditoria, catalogo=configuracion.catalogo)),
        limite_items_por_lote=limite_items_por_lote,
    )
    # Inventario de privilegios directos (change `fronted-mejorado-revocar`, D4).
    inventario = InventarioDiferido(lambda: CrearServicioInventario(
        configuracion,
        sesion_sql_llamante=contexto_llamante.sesion_sql,
        canal_datos_llamante=contexto_llamante.canal_datos,
        canal_control_app=contexto_broker.canal_control,
        descubridor_control=DescubridorControl(
            cliente_sp=contexto_broker.cliente_sp,
            cliente_obo=contexto_llamante.cliente_workspace,
            limite=None,
            identificador_logico_token=identificador_logico_token,
        ),
        sesion_sql_app=sesion_auditoria,
        politicas=politicas,
        resolutor_objetos=resolutor_objetos,
        cliente_app=contexto_broker.cliente_sp,
        registrador_errores=registrador_errores,
    ))
    return VerticalUi(
        controlador=controlador,
        identidad=contexto_llamante.identidad,
        resolucion=resolucion,
        busqueda=busqueda,
        inventario=inventario,
        revocacion=revocacion,
        etiquetador=etiquetador,
    )


def _CriterioDeEscritura(transporte_mixto):
    """Criterio de la bitácora: qué objetos escribe la credencial del llamante.

    El plano de datos se ejecuta siempre con la sesión SQL del llamante; en el
    plano de control decide el mismo enrutamiento que escribe la ACL.

    Args:
        transporte_mixto (TransportePermisosMixto): transporte de ejecución.

    Returns:
        Callable[[ObjetoSecurable], bool]: criterio por objeto.
    """

    def UsaCredencialDelLlamante(objeto):
        if objeto.plano is Plano.DATOS:
            return True
        return transporte_mixto.UsaCredencialDelLlamante(
            CanalControlComputo.RecursoDeTipo(objeto.tipo)
        )

    return UsaCredencialDelLlamante
