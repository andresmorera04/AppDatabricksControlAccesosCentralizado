"""Controlador de la UI de grants (design.md D2, tareas 6.1-6.3).

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`.

Coordinador POO entre el API web (una instancia por petición) y los
servicios de aplicación ya construidos: descubrimiento (OBO y broker),
solicitud, disponibilidad, previsualización, ejecución, presentación y estado
de sesión. No conoce el framework web: expone métodos puros que el API
invoca y que las pruebas funcionales ejercitan con colaboradores simulados.

Responsabilidades:

- **selección**: principals, tipo de objeto, objetos y privilegios (de la
  matriz); al cambiar el tipo se descartan objetos y privilegios previos
  (limpieza);
- **disponibilidad**: evalúa los objetos seleccionados con el resolutor
  híbrido (canal de datos OBO + canal de control SP, design.md D2 broker);
- **previsualización**: planifica y clasifica, guarda la clasificación
  asociada a huella+identidad, y presenta el split;
- **confirmación/ejecución**: confirmación de un solo uso y re-ejecución del
  pre-flight en el pipeline; presenta el reporte por ítem;
- **errores controlados**: un fallo de descubrimiento inhabilita la ejecución
  y se reporta sin secretos (redacción D11).

Estado efímero por sesión: nunca guarda tokens, clientes ni credenciales.
"""

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, Plano, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import MAPA_TIPO_OBJETO_A_PLANO, TiposDelGrupo
from control_accesos.ui.estado_sesion import EstadoSesionGrantsUi
from control_accesos.ui.redaccion import RedactorSecretos

# Identificador del módulo para trazas y mensajes (convención del proyecto).
MODULO_CONTROLADOR = "ui.controlador"


# Contenedores que se eligen en cascada antes de listar objetos.
CONTENEDOR_CATALOGO = "catalogo"
CONTENEDOR_ESQUEMA = "esquema"

# Aviso cuando algo previsualizado deja de figurar entre las opciones.
PLANTILLA_AVISO_NO_DISPONIBLE = (
    "No se ejecutó nada porque ya no está disponible: {objetos}. La "
    "previsualización quedó invalidada; revise la selección y previsualice de "
    "nuevo."
)

# Tipos de objeto de Unity Catalog contenidos en un esquema.
TIPOS_CONTENIDOS_EN_ESQUEMA = (
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
    TipoObjeto.VISTA_MATERIALIZADA,
    TipoObjeto.VISTA_SQL,
    TipoObjeto.VOLUMEN,
    TipoObjeto.MODELO_ML,
)


def ContenedoresDelTipo(tipo_objeto):
    """Contenedores que hay que elegir antes de listar objetos del tipo.

    Args:
        tipo_objeto (TipoObjeto | None): tipo de objeto.

    Returns:
        tuple[str, ...]: vacío, `("catalogo",)` o `("catalogo", "esquema")`.
    """
    if tipo_objeto is TipoObjeto.ESQUEMA:
        return (CONTENEDOR_CATALOGO,)
    if tipo_objeto in TIPOS_CONTENIDOS_EN_ESQUEMA:
        return (CONTENEDOR_CATALOGO, CONTENEDOR_ESQUEMA)
    return ()


class ControladorGrantsUi:
    """Coordina el flujo de selección → previsualización → ejecución → reporte.

    Attributes:
        servicio_descubrimiento (ServicioDescubrimientoUi): listados OBO/broker.
        servicio_solicitud (ServicioSolicitudGrantsUi): construcción y validación.
        servicio_disponibilidad (ServicioDisponibilidadOpciones): disponibilidad
            por privilegios efectivos.
        servicio_previsualizacion (ServicioPrevisualizacionGrants): split.
        servicio_ejecucion (ServicioEjecucionGrantsUi): ejecución con revalidación.
        presentador (PresentadorGrantsUi): filas para la vista.
        consultora (ConsultoraMatrizPrivilegios): privilegios válidos por tipo.
    """

    def __init__(
        self,
        servicio_descubrimiento,
        servicio_solicitud,
        servicio_disponibilidad,
        servicio_previsualizacion,
        servicio_ejecucion,
        presentador,
        consultora,
        estado=None,
        redactor=None,
        registrador_errores=None,
    ):
        """Inicializa el controlador con sus colaboradores inyectados.

        Args:
            registrador_errores (BitacoraErrores | None): bitácora donde quedan
                los fallos de descubrimiento; None no los persiste.

        Raises:
            ValueError: si falta algún colaborador obligatorio.
        """
        colaboradores = {
            "servicio_descubrimiento": servicio_descubrimiento,
            "servicio_solicitud": servicio_solicitud,
            "servicio_disponibilidad": servicio_disponibilidad,
            "servicio_previsualizacion": servicio_previsualizacion,
            "servicio_ejecucion": servicio_ejecucion,
            "presentador": presentador,
            "consultora": consultora,
        }
        for nombre, valor in colaboradores.items():
            if valor is None:
                raise ValueError(
                    f"El controlador requiere el colaborador '{nombre}'."
                )

        self._servicio_descubrimiento = servicio_descubrimiento
        self._servicio_solicitud = servicio_solicitud
        self._servicio_disponibilidad = servicio_disponibilidad
        self._servicio_previsualizacion = servicio_previsualizacion
        self._servicio_ejecucion = servicio_ejecucion
        self._presentador = presentador
        self._consultora = consultora
        self._estado = estado if estado is not None else EstadoSesionGrantsUi()
        self._redactor = redactor if redactor is not None else RedactorSecretos()
        self._registrador_errores = registrador_errores
        self._ultimo_reporte = None

        # Selección vigente (modelos de vista sin credenciales).
        self._principales = ()
        self._tipo_objeto = None
        self._tipo_principal = None
        self._catalogo = None
        self._esquema = None
        self._objetos = ()
        self._privilegios = ()
        # Fallo de descubrimiento visible: inhabilita la ejecución.
        self._error_descubrimiento = None
        # Objetos previsualizados que un listado de esta acción ya no ofrece.
        self._no_disponibles = {}

    # ------------------------------------------------------------------ #
    # Identidad y descubrimiento.
    # ------------------------------------------------------------------ #

    def IdentidadVisible(self, identidad):
        """Devuelve el texto de identidad a mostrar (o None sin identidad)."""
        if identidad is None:
            return None
        return identidad.principal.identificador

    def ListarPrincipales(self, tipo_principal=None):
        """Lista los principals descubiertos (SCIM-SP) para elegir.

        Args:
            tipo_principal (TipoPrincipal | None): limita el listado a ese
                tipo; None devuelve los tres.

        Returns:
            tuple[Principal, ...]: principals; tupla vacía si el descubrimiento
                falla (con el error registrado y la ejecución inhabilitada).
        """
        try:
            self._error_descubrimiento = None
            if tipo_principal is None:
                return self._servicio_descubrimiento.DescubrirPrincipales()
            listados = {
                TipoPrincipal.USUARIO: "DescubrirUsuarios",
                TipoPrincipal.GRUPO: "DescubrirGrupos",
                TipoPrincipal.SERVICE_PRINCIPAL: "DescubrirServicePrincipals",
            }
            return getattr(
                self._servicio_descubrimiento, listados[tipo_principal]
            )()
        except Exception as excepcion:  # noqa: BLE001 - error de catálogo
            self._RegistrarFalloDeDescubrimiento(excepcion)
            return ()

    def ListarPrincipalesMixtos(self):
        """Lista los tres tipos con fallo parcial por tipo (change `fronted-mejorado-seleccion`).

        Returns:
            ListadoPrincipalesMixto | None: principals, tipos fallidos y
                recorte; None si el descubrimiento falla por completo (con el
                error registrado).
        """
        try:
            self._error_descubrimiento = None
            return self._servicio_descubrimiento.DescubrirPrincipalesMixtos()
        except Exception as excepcion:  # noqa: BLE001 - error de catálogo
            self._RegistrarFalloDeDescubrimiento(excepcion)
            return None

    def UltimoListadoTruncado(self):
        """Indica si el último listado se recortó al tope (design.md D6)."""
        obtener = getattr(self._servicio_descubrimiento, "UltimoListadoTruncado", None)
        return bool(obtener()) if obtener else False

    def ListarObjetosDelGrupo(self, grupo):
        """Lista los objetos de un grupo de tipo, cada uno con su tipo real.

        «Tablas / Vistas» lista a la vez las cuatro variantes tabulares del
        esquema elegido; los demás grupos equivalen a su único tipo.
        """
        grupo = grupo if isinstance(grupo, GrupoTipoObjeto) else GrupoTipoObjeto(grupo)
        tipos = TiposDelGrupo(grupo)
        if len(tipos) == 1:
            return self.ListarObjetos(tipos[0])
        try:
            self._error_descubrimiento = None
            tabulares = self._HijosConColumnas(
                self._catalogo, self._esquema,
                self._servicio_descubrimiento.DescubrirTablas,
            )
            objetos = tuple(objeto for objeto in tabulares if objeto.tipo in tipos)
            if self._error_descubrimiento is None:
                self._RegistrarNoDisponibles(
                    contenedor=self._PrefijoDelContenedor(tipos[0]),
                    disponibles={o.identificador for o in objetos},
                    clave=lambda identificador: identificador,
                )
            return objetos
        except Exception as excepcion:  # noqa: BLE001 - error de catálogo
            self._RegistrarFalloDeDescubrimiento(excepcion)
            return ()

    def ListarObjetos(self, tipo_objeto):
        """Lista los objetos del tipo indicado (plano de datos o control)."""
        try:
            self._error_descubrimiento = None
            objetos = self._DescubrirObjetos(tipo_objeto)
            if self._error_descubrimiento is None:
                self._RegistrarNoDisponibles(
                    contenedor=self._PrefijoDelContenedor(tipo_objeto),
                    disponibles={o.identificador for o in objetos},
                    clave=lambda identificador: identificador,
                )
            return objetos
        except Exception as excepcion:  # noqa: BLE001 - error de catálogo
            self._RegistrarFalloDeDescubrimiento(excepcion)
            return ()

    def ListarCatalogos(self):
        """Nombres de los catálogos visibles para el llamante."""
        try:
            self._error_descubrimiento = None
            catalogos = tuple(
                objeto.identificador
                for objeto in self._servicio_descubrimiento.DescubrirCatalogos()
            )
            if self.ContenedoresRequeridos(self._tipo_objeto):
                self._RegistrarNoDisponibles(
                    contenedor="",
                    disponibles=set(catalogos),
                    clave=lambda identificador: identificador.split(".")[0],
                )
            return catalogos
        except Exception as excepcion:  # noqa: BLE001 - error de catálogo
            self._RegistrarFalloDeDescubrimiento(excepcion)
            return ()

    def ListarEsquemas(self, catalogo):
        """Nombres simples de los esquemas del catálogo (vacío sin catálogo)."""
        if not catalogo:
            return ()
        try:
            self._error_descubrimiento = None
            esquemas = tuple(
                objeto.identificador.rsplit(".", 1)[-1]
                for objeto in self._servicio_descubrimiento.DescubrirEsquemas(
                    catalogo
                )
            )
            self._RegistrarNoDisponibles(
                contenedor=f"{catalogo}.",
                disponibles=set(esquemas),
                clave=lambda identificador: identificador.split(".")[1],
            )
            return esquemas
        except Exception as excepcion:  # noqa: BLE001 - error de catálogo
            self._RegistrarFalloDeDescubrimiento(excepcion)
            return ()

    def ContenedoresRequeridos(self, tipo_objeto):
        """Contenedores que hay que elegir antes de listar objetos del tipo.

        Returns:
            tuple[str, ...]: vacío, `("catalogo",)` o `("catalogo", "esquema")`.
        """
        return ContenedoresDelTipo(tipo_objeto)

    def EtiquetaDePrincipal(self, principal):
        """Etiqueta con la que se ofrece un principal (`Client Id (Display Name)` en los SP)."""
        obtener = getattr(self._servicio_descubrimiento, "EtiquetaDePrincipal", None)
        return obtener(principal) if obtener else principal.identificador

    def EtiquetaDe(self, objeto):
        """Texto con el que se ofrece un objeto: su nombre y su identificador."""
        obtener = getattr(self._servicio_descubrimiento, "EtiquetaDe", None)
        nombre = obtener(objeto) if obtener else objeto.identificador
        if nombre == objeto.identificador:
            return nombre
        return f"{nombre} ({objeto.identificador})"

    def PrevisualizacionVigente(self, identidad):
        """Filas de la previsualización si sigue valiendo para la selección.

        Si la selección o el llamante cambiaron, la descarta de forma
        definitiva: volver a la selección anterior exige previsualizar.

        Returns:
            tuple[FilaPresentacion, ...] | None: filas vigentes, o None.
        """
        if not self._estado.TienePrevisualizacion():
            return None
        clasificacion = self._estado.PrevisualizacionVigente(
            self._HuellaActual(), self._IdentificadorDe(identidad)
        )
        if clasificacion is None:
            self._estado.Invalidar()
            return None
        return self._presentador.PresentarPrevisualizacion(clasificacion)

    def AvisoDeObjetosNoDisponibles(self):
        """Aviso si algo previsualizado dejó de figurar entre las opciones.

        Invalida la previsualización (design.md D16).

        Returns:
            str | None: aviso que nombra los objetos, o None.
        """
        if not self._no_disponibles:
            return None
        self._estado.Invalidar()
        return PLANTILLA_AVISO_NO_DISPONIBLE.format(
            objetos=", ".join(self._no_disponibles)
        )

    def MensajeDeError(self, excepcion):
        """Motivo redactado de una excepción, apto para mostrar."""
        return self._redactor.MensajeDeErrorControlado(excepcion)

    def _RegistrarFalloDeDescubrimiento(self, excepcion):
        """Deja el fallo visible en la pantalla y registrado en la bitácora."""
        self._error_descubrimiento = self._redactor.MensajeDeErrorControlado(
            excepcion
        )
        if self._registrador_errores is None:
            return
        try:
            self._registrador_errores.Registrar(
                excepcion,
                modulo=MODULO_CONTROLADOR,
                usuario=None,
                contexto="descubrimiento de opciones de la interfaz",
            )
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            return

    def ListarPrivilegios(self, tipo_objeto):
        """Lista los privilegios exactos de la matriz para el tipo."""
        return self._consultora.ListarOpcionesParaUi(tipo_objeto)

    def ErrorDescubrimiento(self):
        """Devuelve el último fallo de descubrimiento (None si no lo hubo)."""
        return self._error_descubrimiento

    def PuedeEjecutar(self):
        """Indica si la ejecución está habilitada (sin fallo de descubrimiento)."""
        return self._error_descubrimiento is None

    # ------------------------------------------------------------------ #
    # Selección con limpieza al cambiar el tipo.
    # ------------------------------------------------------------------ #

    def SeleccionarPrincipales(self, principales):
        self._principales = tuple(principales)

    def SeleccionarTipoPrincipal(self, tipo_principal):
        """Fija el tipo de principal; al cambiarlo descarta los elegidos."""
        if tipo_principal != self._tipo_principal:
            self._principales = ()
        self._tipo_principal = tipo_principal

    def SeleccionarTipo(self, tipo_objeto):
        if tipo_objeto != self._tipo_objeto:
            self._objetos = ()
            self._privilegios = ()
            self._catalogo = None
            self._esquema = None
        self._tipo_objeto = tipo_objeto

    def SeleccionarObjetos(self, objetos):
        self._objetos = tuple(objetos)

    def SeleccionarPrivilegios(self, privilegios):
        self._privilegios = tuple(privilegios)

    def SeleccionarCatalogo(self, catalogo):
        """Fija el catálogo; al cambiarlo descarta esquema y objetos."""
        if catalogo != self._catalogo:
            self._esquema = None
            self._objetos = ()
        self._catalogo = catalogo

    def SeleccionarEsquema(self, esquema):
        """Fija el esquema; al cambiarlo descarta los objetos."""
        if esquema != self._esquema:
            self._objetos = ()
        self._esquema = esquema

    # ------------------------------------------------------------------ #
    # Solicitud, disponibilidad, previsualización y ejecución.
    # ------------------------------------------------------------------ #

    def ConstruirSolicitud(self):
        """Construye y valida la solicitud con la selección vigente.

        Returns:
            SolicitudGrant | SolicitudLoteGrant: solicitud validada.

        Raises:
            Exception: errores del servicio de solicitud (ErrorSolicitudUi u
                otros) sin redacción aquí; el llamador los maneja.
        """
        return self._servicio_solicitud.Construir(
            self._principales, self._privilegios, self._objetos
        )

    def Disponibilidad(self, identidad):
        """Evalúa la disponibilidad de la selección vigente.

        Args:
            identidad (IdentidadLlamante | None): identidad del llamante.

        Returns:
            tuple[DisponibilidadObjeto, ...]: uno por objeto seleccionado.
        """
        return self._servicio_disponibilidad.Evaluar(
            self._objetos, self._privilegios, identidad
        )

    def Previsualizar(self, identidad):
        """Previsualiza la selección y presenta el split (guarda el estado).

        Returns:
            tuple[FilaPresentacion, ...]: filas de la previsualización.

        Raises:
            ErrorSolicitudUi: si la selección no es válida.
        """
        solicitud = self.ConstruirSolicitud()
        self._no_disponibles = {}
        clasificacion = self._servicio_previsualizacion.Previsualizar(
            solicitud, identidad
        )
        huella = self._HuellaActual()
        self._estado.GuardarPrevisualizacion(
            huella, self._IdentificadorDe(identidad), clasificacion
        )
        return self._presentador.PresentarPrevisualizacion(clasificacion)

    def ConfirmarYEejecutar(self, identidad):
        """Consume la confirmación y ejecuta (reporte presentado).

        Returns:
            tuple[FilaPresentacion, ...] | None: filas del reporte, o None si
                la confirmación no es vigente/consumida (sin ejecución).

        Raises:
            ErrorSolicitudUi: si la selección no es válida.
        """
        huella = self._HuellaActual()
        if not self._estado.Confirmar(huella, self._IdentificadorDe(identidad)):
            return None
        solicitud = self.ConstruirSolicitud()
        reporte = self._servicio_ejecucion.Ejecutar(solicitud, identidad)
        self._ultimo_reporte = reporte
        return self._presentador.PresentarReporte(reporte)

    # ------------------------------------------------------------------ #
    # Selección por petición (change `fronted-mejorado-base`, tarea 6.2).
    # ------------------------------------------------------------------ #

    def AplicarSeleccion(self, principales, objetos, privilegios):
        """Fija de una vez la selección completa que trae una petición del API.

        A diferencia de los `Seleccionar*` (que acumulan la selección paso a
        paso), reemplaza la
        selección entera. El tipo de objeto se toma de los objetos; si son de
        tipos distintos, el servicio de solicitud lo rechaza al construir.

        Args:
            principales (Iterable[Principal]): principals elegidos.
            objetos (Iterable[ObjetoSecurable]): objetos elegidos.
            privilegios (Iterable[str]): privilegios elegidos.
        """
        self._principales = tuple(principales)
        self._objetos = tuple(objetos)
        self._privilegios = tuple(privilegios)
        self._tipo_objeto = self._objetos[0].tipo if self._objetos else None
        self._no_disponibles = {}

    def Huella(self):
        """Huella canónica de la selección vigente (design.md D9 de C9)."""
        return self._HuellaActual()

    def PrevisualizarClasificacion(self, identidad):
        """Previsualiza la selección y devuelve la clasificación y sus filas.

        No guarda el estado de confirmación: lo hace el API en su almacén de
        previsualizaciones (design.md D5).

        Args:
            identidad (IdentidadLlamante): identidad del llamante.

        Returns:
            tuple: (ClasificacionPreFlight, tuple[FilaPresentacion, ...]).

        Raises:
            ErrorSolicitudUi: si la selección no es válida.
        """
        solicitud = self.ConstruirSolicitud()
        clasificacion = self._servicio_previsualizacion.Previsualizar(solicitud, identidad)
        return clasificacion, self._presentador.PresentarPrevisualizacion(clasificacion)

    def EjecutarConfirmada(self, identidad):
        """Ejecuta la selección cuyo uso único ya consumió el API.

        El pipeline vuelve a clasificar cada ítem al ejecutar, de modo que el
        reporte refleja la autorización vigente al confirmar.

        Args:
            identidad (IdentidadLlamante): identidad del llamante.

        Returns:
            tuple: (filas del reporte, totales del lote o None si es 1 a 1).

        Raises:
            ErrorSolicitudUi: si la selección no es válida.
        """
        solicitud = self.ConstruirSolicitud()
        reporte = self._servicio_ejecucion.Ejecutar(solicitud, identidad)
        self._ultimo_reporte = reporte
        return self._presentador.PresentarReporte(reporte), self.TotalesDelUltimoReporte()

    def TotalesDelUltimoReporte(self):
        """Devuelve los totales del último lote ejecutado (o None si fue 1 a 1).

        Returns:
            dict | None: `{"total_items", "totales_por_estado"}` si el último
                reporte es un `ReporteLoteGrant`; None en otro caso.
        """
        if self._ultimo_reporte is None:
            return None
        if not hasattr(self._ultimo_reporte, "totales_por_estado"):
            return None
        return self._presentador.PresentarTotales(self._ultimo_reporte)

    # ------------------------------------------------------------------ #
    # Internos.
    # ------------------------------------------------------------------ #

    def _RegistrarNoDisponibles(self, contenedor, disponibles, clave):
        """Anota los objetos previsualizados que un listado ya no ofrece.

        Args:
            contenedor (str): prefijo de los identificadores que el listado
                cubre; vacío si los cubre todos.
            disponibles (set[str]): opciones que ofrece el listado.
            clave (Callable[[str], str]): parte del identificador del objeto que
                debe figurar entre las opciones.
        """
        for objeto in self._estado.ObjetosPrevisualizados():
            if objeto.tipo is not self._tipo_objeto:
                continue
            if not objeto.identificador.startswith(contenedor):
                continue
            if clave(objeto.identificador) not in disponibles:
                self._no_disponibles[objeto.identificador] = objeto

    def _PrefijoDelContenedor(self, tipo_objeto):
        """Prefijo de los identificadores del contenedor elegido (o vacío)."""
        elegidos = {
            CONTENEDOR_CATALOGO: self._catalogo,
            CONTENEDOR_ESQUEMA: self._esquema,
        }
        return "".join(
            f"{elegidos[contenedor]}."
            for contenedor in self.ContenedoresRequeridos(tipo_objeto)
        )

    def _HuellaActual(self):
        """Huella canónica de la selección vigente (design.md D9)."""
        return EstadoSesionGrantsUi.Huella(
            self._principales, self._objetos, self._privilegios
        )

    @staticmethod
    def _IdentificadorDe(identidad):
        """Identificador estable de la identidad para asociar el estado."""
        return None if identidad is None else identidad.principal.identificador

    def _DescubrirObjetos(self, tipo_objeto):
        """Despacha el listado de objetos según el tipo elegido (design.md D6).

        Args:
            tipo_objeto (TipoObjeto): tipo cuyo listado se solicita.

        Returns:
            tuple[ObjetoSecurable, ...]: objetos del tipo, en orden.
        """
        tipo = tipo_objeto if isinstance(tipo_objeto, TipoObjeto) else TipoObjeto(tipo_objeto)

        if MAPA_TIPO_OBJETO_A_PLANO[tipo] is Plano.CONTROL:
            descubridores_control = {
                TipoObjeto.COMPUTO_CLASICO: self._servicio_descubrimiento.DescubrirClusters,
                TipoObjeto.COMPUTO_SERVERLESS: self._servicio_descubrimiento.DescubrirServerless,
                TipoObjeto.SQL_WAREHOUSE: self._servicio_descubrimiento.DescubrirWarehouses,
                TipoObjeto.DATABRICK_APP: self._servicio_descubrimiento.DescubrirApps,
                TipoObjeto.USO_TOKEN: self._servicio_descubrimiento.DescubrirUsoTokens,
            }
            return descubridores_control[tipo]()

        # Plano de datos: los tipos contenedores se listan sin padre; los hijos
        # (esquemas, tablas, volúmenes, modelos) exigen catálogo/esquema previo.
        if tipo is TipoObjeto.CATALOGO:
            return self._servicio_descubrimiento.DescubrirCatalogos()
        if tipo is TipoObjeto.EXTERNAL_LOCATION:
            return self._servicio_descubrimiento.DescubrirExternalLocations()
        if tipo is TipoObjeto.CONNECTION:
            return self._servicio_descubrimiento.DescubrirConexiones()
        if tipo is TipoObjeto.ESQUEMA:
            return self._HijosConColumna(
                self._catalogo, "catálogo",
                self._servicio_descubrimiento.DescubrirEsquemas,
            )
        if tipo in (
            TipoObjeto.TABLA_DELTA,
            TipoObjeto.STREAMING_TABLE,
            TipoObjeto.VISTA_MATERIALIZADA,
            TipoObjeto.VISTA_SQL,
        ):
            return self._TablasConPadres(tipo)
        if tipo is TipoObjeto.VOLUMEN:
            return self._HijosConColumnas(
                self._catalogo, self._esquema,
                self._servicio_descubrimiento.DescubrirVolumenes,
            )
        return self._HijosConColumnas(
            self._catalogo, self._esquema,
            self._servicio_descubrimiento.DescubrirModelosMl,
        )

    def _HijosConColumna(self, catalogo, etiqueta, descubridor):
        """Lista hijos que exigen un catálogo contenedor (esquemas)."""
        if not catalogo:
            self._error_descubrimiento = (
                f"Seleccione un {etiqueta} contenedor para listar estas opciones."
            )
            return ()
        return descubridor(catalogo)

    def _TablasConPadres(self, tipo):
        """Lista las tablas o vistas del tipo elegido, con sus contenedores."""
        tabulares = self._HijosConColumnas(
            self._catalogo, self._esquema,
            self._servicio_descubrimiento.DescubrirTablas,
        )
        return tuple(objeto for objeto in tabulares if objeto.tipo is tipo)

    def _HijosConColumnas(self, catalogo, esquema, descubridor):
        """Lista hijos que exigen catálogo y esquema (tablas/volúmenes/modelos)."""
        if not catalogo:
            self._error_descubrimiento = (
                "Seleccione un catálogo contenedor para listar estas opciones."
            )
            return ()
        if not esquema:
            self._error_descubrimiento = (
                "Seleccione un esquema contenedor para listar estas opciones."
            )
            return ()
        return descubridor(catalogo, esquema)
