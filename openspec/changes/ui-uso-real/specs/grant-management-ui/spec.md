# Spec Delta

## ADDED Requirements

### Requirement: Selección de contenedores en cascada

La interfaz SHALL ofrecer los contenedores de un objeto de Unity Catalog como listas desplegables de selección única encadenadas (catálogo, luego esquema), pobladas con las opciones descubiertas para el llamante, y SHALL ofrecer los objetos finales como lista de selección múltiple. La interfaz SHALL NO pedir el nombre de un catálogo ni de un esquema como texto libre.

#### Scenario: Selección de un esquema

- **WHEN** el usuario elige el tipo de objeto esquema
- **THEN** la interfaz muestra una lista desplegable de catálogos de selección única y, al elegir uno, lista sus esquemas como opciones de selección múltiple

#### Scenario: Selección de una tabla, vista, volumen o modelo

- **WHEN** el usuario elige un tipo de objeto contenido en un esquema
- **THEN** la interfaz muestra la lista de catálogos, al elegir uno la lista de sus esquemas, y al elegir un esquema los objetos de ese tipo como opciones de selección múltiple

#### Scenario: Cambio del contenedor padre

- **WHEN** el usuario cambia el catálogo después de haber elegido esquema u objetos
- **THEN** la interfaz descarta el esquema y los objetos elegidos, vuelve a poblar las listas dependientes e invalida la previsualización anterior

#### Scenario: Contenedor sin opciones

- **WHEN** el contenedor elegido no tiene objetos del tipo solicitado
- **THEN** la interfaz indica que no hay opciones para ese contenedor, sin ofrecer una entrada ficticia seleccionable

#### Scenario: Tipo de objeto sin contenedor

- **WHEN** el usuario elige un tipo de objeto que no pertenece a un catálogo o esquema
- **THEN** la interfaz no muestra listas de contenedores y lista directamente los objetos de ese tipo

### Requirement: Privilegios coherentes mientras se listan las opciones

Al elegir un tipo de objeto, la interfaz SHALL ofrecer los privilegios de ese tipo sin esperar a que terminen los listados de contenedores y objetos, SHALL NO ofrecer los de otro tipo mientras tanto y SHALL indicar que está listando.

#### Scenario: Privilegios del tipo elegido durante el listado

- **WHEN** el usuario cambia el tipo de objeto y los listados aún no han terminado
- **THEN** los privilegios ofrecidos son los del tipo recién elegido y la interfaz indica que está listando las opciones

### Requirement: Aviso de un objeto previsualizado que deja de estar disponible

Cuando un objeto previsualizado, o su contenedor, deje de figurar entre las opciones descubiertas, la interfaz SHALL invalidar la previsualización sin ejecutar nada y SHALL avisar nombrando el objeto. SHALL NO mostrar ese aviso cuando el usuario cambia la selección ni cuando falla el listado.

#### Scenario: Objeto eliminado antes de confirmar

- **WHEN** un objeto previsualizado deja de existir y el usuario pulsa confirmar
- **THEN** no se ejecuta nada, la previsualización queda invalidada y la interfaz avisa nombrando el objeto

#### Scenario: Contenedor eliminado antes de confirmar

- **WHEN** el catálogo o el esquema de un objeto previsualizado deja de existir
- **THEN** la interfaz avisa nombrando el objeto y exige una nueva previsualización

#### Scenario: Cambio de selección hecho por el usuario

- **WHEN** el usuario quita un objeto o cambia de contenedor y el objeto sigue existiendo
- **THEN** la previsualización se invalida sin el aviso de objeto no disponible

### Requirement: Filtro del principal por tipo y uso del principal elegido

La interfaz SHALL listar como principals seleccionables únicamente los del tipo de principal elegido y SHALL construir la solicitud exactamente con los principals que el usuario seleccionó. La interfaz SHALL NO sustituir la selección del usuario por otro principal del mismo tipo.

#### Scenario: Lista filtrada por tipo

- **WHEN** el usuario elige el tipo de principal grupo
- **THEN** la lista de principals contiene solo grupos y ningún usuario ni service principal

#### Scenario: Principal elegido usado en la solicitud

- **WHEN** el usuario elige un principal que no es el primero de la lista y previsualiza
- **THEN** todos los ítems de la previsualización y de la ejecución nombran ese principal

#### Scenario: Cambio del tipo de principal

- **WHEN** el usuario cambia el tipo de principal después de elegir principals
- **THEN** la interfaz descarta los principals elegidos del tipo anterior e invalida la previsualización anterior

#### Scenario: Varios principals sobre un objeto

- **WHEN** el usuario elige varios principals del mismo tipo y un único objeto
- **THEN** la interfaz admite la solicitud N a 1 y genera ítems para cada principal elegido

#### Scenario: Tipo de principal sin opciones

- **WHEN** el workspace no tiene principals del tipo elegido
- **THEN** la interfaz indica que no hay opciones y no permite previsualizar con un principal ficticio

### Requirement: Motivo comprensible en los ítems no otorgados

Todo ítem que la interfaz reporte con un estado distinto de `otorgado` SHALL mostrar un motivo en español que identifique el objeto, la operación intentada y la causa, y SHALL distinguir un rechazo por autoridad de un fallo técnico. La interfaz SHALL NO presentar como único detalle el nombre de una excepción ni un código de transporte.

#### Scenario: Otorgamiento rechazado sobre un SQL warehouse

- **WHEN** el otorgamiento de `CAN_USE` sobre un SQL warehouse no se aplica
- **THEN** el reporte muestra el ítem con su estado y un motivo legible que identifica el warehouse y la causa

#### Scenario: Selección incompleta al previsualizar

- **WHEN** el usuario intenta previsualizar con una selección incompleta o inválida
- **THEN** la interfaz explica en español qué falta o qué es inválido, sin mostrar el nombre de una excepción

## MODIFIED Requirements

### Requirement: Descubrimiento de principals y objetos

La interfaz SHALL ofrecer opciones de usuarios, grupos, service principals y objetos soportados obtenidas del workspace: con la credencial OBO del llamante para Unity Catalog, SQL warehouses y Databricks Apps, y con la identidad de la App (modo broker) para los listados SCIM y de cómputo, cuyos scopes OBO no existen. El descubrimiento SHALL cubrir todos los tipos de objeto que la interfaz permite elegir, incluidos volúmenes, external locations y todos los serverless compute objects del workspace. Un fallo de descubrimiento SHALL presentarse de forma controlada, sin elevar privilegios ni convertirlo en una lista aparentemente vacía.

#### Scenario: Opciones descubiertas para el tipo elegido

- **WHEN** el usuario selecciona un tipo de principal u objeto y el workspace permite listarlo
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

### Requirement: Disponibilidad según privilegios efectivos

Para las entradas descubiertas del plano de control, la interfaz SHALL evaluar la autoridad de administración del llamante y marcar como no disponibles, con su motivo, las combinaciones que no pueda otorgar. Una opción inhabilitada SHALL NO poder enviarse a ejecución desde la interfaz. Para las entradas del plano de datos, la interfaz SHALL mostrar una indicación orientativa de la autoridad y SHALL NO inhabilitar ninguna combinación por una regla propia: la decisión corresponde a Unity Catalog al ejecutar con la credencial del llamante.

#### Scenario: Objeto sin autorización para el privilegio elegido

- **WHEN** un objeto descubierto del plano de control no tiene la autoridad de administración del llamante requerida para una selección del usuario
- **THEN** esa combinación aparece no disponible con el mensaje de privilegios insuficientes y no puede confirmarse para ejecución

#### Scenario: Selección con disponibilidad mixta

- **WHEN** en una selección 1 a N algunos objetos son autorizados y otros no para los privilegios elegidos
- **THEN** la interfaz distingue visualmente ambos grupos y conserva sus motivos para la previsualización

#### Scenario: Administrador del workspace sobre un objeto del plano de control

- **WHEN** un administrador del workspace selecciona un SQL warehouse, un serverless compute object, una Databricks App o el uso de tokens
- **THEN** las combinaciones aparecen disponibles, sin un bloqueo por falta de `CAN_MANAGE`

#### Scenario: Objeto del plano de datos sin otorgamiento visible

- **WHEN** el llamante es propietario de una tabla o administrador del metastore y la consulta de otorgamientos no lo muestra con el privilegio elegido
- **THEN** la combinación aparece disponible con la indicación «no determinada; decide Unity Catalog» y puede enviarse a ejecución

### Requirement: Previsualización del split ejecutable y bloqueado

Antes de habilitar la ejecución, la interfaz SHALL mostrar todos los ítems planificados clasificados como ejecutables o bloqueados, con principal, privilegio, objeto, estado y motivo. La previsualización SHALL ser de solo lectura y SHALL NO otorgar, revocar ni modificar permisos. Para los ítems del plano de datos la previsualización SHALL ser orientativa: los muestra como ejecutables con la indicación de autoridad y deja la decisión a Unity Catalog; el bloqueo por la matriz de compatibilidad se conserva.

#### Scenario: Previsualización con resultado mixto

- **WHEN** una solicitud contiene ítems ejecutables e ítems bloqueados por matriz o privilegios insuficientes
- **THEN** la previsualización incluye ambos grupos con su motivo y no modifica ningún grant

#### Scenario: Todos los ítems bloqueados

- **WHEN** ningún ítem supera la clasificación previa
- **THEN** la interfaz muestra todos los bloqueos y no habilita la ejecución

#### Scenario: Ítem del plano de datos con autoridad no determinada

- **WHEN** un ítem del plano de datos es válido según la matriz y los otorgamientos consultados no confirman la autoridad del llamante
- **THEN** la previsualización lo muestra como ejecutable con la indicación «no determinada; decide Unity Catalog» y la ejecución queda habilitada

#### Scenario: Ítem del plano de datos incompatible con la matriz

- **WHEN** un ítem del plano de datos combina un privilegio no válido para su tipo de objeto
- **THEN** la previsualización lo muestra bloqueado por la matriz, con independencia de la indicación de autoridad

### Requirement: Interfaz y mensajes en español

Todos los controles, estados, instrucciones y mensajes visibles de la interfaz SHALL presentarse en español y usar el vocabulario del dominio. Los mensajes de privilegios insuficientes SHALL identificar objeto, plano, privilegio requerido y privilegio faltante, y SHALL nombrar la autoridad que realmente se evaluó: el nivel de administración y la pertenencia al grupo de administradores en el plano de control, o el motivo reportado por Unity Catalog en el plano de datos.

#### Scenario: Flujo completo comprensible en español

- **WHEN** un usuario recorre selección, previsualización, confirmación y reporte
- **THEN** encuentra instrucciones y estados en español sin necesidad de interpretar errores técnicos del transporte

#### Scenario: Mensaje de privilegios insuficientes

- **WHEN** la interfaz presenta un ítem bloqueado por falta de privilegios
- **THEN** el mensaje identifica el objeto, su plano, el privilegio requerido y el privilegio faltante

#### Scenario: Mensaje de bloqueo en el plano de control

- **WHEN** la interfaz presenta un ítem del plano de control bloqueado por falta de autoridad
- **THEN** el mensaje indica que el llamante no tiene nivel de administración sobre el objeto, ni directo ni heredado, y que no es administrador del workspace

#### Scenario: Mensaje de rechazo en el plano de datos

- **WHEN** la interfaz presenta un ítem del plano de datos rechazado por Unity Catalog
- **THEN** el mensaje presenta el motivo reportado por Unity Catalog y no afirma que al llamante le falte `MANAGE`

### Requirement: Confirmación explícita y revalidación al ejecutar

La interfaz SHALL exigir una confirmación posterior a una previsualización vigente antes de ejecutar. Al confirmar, SHALL repetir la clasificación de autorización; un cambio en el formulario o una previsualización ya consumida SHALL invalidar la confirmación anterior.

#### Scenario: Ejecución confirmada por el usuario

- **WHEN** el usuario confirma una previsualización vigente con al menos un ítem ejecutable
- **THEN** la interfaz procesa la solicitud una sola vez y presenta el reporte resultante

#### Scenario: Formulario modificado tras previsualizar

- **WHEN** el usuario cambia principals, privilegios u objetos después de previsualizar
- **THEN** la previsualización anterior queda invalidada y la ejecución exige una nueva revisión

#### Scenario: Privilegios modificados entre revisión y ejecución

- **WHEN** la autorización del llamante cambia después de la previsualización
- **THEN** la ejecución vuelve a clasificar los ítems y el reporte refleja la autorización vigente al confirmar

#### Scenario: Confirmación en una interacción posterior

- **WHEN** el usuario previsualiza y, en una interacción posterior de la pantalla, confirma sin haber cambiado la selección
- **THEN** la interfaz conserva la previsualización vigente y ejecuta la solicitud una sola vez, sin conservar credenciales entre interacciones
