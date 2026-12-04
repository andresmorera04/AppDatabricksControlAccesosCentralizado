# Spec Delta

## MODIFIED Requirements

### Requirement: Cardinalidades y resultados parciales sobre objetos de cómputo

El pipeline SHALL procesar sobre objetos de cómputo las cardinalidades 1 a 1, 1 a N, N a 1 y N a M, reutilizando la normalización de lotes a ítems atómicos y el pre-flight ya existentes. Un fallo puntual SHALL quedar en el resultado de su ítem sin abortar los demás. Una solicitud N a M SHALL aceptarse solo cuando todos sus objetos son de un mismo tipo de objeto (capability `batch-grant-operations`); con tipos distintos SHALL rechazarse antes de ejecutar.

#### Scenario: Lote 1 a N sobre varios objetos de cómputo

- **WHEN** un principal solicita permisos sobre varios objetos de cómputo en un solo lote
- **THEN** el lote se normaliza a ítems atómicos, cada uno se ejecuta y se verifica por separado y el reporte entrega un resultado por ítem

#### Scenario: Fallo puntual no aborta el lote

- **WHEN** de varios ítems ejecutables de un lote uno falla durante la ejecución real
- **THEN** los demás ítems se ejecutan y se reportan, y el fallo queda en su resultado por ítem sin cancelar el resto

#### Scenario: Lote N a M sobre objetos de cómputo de un mismo tipo

- **WHEN** una solicitud incluye varios principals y varios SQL warehouses a la vez
- **THEN** el lote se normaliza a un ítem por cada combinación principal, objeto y privilegio, y cada ítem se ejecuta y se verifica por separado

#### Scenario: Cardinalidad N a M rechazada

- **WHEN** una solicitud incluye varios principals y, a la vez, cómputos clásicos y SQL warehouses
- **THEN** la solicitud se rechaza con un mensaje explícito que nombra los tipos mezclados y no se envía llamada alguna al workspace
