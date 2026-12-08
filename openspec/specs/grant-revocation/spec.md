# grant-revocation Specification

## Purpose

Permite retirar un privilegio directo de un principal sobre un objeto con las mismas garantías que el otorgamiento: la autoridad del llamante se valida antes de ejecutar, la revocación se ejecuta por el canal del plano del objeto, se verifica que el privilegio dejó de estar vigente y todo queda registrado en la bitácora.

## Requirements

### Requirement: Revocación de un privilegio directo

El sistema SHALL revocar un privilegio identificado por principal, privilegio y objeto, ejecutándolo por el canal del plano del objeto: instrucción de revocación para el plano de datos y actualización de la lista de permisos para el plano de control. La revocación SHALL afectar únicamente a ese privilegio de ese principal sobre ese objeto.

#### Scenario: Revocación en el plano de datos

- **WHEN** se revoca `SELECT` a un usuario sobre una tabla en la que lo tiene otorgado directamente
- **THEN** el usuario deja de tener ese privilegio directo sobre la tabla y conserva sus demás privilegios

#### Scenario: Revocación en el plano de control

- **WHEN** se revoca `CAN_USE` a un grupo sobre un SQL warehouse en el que lo tiene asignado directamente
- **THEN** el grupo deja de figurar con ese nivel en los permisos del warehouse y los permisos de los demás principals no cambian

#### Scenario: Otros privilegios del mismo principal

- **WHEN** un principal tiene `SELECT` y `MODIFY` sobre una tabla y se revoca `SELECT`
- **THEN** el principal conserva `MODIFY`

### Requirement: Autorización del llamante previa a la revocación

Toda revocación SHALL estar precedida, en la misma acción, de la validación de la autoridad del llamante con las mismas reglas que rigen el otorgamiento sobre ese objeto. En el plano de datos SHALL ejecutarse con la credencial del llamante, y decide Unity Catalog. En el plano de control SHALL ejecutarse con la misma identidad con que se otorga sobre ese objeto, solo tras validar la autoridad de administración del llamante. Sin autoridad, la revocación SHALL NO ejecutarse.

#### Scenario: Llamante con autoridad en el plano de control

- **WHEN** un llamante con nivel de administración sobre un SQL warehouse revoca un permiso de ese warehouse
- **THEN** la revocación se ejecuta con la identidad de la App y la bitácora registra al llamante como usuario del evento

#### Scenario: Llamante sin autoridad en el plano de control

- **WHEN** un llamante sin nivel de administración sobre un objeto del plano de control, y que no es administrador del workspace, intenta revocar un permiso de ese objeto
- **THEN** la revocación no se ejecuta, aunque el service principal de la App pudiera realizarla, y el resultado es `privilegios_insuficientes` con su motivo

#### Scenario: Llamante sin autoridad en el plano de datos

- **WHEN** un llamante intenta revocar un privilegio sobre una tabla y Unity Catalog lo rechaza
- **THEN** el resultado es `privilegios_insuficientes` con el motivo reportado por Unity Catalog y el privilegio sigue vigente

#### Scenario: Aislamiento entre llamantes

- **WHEN** dos llamantes con autoridad distinta intentan revocar el mismo privilegio
- **THEN** cada intento se autoriza exclusivamente con la identidad y la autoridad de su propio llamante

#### Scenario: Propietario del objeto en el plano de datos

- **WHEN** el propietario de una tabla revoca un privilegio que otro usuario otorgó sobre ella
- **THEN** la revocación se ejecuta con la credencial del propietario y Unity Catalog la acepta

#### Scenario: Administrador del metastore

- **WHEN** un administrador del metastore revoca un privilegio otorgado por otro usuario sobre un objeto que no posee
- **THEN** la revocación se ejecuta con su credencial y Unity Catalog la acepta

#### Scenario: Administrador del workspace sobre un objeto de datos ajeno

- **WHEN** un administrador del workspace que no es administrador del metastore, ni propietario, ni tiene `MANAGE`, intenta revocar un privilegio sobre una tabla ajena
- **THEN** Unity Catalog rechaza la operación y el resultado es `privilegios_insuficientes`

#### Scenario: Identidad de ejecución en el plano de control

- **WHEN** un llamante con autoridad revoca un permiso sobre un SQL warehouse, un cómputo o el uso de tokens
- **THEN** la operación se ejecuta con la identidad de la App en modo broker, y sobre una Databricks App se ejecuta con la credencial del llamante, igual que al otorgar

### Requirement: Verificación posterior a la revocación

Después de ejecutar una revocación, el sistema SHALL consultar los privilegios vigentes del objeto y SHALL reportar el estado `revocado` solo cuando el privilegio ya no figure como directo para ese principal. Si sigue figurando, SHALL reportar `fallido` con un detalle que indique la discrepancia.

#### Scenario: Revocación verificada

- **WHEN** una revocación se ejecuta sin error y la consulta posterior no encuentra el privilegio directo
- **THEN** el resultado es `revocado`

#### Scenario: Discrepancia tras la revocación

- **WHEN** una revocación se ejecuta sin error pero la consulta posterior aún encuentra el privilegio directo
- **THEN** el resultado es `fallido` con un detalle que indica que el privilegio sigue vigente

### Requirement: Resultado por ítem de la revocación

Toda revocación SHALL producir un resultado por ítem con principal, privilegio, objeto y un estado final que será `revocado`, `fallido` o `privilegios_insuficientes`, con un motivo en español que identifique el objeto, la operación y la causa cuando el estado no sea `revocado`. Un error del sistema externo SHALL NO propagarse como excepción no controlada.

#### Scenario: Objeto inexistente

- **WHEN** se intenta revocar un privilegio sobre un objeto que ya no existe
- **THEN** el resultado es `fallido` con un motivo que nombra el objeto y explica que no existe

#### Scenario: Principal inexistente

- **WHEN** se intenta revocar un privilegio a un principal que ya no existe en el workspace
- **THEN** el resultado es `fallido` con un motivo que nombra el principal

#### Scenario: Motivo comprensible

- **WHEN** una revocación no termina en `revocado`
- **THEN** el resultado muestra un motivo en español y no únicamente el nombre de una excepción o un código de transporte

### Requirement: Privilegio que ya no está vigente

Cuando el privilegio a revocar ya no figure como directo para el principal al momento de ejecutar, el sistema SHALL NO ejecutar ninguna modificación, SHALL informar que el privilegio ya no estaba vigente y SHALL NO registrar una revocación que no realizó.

#### Scenario: Revocado por fuera entre la consulta y la confirmación

- **WHEN** el usuario confirma la revocación de un privilegio que otro medio retiró después de mostrarse en pantalla
- **THEN** el sistema no modifica nada, informa que el privilegio ya no estaba vigente y no registra un evento de revocación

### Requirement: Solo se revocan privilegios directos y revocables

El sistema SHALL revocar únicamente privilegios otorgados directamente al principal sobre el objeto. SHALL NO revocar privilegios heredados de un grupo ni de un objeto contenedor, ni la propiedad de un objeto, y SHALL rechazar esos intentos con un motivo que explique dónde debe retirarse el privilegio.

#### Scenario: Privilegio heredado de un grupo

- **WHEN** se intenta revocar a un usuario un privilegio que solo tiene por pertenecer a un grupo
- **THEN** el sistema no ejecuta la revocación y explica que el privilegio proviene del grupo

#### Scenario: Privilegio heredado de un contenedor

- **WHEN** se intenta revocar sobre una tabla un privilegio que el principal tiene por un otorgamiento en el catálogo o el esquema
- **THEN** el sistema no ejecuta la revocación y explica que el privilegio está otorgado en el contenedor

#### Scenario: Propiedad del objeto

- **WHEN** se intenta revocar la propiedad de un objeto
- **THEN** el sistema no ejecuta la revocación y explica que la propiedad no se retira por esta vía

### Requirement: Confirmación explícita y de un solo uso

Toda revocación SHALL ejecutarse solo tras una confirmación explícita asociada al lote solicitado, de uno o varios ítems, y al llamante que lo solicitó, vigente por un tiempo configurable y utilizable una sola vez. Una confirmación de revocación SHALL NO servir para otorgar, ni una de otorgamiento para revocar. Al confirmar, el sistema SHALL repetir, ítem por ítem, la validación de autoridad y de vigencia del privilegio.

#### Scenario: Confirmación válida

- **WHEN** el llamante confirma el lote de revocación que solicitó, dentro del tiempo de vigencia
- **THEN** el lote se ejecuta una sola vez

#### Scenario: Confirmación repetida

- **WHEN** la misma confirmación se envía dos veces
- **THEN** la revocación se ejecuta una sola vez y la segunda indica que no hay confirmación vigente

#### Scenario: Confirmación de otro llamante

- **WHEN** un llamante intenta confirmar una revocación solicitada por otro
- **THEN** la revocación no se ejecuta

#### Scenario: Confirmación caducada

- **WHEN** el llamante confirma después de vencido el tiempo de vigencia
- **THEN** la revocación no se ejecuta y se indica que debe solicitarse de nuevo

#### Scenario: Autoridad perdida antes de confirmar

- **WHEN** el llamante pierde la autoridad sobre el objeto entre la solicitud y la confirmación
- **THEN** ese ítem no se ejecuta y su resultado es `privilegios_insuficientes`, sin impedir los demás ítems del lote

#### Scenario: Ítems distintos de los confirmados

- **WHEN** se intenta ejecutar con una confirmación un conjunto de ítems distinto del que se solicitó
- **THEN** no se ejecuta ninguna revocación y se indica que debe solicitarse de nuevo

#### Scenario: Confirmación de otorgamiento usada para revocar

- **WHEN** se envía como confirmación de revocación una confirmación obtenida al previsualizar un otorgamiento
- **THEN** no se ejecuta ninguna revocación

### Requirement: Revocación de privilegios no otorgados por la App

El sistema SHALL permitir revocar un privilegio vigente aunque la App no lo haya otorgado, con las mismas validaciones de autoridad, verificación y registro que cualquier otra revocación.

#### Scenario: Privilegio anterior al despliegue de la App

- **WHEN** un llamante con autoridad revoca un privilegio que fue otorgado antes de que la App existiera
- **THEN** la revocación se ejecuta, se verifica y queda registrada en la bitácora indicando que el privilegio era externo

#### Scenario: Privilegio otorgado por la App

- **WHEN** un llamante con autoridad revoca un privilegio que la App otorgó
- **THEN** la revocación se ejecuta, se verifica y queda registrada en la bitácora indicando que el privilegio lo había otorgado la App

### Requirement: Clasificación previa del lote de revocación

Antes de confirmar, el sistema SHALL clasificar cada ítem del lote como ejecutable o bloqueado, con su motivo: sin autoridad del llamante, privilegio que ya no está vigente, privilegio heredado o no revocable. La clasificación SHALL ser de solo lectura. SHALL indicar además, por ítem, si el principal es el propio llamante o un grupo del que obtiene su autoridad sobre el objeto.

#### Scenario: Lote con ítems ejecutables y bloqueados

- **WHEN** se clasifica un lote con dos privilegios revocables y uno sobre un objeto del plano de control que el llamante no administra
- **THEN** la clasificación devuelve dos ítems ejecutables y uno bloqueado con su motivo, sin modificar ningún permiso

#### Scenario: Todos los ítems bloqueados

- **WHEN** ningún ítem del lote es ejecutable
- **THEN** la clasificación lo indica y no entrega una confirmación utilizable

#### Scenario: Privilegio propio

- **WHEN** un ítem del lote tiene como principal al propio llamante
- **THEN** la clasificación lo marca como privilegio propio

### Requirement: Revocación por lote con resultados parciales

El sistema SHALL revocar en una misma confirmación uno o varios ítems, que pueden ser de principals, objetos, tipos y planos distintos, procesando cada uno de forma independiente y en el orden recibido. El fallo, el bloqueo o la falta de autoridad en un ítem SHALL NO impedir el procesamiento de los demás. El lote SHALL producir siempre un reporte con el resultado de cada ítem y los totales por estado.

#### Scenario: Lote de un solo ítem

- **WHEN** se confirma un lote con un único privilegio
- **THEN** se revoca ese privilegio y el reporte contiene un ítem

#### Scenario: Fallo puntual en un lote

- **WHEN** en un lote de tres ítems el segundo falla durante la ejecución
- **THEN** el primero y el tercero se revocan y se verifican, el segundo queda `fallido` con su motivo y el reporte incluye los tres

#### Scenario: Ítems de planos distintos

- **WHEN** un lote incluye un privilegio sobre una tabla y un permiso sobre un SQL warehouse
- **THEN** cada ítem se revoca por el canal del plano de su objeto

#### Scenario: Ítem que dejó de estar vigente dentro de un lote

- **WHEN** al confirmar, uno de los ítems ya no está vigente
- **THEN** ese ítem se informa como ya no vigente, sin ejecutar ni registrar una revocación, y los demás se procesan

#### Scenario: Totales del lote

- **WHEN** un lote termina con dos ítems revocados, uno fallido y uno con privilegios insuficientes
- **THEN** el reporte expone cuatro ítems y los totales dos revocados, uno fallido y uno con privilegios insuficientes

### Requirement: Límite de ítems del lote de revocación

El sistema SHALL rechazar, antes de clasificar o ejecutar, un lote de revocación vacío o con más ítems que el máximo configurado de ítems por lote, con un mensaje que indica el máximo y la cantidad recibida.

#### Scenario: Lote por encima del máximo

- **WHEN** se solicita un lote de revocación con más ítems que el máximo configurado
- **THEN** el sistema lo rechaza indicando el máximo y la cantidad recibida, sin clasificar ni revocar nada

#### Scenario: Lote vacío

- **WHEN** se solicita un lote de revocación sin ítems
- **THEN** el sistema lo rechaza con un mensaje que indica que falta al menos un ítem
