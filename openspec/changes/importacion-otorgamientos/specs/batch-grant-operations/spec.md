# Spec Delta

## MODIFIED Requirements

### Requirement: Lote N a M sobre un único tipo de objeto

El sistema SHALL aceptar un lote de producto cruzado con varios principals y varios objetos únicamente cuando todos los objetos pertenezcan a un mismo tipo de objeto, considerando un mismo tipo a las variantes tabla delta, streaming table, vista SQL y vista materializada. Un lote N a M con objetos de tipos distintos SHALL rechazarse antes de generar ítems, con un mensaje que identifique los tipos encontrados. Los lotes 1 a N y N a 1 SHALL conservar su comportamiento.

#### Scenario: Lote N a M de tablas y vistas

- **WHEN** llega un lote con cinco principals, un privilegio, cinco tablas delta y dos vistas materializadas
- **THEN** el sistema lo acepta y genera treinta y cinco ítems

#### Scenario: Lote N a M de un tipo del plano de control

- **WHEN** llega un lote con cuatro principals, un privilegio y dos SQL warehouses
- **THEN** el sistema lo acepta y genera ocho ítems

#### Scenario: Lote N a M con tipos distintos

- **WHEN** llega un lote con tres principals, dos tablas delta y dos cómputos clásicos
- **THEN** el sistema lo rechaza con un mensaje que nombra los tipos mezclados, sin generar ítems ni ejecutar fase alguna

#### Scenario: Lote 1 a N con tipos distintos

- **WHEN** llega un lote 1 a N con un catálogo y una tabla delta
- **THEN** el sistema lo acepta como hasta ahora y clasifica cada ítem según su propio tipo

#### Scenario: Lote por lista de ítems con tipos distintos

- **WHEN** llega un lote definido por una lista de ítems con dos principals y objetos de tres tipos distintos
- **THEN** el sistema lo acepta y clasifica cada ítem según su propio tipo

## ADDED Requirements

### Requirement: Lote definido por una lista de ítems

El sistema SHALL aceptar un lote definido por una lista explícita de ítems (principal, objeto, privilegio), en la que cada ítem puede tener un principal, un tipo de objeto y un plano distintos. SHALL procesarlos en el orden de la lista, con las mismas fases, guardrails e idempotencia que un lote de producto cruzado, y SHALL unir los ítems repetidos en uno.

#### Scenario: Lista de ítems de planos distintos

- **WHEN** llega una lista con un ítem sobre una tabla delta y otro sobre un SQL warehouse
- **THEN** el sistema ejecuta el primero por el canal del plano de datos y el segundo por el del plano de control, y reporta ambos en el orden de la lista

#### Scenario: Ítems repetidos en la lista

- **WHEN** la lista contiene dos veces la misma terna
- **THEN** el sistema genera un único ítem

#### Scenario: Lista vacía

- **WHEN** llega un lote por lista de ítems sin ningún ítem
- **THEN** el sistema lo rechaza con un error explícito, sin ejecutar fase alguna

#### Scenario: Lista por encima del límite

- **WHEN** la lista tiene más ítems distintos que el límite configurado
- **THEN** el sistema la rechaza indicando el límite y la cantidad, sin generar ítems ni ejecutar fase alguna

### Requirement: Lote dividido en tramos

El sistema SHALL dividir todo lote en tramos consecutivos del tamaño configurado, respetando el orden de los ítems, y SHALL clasificar y ejecutar cada tramo por separado. Un lote con tantos ítems como el tamaño de tramo, o menos, SHALL formar un único tramo.

#### Scenario: Lote de 120 ítems con tramos de 50

- **WHEN** se abre un lote de 120 ítems
- **THEN** el sistema lo divide en tres tramos de 50, 50 y 20 ítems, en el orden de planificación

#### Scenario: Lote igual al tamaño de tramo

- **WHEN** se abre un lote de 50 ítems
- **THEN** el sistema forma un único tramo

### Requirement: Tramo ejecutado una sola vez

Cada tramo de un lote SHALL ejecutarse como máximo una vez. Una petición repetida de un tramo ya ejecutado SHALL devolver el resultado obtenido, sin volver a aplicar sus ítems. Los tramos SHALL ejecutarse en orden: un tramo SHALL rechazarse mientras el anterior no haya terminado.

#### Scenario: Tramo repetido

- **WHEN** llega por segunda vez la ejecución del segundo tramo de un lote
- **THEN** el sistema devuelve el mismo resultado de la primera vez y no ejecuta ninguna operación

#### Scenario: Tramo fuera de orden

- **WHEN** llega la ejecución del tercer tramo sin haberse ejecutado el segundo
- **THEN** el sistema la rechaza indicando el tramo que corresponde, sin ejecutar nada

#### Scenario: Peticiones simultáneas del mismo tramo

- **WHEN** llegan dos ejecuciones simultáneas del mismo tramo
- **THEN** sus ítems se aplican una sola vez

### Requirement: Reporte consolidado de un lote por tramos

El resultado de un lote por tramos SHALL poder consolidarse en un único reporte, con todos los ítems en el orden de planificación y los totales por estado. Un fallo en un tramo SHALL NO invalidar los resultados de los tramos anteriores. Los ítems de los tramos no ejecutados SHALL constar como sin ejecutar.

#### Scenario: Lote completo

- **WHEN** terminan los tres tramos de un lote de 120 ítems
- **THEN** el reporte consolidado contiene 120 ítems en el orden de planificación y sus totales por estado suman 120

#### Scenario: Lote detenido tras el primer tramo

- **WHEN** un lote de 120 ítems se detiene después del primer tramo
- **THEN** el reporte contiene 50 ítems con su resultado y 70 sin ejecutar
