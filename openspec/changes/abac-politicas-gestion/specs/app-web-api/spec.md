# Spec Delta

## ADDED Requirements

### Requirement: Previsualización de un cambio sobre una política

El servicio SHALL ofrecer una operación de solo lectura que reciba la definición de una creación, una modificación o una eliminación y devuelva la sentencia, las diferencias respecto de la definición vigente, los bloqueos, los avisos y, si no hay bloqueos, un identificador de confirmación opaco. SHALL validar las entradas en el servidor.

#### Scenario: Previsualización confirmable

- **WHEN** la interfaz previsualiza una creación sin bloqueos
- **THEN** el servicio responde con la sentencia, los avisos y un identificador de confirmación

#### Scenario: Previsualización bloqueada

- **WHEN** la previsualización detecta columnas ambiguas o un nombre ya usado
- **THEN** el servicio responde con el bloqueo y su detalle, sin identificador de confirmación

#### Scenario: Previsualización sin efectos

- **WHEN** se previsualiza cualquier cambio sobre una política
- **THEN** ninguna política resulta creada, modificada ni eliminada

### Requirement: Confirmación de un cambio sobre una política

El servicio SHALL ejecutar un cambio sobre una política solo con un identificador de confirmación vigente, del mismo llamante, de un solo uso y con la misma definición previsualizada, y SHALL cumplir la protección de las operaciones que modifican permisos. La respuesta SHALL incluir el resultado del cambio y el de la verificación de lectura.

#### Scenario: Confirmación válida

- **WHEN** la interfaz confirma una creación previsualizada y vigente
- **THEN** el servicio la ejecuta una sola vez y responde con el resultado y la verificación de lectura

#### Scenario: Confirmación repetida

- **WHEN** la misma confirmación llega dos veces
- **THEN** el cambio se ejecuta una sola vez y la segunda respuesta devuelve el resultado ya obtenido

#### Scenario: Confirmación sin la marca de la interfaz

- **WHEN** llega una confirmación sin la marca de petición propia de la interfaz
- **THEN** el servicio la rechaza sin ejecutar

#### Scenario: Confirmación de otorgamiento usada para una política

- **WHEN** se envía como confirmación de un cambio de política un identificador obtenido para otorgar o revocar
- **THEN** el servicio lo rechaza y no ejecuta nada

### Requirement: Reversión de un cambio sobre una política

El servicio SHALL ofrecer la reversión de un cambio recién aplicado, identificada por ese cambio, solo para su llamante, dentro del tiempo de vigencia y una sola vez. SHALL cumplir la protección de las operaciones que modifican permisos.

#### Scenario: Reversión de una creación

- **WHEN** la interfaz pide revertir una creación recién aplicada
- **THEN** el servicio elimina esa política y responde con el resultado

#### Scenario: Reversión fuera de plazo

- **WHEN** la interfaz pide revertir un cambio pasado el tiempo de vigencia
- **THEN** el servicio la rechaza e indica que el cambio debe deshacerse con una modificación o una eliminación
