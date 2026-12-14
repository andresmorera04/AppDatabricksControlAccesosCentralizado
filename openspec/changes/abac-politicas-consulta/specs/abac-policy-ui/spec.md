# Spec Delta

## Purpose

Define la pantalla del módulo Políticas ABAC, con la que el usuario elige un catálogo, un esquema o una tabla y revisa sus políticas de filtro de fila y de máscara de columna.

## ADDED Requirements

### Requirement: Selección del objeto a consultar

La pantalla SHALL permitir elegir un catálogo, un esquema o una tabla (tabla delta, streaming table o vista materializada), eligiendo de las listas en cascada o escribiendo su nombre completo. SHALL NO ofrecer vistas SQL ni otros tipos de objeto. Al elegir un objeto, SHALL consultar sus políticas sin más pasos.

#### Scenario: Selección en cascada

- **WHEN** el usuario elige un catálogo, luego un esquema y luego una tabla
- **THEN** la pantalla consulta y muestra las políticas de esa tabla

#### Scenario: Consulta a nivel de esquema

- **WHEN** el usuario elige un catálogo y un esquema, sin elegir tabla
- **THEN** la pantalla muestra las políticas del esquema

#### Scenario: Nombre escrito que no existe

- **WHEN** el usuario escribe el nombre de una tabla que no existe o que no puede ver
- **THEN** la pantalla indica que el objeto no existe y no consulta políticas

### Requirement: Lista de políticas del objeto

La pantalla SHALL mostrar las políticas del objeto en una tabla con el nombre, el tipo en español (filtro de fila o máscara de columna), el objeto sobre el que está definida, si es propia o heredada y el comentario. Las propias SHALL distinguirse a simple vista de las heredadas. La lista SHALL poder ordenarse y filtrarse por texto.

#### Scenario: Tabla con políticas propias y heredadas

- **WHEN** el objeto tiene una política propia y dos heredadas
- **THEN** la lista muestra las tres, la propia identificada como «Propia» y las otras como «Heredada de» seguido del esquema o catálogo

#### Scenario: Dos filtros sobre la misma tabla

- **WHEN** a una tabla le aplican un filtro propio y otro heredado
- **THEN** la lista muestra los dos, sin ocultar ninguno

#### Scenario: Filtro por texto

- **WHEN** el usuario escribe parte del nombre de una política
- **THEN** la lista muestra solo las políticas que coinciden e indica cuántas de cuántas

### Requirement: Detalle de una política

Al elegir una política, la pantalla SHALL mostrar su detalle: a quién aplica, quién está exceptuado, las condiciones, la función con sus columnas, la columna enmascarada cuando corresponde y el comentario. El detalle SHALL pedirse en ese momento.

#### Scenario: Apertura del detalle

- **WHEN** el usuario elige una política de la lista
- **THEN** la pantalla muestra un indicador de carga y después el detalle completo de esa política

#### Scenario: Detalle no disponible

- **WHEN** el detalle de la política no puede leerse
- **THEN** la pantalla muestra «detalle no disponible» con su motivo y la opción de reintentar, sin mostrar campos vacíos como si fueran el detalle

### Requirement: Estados de carga, vacío y fallo

La pantalla SHALL distinguir cuatro estados: consultando, sin políticas, no pudo consultarse y sin permiso. «Sin políticas» SHALL mostrarse solo cuando la consulta terminó bien y no devolvió ninguna. Ante un fallo SHALL ofrecer reintentar.

#### Scenario: Objeto sin políticas

- **WHEN** la consulta termina bien y el objeto no tiene políticas
- **THEN** la pantalla indica que el objeto no tiene políticas ABAC

#### Scenario: Consulta fallida

- **WHEN** la consulta falla
- **THEN** la pantalla indica que las políticas no pudieron consultarse, con el motivo y la acción de reintentar, y nunca muestra «sin políticas»

#### Scenario: Sin permiso para verlas

- **WHEN** Unity Catalog no permite al usuario ver las políticas del objeto
- **THEN** la pantalla lo explica en español

#### Scenario: Heredadas no consultables

- **WHEN** las políticas propias se obtienen y las heredadas fallan
- **THEN** la pantalla muestra las propias y avisa de que las heredadas no pudieron consultarse

### Requirement: Pantalla de solo lectura

En este módulo, la pantalla SHALL NO ofrecer ninguna acción que cree, modifique o elimine políticas, funciones o etiquetas.

#### Scenario: Acciones disponibles

- **WHEN** el usuario revisa las políticas de un objeto
- **THEN** las únicas acciones disponibles son elegir otro objeto, ordenar, filtrar, abrir un detalle y reintentar

### Requirement: Pantalla en español, accesible y adaptable

La pantalla SHALL presentar todos sus textos en español, seguir el estilo y la marca visual de la aplicación, poder usarse solo con el teclado, exponer sus estados a las tecnologías de asistencia y adaptarse a pantallas estrechas sin ocultar el nombre ni el tipo de la política.

#### Scenario: Uso con teclado

- **WHEN** el usuario recorre la pantalla con el teclado
- **THEN** puede elegir el objeto, recorrer la lista y abrir y cerrar el detalle de una política

#### Scenario: Pantalla estrecha

- **WHEN** la pantalla se abre en un ancho de teléfono
- **THEN** cada política muestra al menos su nombre, su tipo y su procedencia
