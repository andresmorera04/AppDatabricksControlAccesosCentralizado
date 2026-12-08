"""Aceptación 1:1 de la spec `revocation-ui` (change `fronted-mejorado-revocar`, tarea 8.1).

Los escenarios de la pantalla Revocar accesos son de presentación: se
comprueban ejecutando las suites del frontend (Vitest con Testing Library
sobre un servidor simulado con estado, y Playwright contra el servidor local
en modo de canales simulados, tarea 6.6) y exigiendo que las pruebas que
cubren cada escenario existan y pasen (`tests/aceptacion/_soporte_frontend.py`).
Los textos de los dos mensajes de confirmación se comparan con los de esta
spec en la propia prueba de Vitest «los textos del mensaje de una fila y de
varias filas son los de la spec».
"""

from _soporte_frontend import ExigirNavegador, ExigirVitest


# ===================================================================== #
# Filtro por principal
# ===================================================================== #


def TestEscenarioPrincipalElegidoDeLaLista():
    """Scenario: Principal elegido de la lista.

    WHEN el usuario elige un principal en la lista
    THEN el grid muestra los privilegios directos vigentes de ese principal
    """
    ExigirVitest(
        "principal elegido de la lista: consulta sus privilegios directos",
        "solo el filtro de principal: muestra todos sus privilegios directos de ambos planos",
    )


def TestEscenarioPrincipalEscritoYValido():
    """Scenario: Principal escrito y válido.

    WHEN el usuario escribe el nombre de un principal existente
    THEN el nombre se valida, queda resaltado y el grid muestra sus privilegios directos
    """
    ExigirVitest(
        "principal escrito y válido: se valida, queda resaltado y filtra",
    )


def TestEscenarioPrincipalEscritoEInexistente():
    """Scenario: Principal escrito e inexistente.

    WHEN el usuario escribe un nombre que no corresponde a ningún principal
    THEN el nombre queda marcado con error y el grid no se llena con ese filtro
    """
    ExigirVitest(
        "principal escrito e inexistente: queda con error y no filtra",
    )


def TestEscenarioUnSoloPrincipal():
    """Scenario: Un solo principal.

    WHEN el usuario pega varios nombres en el filtro de principal
    THEN la pantalla indica que la búsqueda por principal es de uno en uno y no cambia el filtro
    """
    ExigirVitest(
        "principal: pegar varios nombres indica que es de uno en uno y no cambia el filtro",
    )


# ===================================================================== #
# Filtro por objetos dependiente del principal
# ===================================================================== #


def TestEscenarioListaConPrincipalElegido():
    """Scenario: Lista con principal elegido.

    WHEN hay un principal en el primer filtro y el usuario abre la lista de objetos
    THEN la lista contiene solo los objetos sobre los que ese principal tiene privilegios directos
    """
    ExigirVitest(
        "lista de objetos con principal elegido: solo sus objetos",
        "ninguna petición de objetos candidatos lleva principal: con principal se derivan del inventario",
        "con principal: deriva los objetos candidatos del inventario de ambos planos sin pedirlo otra vez",
    )


def TestEscenarioListaSinPrincipal():
    """Scenario: Lista sin principal.

    WHEN el primer filtro está vacío y el usuario abre la lista de objetos
    THEN la lista contiene los objetos con accesos registrados por la App que el llamante puede ver o administra
    """
    ExigirVitest(
        "lista de objetos sin principal: los registrados por la App, mezclando tipos con su tipo visible",
        "sin principal: pide los objetos candidatos al servidor",
    )


def TestEscenarioObjetosPegadosConResultadoMixto():
    """Scenario: Objetos pegados con resultado mixto.

    WHEN el usuario pega varios nombres de objetos y alguno no existe
    THEN los existentes quedan resaltados y se usan como filtro, y los inexistentes quedan como borrador con marca de error y no se usan
    """
    ExigirVitest(
        "objetos pegados con resultado mixto: los existentes filtran y los inexistentes quedan con error",
    )


def TestEscenarioCambioDelPrincipalConObjetosElegidos():
    """Scenario: Cambio del principal con objetos elegidos.

    WHEN el usuario cambia el principal después de elegir objetos
    THEN la lista de objetos se vuelve a poblar para el nuevo principal y se conservan los objetos elegidos que sigan siendo aplicables
    """
    ExigirVitest(
        "cambio del principal con objetos elegidos: repuebla la lista y conserva los objetos",
    )


def TestEscenarioNombreQueCorrespondeAObjetosDeTiposDistintos():
    """Scenario: Nombre que corresponde a objetos de tipos distintos.

    WHEN el usuario pega un nombre que corresponde a objetos de más de un tipo
    THEN la ficha queda como ambigua, muestra los candidatos con su tipo y solo se usa como filtro tras elegir uno
    """
    ExigirVitest(
        "nombre de objetos de tipos distintos: ficha ambigua con candidatos y filtro tras elegir uno",
        "resuelve nombres de objetos sin tipo",
    )


# ===================================================================== #
# Grid de privilegios según los filtros
# ===================================================================== #


def TestEscenarioAmbosFiltros():
    """Scenario: Ambos filtros.

    WHEN hay un principal y dos objetos en los filtros
    THEN el grid muestra solo los privilegios directos de ese principal sobre esos dos objetos
    """
    ExigirVitest(
        "ambos filtros: solo los privilegios del principal sobre esos objetos",
    )


def TestEscenarioSoloElFiltroDeObjetos():
    """Scenario: Solo el filtro de objetos.

    WHEN el primer filtro está vacío y hay objetos en el segundo
    THEN el grid muestra los privilegios directos de todos los principals sobre esos objetos que el alcance del llamante permite ver
    """
    ExigirVitest(
        "solo el filtro de objetos: muestra los privilegios de todos los principals sobre esos objetos",
    )


def TestEscenarioSoloElFiltroDePrincipal():
    """Scenario: Solo el filtro de principal.

    WHEN hay un principal y el segundo filtro está vacío
    THEN el grid muestra todos los privilegios directos de ese principal que el alcance del llamante permite ver
    """
    ExigirVitest(
        "solo el filtro de principal: muestra todos sus privilegios directos de ambos planos",
    )


def TestEscenarioAmbosFiltrosVacios():
    """Scenario: Ambos filtros vacíos.

    WHEN ningún filtro tiene valor
    THEN el grid no muestra entradas y la pantalla indica cómo iniciar la búsqueda
    """
    ExigirVitest(
        "ambos filtros vacíos: no muestra entradas e indica cómo buscar",
        "no pide el inventario sin principal ni objetos",
    )


def TestEscenarioSinResultados():
    """Scenario: Sin resultados.

    WHEN los filtros no producen ninguna entrada
    THEN la pantalla indica que no hay privilegios directos para esa búsqueda, distinto de un error
    """
    ExigirVitest(
        "sin resultados: lo indica, distinto de un error",
        "un plano que falla no se presenta como ausencia de privilegios",
    )


# ===================================================================== #
# Columnas y detalle del grid
# ===================================================================== #


def TestEscenarioFilaDeUnPrivilegio():
    """Scenario: Fila de un privilegio.

    WHEN el grid muestra un privilegio vigente
    THEN la fila tiene la casilla «Privilegio Activo» marcada, el principal, el nombre completo del objeto, el privilegio y el origen
    """
    ExigirVitest(
        "fila de un privilegio: columnas en orden con la casilla «Privilegio Activo» marcada y sin casilla de encabezado",
        "muestra los service principals como Client Id (Display Name)",
    )


def TestEscenarioNombreCompletoDelObjeto():
    """Scenario: Nombre completo del objeto.

    WHEN el objeto es una tabla
    THEN la columna de objeto muestra `catalogo.esquema.tabla`
    """
    ExigirVitest(
        "muestra el nombre completo del objeto (catalogo.esquema.tabla)",
    )


# Legibilidad del grid en el plano de control y en pantallas estrechas


def TestEscenarioObjetoDelPlanoDeControlConNombre():
    """Scenario: Objeto del plano de control con nombre.

    WHEN el objeto es un SQL warehouse cuyo nombre informa el workspace
    THEN la columna de objeto muestra el nombre del warehouse y, debajo, su identificador
    """
    ExigirVitest(
        "objeto del plano de control: muestra el nombre con el identificador debajo",
    )
    ExigirNavegador(
        "objeto del plano de control con nombre: nombre con el identificador debajo, también en el mensaje",
    )


def TestEscenarioPantallaEstrecha():
    """Scenario: Pantalla estrecha.

    WHEN la pantalla se usa en un ancho estrecho, como una tablet
    THEN las cinco columnas siguen visibles y alineadas, sin desplazamiento horizontal de la página, y los nombres se parten solo por sus separadores, sin texto cortado ni superpuesto
    """
    ExigirNavegador(
        "pantalla estrecha: columnas visibles, alineadas y sin texto cortado",
    )


def TestEscenarioAnchoDeTelefono():
    """Scenario: Ancho de teléfono.

    WHEN la pantalla se usa en un ancho de teléfono
    THEN cada privilegio se muestra como una fila tipo tarjeta con la casilla, el principal, el objeto, el privilegio y el origen etiquetados y alineados, sin palabras partidas por dentro ni texto superpuesto
    """
    ExigirVitest(
        "tarjeta de teléfono: cada valor lleva el rótulo de su columna, oculto a los lectores de pantalla",
    )
    ExigirNavegador(
        "ancho de teléfono: filas tipo tarjeta alineadas y sin palabras partidas",
    )


def TestEscenarioOrdenacion():
    """Scenario: Ordenación.

    WHEN el usuario ordena por la columna de objeto
    THEN las filas se reordenan por el nombre del objeto
    """
    ExigirVitest(
        "ordena por la columna de objeto",
    )


def TestEscenarioCientosDeFilas():
    """Scenario: Cientos de filas.

    WHEN el resultado tiene cientos de filas
    THEN el grid se desplaza y se ordena con fluidez
    """
    ExigirVitest(
        "cientos de filas: el grid se virtualiza y se ordena",
        "filtra por texto y el recuento lo refleja",
    )


# ===================================================================== #
# Filas pendientes de retirar
# ===================================================================== #


def TestEscenarioDesmarcarUnaCasilla():
    """Scenario: Desmarcar una casilla.

    WHEN el usuario desmarca la casilla de una fila
    THEN la fila queda identificada como «Pendiente de retirar», no se revoca nada y no aparece ningún mensaje de confirmación
    """
    ExigirVitest(
        "desmarcar una casilla deja la fila pendiente sin revocar, sin pedir nada al servidor y sin mensaje",
    )


def TestEscenarioVolverAMarcarUnaFilaPendiente():
    """Scenario: Volver a marcar una fila pendiente.

    WHEN el usuario vuelve a marcar la casilla de una fila pendiente
    THEN la fila vuelve a mostrarse como activa y deja de contarse como pendiente
    """
    ExigirVitest(
        "volver a marcar una fila pendiente la deja activa y deja de contarse",
    )


def TestEscenarioVariasFilasPendientes():
    """Scenario: Varias filas pendientes.

    WHEN el usuario desmarca tres casillas
    THEN las tres filas quedan como pendientes y ninguna se revoca
    """
    ExigirVitest(
        "varias filas pendientes: quedan las tres pendientes y ninguna se revoca",
    )


def TestEscenarioSinSeleccionPorEncabezado():
    """Scenario: Sin selección por encabezado.

    WHEN el usuario busca una forma de desmarcar todas las filas a la vez
    THEN la pantalla no ofrece casilla de encabezado ni acción equivalente: cada fila se desmarca individualmente
    """
    ExigirVitest(
        "fila de un privilegio: columnas en orden con la casilla «Privilegio Activo» marcada y sin casilla de encabezado",
    )


# ===================================================================== #
# Acción de retirar los privilegios pendientes
# ===================================================================== #


def TestEscenarioSinFilasPendientes():
    """Scenario: Sin filas pendientes.

    WHEN no hay ninguna fila pendiente
    THEN la acción de retirar está deshabilitada
    """
    ExigirVitest(
        "sin filas pendientes la acción de retirar está deshabilitada",
    )


def TestEscenarioContadorDePendientes():
    """Scenario: Contador de pendientes.

    WHEN hay tres filas pendientes
    THEN la acción muestra «Retirar 3 privilegios» y está habilitada
    """
    ExigirVitest(
        "contador de pendientes: «Retirar 3 privilegios» habilitado",
    )


def TestEscenarioPendientesPorEncimaDelMaximo():
    """Scenario: Pendientes por encima del máximo.

    WHEN las filas pendientes superan el máximo configurado de ítems por lote
    THEN la pantalla indica el máximo y la cantidad pendiente, y no abre el mensaje de confirmación
    """
    ExigirVitest(
        "pendientes por encima del máximo: indica el máximo y la cantidad y no abre el mensaje",
    )


# ===================================================================== #
# Confirmación emergente única
# ===================================================================== #


def TestEscenarioMensajeConUnaFila():
    """Scenario: Mensaje con una fila.

    WHEN la única fila pendiente es `SELECT` sobre `ventas.core.clientes` para `ana.mora@empresa.com` y el usuario pulsa la acción de retirar
    THEN aparece el mensaje nombrando ese privilegio, ese objeto y ese principal, con las opciones «Sí» y «No»
    """
    ExigirVitest(
        "mensaje con una fila: nombra el privilegio, el objeto y el principal, con «Sí» y «No»",
        "los textos del mensaje de una fila y de varias filas son los de la spec",
    )
    ExigirNavegador("revocación de una fila")


def TestEscenarioMensajeConVariasFilas():
    """Scenario: Mensaje con varias filas.

    WHEN hay cuatro filas pendientes ejecutables y el usuario pulsa la acción de retirar
    THEN aparece un único mensaje que indica cuatro privilegios y lista el privilegio, el objeto y el principal de cada uno
    """
    ExigirVitest(
        "mensaje con varias filas: un único mensaje con la cantidad y la lista de cada privilegio",
        "los textos del mensaje de una fila y de varias filas son los de la spec",
    )
    ExigirNavegador("revocación de un lote con resultado mixto")


def TestEscenarioRespuestaNo():
    """Scenario: Respuesta No.

    WHEN el usuario elige «No»
    THEN no se revoca nada, el mensaje se cierra y todas las casillas pendientes vuelven a quedar marcadas
    """
    ExigirVitest(
        "respuesta No: no se revoca nada, el mensaje se cierra y las casillas pendientes vuelven a quedar marcadas",
    )
    ExigirNavegador("cancelación con «No» y con escape")


def TestEscenarioCierreSinResponder():
    """Scenario: Cierre sin responder.

    WHEN el usuario cierra el mensaje con la tecla de escape o pulsando fuera
    THEN se trata como «No»: no se revoca nada y todas las casillas pendientes vuelven a quedar marcadas
    """
    ExigirVitest(
        "cierre con escape: se trata como «No»",
        "cierre pulsando fuera: se trata como «No»",
    )
    ExigirNavegador("cancelación con «No» y con escape")


def TestEscenarioRespuestaSi():
    """Scenario: Respuesta Sí.

    WHEN el usuario elige «Sí»
    THEN se revocan exactamente los privilegios ejecutables listados en el mensaje, y ningún otro
    """
    ExigirVitest(
        "respuesta Sí: se revocan exactamente los privilegios ejecutables listados",
        "clasifica con lectura y confirma con la marca de la interfaz",
    )
    ExigirNavegador("revocación de una fila")


def TestEscenarioFocoInicialEnLaOpcionSegura():
    """Scenario: Foco inicial en la opción segura.

    WHEN aparece el mensaje de confirmación
    THEN el foco inicial está en «No», de modo que pulsar la tecla de confirmación sin leer no revoca
    """
    ExigirVitest(
        "foco inicial en la opción segura «No»",
    )
    ExigirNavegador("cancelación con «No» y con escape")


# ===================================================================== #
# Filas bloqueadas en la confirmación
# ===================================================================== #


def TestEscenarioPendientesEjecutablesYBloqueadas():
    """Scenario: Pendientes ejecutables y bloqueadas.

    WHEN de tres filas pendientes una está bloqueada por falta de autoridad
    THEN el mensaje pide confirmar las dos ejecutables y muestra aparte la bloqueada con su motivo
    """
    ExigirVitest(
        "pendientes ejecutables y bloqueadas: confirma las ejecutables y muestra aparte la bloqueada con su motivo",
    )


def TestEscenarioTodasLasPendientesBloqueadas():
    """Scenario: Todas las pendientes bloqueadas.

    WHEN ninguna fila pendiente es ejecutable
    THEN el mensaje muestra los motivos y solo ofrece cerrar
    """
    ExigirVitest(
        "todas las pendientes bloqueadas: muestra los motivos y solo ofrece cerrar",
    )


def TestEscenarioFilaBloqueadaTrasCerrarElMensaje():
    """Scenario: Fila bloqueada tras cerrar el mensaje.

    WHEN el usuario confirma un lote que tenía una fila bloqueada
    THEN esa fila vuelve a quedar marcada, con su motivo visible, y no se revoca
    """
    ExigirVitest(
        "fila bloqueada tras cerrar el mensaje: vuelve a quedar marcada con su motivo y no se revoca",
    )


# ===================================================================== #
# Confirmación reforzada para lotes grandes
# ===================================================================== #


def TestEscenarioLotePorDebajoDelUmbral():
    """Scenario: Lote por debajo del umbral.

    WHEN las filas ejecutables son menos que el umbral
    THEN «Sí» está habilitado sin escribir nada
    """
    ExigirVitest(
        "lote por debajo del umbral: «Sí» habilitado sin escribir nada",
        "lee las reglas de revocación del servidor",
    )


def TestEscenarioLoteEnElUmbralConLaCantidadCorrecta():
    """Scenario: Lote en el umbral con la cantidad correcta.

    WHEN las filas ejecutables alcanzan el umbral y el usuario escribe la cantidad exacta
    THEN «Sí» se habilita
    """
    ExigirVitest(
        "lote en el umbral con la cantidad correcta: «Sí» se habilita",
    )
    ExigirNavegador("confirmación reforzada")


def TestEscenarioCantidadIncorrecta():
    """Scenario: Cantidad incorrecta.

    WHEN el usuario escribe una cantidad distinta de la de filas ejecutables
    THEN «Sí» permanece deshabilitado
    """
    ExigirVitest(
        "confirmación reforzada con una cantidad incorrecta: «Sí» permanece deshabilitado",
    )
    ExigirNavegador("confirmación reforzada")


# ===================================================================== #
# Reflejo del resultado de la revocación
# ===================================================================== #


def TestEscenarioRevocacionCompletada():
    """Scenario: Revocación completada.

    WHEN la revocación de una fila termina con estado `revocado`
    THEN la fila queda desmarcada e identificada como revocada, y la pantalla confirma la operación
    """
    ExigirVitest(
        "revocación completada: la fila queda desmarcada e identificada como revocada y la pantalla lo confirma",
    )
    ExigirNavegador("revocación de una fila")


def TestEscenarioLoteConResultadoMixto():
    """Scenario: Lote con resultado mixto.

    WHEN un lote de cuatro filas termina con tres revocadas y una fallida
    THEN tres filas quedan como revocadas, la fallida vuelve a quedar marcada con su motivo y la pantalla muestra los totales tres y una
    """
    ExigirVitest(
        "lote con resultado mixto: tres revocadas, la fallida vuelve marcada con su motivo y totales tres y una",
    )
    ExigirNavegador("revocación de un lote con resultado mixto")


def TestEscenarioRevocacionFallida():
    """Scenario: Revocación fallida.

    WHEN la revocación de una fila termina con estado `fallido`
    THEN la casilla vuelve a quedar marcada y la pantalla muestra el motivo en español
    """
    ExigirVitest(
        "revocación fallida: la casilla vuelve a quedar marcada y se muestra el motivo en español",
        "una confirmación rechazada restaura las filas y muestra el motivo del servidor",
    )


def TestEscenarioSinAutoridadParaRevocar():
    """Scenario: Sin autoridad para revocar.

    WHEN la revocación de una fila termina con estado `privilegios_insuficientes`
    THEN la casilla vuelve a quedar marcada y la pantalla explica la autoridad que falta
    """
    ExigirVitest(
        "sin autoridad para revocar: la casilla vuelve a quedar marcada y explica la autoridad que falta",
    )


def TestEscenarioPrivilegioQueYaNoEstabaVigente():
    """Scenario: Privilegio que ya no estaba vigente.

    WHEN el privilegio de una fila había sido retirado por otro medio antes de confirmar
    THEN la pantalla informa que ya no estaba vigente y la fila deja de mostrarse como activa
    """
    ExigirVitest(
        "privilegio que ya no estaba vigente: lo informa y la fila deja de mostrarse como activa",
    )


def TestEscenarioFilaRevocadaNoReactivable():
    """Scenario: Fila revocada no reactivable.

    WHEN el usuario intenta marcar de nuevo la casilla de una fila revocada
    THEN la casilla no cambia y la pantalla indica que los privilegios se otorgan desde Otorgar accesos
    """
    ExigirVitest(
        "fila revocada no reactivable: la casilla no cambia e indica que se otorga desde Otorgar accesos",
    )


def TestEscenarioLoteEnCurso():
    """Scenario: Lote en curso.

    WHEN un lote de revocación está en curso
    THEN sus filas indican que están en curso y la pantalla no admite desmarcar ni retirar hasta que termine
    """
    ExigirVitest(
        "lote en curso: sus filas lo indican y no se admite desmarcar ni retirar hasta que termine",
    )


# ===================================================================== #
# Pendientes descartadas al cambiar la búsqueda
# ===================================================================== #


def TestEscenarioCambioDeFiltroConPendientes():
    """Scenario: Cambio de filtro con pendientes.

    WHEN hay filas pendientes y el usuario cambia el principal o los objetos de la búsqueda
    THEN la pantalla avisa de que las pendientes se descartarán y permite cancelar el cambio
    """
    ExigirVitest(
        "cambio de filtro con pendientes: avisa que se descartarán y, al cancelar, conserva búsqueda y pendientes",
        "actualización con pendientes: avisa antes de descartarlas",
    )
    ExigirNavegador("descarte de pendientes al cambiar la búsqueda")


def TestEscenarioCambioAceptado():
    """Scenario: Cambio aceptado.

    WHEN el usuario acepta el aviso
    THEN la búsqueda cambia, ninguna fila queda pendiente y no se revoca nada
    """
    ExigirVitest(
        "cambio de filtro aceptado: la búsqueda cambia, nada queda pendiente y no se revoca nada",
    )
    ExigirNavegador("descarte de pendientes al cambiar la búsqueda")


def TestEscenarioCambioCancelado():
    """Scenario: Cambio cancelado.

    WHEN el usuario cancela el aviso
    THEN la búsqueda no cambia y las filas pendientes se conservan
    """
    ExigirVitest(
        "cambio de filtro con pendientes: avisa que se descartarán y, al cancelar, conserva búsqueda y pendientes",
    )
    ExigirNavegador("descarte de pendientes al cambiar la búsqueda")


def TestEscenarioOrdenarOFiltrarPorTexto():
    """Scenario: Ordenar o filtrar por texto.

    WHEN hay filas pendientes y el usuario ordena el grid o lo filtra por texto
    THEN las pendientes se conservan, el contador de la acción no cambia y el mensaje de confirmación las lista todas
    """
    ExigirVitest(
        "ordenar o filtrar por texto conserva las pendientes y el contador",
        "mensaje con varias filas: un único mensaje con la cantidad y la lista de cada privilegio",
    )


def TestEscenarioSalidaDeLaPantallaConPendientes():
    """Scenario: Salida de la pantalla con pendientes.

    WHEN hay filas pendientes y el usuario elige otra función
    THEN la aplicación avisa de que las pendientes se descartarán antes de salir
    """
    ExigirVitest(
        "salida de la pantalla con pendientes: registra trabajo en curso para que la navegación avise",
    )


# ===================================================================== #
# Privilegios no revocables identificados
# ===================================================================== #


def TestEscenarioPropiedadDeUnObjetoDelPlanoDeControl():
    """Scenario: Propiedad de un objeto del plano de control.

    WHEN el grid muestra que un principal es propietario de un objeto del plano de control
    THEN la casilla de esa fila está deshabilitada y la fila explica que la propiedad no se retira por esta vía
    """
    ExigirVitest(
        "propiedad de un objeto del plano de control: casilla deshabilitada con el motivo",
    )


# ===================================================================== #
# Advertencia al retirar un privilegio propio
# ===================================================================== #


def TestEscenarioRetiroDeUnPrivilegioPropio():
    """Scenario: Retiro de un privilegio propio.

    WHEN el lote incluye un privilegio cuyo principal es el propio llamante
    THEN el mensaje de confirmación señala esa fila con la advertencia de que puede perder su propio acceso
    """
    ExigirVitest(
        "retiro de un privilegio propio: el mensaje señala la fila con su advertencia",
    )


# ===================================================================== #
# Alcance de lo mostrado explicado al usuario
# ===================================================================== #


def TestEscenarioAdministradorDelMetastore():
    """Scenario: Administrador del metastore.

    WHEN un administrador del metastore usa la pantalla
    THEN la pantalla indica que ve todos los privilegios directos del plano de datos
    """
    ExigirVitest(
        "alcance de un administrador del metastore: ve todos los privilegios directos",
    )


def TestEscenarioOtroLlamante():
    """Scenario: Otro llamante.

    WHEN un llamante que no es administrador del metastore usa la pantalla
    THEN la pantalla indica que en el plano de datos ve los privilegios de los objetos que posee o administra
    """
    ExigirVitest(
        "alcance de otro llamante: ve los objetos que posee o administra",
    )


def TestEscenarioRolNoDeterminado():
    """Scenario: Rol no determinado.

    WHEN no pudo determinarse si el llamante es administrador del metastore
    THEN la pantalla lo advierte e indica que el grid se muestra con el alcance reducido
    """
    ExigirVitest(
        "rol no determinado: lo advierte y muestra el alcance reducido",
    )


# ===================================================================== #
# Carga, fallos parciales y actualización
# ===================================================================== #


def TestEscenarioBusquedaEnCurso():
    """Scenario: Búsqueda en curso.

    WHEN el inventario se está obteniendo
    THEN la pantalla indica que está buscando y los filtros siguen respondiendo
    """
    ExigirVitest(
        "búsqueda en curso: indica que busca y los filtros siguen respondiendo",
        "carga conjunta: no muestra ningún plano hasta que ambos terminan",
        "pide el inventario de cada plano por separado",
    )
    ExigirNavegador("carga conjunta de ambos planos")


def TestEscenarioFalloParcial():
    """Scenario: Fallo parcial.

    WHEN una fuente del inventario falla y las demás responden
    THEN el grid muestra lo obtenido y un aviso indica qué tipo de objeto no pudo consultarse
    """
    ExigirVitest(
        "fallo parcial: muestra lo obtenido y qué tipo de objeto no pudo consultarse",
        "un plano que falla no oculta las filas del otro",
    )


def TestEscenarioResultadoPosiblementeIncompleto():
    """Scenario: Resultado posiblemente incompleto.

    WHEN el inventario indica que el resultado puede estar incompleto
    THEN la pantalla muestra el aviso con el motivo, sin presentar el grid como completo
    """
    ExigirVitest(
        "resultado posiblemente incompleto: muestra el aviso con el motivo",
    )


def TestEscenarioActualizacionManual():
    """Scenario: Actualización manual.

    WHEN el usuario pulsa actualizar sin filas pendientes
    THEN la pantalla vuelve a consultar el estado vigente y actualiza el grid
    """
    ExigirVitest(
        "actualización manual sin pendientes: vuelve a consultar el estado vigente",
        "actualizar tras revocar vuelve a consultar el estado vigente y quita las revocadas",
    )


# ===================================================================== #
# Pantalla y mensajes en español y accesibles
# ===================================================================== #


def TestEscenarioRevocacionSoloConTeclado():
    """Scenario: Revocación solo con teclado.

    WHEN el usuario recorre el grid con el teclado, desmarca casillas, activa la acción de retirar y responde al mensaje con el teclado
    THEN puede completar o cancelar la revocación sin usar el ratón
    """
    ExigirVitest(
        "foco inicial en la opción segura «No»",
        "../revocar/PantallaRevocar.tsx toma sus textos del catálogo",
        "../revocar/GridPrivilegios.tsx toma sus textos del catálogo",
        "../revocar/DialogoConfirmacion.tsx toma sus textos del catálogo",
        "../revocar/DialogoDescarte.tsx toma sus textos del catálogo",
    )
    ExigirNavegador("recorrido solo con teclado con retorno de foco")


def TestEscenarioFocoAlCerrarElMensaje():
    """Scenario: Foco al cerrar el mensaje.

    WHEN el usuario cierra el mensaje de confirmación
    THEN el foco vuelve a la acción de retirar
    """
    ExigirVitest(
        "foco al cerrar el mensaje: vuelve a la acción de retirar",
        "../revocar/PantallaRevocar.tsx toma sus textos del catálogo",
        "../revocar/GridPrivilegios.tsx toma sus textos del catálogo",
        "../revocar/DialogoConfirmacion.tsx toma sus textos del catálogo",
        "../revocar/DialogoDescarte.tsx toma sus textos del catálogo",
    )
    ExigirNavegador("recorrido solo con teclado con retorno de foco")
