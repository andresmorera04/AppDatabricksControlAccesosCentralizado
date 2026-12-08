# Spec Delta

## ADDED Requirements

### Requirement: Registro estructurado de otorgamientos y revocaciones

Cada ítem de otorgamiento o de revocación SHALL registrarse en `bitacora_eventos` con datos estructurados y consultables por campo: la operación (otorgar o revocar), el principal y su tipo, el objeto con su nombre completo y su tipo, el privilegio y la identidad con que se ejecutó, además del usuario que lo provoca, el resultado y la marca de tiempo. Añadir estos campos SHALL NO alterar los eventos ya registrados.

#### Scenario: Revocación registrada

- **WHEN** se completa una revocación
- **THEN** la bitácora registra un evento con la operación revocar, el principal, el objeto, el privilegio, el usuario llamante, la identidad de ejecución, el resultado y la marca de tiempo

#### Scenario: Otorgamiento registrado con datos estructurados

- **WHEN** se completa un otorgamiento de un ítem, sea de una solicitud 1 a 1 o de un lote
- **THEN** la bitácora registra un evento con la operación otorgar y el principal, el objeto y el privilegio en campos propios

#### Scenario: Consulta por principal

- **WHEN** se consultan los eventos de un principal
- **THEN** pueden obtenerse filtrando por el campo de principal, sin interpretar el texto del detalle

#### Scenario: Eventos anteriores intactos

- **WHEN** se consulta un evento registrado antes de existir los campos estructurados
- **THEN** el evento conserva su contenido original y sus campos estructurados aparecen sin valor

### Requirement: El usuario llamante como otorgante registrado

En todo evento de otorgamiento o de revocación, el campo de usuario SHALL contener al usuario llamante que provocó la operación: él es el otorgante o quien revoca. El service principal de la App SHALL NO registrarse en ese campo, tampoco cuando la operación se ejecuta con la identidad de la App. El campo de identidad de ejecución SHALL indicar si se ejecutó con la credencial del llamante o con la identidad de la App.

#### Scenario: Otorgamiento en el plano de control con la identidad de la App

- **WHEN** un usuario otorga `CAN_USE` sobre un SQL warehouse a un grupo y la operación se ejecuta con la identidad de la App
- **THEN** el evento registra a ese usuario en el campo de usuario, al grupo como principal y la identidad de ejecución «app»

#### Scenario: Revocación en el plano de control con la identidad de la App

- **WHEN** un usuario revoca un permiso sobre un cómputo y la operación se ejecuta con la identidad de la App
- **THEN** el evento registra a ese usuario en el campo de usuario y la identidad de ejecución «app», y no registra al service principal como quien revoca

#### Scenario: Operación en el plano de datos

- **WHEN** un usuario otorga o revoca un privilegio de Unity Catalog
- **THEN** el evento registra a ese usuario en el campo de usuario y la identidad de ejecución «llamante»

#### Scenario: Consulta de quién otorgó en el plano de control

- **WHEN** se necesita saber quién otorgó un permiso sobre un SQL warehouse a través de la App
- **THEN** puede obtenerse de la bitácora filtrando por objeto, principal y operación, y leyendo el campo de usuario

### Requirement: Origen del privilegio revocado

Todo evento de revocación SHALL indicar el origen del privilegio retirado: otorgado por la App o externo. Una revocación de un privilegio externo SHALL registrarse igual que cualquier otra, de modo que desde ese momento el privilegio quede trazado en la bitácora de la App.

#### Scenario: Revocación de un privilegio externo

- **WHEN** se revoca un privilegio que no figuraba como otorgado por la App
- **THEN** el evento de revocación indica origen externo y registra principal, objeto y privilegio

#### Scenario: Revocación de un privilegio otorgado por la App

- **WHEN** se revoca un privilegio que la App había otorgado
- **THEN** el evento de revocación indica que el origen es la App

### Requirement: Revocaciones no completadas registradas con su resultado

Una revocación que no se completa SHALL registrarse con su resultado real (`fallido` o `privilegios_insuficientes`) y su motivo. Un intento que no llega a ejecutarse porque el privilegio ya no estaba vigente SHALL NO registrarse como revocación. Un fallo de la bitácora SHALL NO ocultar el resultado de la revocación al usuario.

#### Scenario: Revocación rechazada por falta de autoridad

- **WHEN** una revocación termina con `privilegios_insuficientes`
- **THEN** la bitácora registra el intento con ese resultado y su motivo

#### Scenario: Privilegio que ya no estaba vigente

- **WHEN** se confirma la revocación de un privilegio que ya no estaba vigente
- **THEN** la bitácora no registra un evento de revocación completada

#### Scenario: Ítem bloqueado en la clasificación previa

- **WHEN** la clasificación previa bloquea un ítem y el usuario no llega a confirmarlo
- **THEN** la bitácora no registra ningún evento de revocación para ese ítem, porque no se intentó

#### Scenario: Fallo de bitácora tras revocar

- **WHEN** la revocación se completó pero la escritura del evento falla
- **THEN** el usuario recibe el resultado de la revocación y el fallo de la bitácora queda reportado de forma controlada

### Requirement: Evento consolidado del lote de revocación

Además del evento de cada ítem, toda revocación confirmada SHALL registrar un evento consolidado con el usuario llamante, la cantidad de ítems procesados y los totales por resultado. Una revocación de un solo ítem SHALL registrar igualmente su evento por ítem y su evento consolidado.

#### Scenario: Lote con resultado mixto

- **WHEN** un lote de cuatro revocaciones termina con tres revocadas y una fallida
- **THEN** la bitácora registra cuatro eventos por ítem con su resultado y un evento consolidado con cuatro ítems, tres revocados y uno fallido

#### Scenario: Revocación de un solo ítem

- **WHEN** se confirma la revocación de un único privilegio
- **THEN** la bitácora registra el evento de ese ítem y un evento consolidado de un ítem
