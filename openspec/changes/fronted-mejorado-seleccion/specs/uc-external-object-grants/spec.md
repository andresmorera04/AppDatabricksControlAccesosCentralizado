# Spec Delta

## MODIFIED Requirements

### Requirement: Cardinalidades 1 a 1, 1 a N y N a 1

El sistema SHALL procesar solicitudes sobre objetos externos en las cardinalidades 1 a 1, 1 a N (un principal, N objetos) y N a 1 (N principals, un objeto), normalizadas a ítems atómicos con resultados parciales independientes y reporte consolidado del lote. También SHALL procesar la cardinalidad N a M cuando todos los objetos son de un mismo tipo de objeto (capability `batch-grant-operations`), y SHALL rechazar explícitamente una solicitud N a M que mezcle tipos de objeto.

#### Scenario: Lote 1 a N sobre external locations

- **WHEN** un principal recibe privilegios sobre varias external locations en un lote
- **THEN** cada combinación privilegio-objeto se procesa como ítem atómico con su resultado parcial, y el lote se consolida en el reporte

#### Scenario: Lote N a 1 sobre una connection

- **WHEN** varios principals reciben privilegios sobre una misma connection en un lote
- **THEN** cada combinación principal-privilegio se procesa como ítem atómico con su resultado parcial

#### Scenario: Lote N a M sobre external locations

- **WHEN** una solicitud declara varios principals y varias external locations
- **THEN** cada combinación principal, objeto y privilegio se procesa como ítem atómico con su resultado parcial, y el lote se consolida en el reporte

#### Scenario: Lote N a M rechazado

- **WHEN** una solicitud declara varios principals y, a la vez, external locations y connections
- **THEN** se rechaza con un mensaje explícito que nombra los tipos mezclados, sin ejecutar instrucción alguna
