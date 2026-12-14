# Spec Delta

## ADDED Requirements

### Requirement: Mismo formato para importar revocaciones

El archivo de importación de revocaciones SHALL usar el mismo formato estricto, las mismas reglas de lectura de Excel y CSV, el mismo tope de filas y el mismo archivo de errores que el de otorgamientos. Cada fila SHALL indicar un privilegio a retirar de un principal sobre un objeto.

#### Scenario: Archivo de revocaciones con el encabezado exacto

- **WHEN** el usuario importa en Revocar accesos un archivo con el encabezado `principal`, `tipo_objeto`, `objeto`, `privilegio`
- **THEN** el sistema lo acepta y valida sus filas como revocaciones

#### Scenario: Archivo que no cumple el formato

- **WHEN** el usuario importa en Revocar accesos un archivo con una columna de más
- **THEN** el sistema lo rechaza completo con el mismo motivo que en Otorgar accesos

### Requirement: Validación de una fila de revocación

Además de comprobar el principal, el objeto y su tipo, la validación de una fila de revocación SHALL comprobar que el privilegio esté vigente para ese principal sobre ese objeto y que sea directo. Un privilegio que no está vigente, que es heredado o que corresponde a la propiedad del objeto SHALL dejar la fila como error de validación con su motivo.

#### Scenario: Privilegio directo vigente

- **WHEN** una fila pide retirar `SELECT` que el principal tiene otorgado directamente sobre la tabla
- **THEN** la fila queda válida

#### Scenario: Privilegio no vigente

- **WHEN** una fila pide retirar un privilegio que el principal no tiene sobre el objeto
- **THEN** la fila queda como error de validación con el motivo «el privilegio no está vigente»

#### Scenario: Privilegio heredado

- **WHEN** una fila pide retirar un privilegio que el principal obtiene por un grupo o por el contenedor del objeto
- **THEN** la fila queda como error de validación y el motivo indica que es heredado y de dónde proviene

#### Scenario: Privilegios que no pudieron consultarse

- **WHEN** la consulta de los privilegios vigentes del objeto falla
- **THEN** la fila queda como error de validación con el motivo «no pudo verificarse», nunca como válida

### Requirement: Comodín ALL en la columna privilegio

En un archivo de revocaciones, el valor `ALL` en la columna `privilegio`, sin distinguir mayúsculas, SHALL significar todos los privilegios directos vigentes de ese principal sobre ese objeto. El sistema SHALL sustituir la fila por una fila por cada privilegio real. Una fila `ALL` sin ningún privilegio directo vigente SHALL quedar como error de validación. `ALL` SHALL NO admitirse en un archivo de otorgamientos.

#### Scenario: Fila ALL con tres privilegios directos

- **WHEN** una fila indica `ALL` y el principal tiene `SELECT`, `MODIFY` y `REFRESH` directos sobre la tabla
- **THEN** la revisión muestra tres filas, una por privilegio, y ninguna con el valor `ALL`

#### Scenario: Fila ALL sin privilegios directos

- **WHEN** una fila indica `ALL` y el principal solo tiene privilegios heredados sobre el objeto
- **THEN** la fila queda como error de validación con el motivo «no tiene privilegios directos sobre el objeto»

#### Scenario: ALL en un archivo de otorgamientos

- **WHEN** una fila de un archivo importado en Otorgar accesos indica `ALL`
- **THEN** la fila queda como error de validación indicando que el comodín solo sirve para revocar

#### Scenario: ALL junto a un privilegio específico repetido

- **WHEN** el archivo tiene una fila `ALL` y otra con `SELECT` para el mismo principal y objeto
- **THEN** tras la expansión `SELECT` aparece una sola vez

### Requirement: Archivo de errores de una revocación importada

El archivo de errores de una revocación importada SHALL contener las filas con error de validación tal como se importaron y las filas bloqueadas. Un privilegio bloqueado que proviene de una fila `ALL` SHALL descargarse con su nombre específico, de modo que pueda reimportarse sin volver a expandir.

#### Scenario: Privilegio bloqueado de una fila ALL

- **WHEN** una fila `ALL` se expande en tres privilegios y uno queda bloqueado por falta de autoridad
- **THEN** el archivo de errores contiene una fila con el nombre de ese privilegio y su motivo, no la fila `ALL`

#### Scenario: Fila ALL sin privilegios directos

- **WHEN** una fila `ALL` queda como error por no tener privilegios directos
- **THEN** el archivo de errores la contiene con el valor `ALL` y su motivo
