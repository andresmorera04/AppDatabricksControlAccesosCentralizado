# revocation-ui Specification

## Purpose

Define la pantalla Revocar accesos: el usuario busca por principal y por objetos, ve en un grid los privilegios directos vigentes que su alcance le permite ver, y retira uno o varios desmarcando sus casillas y confirmándolo en un único mensaje, con un flujo corto, claro y sin riesgo de revocar por accidente.

## Requirements

### Requirement: Filtro por principal

La pantalla SHALL ofrecer un primer filtro que admite un solo principal, que puede ser un usuario, un grupo o un service principal, elegido de la lista desplegable o escrito o pegado. Un nombre escrito SHALL validarse antes de usarse como filtro. Al quedar un principal válido, el grid SHALL llenarse con los privilegios directos de ese principal.

#### Scenario: Principal elegido de la lista

- **WHEN** el usuario elige un principal en la lista
- **THEN** el grid muestra los privilegios directos vigentes de ese principal

#### Scenario: Principal escrito y válido

- **WHEN** el usuario escribe el nombre de un principal existente
- **THEN** el nombre se valida, queda resaltado y el grid muestra sus privilegios directos

#### Scenario: Principal escrito e inexistente

- **WHEN** el usuario escribe un nombre que no corresponde a ningún principal
- **THEN** el nombre queda marcado con error y el grid no se llena con ese filtro

#### Scenario: Un solo principal

- **WHEN** el usuario pega varios nombres en el filtro de principal
- **THEN** la pantalla indica que la búsqueda por principal es de uno en uno y no cambia el filtro

### Requirement: Filtro por objetos dependiente del principal

La pantalla SHALL ofrecer un segundo filtro que admite uno o varios objetos, por casillas en la lista desplegable o por nombres escritos o pegados y validados. Con un principal en el primer filtro, la lista SHALL ofrecer solo los objetos sobre los que ese principal tiene privilegios directos; con el primer filtro vacío, los registrados por la App que el llamante puede ver o administra.

#### Scenario: Lista con principal elegido

- **WHEN** hay un principal en el primer filtro y el usuario abre la lista de objetos
- **THEN** la lista contiene solo los objetos sobre los que ese principal tiene privilegios directos

#### Scenario: Lista sin principal

- **WHEN** el primer filtro está vacío y el usuario abre la lista de objetos
- **THEN** la lista contiene los objetos con accesos registrados por la App que el llamante puede ver o administra

#### Scenario: Objetos pegados con resultado mixto

- **WHEN** el usuario pega varios nombres de objetos y alguno no existe
- **THEN** los existentes quedan resaltados y se usan como filtro, y los inexistentes quedan como borrador con marca de error y no se usan

#### Scenario: Cambio del principal con objetos elegidos

- **WHEN** el usuario cambia el principal después de elegir objetos
- **THEN** la lista de objetos se vuelve a poblar para el nuevo principal y se conservan los objetos elegidos que sigan siendo aplicables

#### Scenario: Nombre que corresponde a objetos de tipos distintos

- **WHEN** el usuario pega un nombre que corresponde a objetos de más de un tipo
- **THEN** la ficha queda como ambigua, muestra los candidatos con su tipo y solo se usa como filtro tras elegir uno

### Requirement: Grid de privilegios según los filtros

El grid SHALL mostrar las entradas que cumplen ambos filtros; con el primer filtro vacío SHALL filtrar solo por los objetos del segundo; con ambos vacíos SHALL mostrar una indicación para buscar y ninguna entrada. El grid SHALL reaccionar a cada cambio de filtro y SHALL indicar cuántas entradas muestra.

#### Scenario: Ambos filtros

- **WHEN** hay un principal y dos objetos en los filtros
- **THEN** el grid muestra solo los privilegios directos de ese principal sobre esos dos objetos

#### Scenario: Solo el filtro de objetos

- **WHEN** el primer filtro está vacío y hay objetos en el segundo
- **THEN** el grid muestra los privilegios directos de todos los principals sobre esos objetos que el alcance del llamante permite ver

#### Scenario: Solo el filtro de principal

- **WHEN** hay un principal y el segundo filtro está vacío
- **THEN** el grid muestra todos los privilegios directos de ese principal que el alcance del llamante permite ver

#### Scenario: Ambos filtros vacíos

- **WHEN** ningún filtro tiene valor
- **THEN** el grid no muestra entradas y la pantalla indica cómo iniciar la búsqueda

#### Scenario: Sin resultados

- **WHEN** los filtros no producen ninguna entrada
- **THEN** la pantalla indica que no hay privilegios directos para esa búsqueda, distinto de un error

### Requirement: Columnas y detalle del grid

Cada fila del grid SHALL mostrar, en este orden: una casilla marcada bajo la columna «Privilegio Activo», el principal, el objeto con su nombre completo, el privilegio específico y el origen. Los service principals SHALL mostrarse como `Client Id (Display Name)`. El grid SHALL permitir ordenar por columna y filtrar por texto, y SHALL mantener la fluidez con cientos de filas.

#### Scenario: Fila de un privilegio

- **WHEN** el grid muestra un privilegio vigente
- **THEN** la fila tiene la casilla «Privilegio Activo» marcada, el principal, el nombre completo del objeto, el privilegio y el origen

#### Scenario: Nombre completo del objeto

- **WHEN** el objeto es una tabla
- **THEN** la columna de objeto muestra `catalogo.esquema.tabla`

#### Scenario: Ordenación

- **WHEN** el usuario ordena por la columna de objeto
- **THEN** las filas se reordenan por el nombre del objeto

#### Scenario: Cientos de filas

- **WHEN** el resultado tiene cientos de filas
- **THEN** el grid se desplaza y se ordena con fluidez

### Requirement: Legibilidad del grid en el plano de control y en pantallas estrechas

Los objetos del plano de control SHALL mostrarse por su nombre legible con su identificador debajo, cuando el workspace informa el nombre. Las columnas SHALL quedar alineadas y visibles en pantallas estrechas, con los nombres partidos solo por sus separadores, sin texto cortado, oculto ni superpuesto. En un ancho de teléfono, donde las cinco columnas no caben sin partir palabras, cada privilegio SHALL presentarse como una fila tipo tarjeta con los mismos datos, etiquetados y alineados.

#### Scenario: Objeto del plano de control con nombre

- **WHEN** el objeto es un SQL warehouse cuyo nombre informa el workspace
- **THEN** la columna de objeto muestra el nombre del warehouse y, debajo, su identificador

#### Scenario: Pantalla estrecha

- **WHEN** la pantalla se usa en un ancho estrecho, como una tablet
- **THEN** las cinco columnas siguen visibles y alineadas, sin desplazamiento horizontal de la página, y los nombres se parten solo por sus separadores, sin texto cortado ni superpuesto

#### Scenario: Ancho de teléfono

- **WHEN** la pantalla se usa en un ancho de teléfono
- **THEN** cada privilegio se muestra como una fila tipo tarjeta con la casilla, el principal, el objeto, el privilegio y el origen etiquetados y alineados, sin palabras partidas por dentro ni texto superpuesto

### Requirement: Filas pendientes de retirar

Al desmarcar la casilla de una fila, la pantalla SHALL dejarla como «Pendiente de retirar», de forma visible y distinta de una fila activa y de una revocada, y SHALL NO revocar nada ni solicitar nada al servidor. Volver a marcar la casilla SHALL quitarla de pendientes. La pantalla SHALL NO ofrecer un control que desmarque varias filas a la vez.

#### Scenario: Desmarcar una casilla

- **WHEN** el usuario desmarca la casilla de una fila
- **THEN** la fila queda identificada como «Pendiente de retirar», no se revoca nada y no aparece ningún mensaje de confirmación

#### Scenario: Volver a marcar una fila pendiente

- **WHEN** el usuario vuelve a marcar la casilla de una fila pendiente
- **THEN** la fila vuelve a mostrarse como activa y deja de contarse como pendiente

#### Scenario: Varias filas pendientes

- **WHEN** el usuario desmarca tres casillas
- **THEN** las tres filas quedan como pendientes y ninguna se revoca

#### Scenario: Sin selección por encabezado

- **WHEN** el usuario busca una forma de desmarcar todas las filas a la vez
- **THEN** la pantalla no ofrece casilla de encabezado ni acción equivalente: cada fila se desmarca individualmente

### Requirement: Acción de retirar los privilegios pendientes

La pantalla SHALL ofrecer una acción «Retirar N privilegios», donde N es la cantidad de filas pendientes, deshabilitada cuando no hay ninguna. Al pulsarla, la pantalla SHALL solicitar la clasificación previa del lote y SHALL abrir un único mensaje de confirmación. Si N supera el máximo de ítems por lote, SHALL indicarlo y SHALL NO solicitar la clasificación.

#### Scenario: Sin filas pendientes

- **WHEN** no hay ninguna fila pendiente
- **THEN** la acción de retirar está deshabilitada

#### Scenario: Contador de pendientes

- **WHEN** hay tres filas pendientes
- **THEN** la acción muestra «Retirar 3 privilegios» y está habilitada

#### Scenario: Pendientes por encima del máximo

- **WHEN** las filas pendientes superan el máximo configurado de ítems por lote
- **THEN** la pantalla indica el máximo y la cantidad pendiente, y no abre el mensaje de confirmación

### Requirement: Confirmación emergente única

El mensaje de confirmación SHALL ofrecer «Sí» y «No» y SHALL NO revocar nada hasta que el usuario elija «Sí». Con una fila ejecutable SHALL decir «¿Confirmas que efectivamente deseas retirar el privilegio "<privilegio>" sobre el objeto "<objeto>" para el principal "<principal>"?». Con varias SHALL decir «¿Confirmas que efectivamente deseas retirar los <N> privilegios siguientes?» y listar el privilegio, el objeto y el principal de cada una.

#### Scenario: Mensaje con una fila

- **WHEN** la única fila pendiente es `SELECT` sobre `ventas.core.clientes` para `ana.mora@empresa.com` y el usuario pulsa la acción de retirar
- **THEN** aparece el mensaje nombrando ese privilegio, ese objeto y ese principal, con las opciones «Sí» y «No»

#### Scenario: Mensaje con varias filas

- **WHEN** hay cuatro filas pendientes ejecutables y el usuario pulsa la acción de retirar
- **THEN** aparece un único mensaje que indica cuatro privilegios y lista el privilegio, el objeto y el principal de cada uno

#### Scenario: Respuesta No

- **WHEN** el usuario elige «No»
- **THEN** no se revoca nada, el mensaje se cierra y todas las casillas pendientes vuelven a quedar marcadas

#### Scenario: Cierre sin responder

- **WHEN** el usuario cierra el mensaje con la tecla de escape o pulsando fuera
- **THEN** se trata como «No»: no se revoca nada y todas las casillas pendientes vuelven a quedar marcadas

#### Scenario: Respuesta Sí

- **WHEN** el usuario elige «Sí»
- **THEN** se revocan exactamente los privilegios ejecutables listados en el mensaje, y ningún otro

#### Scenario: Foco inicial en la opción segura

- **WHEN** aparece el mensaje de confirmación
- **THEN** el foco inicial está en «No», de modo que pulsar la tecla de confirmación sin leer no revoca

### Requirement: Filas bloqueadas en la confirmación

Las filas pendientes que la clasificación previa bloquea SHALL mostrarse en el mensaje con su motivo, separadas de las ejecutables, y SHALL quedar excluidas de la revocación. Si ninguna fila es ejecutable, el mensaje SHALL ofrecer solo cerrar.

#### Scenario: Pendientes ejecutables y bloqueadas

- **WHEN** de tres filas pendientes una está bloqueada por falta de autoridad
- **THEN** el mensaje pide confirmar las dos ejecutables y muestra aparte la bloqueada con su motivo

#### Scenario: Todas las pendientes bloqueadas

- **WHEN** ninguna fila pendiente es ejecutable
- **THEN** el mensaje muestra los motivos y solo ofrece cerrar

#### Scenario: Fila bloqueada tras cerrar el mensaje

- **WHEN** el usuario confirma un lote que tenía una fila bloqueada
- **THEN** esa fila vuelve a quedar marcada, con su motivo visible, y no se revoca

### Requirement: Confirmación reforzada para lotes grandes

Cuando la cantidad de filas ejecutables alcance el umbral configurado, el mensaje SHALL exigir que el usuario escriba esa cantidad antes de habilitar «Sí».

#### Scenario: Lote por debajo del umbral

- **WHEN** las filas ejecutables son menos que el umbral
- **THEN** «Sí» está habilitado sin escribir nada

#### Scenario: Lote en el umbral con la cantidad correcta

- **WHEN** las filas ejecutables alcanzan el umbral y el usuario escribe la cantidad exacta
- **THEN** «Sí» se habilita

#### Scenario: Cantidad incorrecta

- **WHEN** el usuario escribe una cantidad distinta de la de filas ejecutables
- **THEN** «Sí» permanece deshabilitado

### Requirement: Reflejo del resultado de la revocación

Tras confirmar, cada fila SHALL reflejar su propio resultado: con `revocado` queda desmarcada e identificada como revocada, sin poder volver a marcarse; si no se completa, vuelve a quedar marcada con su motivo. La pantalla SHALL mostrar los totales por resultado. Mientras el lote está en curso, sus filas SHALL indicarlo y la pantalla SHALL NO admitir otra revocación.

#### Scenario: Revocación completada

- **WHEN** la revocación de una fila termina con estado `revocado`
- **THEN** la fila queda desmarcada e identificada como revocada, y la pantalla confirma la operación

#### Scenario: Lote con resultado mixto

- **WHEN** un lote de cuatro filas termina con tres revocadas y una fallida
- **THEN** tres filas quedan como revocadas, la fallida vuelve a quedar marcada con su motivo y la pantalla muestra los totales tres y una

#### Scenario: Revocación fallida

- **WHEN** la revocación de una fila termina con estado `fallido`
- **THEN** la casilla vuelve a quedar marcada y la pantalla muestra el motivo en español

#### Scenario: Sin autoridad para revocar

- **WHEN** la revocación de una fila termina con estado `privilegios_insuficientes`
- **THEN** la casilla vuelve a quedar marcada y la pantalla explica la autoridad que falta

#### Scenario: Privilegio que ya no estaba vigente

- **WHEN** el privilegio de una fila había sido retirado por otro medio antes de confirmar
- **THEN** la pantalla informa que ya no estaba vigente y la fila deja de mostrarse como activa

#### Scenario: Fila revocada no reactivable

- **WHEN** el usuario intenta marcar de nuevo la casilla de una fila revocada
- **THEN** la casilla no cambia y la pantalla indica que los privilegios se otorgan desde Otorgar accesos

#### Scenario: Lote en curso

- **WHEN** un lote de revocación está en curso
- **THEN** sus filas indican que están en curso y la pantalla no admite desmarcar ni retirar hasta que termine

### Requirement: Pendientes descartadas al cambiar la búsqueda

Las filas pendientes SHALL conservarse solo mientras sigan en el resultado de la búsqueda. Antes de un cambio de los filtros de búsqueda, de una actualización o de una salida de la pantalla, la pantalla SHALL avisar de que las pendientes se descartarán y SHALL permitir cancelar. Ordenar el grid o filtrarlo por texto SHALL NO descartarlas. SHALL NO revocarse una fila que no figure en el mensaje de confirmación.

#### Scenario: Cambio de filtro con pendientes

- **WHEN** hay filas pendientes y el usuario cambia el principal o los objetos de la búsqueda
- **THEN** la pantalla avisa de que las pendientes se descartarán y permite cancelar el cambio

#### Scenario: Cambio aceptado

- **WHEN** el usuario acepta el aviso
- **THEN** la búsqueda cambia, ninguna fila queda pendiente y no se revoca nada

#### Scenario: Cambio cancelado

- **WHEN** el usuario cancela el aviso
- **THEN** la búsqueda no cambia y las filas pendientes se conservan

#### Scenario: Ordenar o filtrar por texto

- **WHEN** hay filas pendientes y el usuario ordena el grid o lo filtra por texto
- **THEN** las pendientes se conservan, el contador de la acción no cambia y el mensaje de confirmación las lista todas

#### Scenario: Salida de la pantalla con pendientes

- **WHEN** hay filas pendientes y el usuario elige otra función
- **THEN** la aplicación avisa de que las pendientes se descartarán antes de salir

### Requirement: Privilegios no revocables identificados

Las filas cuyo privilegio no puede retirarse por esta vía SHALL mostrarse con la casilla deshabilitada y con el motivo, y SHALL NO poder quedar como pendientes.

#### Scenario: Propiedad de un objeto del plano de control

- **WHEN** el grid muestra que un principal es propietario de un objeto del plano de control
- **THEN** la casilla de esa fila está deshabilitada y la fila explica que la propiedad no se retira por esta vía

### Requirement: Advertencia al retirar un privilegio propio

Cuando el principal de una fila del lote sea el propio llamante, o un grupo del que el llamante obtiene su autoridad sobre el objeto, el mensaje de confirmación SHALL señalar esa fila y advertir que la revocación puede dejarlo sin acceso o sin capacidad de administrar ese objeto.

#### Scenario: Retiro de un privilegio propio

- **WHEN** el lote incluye un privilegio cuyo principal es el propio llamante
- **THEN** el mensaje de confirmación señala esa fila con la advertencia de que puede perder su propio acceso

### Requirement: Alcance de lo mostrado explicado al usuario

La pantalla SHALL indicar con qué alcance se muestra el grid en el plano de datos: todos los privilegios directos, cuando el llamante es administrador del metastore; o solo los de los objetos que posee, directamente o por su catálogo o esquema, o sobre los que tiene `MANAGE`, en otro caso. En el plano de control SHALL indicar que se muestran los objetos que el llamante administra.

#### Scenario: Administrador del metastore

- **WHEN** un administrador del metastore usa la pantalla
- **THEN** la pantalla indica que ve todos los privilegios directos del plano de datos

#### Scenario: Otro llamante

- **WHEN** un llamante que no es administrador del metastore usa la pantalla
- **THEN** la pantalla indica que en el plano de datos ve los privilegios de los objetos que posee o administra

#### Scenario: Rol no determinado

- **WHEN** no pudo determinarse si el llamante es administrador del metastore
- **THEN** la pantalla lo advierte e indica que el grid se muestra con el alcance reducido

### Requirement: Carga, fallos parciales y actualización

La pantalla SHALL indicar que está buscando mientras se obtiene el inventario, SHALL mostrar las entradas ya obtenidas aunque alguna fuente falle, indicando qué no pudo consultarse, SHALL mostrar el aviso cuando el inventario indique que puede estar incompleto, y SHALL ofrecer una acción para actualizar la búsqueda. Un fallo SHALL NO presentarse como ausencia de privilegios.

#### Scenario: Búsqueda en curso

- **WHEN** el inventario se está obteniendo
- **THEN** la pantalla indica que está buscando y los filtros siguen respondiendo

#### Scenario: Fallo parcial

- **WHEN** una fuente del inventario falla y las demás responden
- **THEN** el grid muestra lo obtenido y un aviso indica qué tipo de objeto no pudo consultarse

#### Scenario: Resultado posiblemente incompleto

- **WHEN** el inventario indica que el resultado puede estar incompleto
- **THEN** la pantalla muestra el aviso con el motivo, sin presentar el grid como completo

#### Scenario: Actualización manual

- **WHEN** el usuario pulsa actualizar sin filas pendientes
- **THEN** la pantalla vuelve a consultar el estado vigente y actualiza el grid

### Requirement: Pantalla y mensajes en español y accesibles

Todos los textos de la pantalla SHALL presentarse en español. El grid, los filtros, la acción de retirar y el mensaje de confirmación SHALL poder usarse con el teclado, y el mensaje de confirmación SHALL retener el foco mientras está abierto y devolverlo al control que lo abrió al cerrarse.

#### Scenario: Revocación solo con teclado

- **WHEN** el usuario recorre el grid con el teclado, desmarca casillas, activa la acción de retirar y responde al mensaje con el teclado
- **THEN** puede completar o cancelar la revocación sin usar el ratón

#### Scenario: Foco al cerrar el mensaje

- **WHEN** el usuario cierra el mensaje de confirmación
- **THEN** el foco vuelve a la acción de retirar
