# Spec Delta

## MODIFIED Requirements

### Requirement: Descubrimiento de principals y objetos

La interfaz SHALL ofrecer usuarios, grupos, service principals y objetos de todos los tipos que permite elegir, incluidos volúmenes, external locations y todos los serverless compute objects. Los SHALL descubrir con la credencial OBO del llamante (Unity Catalog, SQL warehouses y Databricks Apps) o, para SCIM y cómputo, sin scopes OBO, con la identidad de la App en modo broker. Un fallo de descubrimiento SHALL mostrarse de forma controlada, sin elevar privilegios ni parecer una lista vacía.

#### Scenario: Opciones descubiertas para el tipo elegido

- **WHEN** el usuario abre el selector de principals o elige un tipo de objeto, y el workspace permite listarlo
- **THEN** la interfaz presenta las entradas descubiertas con identificadores utilizables para construir la solicitud

#### Scenario: Listados SCIM y de cómputo con la identidad de la App

- **WHEN** la interfaz necesita opciones de usuarios, grupos, service principals, clusters o serverless compute objects
- **THEN** los listados se obtienen con la identidad de la App en modo broker y se presentan como opciones, sin que ello habilite ejecución alguna sin la autorización del llamante

#### Scenario: Descubrimiento denegado o no disponible

- **WHEN** el workspace deniega o falla el listado de un tipo de principal u objeto
- **THEN** la interfaz informa que no pudo descubrir esas opciones, registra el error y no habilita una ejecución basada en datos incompletos

#### Scenario: Volúmenes de un esquema

- **WHEN** el usuario elige el tipo volumen, un catálogo y un esquema que contiene volúmenes visibles para el llamante
- **THEN** la interfaz lista esos volúmenes con la credencial OBO del llamante

#### Scenario: External locations

- **WHEN** el usuario elige el tipo external location y el llamante puede ver external locations
- **THEN** la interfaz las lista con la credencial OBO del llamante

#### Scenario: Serverless compute interactivo y automatizado

- **WHEN** el usuario elige el tipo cómputo serverless en un workspace que tiene los objetos «Default Interactive Compute» y «Default Automated Compute»
- **THEN** la interfaz ofrece ambos como opciones

#### Scenario: Fallo parcial del listado de principals

- **WHEN** el listado de uno de los tipos de principal falla y los otros dos se obtienen
- **THEN** la interfaz ofrece los principals obtenidos, informa qué tipo no pudo listarse y permite seguir eligiendo o pegando nombres

### Requirement: Selección de privilegios guiada por la matriz

La interfaz SHALL presentar como seleccionables únicamente los privilegios válidos para el tipo de objeto elegido. Al cambiar el tipo, SHALL descartar selecciones incompatibles antes de permitir la previsualización. Para el tipo «Tablas / Vistas» SHALL presentar la unión de los privilegios válidos de sus variantes; la compatibilidad de cada privilegio con cada objeto se resuelve por ítem en la previsualización.

#### Scenario: Privilegios filtrados por tipo

- **WHEN** el usuario selecciona un tipo de objeto
- **THEN** las opciones de privilegio contienen exactamente las combinaciones válidas declaradas para ese tipo y ninguna de otro tipo

#### Scenario: Cambio de tipo con selección previa

- **WHEN** el usuario cambia el tipo de objeto después de seleccionar privilegios
- **THEN** la interfaz elimina los privilegios incompatibles y exige una nueva previsualización antes de ejecutar

#### Scenario: Privilegios de Tablas / Vistas

- **WHEN** el usuario elige el tipo «Tablas / Vistas»
- **THEN** las opciones de privilegio son la unión de los privilegios válidos de tabla delta, streaming table, vista SQL y vista materializada, sin privilegios de otros tipos

#### Scenario: Privilegio que no aplica a una de las variantes

- **WHEN** el usuario elige un privilegio válido para tablas delta pero no para vistas SQL y selecciona objetos de ambas variantes
- **THEN** la previsualización muestra ejecutables los ítems de las tablas delta y bloqueados por la matriz los de las vistas SQL, con su motivo

### Requirement: Cardinalidades admitidas por la interfaz

La interfaz SHALL admitir solicitudes 1 a 1, 1 a N, N a 1 y N a M, con uno o varios privilegios, que se aplican por igual a todos los principals sobre todos los objetos. Cada solicitud SHALL usar un único tipo de objeto, donde las variantes de «Tablas / Vistas» cuentan como un mismo tipo; SHALL NO admitir objetos de tipos distintos en una misma acción.

#### Scenario: Flujo 1 a 1

- **WHEN** el usuario selecciona un principal, uno o varios privilegios y un objeto
- **THEN** la interfaz admite la solicitud y genera un ítem por privilegio para su previsualización

#### Scenario: Flujo 1 a N

- **WHEN** el usuario selecciona un principal, uno o varios privilegios y varios objetos del mismo tipo
- **THEN** la interfaz admite la solicitud y genera ítems por cada combinación objeto-privilegio

#### Scenario: Flujo N a 1

- **WHEN** el usuario selecciona varios principals, uno o varios privilegios y un objeto
- **THEN** la interfaz admite la solicitud y genera ítems por cada combinación principal-privilegio

#### Scenario: Flujo N a M sobre tablas y vistas

- **WHEN** el usuario selecciona cinco usuarios, el privilegio `SELECT`, cinco tablas delta y dos vistas materializadas
- **THEN** la interfaz admite la solicitud y genera treinta y cinco ítems, uno por cada combinación principal-objeto

#### Scenario: Flujo N a M con principals de tipos mixtos

- **WHEN** el usuario selecciona dos grupos y dos usuarios, un privilegio y dos SQL warehouses
- **THEN** la interfaz admite la solicitud y genera ocho ítems

#### Scenario: Cardinalidad N a M rechazada

- **WHEN** llega una solicitud con varios principals y varios objetos de tipos de objeto distintos
- **THEN** la interfaz la rechaza con un mensaje que indica que una acción admite un único tipo de objeto, y no genera previsualización ni ejecuta operación alguna

#### Scenario: Objetos de tipos distintos en una misma acción

- **WHEN** el usuario intenta combinar en una misma solicitud tablas delta con cómputos clásicos
- **THEN** la interfaz no lo permite: al cambiar el tipo de objeto descarta los objetos del tipo anterior y sus privilegios, y nunca envía a previsualizar objetos de dos tipos

### Requirement: Validación de la solicitud antes de previsualizar

La interfaz SHALL exigir al menos un principal, un privilegio y un objeto, además de identificadores válidos, antes de iniciar la previsualización. Una solicitud incompleta SHALL producir un mensaje específico sin invocar operaciones de grant. SHALL NO previsualizar mientras haya nombres con error, ambiguos o sin validar, ni cuando los ítems superen el límite configurado.

#### Scenario: Conjunto obligatorio vacío

- **WHEN** el usuario solicita previsualizar sin seleccionar alguno de los conjuntos obligatorios
- **THEN** la interfaz identifica el conjunto faltante y no inicia pre-flight ni ejecución

#### Scenario: Identificador inválido

- **WHEN** una entrada contiene un identificador vacío o no válido para el dominio
- **THEN** la interfaz muestra el error de validación correspondiente sin ejecutar ningún cambio

#### Scenario: Nombres con error en la selección

- **WHEN** la selección contiene fichas con error o ambiguas y el usuario solicita previsualizar
- **THEN** la interfaz no previsualiza, indica cuántas fichas deben corregirse o quitarse y ofrece quitarlas de una vez

#### Scenario: Validación en curso

- **WHEN** el usuario solicita previsualizar mientras hay fichas todavía en validación
- **THEN** la interfaz espera el resultado de la validación antes de decidir si previsualiza

#### Scenario: Solicitud por encima del límite de ítems

- **WHEN** la combinación de principals, objetos y privilegios supera el límite de ítems configurado
- **THEN** la interfaz lo avisa antes de previsualizar, indicando el límite y la cantidad calculada, y no inicia la previsualización

### Requirement: Selección de contenedores en cascada

En el modo de exploración, la interfaz SHALL ofrecer los contenedores de un objeto de Unity Catalog como listas desplegables de selección única encadenadas (catálogo, luego esquema), pobladas con las opciones descubiertas para el llamante, y los objetos finales como lista de selección múltiple. En el modo de nombres SHALL admitir el nombre completo del objeto como texto. SHALL NO pedir por separado el nombre de un catálogo ni de un esquema como texto libre.

#### Scenario: Selección de un esquema

- **WHEN** el usuario elige el tipo de objeto esquema
- **THEN** la interfaz muestra una lista desplegable de catálogos de selección única y, al elegir uno, lista sus esquemas como opciones de selección múltiple

#### Scenario: Selección de una tabla, vista, volumen o modelo

- **WHEN** el usuario elige un tipo de objeto contenido en un esquema
- **THEN** la interfaz muestra la lista de catálogos, al elegir uno la lista de sus esquemas, y al elegir un esquema los objetos de ese tipo como opciones de selección múltiple

#### Scenario: Cambio del contenedor padre

- **WHEN** el usuario cambia el catálogo después de haber elegido esquema
- **THEN** la interfaz descarta el esquema elegido, vuelve a poblar las listas dependientes, conserva los objetos ya seleccionados de otros contenedores e invalida la previsualización anterior

#### Scenario: Contenedor sin opciones

- **WHEN** el contenedor elegido no tiene objetos del tipo solicitado
- **THEN** la interfaz indica que no hay opciones para ese contenedor, sin ofrecer una entrada ficticia seleccionable

#### Scenario: Tipo de objeto sin contenedor

- **WHEN** el usuario elige un tipo de objeto que no pertenece a un catálogo o esquema
- **THEN** la interfaz no muestra listas de contenedores y lista directamente los objetos de ese tipo

#### Scenario: Objetos de varios esquemas en una misma selección

- **WHEN** el usuario marca objetos de un esquema, cambia de esquema y marca otros
- **THEN** la selección conserva los objetos de ambos esquemas, cada uno con su nombre completo

#### Scenario: Nombre completo en el modo de nombres

- **WHEN** el usuario escribe o pega el nombre completo de un objeto en el modo «Escribir o pegar nombres»
- **THEN** la interfaz lo admite sin pedir catálogo ni esquema por separado

## REMOVED Requirements

### Requirement: Filtro del principal por tipo y uso del principal elegido

**Reason**: La elección previa del tipo de principal desaparece: el usuario puede mezclar usuarios, grupos y service principals en una misma selección, por casillas o pegando nombres. Filtrar la lista por un tipo elegido ya no describe la interfaz.

**Migration**: El comportamiento que se conserva (la solicitud se construye exactamente con los principals que el usuario eligió, sin sustituirlos, y varios principals sobre un objeto generan ítems para cada uno) pasa al requisito nuevo «Selección de principals de tipos mixtos». Las pruebas que afirmaban una lista filtrada por tipo se sustituyen por las de ese requisito.

## ADDED Requirements

### Requirement: Selección de principals de tipos mixtos

La interfaz SHALL ofrecer en un único selector usuarios, grupos y service principals a la vez, identificando el tipo de cada uno, sin exigir la elección previa de un tipo. SHALL admitir en una misma selección principals de tipos distintos, por casillas o por nombres escritos o pegados, y SHALL construir la solicitud exactamente con los principals elegidos, sin sustituir ninguno.

#### Scenario: Lista con los tres tipos

- **WHEN** el usuario abre el selector de principals
- **THEN** la lista contiene usuarios, grupos y service principals, cada uno identificado con su tipo

#### Scenario: Selección mixta

- **WHEN** el usuario selecciona un usuario, un grupo y un service principal y previsualiza
- **THEN** la previsualización contiene ítems para los tres principals, cada uno con su tipo

#### Scenario: Principals pegados de tipos distintos

- **WHEN** el usuario pega el correo de un usuario, el nombre de un grupo y el Client Id de un service principal
- **THEN** las tres fichas se validan por separado y cada una queda con el tipo que le corresponde

#### Scenario: Principal elegido usado en la solicitud

- **WHEN** el usuario elige un principal que no es el primero de la lista y previsualiza
- **THEN** todos los ítems de la previsualización y de la ejecución nombran ese principal

#### Scenario: Nombre ambiguo entre tipos

- **WHEN** el usuario pega un nombre que corresponde a un grupo y a un service principal
- **THEN** la ficha queda como ambigua, muestra los candidatos con su tipo y exige elegir uno antes de previsualizar

#### Scenario: Workspace sin principals listables

- **WHEN** el workspace no devuelve ningún principal
- **THEN** la interfaz indica que no hay opciones y no permite previsualizar con un principal ficticio

### Requirement: Etiqueta de los service principals

La interfaz SHALL mostrar todo service principal con el formato `Client Id (Display Name)`, en la lista, en las fichas, en la previsualización y en el reporte. Cuando el service principal no tenga nombre para mostrar, SHALL presentar solo su Client Id. La búsqueda SHALL encontrar un service principal tanto por su Client Id como por su nombre para mostrar.

#### Scenario: Service principal con nombre para mostrar

- **WHEN** la interfaz presenta un service principal con Client Id `aaaaaa878a67d67ad7uahudha878a687a` y nombre `SP-Databricks-Jobs`
- **THEN** lo muestra como `aaaaaa878a67d67ad7uahudha878a687a (SP-Databricks-Jobs)`

#### Scenario: Service principal sin nombre para mostrar

- **WHEN** un service principal no tiene nombre para mostrar
- **THEN** la interfaz presenta únicamente su Client Id, sin paréntesis vacíos

#### Scenario: Búsqueda por nombre para mostrar

- **WHEN** el usuario escribe parte del nombre para mostrar de un service principal
- **THEN** la lista lo ofrece con su etiqueta completa

### Requirement: Tipo de objeto unificado Tablas / Vistas

La interfaz SHALL ofrecer un único tipo de objeto «Tablas / Vistas» que engloba tablas delta, streaming tables, vistas SQL y vistas materializadas, y SHALL NO ofrecer esas cuatro variantes como tipos separados. Bajo ese tipo SHALL listar y admitir objetos de las cuatro variantes en una misma selección, indicando la variante de cada objeto, y cada ítem SHALL procesarse con el tipo real de su objeto.

#### Scenario: Opciones de tipo de objeto

- **WHEN** el usuario abre la lista de tipos de objeto
- **THEN** encuentra «Tablas / Vistas» y no encuentra tabla delta, streaming table, vista SQL ni vista materializada como opciones separadas

#### Scenario: Listado con las cuatro variantes

- **WHEN** el usuario elige «Tablas / Vistas», un catálogo y un esquema que contiene tablas y vistas
- **THEN** la lista contiene los objetos de las cuatro variantes, cada uno con la indicación de su variante

#### Scenario: Selección que mezcla variantes

- **WHEN** el usuario selecciona tablas delta y vistas materializadas y previsualiza
- **THEN** la interfaz admite la selección y cada ítem se evalúa y se ejecuta según la variante real de su objeto

#### Scenario: Reporte con la variante real

- **WHEN** termina una ejecución sobre objetos de varias variantes
- **THEN** el reporte identifica cada objeto con su nombre completo y su variante
