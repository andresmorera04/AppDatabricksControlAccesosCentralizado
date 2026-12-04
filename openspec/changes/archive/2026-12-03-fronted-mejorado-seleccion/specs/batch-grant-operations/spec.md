# Spec Delta

## MODIFIED Requirements

### Requirement: Normalización de lotes a ítems atómicos

El sistema SHALL normalizar toda solicitud por lote a una lista de ítems atómicos (principal, privilegio, objeto): un ítem por cada combinación distinta de principal, objeto y privilegio, sea la cardinalidad 1 a N, N a 1 o N a M. El orden de los ítems SHALL seguir el orden de entrada de los principals, dentro de cada uno el de los objetos y, dentro de cada objeto, el de los privilegios.

#### Scenario: Lote 1 a N normalizado por objeto y privilegio

- **WHEN** se normaliza un lote 1 a N con un principal, dos privilegios y tres objetos
- **THEN** produce seis ítems atómicos, recorriendo los objetos en su orden de entrada y, dentro de cada objeto, los privilegios en su orden de entrada

#### Scenario: Lote N a 1 normalizado por principal y privilegio

- **WHEN** se normaliza un lote N a 1 con tres principals, dos privilegios y un objeto
- **THEN** produce seis ítems atómicos, recorriendo los principals en su orden de entrada y, dentro de cada principal, los privilegios en su orden de entrada

#### Scenario: Lote degenerado equivalente a una solicitud 1 a 1

- **WHEN** se normaliza un lote con un solo principal y un solo objeto
- **THEN** produce los mismos ítems atómicos que la solicitud 1 a 1 equivalente

#### Scenario: Lote N a M normalizado por principal, objeto y privilegio

- **WHEN** se normaliza un lote N a M con dos principals, dos privilegios y tres objetos
- **THEN** produce doce ítems atómicos, recorriendo los principals en su orden de entrada, dentro de cada principal los objetos y, dentro de cada objeto, los privilegios

#### Scenario: Entradas repetidas en un lote

- **WHEN** un lote incluye dos veces el mismo principal o el mismo objeto
- **THEN** la normalización produce un único ítem por cada combinación distinta

## REMOVED Requirements

### Requirement: Rechazo explícito de cardinalidad N a M

**Reason**: La cardinalidad N a M deja de estar fuera de alcance: otorgar los mismos privilegios a varios principals sobre varios objetos del mismo tipo en una sola acción es un uso requerido (decisión del humano del 2026-11-30).

**Migration**: Las solicitudes N a M se aceptan cuando todos sus objetos son de un mismo tipo, según el requisito nuevo «Lote N a M sobre un único tipo de objeto». Los llamadores que dependían del rechazo para partir sus lotes pueden enviar el lote completo; los que mezclan tipos de objeto en un lote N a M reciben el rechazo descrito en ese requisito y deben separar un lote por tipo.

## ADDED Requirements

### Requirement: Lote N a M sobre un único tipo de objeto

El sistema SHALL aceptar un lote con varios principals y varios objetos únicamente cuando todos los objetos pertenezcan a un mismo tipo de objeto, considerando un mismo tipo a las variantes tabla delta, streaming table, vista SQL y vista materializada. Un lote N a M con objetos de tipos distintos SHALL rechazarse antes de generar ítems, con un mensaje que identifique los tipos encontrados. Los lotes 1 a N y N a 1 SHALL conservar su comportamiento.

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

### Requirement: Límite de ítems por lote

El sistema SHALL rechazar, antes de generar ítems, todo lote cuya normalización supere el límite de ítems configurado, con un mensaje que indique el límite y la cantidad que resultaría. El límite SHALL provenir del archivo de propiedades.

#### Scenario: Lote dentro del límite

- **WHEN** llega un lote cuya normalización produce una cantidad de ítems igual o inferior al límite
- **THEN** el sistema lo acepta y lo procesa

#### Scenario: Lote por encima del límite

- **WHEN** llega un lote cuya normalización produciría más ítems que el límite configurado
- **THEN** el sistema lo rechaza con un mensaje que indica el límite y la cantidad calculada, sin generar ítems ni ejecutar fase alguna
