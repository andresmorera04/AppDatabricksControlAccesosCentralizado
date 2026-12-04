# smart-selector Specification

## Purpose

Define el comportamiento del selector con el que el usuario elige principals y objetos: marcar casillas en una lista, buscar por texto, o escribir y pegar uno o varios nombres que se validan y se muestran como fichas con su estado, de modo que elegir uno o cien elementos sea igual de simple.

## Requirements

### Requirement: Selección múltiple por casillas

El selector SHALL presentar sus opciones en una lista desplegable donde cada opción tiene una casilla de selección. Marcar o desmarcar una casilla SHALL añadir o quitar ese elemento de la selección sin cerrar la lista. El selector SHALL ofrecer una acción para marcar todas las opciones visibles y otra para limpiar la selección.

#### Scenario: Marcar varias opciones

- **WHEN** el usuario abre la lista y marca tres casillas
- **THEN** los tres elementos quedan seleccionados y se muestran como fichas, y la lista permanece abierta

#### Scenario: Desmarcar una opción

- **WHEN** el usuario desmarca la casilla de un elemento seleccionado
- **THEN** el elemento sale de la selección y su ficha desaparece

#### Scenario: Marcar todas las visibles

- **WHEN** el usuario filtra la lista y elige marcar todas las opciones visibles
- **THEN** quedan seleccionadas exactamente las opciones que el filtro muestra

### Requirement: Búsqueda textual sobre las opciones

El selector SHALL filtrar las opciones mientras el usuario escribe, sin distinguir mayúsculas de minúsculas y coincidiendo con cualquier parte del nombre mostrado. Cuando el listado esté truncado por el límite de descubrimiento, la búsqueda SHALL consultar al servidor para encontrar elementos que no estaban entre las opciones cargadas y SHALL indicar que hay más resultados de los mostrados.

#### Scenario: Filtro mientras se escribe

- **WHEN** el usuario escribe parte de un nombre
- **THEN** la lista muestra solo las opciones cuyo nombre contiene ese texto

#### Scenario: Elemento fuera de las opciones cargadas

- **WHEN** el listado está truncado y el usuario busca un elemento que existe pero no estaba cargado
- **THEN** la búsqueda lo encuentra y lo ofrece como opción seleccionable

#### Scenario: Sin coincidencias

- **WHEN** el texto buscado no coincide con ninguna opción
- **THEN** la lista indica que no hay coincidencias, sin ofrecer una opción ficticia

### Requirement: Entrada por texto y pegado desde el portapapeles

El selector SHALL aceptar nombres escritos o pegados desde el portapapeles, uno o varios a la vez, y SHALL convertir cada nombre en una ficha de la selección. El pegado SHALL funcionar con el atajo de teclado y con el menú contextual. Los nombres repetidos SHALL producir una sola ficha.

#### Scenario: Pegado de varios nombres

- **WHEN** el usuario pega cuatro nombres separados por comas
- **THEN** el selector crea cuatro fichas, una por nombre

#### Scenario: Nombre escrito y confirmado

- **WHEN** el usuario escribe un nombre completo y pulsa la tecla de confirmación
- **THEN** el selector crea una ficha con ese nombre

#### Scenario: Nombres repetidos en el pegado

- **WHEN** el texto pegado contiene el mismo nombre dos veces, con distinta escritura de mayúsculas
- **THEN** el selector crea una sola ficha para ese nombre

#### Scenario: Pegado de un elemento ya seleccionado

- **WHEN** el usuario pega un nombre que ya está seleccionado
- **THEN** la selección no cambia y no se crea una ficha duplicada

### Requirement: Separadores de elementos

Al recibir un texto con varios nombres, el selector SHALL separar los elementos por coma, punto y coma, barra vertical, salto de línea y tabulación, y SHALL ignorar los espacios al inicio y al final de cada elemento y los elementos vacíos. El punto y el espacio interior SHALL NO separar elementos. Los separadores SHALL provenir de la configuración.

#### Scenario: Separadores mezclados

- **WHEN** el usuario pega `ventas.core.clientes, ventas.core.pedidos; ventas.core.facturas | ventas.core.pagos`
- **THEN** el selector crea cuatro fichas con esos cuatro nombres

#### Scenario: Columna copiada de una hoja de cálculo

- **WHEN** el usuario pega varios nombres separados por saltos de línea o tabulaciones
- **THEN** el selector crea una ficha por cada nombre

#### Scenario: El punto no separa

- **WHEN** el usuario pega `ventas.core.clientes`
- **THEN** el selector crea una sola ficha con el nombre completo, no tres

#### Scenario: Correo con puntos

- **WHEN** el usuario pega `ana.mora@empresa.com` en el selector de principals
- **THEN** el selector crea una sola ficha con ese correo

#### Scenario: Nombre con espacios

- **WHEN** el usuario pega `Equipo de Datos, Equipo de Riesgo` en el selector de principals
- **THEN** el selector crea dos fichas, cada una con su nombre completo incluidos los espacios

#### Scenario: Separadores consecutivos

- **WHEN** el texto pegado contiene separadores consecutivos o termina en un separador
- **THEN** el selector no crea fichas vacías

### Requirement: Fichas con estado de validación

Toda ficha creada por texto o pegado SHALL mostrar su estado: validando mientras se comprueba, válida y resaltada cuando el elemento existe, o con error y aspecto de borrador con una marca roja cuando no existe o su nombre es incorrecto. El estado SHALL distinguirse por icono y texto además del color, y la ficha con error SHALL mostrar su motivo.

#### Scenario: Ficha válida

- **WHEN** un nombre pegado corresponde a un elemento existente
- **THEN** su ficha pasa de validando a válida y se muestra resaltada

#### Scenario: Ficha con error por nombre inexistente

- **WHEN** un nombre pegado no corresponde a ningún elemento
- **THEN** su ficha se muestra como borrador con una marca roja y el motivo «no existe»

#### Scenario: Ficha con error por formato

- **WHEN** un nombre pegado no cumple el formato exigido para su tipo
- **THEN** su ficha se muestra como borrador con una marca roja y un motivo que indica el formato esperado

#### Scenario: Estado no dependiente solo del color

- **WHEN** el usuario no distingue colores
- **THEN** puede diferenciar una ficha válida de una con error por su icono y su texto

#### Scenario: Validación que no puede completarse

- **WHEN** la comprobación de un nombre falla por un error del workspace
- **THEN** la ficha indica que no pudo validarse, distinto de «no existe», y ofrece reintentar

### Requirement: Validación posterior al pegado y en lote

El selector SHALL validar los nombres después de pegarlos o confirmarlos, sin impedir que el usuario siga trabajando, y SHALL comprobar en una sola consulta todos los nombres de un mismo pegado. Las fichas SHALL aparecer de inmediato y actualizar su estado al terminar la comprobación.

#### Scenario: Fichas inmediatas

- **WHEN** el usuario pega veinte nombres
- **THEN** las veinte fichas aparecen de inmediato en estado validando y el usuario puede seguir usando la pantalla

#### Scenario: Resultado mixto

- **WHEN** de los nombres pegados unos existen y otros no
- **THEN** cada ficha termina en su propio estado, sin que las inválidas afecten a las válidas

### Requirement: Corrección y limpieza de fichas

El usuario SHALL poder editar en línea el texto de una ficha con error, tras lo cual el selector la valida de nuevo, y SHALL poder quitar cualquier ficha. El selector SHALL mostrar el recuento de fichas válidas y con error, y una acción para quitar de una vez todas las fichas con error.

#### Scenario: Corrección de un nombre

- **WHEN** el usuario edita una ficha con error y corrige el nombre
- **THEN** la ficha se valida de nuevo y, si el elemento existe, pasa a válida

#### Scenario: Quitar las fichas con error

- **WHEN** el usuario elige quitar las fichas con error
- **THEN** desaparecen todas las fichas con error y permanecen las válidas

#### Scenario: Recuento visible

- **WHEN** la selección contiene doce fichas válidas y dos con error
- **THEN** el selector muestra «12 válidos» y «2 con error»

### Requirement: Selección única o múltiple según el uso

El selector SHALL poder configurarse para admitir un solo elemento o varios. En modo de un solo elemento, elegir o pegar un nuevo elemento SHALL sustituir al anterior, y un pegado con varios nombres SHALL rechazarse con un mensaje que indica que solo se admite uno.

#### Scenario: Sustitución en modo de un solo elemento

- **WHEN** el selector admite un solo elemento y el usuario elige otro
- **THEN** el nuevo elemento sustituye al anterior

#### Scenario: Pegado múltiple en modo de un solo elemento

- **WHEN** el selector admite un solo elemento y el usuario pega tres nombres
- **THEN** el selector no cambia la selección e indica que solo admite un elemento

### Requirement: Modos de selección de objetos

Para los tipos de objeto contenidos en un catálogo o esquema, la interfaz SHALL ofrecer dos modos con un conmutador visible: «Explorar por catálogo», con los contenedores en cascada, y «Escribir o pegar nombres», que muestra solo el campo de objeto y exige el nombre completo. Al pegar o confirmar un nombre completo en el primer modo, la interfaz SHALL cambiar al segundo y avisarlo. Los tipos sin contenedor SHALL usar un único campo.

#### Scenario: Modo inicial

- **WHEN** el usuario elige un tipo de objeto contenido en un esquema
- **THEN** la interfaz muestra el modo «Explorar por catálogo» con catálogo, esquema y objetos

#### Scenario: Cambio automático al pegar nombres completos

- **WHEN** el usuario pega nombres completos en el campo de objeto estando en «Explorar por catálogo»
- **THEN** la interfaz cambia a «Escribir o pegar nombres», oculta catálogo y esquema, conserva las fichas pegadas y muestra un aviso que explica el cambio

#### Scenario: Cambio manual de modo

- **WHEN** el usuario pulsa el conmutador para volver a «Explorar por catálogo»
- **THEN** la interfaz muestra de nuevo catálogo y esquema y conserva los objetos ya seleccionados

#### Scenario: Selección combinada de ambos modos

- **WHEN** el usuario marca dos objetos explorando y luego pega otros dos nombres completos
- **THEN** la selección contiene los cuatro objetos

#### Scenario: Tipo sin contenedor

- **WHEN** el usuario elige un tipo de objeto que no pertenece a un catálogo o esquema
- **THEN** la interfaz no muestra el conmutador y ofrece un único campo que admite casillas, búsqueda y pegado

### Requirement: Uso con teclado y tecnologías de apoyo

El selector SHALL poder usarse completamente con el teclado: abrir y cerrar la lista, recorrer opciones, marcar y desmarcar, confirmar un nombre escrito, recorrer las fichas y quitarlas. Los cambios de estado de las fichas SHALL anunciarse a las tecnologías de apoyo.

#### Scenario: Selección solo con teclado

- **WHEN** el usuario enfoca el selector, abre la lista, recorre opciones y marca una con el teclado
- **THEN** el elemento queda seleccionado sin usar el ratón

#### Scenario: Quitar una ficha con el teclado

- **WHEN** el usuario enfoca una ficha y pulsa la tecla de borrado
- **THEN** la ficha se quita de la selección

#### Scenario: Anuncio del resultado de la validación

- **WHEN** termina la validación de un pegado con fichas válidas y con error
- **THEN** la interfaz anuncia cuántas son válidas y cuántas tienen error

### Requirement: Listas extensas sin pérdida de fluidez

El selector SHALL mantener la fluidez al desplazar, filtrar y seleccionar cuando las opciones o las fichas se cuentan por cientos, y SHALL limitar la cantidad de nombres aceptados en un pegado al máximo configurado, indicándolo cuando se supere.

#### Scenario: Cientos de opciones

- **WHEN** la lista contiene cientos de opciones
- **THEN** el desplazamiento y el filtrado responden sin congelar la pantalla

#### Scenario: Pegado por encima del máximo

- **WHEN** el usuario pega más nombres que el máximo configurado
- **THEN** el selector no los añade e indica el máximo permitido y la cantidad recibida

### Requirement: Área de fichas con desplazamiento propio

El área de fichas del selector SHALL mostrar completas como máximo las fichas indicadas por el máximo configurado de fichas visibles sin desplazamiento; por encima de ese máximo SHALL limitar su altura a esas fichas y mostrar una barra de desplazamiento vertical propia, sin alargar la pantalla. El recuento y «Quitar inválidos» SHALL quedar fuera del área desplazable.

#### Scenario: Hasta el máximo de fichas no hay desplazamiento

- **WHEN** el área contiene diez fichas y el máximo configurado es diez
- **THEN** las diez fichas se ven completas y el área no muestra barra de desplazamiento propia

#### Scenario: Por encima del máximo aparece el desplazamiento

- **WHEN** el área contiene once fichas o más y el máximo configurado es diez
- **THEN** el área muestra completas las diez primeras, limita su altura a ellas y muestra una barra de desplazamiento vertical propia para ver las demás

#### Scenario: Recuento siempre visible

- **WHEN** el área de fichas tiene desplazamiento propio y hay fichas con error fuera de la parte visible
- **THEN** el recuento de válidas y con error y la acción «Quitar inválidos» siguen visibles sin desplazar el área

#### Scenario: Foco con teclado sobre una ficha oculta

- **WHEN** el usuario recorre las fichas con el teclado y el foco llega a una ficha fuera de la parte visible del área
- **THEN** el área se desplaza hasta mostrar la ficha enfocada

#### Scenario: Volver por debajo del máximo

- **WHEN** el usuario quita fichas hasta quedar en el máximo configurado o por debajo
- **THEN** el área deja de mostrar la barra de desplazamiento propia y recupera su altura natural

#### Scenario: Máximo tomado de la configuración

- **WHEN** el máximo de fichas visibles sin desplazamiento configurado cambia
- **THEN** el selector aplica el nuevo máximo sin cambios de código
