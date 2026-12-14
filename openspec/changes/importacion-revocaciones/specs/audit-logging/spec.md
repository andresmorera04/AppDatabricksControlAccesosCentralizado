# Spec Delta

## ADDED Requirements

### Requirement: Lote de revocación por tramos registrado como un solo lote

Los eventos por ítem de una revocación ejecutada por tramos SHALL registrar el identificador del lote y el número de tramo. El evento consolidado SHALL registrarse una sola vez por lote, al cerrarse, con el origen (grid o importación), los ítems planificados, los procesados, los totales por resultado y si terminó completo, detenido o incompleto.

#### Scenario: Lote de tres tramos

- **WHEN** se revoca un lote importado de 120 ítems en tres tramos
- **THEN** la bitácora registra 120 eventos por ítem con el mismo identificador de lote y un único evento consolidado con origen importación y estado completo

#### Scenario: Lote detenido

- **WHEN** el usuario detiene un lote de 120 revocaciones después del primer tramo
- **THEN** el evento consolidado indica 120 planificados, 50 procesados y el estado detenido

#### Scenario: Revocación de un solo ítem desde el grid

- **WHEN** se confirma la revocación de un único privilegio
- **THEN** la bitácora registra el evento de ese ítem y un evento consolidado de un ítem con origen grid
