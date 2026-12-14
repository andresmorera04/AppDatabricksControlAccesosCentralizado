# Spec Delta

## ADDED Requirements

### Requirement: Lote por tramos registrado como un solo lote

Los eventos por ítem de un lote ejecutado por tramos SHALL registrar el identificador del lote y el número de tramo, de modo que todos los ítems de un mismo lote puedan consultarse juntos. Añadir estos datos SHALL NO alterar los eventos ya registrados.

#### Scenario: Lote de tres tramos

- **WHEN** se ejecuta un lote de 120 ítems en tres tramos
- **THEN** la bitácora registra 120 eventos por ítem con el mismo identificador de lote y su número de tramo

#### Scenario: Eventos anteriores intactos

- **WHEN** se consulta un evento registrado antes de existir estos datos
- **THEN** conserva su contenido y los datos del lote aparecen sin valor

### Requirement: Evento consolidado del lote de otorgamiento

Al cerrarse un lote de otorgamiento, la bitácora SHALL registrar un evento consolidado con el usuario llamante, el identificador del lote, su origen (manual o importación), los ítems planificados, los procesados, los totales por resultado y si el lote terminó completo, detenido o incompleto.

#### Scenario: Lote completo

- **WHEN** termina un lote importado de 120 ítems
- **THEN** la bitácora registra un evento consolidado con origen importación, 120 ítems procesados, sus totales y el estado completo

#### Scenario: Lote detenido por el usuario

- **WHEN** el usuario detiene un lote de 200 ítems después del segundo tramo
- **THEN** el evento consolidado indica 200 planificados, 100 procesados y el estado detenido

#### Scenario: Lote abandonado

- **WHEN** un lote deja de recibir tramos y caduca con tramos pendientes
- **THEN** la bitácora registra un evento consolidado con el estado incompleto y los ítems procesados hasta ese momento

### Requirement: Validaciones de importación sin evento por fila

La validación de las filas de un archivo SHALL NO registrar un evento por fila. Un fallo del servicio durante la validación SHALL registrarse en la bitácora de errores con el usuario llamante.

#### Scenario: Importación con filas inválidas

- **WHEN** se valida un archivo con filas inválidas
- **THEN** la bitácora de eventos no registra esas filas, que constan solo en la revisión y en el archivo de errores

#### Scenario: Fallo del servicio al validar

- **WHEN** la validación falla por un error del workspace
- **THEN** la bitácora de errores registra el fallo con el usuario llamante
