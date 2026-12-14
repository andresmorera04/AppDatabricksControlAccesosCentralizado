# Spec Delta

## Purpose

Permite consultar las políticas ABAC de Unity Catalog (filtros de fila y máscaras de columna) definidas y efectivas sobre un catálogo, un esquema o una tabla, y lo necesario para armar una política: governed tags, sus valores asignados y las funciones disponibles.

## ADDED Requirements

### Requirement: Políticas definidas sobre un objeto

El sistema SHALL listar las políticas ABAC definidas sobre un catálogo, un esquema o una tabla (tabla delta, streaming table o vista materializada), con su nombre, su tipo (filtro de fila o máscara de columna), el objeto sobre el que está definida y su comentario. La consulta SHALL ser de solo lectura.

#### Scenario: Tabla con un filtro y una máscara

- **WHEN** se consultan las políticas de una tabla que tiene definidos un filtro de fila y una máscara de columna
- **THEN** el resultado contiene las dos políticas, cada una con su nombre, su tipo, la tabla y su comentario

#### Scenario: Objeto sin políticas

- **WHEN** se consultan las políticas de un esquema que no tiene ninguna
- **THEN** el resultado es una lista vacía, distinguible de una consulta fallida

#### Scenario: Streaming table y vista materializada

- **WHEN** se consultan las políticas de una streaming table o de una vista materializada
- **THEN** el resultado contiene sus políticas igual que para una tabla delta

#### Scenario: Tipo de objeto no admitido

- **WHEN** se consultan las políticas de una vista SQL o de un volumen
- **THEN** el sistema rechaza la consulta indicando los tipos de objeto admitidos, sin consultar el workspace

### Requirement: Políticas efectivas y su procedencia

Para una tabla o un esquema, el sistema SHALL devolver además las políticas que les aplican por herencia de su esquema o de su catálogo, indicando en cada política si es propia o heredada y, si es heredada, de qué objeto proviene.

#### Scenario: Tabla con política propia y heredada del esquema

- **WHEN** se consultan las políticas de una tabla con un filtro propio y otro definido en su esquema
- **THEN** el resultado contiene los dos filtros, el primero como propio y el segundo como heredado del esquema, con el nombre de ese esquema

#### Scenario: Esquema con política heredada del catálogo

- **WHEN** se consultan las políticas de un esquema cuyo catálogo tiene una máscara definida
- **THEN** el resultado contiene esa máscara como heredada del catálogo

#### Scenario: Catálogo

- **WHEN** se consultan las políticas de un catálogo
- **THEN** todas las políticas del resultado constan como propias

### Requirement: Detalle completo de una política

El sistema SHALL devolver el detalle completo de una política: principals a los que aplica, principals exceptuados, condición sobre las etiquetas del objeto, condiciones sobre las columnas, función usada, columnas que recibe la función, columna enmascarada cuando es una máscara, y comentario. El detalle SHALL bastar para reconstruir la definición de la política.

#### Scenario: Detalle de un filtro de fila

- **WHEN** se pide el detalle de un filtro con dos principals, uno exceptuado, una condición de objeto y una condición de columnas
- **THEN** el detalle contiene esos principals, el exceptuado, las dos condiciones, el nombre completo de la función y las columnas que recibe

#### Scenario: Detalle de una máscara de columna

- **WHEN** se pide el detalle de una máscara de columna
- **THEN** el detalle contiene la función y la columna sobre la que se aplica

#### Scenario: Política sin partes opcionales

- **WHEN** se pide el detalle de una política sin exceptuados ni condiciones
- **THEN** el detalle indica esas partes como vacías, no como desconocidas

#### Scenario: Política que ya no existe

- **WHEN** se pide el detalle de una política eliminada después de listarla
- **THEN** el sistema responde que la política ya no existe

### Requirement: Detalle no disponible distinguido del vacío

Cuando el detalle de una política no puede leerse o interpretarse, el sistema SHALL informarlo como «detalle no disponible» con su motivo, y SHALL NO devolver la política con la función o las condiciones vacías. Una propiedad que el sistema no reconoce SHALL conservarse en el detalle sin impedir la lectura de las demás.

#### Scenario: Fallo al leer el detalle

- **WHEN** la lectura del detalle de una política falla por un error del workspace
- **THEN** el resultado indica «detalle no disponible» con su motivo y la política sigue apareciendo en la lista

#### Scenario: Propiedad desconocida

- **WHEN** el detalle incluye una propiedad que el sistema no conoce
- **THEN** el detalle la conserva con su nombre y su valor, y las demás propiedades se interpretan con normalidad

### Requirement: Detalle a petición y acotado

El sistema SHALL leer el detalle de las políticas a petición, para las políticas indicadas, y SHALL rechazar una solicitud que pida más detalles que el máximo configurado por operación, indicando el máximo. Listar las políticas de un objeto SHALL NO leer el detalle de todas ellas.

#### Scenario: Detalle de una política elegida

- **WHEN** se pide el detalle de una política de una lista de veinte
- **THEN** el sistema lee únicamente el detalle de esa política

#### Scenario: Solicitud por encima del máximo

- **WHEN** se piden más detalles que el máximo configurado por operación
- **THEN** el sistema rechaza la solicitud indicando el máximo y la cantidad recibida

### Requirement: Consulta con la credencial y la visibilidad del usuario

Toda consulta de políticas, etiquetas y funciones SHALL ejecutarse con la credencial del usuario llamante. El service principal de la aplicación SHALL NO intervenir, ni como respaldo. Lo que el usuario no puede ver SHALL NO revelarse.

#### Scenario: Usuario sin permiso para ver las políticas de un objeto

- **WHEN** un usuario consulta las políticas de una tabla sobre la que Unity Catalog no le permite verlas
- **THEN** el resultado indica que no tiene permiso para verlas, y la aplicación no repite la consulta con otra identidad

#### Scenario: Petición sin credencial del usuario

- **WHEN** llega una consulta sin la credencial on-behalf-of del usuario
- **THEN** el sistema la rechaza sin consultar el workspace

### Requirement: Fallos de consulta controlados y registrados

Un fallo al consultar políticas, etiquetas o funciones SHALL capturarse, registrarse en la bitácora de errores con el usuario llamante y devolverse como «no pudo consultarse» con un motivo en español. SHALL NO presentarse como una lista vacía ni exponer secretos.

#### Scenario: Fallo del workspace al listar

- **WHEN** la consulta de las políticas de un objeto falla por un error del workspace
- **THEN** el resultado indica «no pudo consultarse» con su motivo, la bitácora de errores registra el fallo con el usuario llamante y no se devuelve una lista vacía

#### Scenario: Fallo parcial

- **WHEN** se leen las políticas propias de un esquema y falla la lectura de las heredadas de su catálogo
- **THEN** el resultado contiene las propias e indica que las heredadas no pudieron consultarse

### Requirement: Governed tags con fuente principal y de respaldo

El sistema SHALL devolver las governed tags disponibles para el usuario. La fuente principal SHALL ser el registro de governed tags de la cuenta, excluyendo las eliminadas. Cuando esa fuente no existe o no puede leerse, el sistema SHALL usar como respaldo las etiquetas asignadas a columnas y tablas, SHALL indicar en el resultado que la lista proviene del respaldo y SHALL NO tratarlo como error.

#### Scenario: Fuente principal disponible

- **WHEN** el registro de governed tags existe y el usuario puede leerlo
- **THEN** el resultado contiene las claves de las governed tags vigentes y ninguna eliminada

#### Scenario: Fuente principal inexistente

- **WHEN** el registro de governed tags no existe en el workspace
- **THEN** el resultado contiene las claves de las etiquetas asignadas a columnas y tablas, indica que proviene del respaldo y no se registra un error

#### Scenario: Fallan las dos fuentes

- **WHEN** ni la fuente principal ni la de respaldo pueden leerse
- **THEN** el resultado indica «no pudo consultarse» y el fallo se registra en la bitácora de errores

### Requirement: Valores asignados de una etiqueta

Para una etiqueta y un objeto, el sistema SHALL devolver los valores distintos de esa etiqueta ya asignados en las tablas y columnas del objeto y de lo que contiene, e indicar cuántas columnas tienen cada valor.

#### Scenario: Etiqueta asignada con dos valores

- **WHEN** se piden los valores de una etiqueta en un esquema donde tres columnas tienen el valor `confidencial` y una el valor `publico`
- **THEN** el resultado contiene `confidencial` con tres columnas y `publico` con una

#### Scenario: Etiqueta sin asignaciones

- **WHEN** se piden los valores de una etiqueta que no está asignada en ese objeto
- **THEN** el resultado es una lista vacía

### Requirement: Funciones disponibles para una política

El sistema SHALL devolver las funciones que el usuario puede usar en una política, con su nombre completo, sus parámetros con tipo y su tipo de retorno, distinguiendo las válidas para un filtro de fila, que devuelven un valor booleano, de las válidas para una máscara de columna.

#### Scenario: Función de filtro

- **WHEN** se piden las funciones de un esquema que contiene una función que devuelve un booleano
- **THEN** la función aparece como válida para filtro de fila, con sus parámetros y sus tipos

#### Scenario: Función de máscara

- **WHEN** se piden las funciones de un esquema que contiene una función que devuelve un texto
- **THEN** la función aparece como válida para máscara de columna y no para filtro de fila

#### Scenario: Función que el usuario no puede ver

- **WHEN** en el esquema existe una función que el usuario no puede ver
- **THEN** la función no aparece en el resultado

### Requirement: Pruebas integrales de la consulta sobre andresFree

La consulta de políticas, etiquetas y funciones SHALL verificarse con pruebas integrales en `andresFree` sobre objetos, funciones, etiquetas y políticas que la propia prueba crea y destruye. Los objetos preexistentes del workspace SHALL usarse solo en lectura.

#### Scenario: Ciclo de consulta sobre objetos de prueba

- **WHEN** la prueba crea una tabla con una política propia y otra heredada del esquema y consulta sus políticas con la aplicación
- **THEN** obtiene ambas con su procedencia y su detalle completo, y al terminar no queda ningún objeto ni política de prueba
