# Spec Delta

## MODIFIED Requirements

### Requirement: Resultado por ítem

El sistema SHALL producir un resultado por cada ítem procesado (par principal-privilegio-objeto), con un estado final que será uno de: otorgado, revocado, fallido o privilegios insuficientes, junto con el detalle del ítem procesado y, cuando aplique, el detalle del error ocurrido. El estado `otorgado` SHALL usarse solo en operaciones de otorgamiento y el estado `revocado` solo en operaciones de revocación.

#### Scenario: Ítem otorgado

- **WHEN** un ítem de grant se procesa y el canal de ejecución confirma el otorgamiento
- **THEN** el resultado del ítem registra el estado `otorgado` con la referencia completa al principal, privilegio y objeto

#### Scenario: Ítem fallido

- **WHEN** un ítem de grant se procesa y el canal de ejecución reporta un error
- **THEN** el resultado del ítem registra el estado `fallido` con el detalle del error ocurrido

#### Scenario: Ítem con privilegios insuficientes

- **WHEN** un ítem de grant se procesa y el ejecutor carece de privilegios para otorgarlo
- **THEN** el resultado del ítem registra el estado `privilegios_insuficientes` con el detalle de la causa

#### Scenario: Ítem revocado

- **WHEN** un ítem de revocación se procesa y se verifica que el privilegio dejó de estar vigente
- **THEN** el resultado del ítem registra el estado `revocado` con la referencia completa al principal, privilegio y objeto

#### Scenario: Revocación que nunca se reporta como otorgado

- **WHEN** una operación de revocación termina sin error
- **THEN** el estado del resultado es `revocado` y no `otorgado`

#### Scenario: Estado no soportado

- **WHEN** se intenta registrar un resultado con un estado fuera de la enumeración
- **THEN** el sistema lo rechaza con un error explícito que indica el estado recibido y los estados válidos
