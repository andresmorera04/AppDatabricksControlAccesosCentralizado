# audit-logging Specification

## Purpose

Registra en tablas delta toda la actividad de la aplicación (bitácora de eventos generales, con el usuario que provoca cada evento) y todo error controlado vía try/except (bitácora de errores, con el detalle del error en un campo estructurado tipo `STRUCT<...>`).

## Requirements

### Requirement: Registro de eventos generales con usuario

El sistema SHALL registrar en la tabla `bitacora_eventos` cada evento relevante de la aplicación, incluyendo como mínimo: identificador del evento, marca de tiempo, usuario que provoca el evento, acción realizada, detalle y resultado. El usuario SHALL provenir de la identidad on-behalf-of cuando esté disponible (change `auth-caller-obo`) y SHALL quedar explícitamente sin usuario cuando aún no lo esté.

#### Scenario: Evento con usuario identificado

- **WHEN** ocurre un evento de la aplicación provocado por un usuario cuya identidad on-behalf-of está disponible
- **THEN** el sistema registra el evento con ese usuario, la acción, el detalle, el resultado y su marca de tiempo

#### Scenario: Evento sin identidad de usuario disponible

- **WHEN** ocurre un evento de la aplicación antes de que exista identidad on-behalf-of
- **THEN** el sistema registra el evento con el campo de usuario explícitamente sin valor de usuario, sin rechazar el evento

#### Scenario: Actividad completa consultable

- **WHEN** se consulta la bitácora de eventos tras varias acciones de la aplicación
- **THEN** cada acción figura como un evento con su usuario, acción, detalle, resultado y marca de tiempo ordenables cronológicamente

### Requirement: Registro de errores con detalle estructurado

El sistema SHALL registrar en la tabla `bitacora_errores` todo error controlado mediante try/except, con el máximo detalle disponible; el detalle del error SHALL almacenarse en un campo de tipo `STRUCT<...>` que incluya al menos: tipo de excepción, mensaje, traza y contexto de la operación que falló.

#### Scenario: Error controlado registrado con detalle estructurado

- **WHEN** una operación de la aplicación falla y el error es capturado por try/except
- **THEN** el sistema registra el error en la bitácora de errores con el detalle STRUCT poblado con tipo de excepción, mensaje, traza y contexto

#### Scenario: Detalle del error consultable por campos

- **WHEN** se consulta el detalle de un error registrado
- **THEN** cada componente del STRUCT (tipo de excepción, mensaje, traza, contexto) es accesible de forma independiente

### Requirement: Bitácoras como tablas delta del esquema dedicado

Las bitácoras de eventos y de errores SHALL ser tablas delta del esquema dedicado `control_acceso_app`, creadas idempotentemente con liquid clustering, change data feed, optimizeWrite y autoCompact, y SHALL escribirse a través de la capa de persistencia con operaciones masivas de PySpark.

#### Scenario: Creación idempotente de las bitácoras

- **WHEN** se inicializa la persistencia y las tablas de bitácora ya existen
- **THEN** la inicialización completa sin error y los registros históricos permanecen intactos

#### Scenario: Escritura masiva de eventos

- **WHEN** se solicita registrar un lote de varios eventos
- **THEN** el sistema los escribe en una operación masiva, sin ciclos por fila

### Requirement: Degradación controlada ante fallo de la propia bitácora

Cuando la escritura de una bitácora falle por una causa externa, el sistema SHALL reportar el fallo de forma controlada y visible (salida local) sin propagar una excepción no controlada que interrumpa la operación principal ni provoque registros recursivos.

#### Scenario: Fallo al escribir la bitácora de errores

- **WHEN** el registro de un error en la bitácora de errores falla por causa externa
- **THEN** el sistema deja constancia visible del fallo en la salida local y la ejecución continúa sin excepción no controlada ni reintentos recursivos

### Requirement: Detalle por ítem en las solicitudes 1 a 1

Cada ítem de una solicitud 1 a 1 (un principal, uno o varios privilegios, un objeto) SHALL registrarse en la bitácora de eventos con el usuario que lo provoca, el principal, el privilegio, el objeto, su estado final y la identidad con la que se ejecutó, además del evento consolidado de la solicitud, con el mismo criterio que los lotes. El evento consolidado SHALL conservar el desglose por estado.

#### Scenario: Solicitud 1 a 1 con varios privilegios

- **WHEN** un usuario otorga tres privilegios a un principal sobre un objeto
- **THEN** la bitácora de eventos registra un evento por cada privilegio con el principal, el privilegio, el objeto, el estado final y la identidad de ejecución, y un evento consolidado con el desglose por estado

#### Scenario: Ítem bloqueado o fallido en una solicitud 1 a 1

- **WHEN** uno de los ítems de una solicitud 1 a 1 queda bloqueado en la previsualización o falla al ejecutarse
- **THEN** su evento por ítem registra ese estado final y su detalle, y los demás ítems registran el suyo

#### Scenario: Solicitud 1 a 1 sin identidad de usuario

- **WHEN** se procesa una solicitud 1 a 1 sin identidad on-behalf-of disponible
- **THEN** los eventos por ítem y el consolidado se registran igualmente, con el usuario explícitamente sin valor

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
