# Spec Delta

## ADDED Requirements

### Requirement: Validación y expansión de las filas de revocación importadas

El servicio SHALL ofrecer una operación de solo lectura que reciba filas de revocación importadas y devuelva, por cada fila de entrada, su resultado y las filas en que se expande: una por privilegio, con el tipo identificado del principal y del objeto, o su motivo de error. SHALL rechazar la solicitud entera cuando supere el máximo de filas por petición.

#### Scenario: Fila con un privilegio específico

- **WHEN** la interfaz envía una fila con `SELECT` vigente y directo
- **THEN** el servicio devuelve esa fila como válida

#### Scenario: Fila ALL

- **WHEN** la interfaz envía una fila `ALL` de un principal con tres privilegios directos sobre el objeto
- **THEN** el servicio devuelve tres filas válidas asociadas a la fila de entrada

#### Scenario: Validación sin efectos

- **WHEN** se validan y expanden filas de revocación
- **THEN** ningún permiso resulta otorgado, revocado ni modificado

### Requirement: Lote de revocación por tramos

El servicio SHALL ofrecer para la revocación el mismo protocolo de lote que para el otorgamiento: abrir el lote con sus ítems, clasificarlo por tramos, ejecutarlo por tramos y cerrarlo, con las mismas reglas de llamante, huella, vigencia renovada, orden y protección de escritura. Un lote de revocación SHALL NO poder ejecutarse como otorgamiento, ni al revés.

#### Scenario: Apertura de un lote de revocación

- **WHEN** la interfaz abre un lote con 120 ítems de revocación
- **THEN** el servicio responde con el identificador del lote, 120 ítems y 3 tramos

#### Scenario: Lote de otorgamiento usado para revocar

- **WHEN** se envía a la ejecución de revocación el identificador de un lote abierto para otorgar
- **THEN** el servicio lo rechaza y no revoca nada

#### Scenario: Ejecución con tramos sin clasificar

- **WHEN** la interfaz pide ejecutar un tramo de un lote de revocación con tramos sin clasificar
- **THEN** el servicio lo rechaza indicando que la clasificación está incompleta

#### Scenario: Apertura por encima del máximo

- **WHEN** la interfaz intenta abrir un lote de revocación con más ítems que el máximo configurado
- **THEN** el servicio lo rechaza indicando el máximo y la cantidad, y no crea el lote
