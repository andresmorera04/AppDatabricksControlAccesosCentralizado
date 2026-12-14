# Spec Delta

## ADDED Requirements

### Requirement: Acciones de gestión en el módulo

La pantalla de Políticas ABAC SHALL ofrecer crear una política sobre el objeto consultado y, para cada política propia del objeto, modificarla y eliminarla. Las políticas heredadas SHALL gestionarse desde el objeto donde están definidas: la pantalla SHALL ofrecer ir a ese objeto y SHALL NO ofrecer modificarlas ni eliminarlas desde el objeto que las hereda.

#### Scenario: Objeto consultado

- **WHEN** el usuario consulta una tabla
- **THEN** la pantalla ofrece «Crear política» y, en cada política propia, «Modificar» y «Eliminar»

#### Scenario: Política heredada

- **WHEN** el usuario elige una política heredada del esquema
- **THEN** la pantalla ofrece ir al esquema y no ofrece modificarla ni eliminarla desde la tabla

### Requirement: Formulario de creación

El formulario de creación SHALL pedir el nombre, el tipo de política, la función (elegida entre las disponibles para ese tipo), los principals a los que aplica y los exceptuados, la condición sobre las etiquetas del objeto, las condiciones sobre las columnas, la asociación de cada parámetro de la función y un comentario. SHALL validar los datos obligatorios antes de previsualizar e indicar cuál falta.

#### Scenario: Funciones según el tipo

- **WHEN** el usuario elige «filtro de fila»
- **THEN** la lista de funciones contiene solo las válidas para filtro, cada una con sus parámetros

#### Scenario: Parámetros de la función

- **WHEN** el usuario elige una función con dos parámetros
- **THEN** el formulario pide asociar cada uno a una condición de columnas

#### Scenario: Dato obligatorio ausente

- **WHEN** el usuario pide previsualizar sin haber indicado ningún principal
- **THEN** el formulario señala el dato que falta y no previsualiza

#### Scenario: Cambio de tipo de política

- **WHEN** el usuario cambia el tipo después de elegir una función
- **THEN** el formulario descarta la función y la asociación de parámetros, y lo indica

### Requirement: Selección de principals de una política

El formulario SHALL permitir elegir usuarios, service principals y grupos como principals incluidos y exceptuados, con el mismo selector de principals de la aplicación. Cuando pueda distinguirlos, SHALL ofrecer solo grupos de cuenta; en todo caso SHALL explicar que una política no admite grupos locales del workspace.

#### Scenario: Principals de tipos mixtos

- **WHEN** el usuario elige un grupo de cuenta y un usuario como principals
- **THEN** el formulario los acepta y los muestra con su tipo

#### Scenario: Mismo principal incluido y exceptuado

- **WHEN** el usuario pone el mismo principal como incluido y como exceptuado
- **THEN** el formulario lo señala y no previsualiza

### Requirement: Valor de la etiqueta con lista y edición libre

En cada condición, la clave de la etiqueta SHALL elegirse entre las governed tags disponibles, y su valor SHALL indicarse en un único control que ofrezca en una lista desplegable los valores ya asignados y permita además escribir un valor libre. El control SHALL indicar cuántas columnas tienen cada valor de la lista.

#### Scenario: Valor elegido de la lista

- **WHEN** el usuario abre el control de valor de una etiqueta con valores asignados
- **THEN** ve esos valores con su número de columnas y puede elegir uno

#### Scenario: Valor escrito a mano

- **WHEN** el usuario escribe un valor que no está en la lista
- **THEN** el control lo acepta y la condición usa ese valor

#### Scenario: Etiqueta sin valores asignados

- **WHEN** la etiqueta elegida no tiene valores asignados en el objeto
- **THEN** el control indica que no hay valores asignados y permite escribir uno

#### Scenario: Condición solo por clave

- **WHEN** el usuario deja el valor vacío
- **THEN** la condición se cumple con cualquier valor de esa etiqueta

### Requirement: Formulario de modificación

El formulario de modificación SHALL abrirse con la definición vigente de la política, SHALL mostrar el nombre, el objeto y el tipo sin permitir cambiarlos, y SHALL permitir cambiar el resto. Si la definición vigente no puede leerse, SHALL indicarlo y SHALL NO abrir el formulario con campos vacíos.

#### Scenario: Apertura con la definición vigente

- **WHEN** el usuario elige «Modificar» en una política
- **THEN** el formulario muestra su función, sus principals, sus condiciones y su comentario actuales, con el nombre, el objeto y el tipo bloqueados

#### Scenario: Definición no disponible

- **WHEN** el detalle de la política no puede leerse
- **THEN** la pantalla indica que no puede modificarse en este momento y ofrece reintentar

### Requirement: Previsualización del cambio

Antes de confirmar, la pantalla SHALL mostrar la sentencia que se ejecutará, las diferencias respecto de la definición vigente cuando es una modificación, los bloqueos y los avisos. Con un bloqueo, SHALL explicar su motivo y SHALL NO habilitar la confirmación. Con avisos, SHALL habilitarla. Un cambio en el formulario SHALL invalidar la previsualización.

#### Scenario: Previsualización sin incidencias

- **WHEN** el usuario previsualiza una política sin bloqueos ni avisos
- **THEN** la pantalla muestra la sentencia y habilita la confirmación

#### Scenario: Bloqueo por columnas ambiguas

- **WHEN** la previsualización detecta una tabla con dos columnas que cumplen la condición
- **THEN** la pantalla nombra la tabla y las columnas, explica que la tabla quedaría sin lectura y no habilita la confirmación

#### Scenario: Aviso de conflicto

- **WHEN** la previsualización detecta otro filtro que aplica a la misma tabla
- **THEN** la pantalla muestra el aviso con la política existente y habilita la confirmación

#### Scenario: Formulario modificado tras previsualizar

- **WHEN** el usuario cambia un dato después de previsualizar
- **THEN** la previsualización queda invalidada y hay que previsualizar de nuevo

### Requirement: Confirmación de la eliminación

Eliminar SHALL pedir una confirmación explícita que nombre la política y su objeto y advierta de que quienes estaban filtrados o enmascarados dejarán de estarlo. El foco inicial SHALL estar en la opción que no elimina.

#### Scenario: Diálogo de eliminación

- **WHEN** el usuario elige «Eliminar» en una política
- **THEN** aparece un diálogo con el nombre de la política, su objeto y la advertencia, con el foco en «No»

#### Scenario: Respuesta No

- **WHEN** el usuario elige «No» o cierra el diálogo
- **THEN** la política se conserva

### Requirement: Resultado del cambio y oferta de reversión

Tras ejecutar, la pantalla SHALL mostrar el resultado en español (creada, modificada, eliminada, ya existía, ya no existe o fallida, con su motivo) y el estado de la verificación de lectura, y SHALL actualizar la lista de políticas. Si una tabla quedó sin lectura, SHALL mostrarlo de forma destacada con la acción «Revertir».

#### Scenario: Creación verificada

- **WHEN** la política se crea y la lectura se verifica
- **THEN** la pantalla lo confirma y la política aparece en la lista

#### Scenario: Tabla sin lectura

- **WHEN** tras crear la política una tabla deja de poder leerse
- **THEN** la pantalla lo destaca, nombra la tabla y ofrece «Revertir»

#### Scenario: Lectura no verificada

- **WHEN** la lectura no pudo comprobarse
- **THEN** la pantalla indica «no verificada» con su motivo, sin presentarla como correcta

#### Scenario: Error de Databricks

- **WHEN** Databricks rechaza el cambio
- **THEN** la pantalla muestra la explicación en español y conserva los datos del formulario para corregirlos

### Requirement: Formularios en español, accesibles y sin pérdida de trabajo

Los formularios y diálogos de gestión SHALL presentarse en español, con el estilo de la aplicación, poder usarse solo con el teclado, asociar cada error a su campo y advertir antes de salir de un formulario con cambios sin aplicar.

#### Scenario: Salida con cambios sin aplicar

- **WHEN** el usuario intenta salir del formulario con datos sin aplicar
- **THEN** la pantalla le advierte antes de descartarlos

#### Scenario: Error asociado a su campo

- **WHEN** la validación señala un dato
- **THEN** el mensaje aparece junto al campo y las tecnologías de asistencia lo anuncian

## REMOVED Requirements

### Requirement: Pantalla de solo lectura

**Reason**: El módulo deja de ser de solo lectura: este change añade crear, modificar y eliminar políticas. El requisito lo introdujo `abac-politicas-consulta` como límite de aquel change.

**Migration**: Las acciones disponibles las define el requisito «Acciones de gestión en el módulo». La consulta sigue sin modificar nada: toda escritura pasa por la previsualización y la confirmación.
