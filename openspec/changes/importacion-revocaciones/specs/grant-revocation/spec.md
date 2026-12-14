# Spec Delta

## MODIFIED Requirements

### Requirement: Confirmación explícita y de un solo uso

Toda revocación SHALL ejecutarse solo tras una confirmación explícita asociada al lote solicitado, de uno o varios ítems, y al llamante que lo solicitó, vigente por un tiempo configurable y con cada tramo utilizable una sola vez. Una confirmación de revocación SHALL NO servir para otorgar, ni una de otorgamiento para revocar. Al confirmar, el sistema SHALL repetir, ítem por ítem, la validación de autoridad y de vigencia del privilegio.

#### Scenario: Confirmación válida

- **WHEN** el llamante confirma el lote de revocación que solicitó, dentro del tiempo de vigencia
- **THEN** el lote se ejecuta una sola vez

#### Scenario: Confirmación repetida

- **WHEN** la misma confirmación se envía dos veces
- **THEN** la revocación se ejecuta una sola vez y la segunda devuelve el resultado ya obtenido, sin revocar de nuevo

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

#### Scenario: Una sola confirmación para un lote de varios tramos

- **WHEN** el llamante confirma un lote de 120 revocaciones
- **THEN** los tres tramos se ejecutan uno tras otro con esa única confirmación

#### Scenario: Lote que tarda más que la vigencia inicial

- **WHEN** un lote de varios tramos sigue ejecutándose pasado el tiempo de vigencia contado desde la solicitud
- **THEN** los tramos siguientes se ejecutan, porque cada tramo terminado renueva la vigencia

## ADDED Requirements

### Requirement: Expansión de todos los privilegios directos

El sistema SHALL poder expandir la petición de retirar todos los privilegios de un principal sobre un objeto en un ítem por cada privilegio directo vigente en ese momento, leído del estado real con la visibilidad del llamante. Los privilegios heredados y la propiedad del objeto SHALL NO incluirse.

#### Scenario: Principal con privilegios directos y heredados

- **WHEN** se expande un principal con dos privilegios directos y uno heredado de un grupo sobre la misma tabla
- **THEN** la expansión produce dos ítems, los directos

#### Scenario: Objeto del plano de control

- **WHEN** se expande un principal con el permiso `CAN_USE` directo sobre un SQL warehouse
- **THEN** la expansión produce un ítem con ese permiso

### Requirement: Se revoca exactamente lo expandido

Una vez expandida y revisada, la revocación SHALL aplicarse a los ítems expandidos y a ningún otro. Un privilegio otorgado después de la expansión SHALL NO revocarse, y uno que dejó de estar vigente SHALL informarse como ya no vigente.

#### Scenario: Privilegio otorgado después de la revisión

- **WHEN** entre la revisión y la confirmación alguien otorga `MODIFY` al mismo principal sobre el mismo objeto
- **THEN** `MODIFY` no se revoca y sigue vigente al terminar el lote

#### Scenario: Privilegio retirado después de la revisión

- **WHEN** entre la revisión y la confirmación uno de los privilegios expandidos es retirado por otro medio
- **THEN** ese ítem se informa como ya no vigente y los demás se revocan

### Requirement: Tope aplicado a los ítems expandidos

El máximo de ítems por lote SHALL aplicarse a los ítems resultantes de la expansión. Si se supera, el lote SHALL rechazarse antes de clasificar, indicando el máximo y cuántos ítems resultarían.

#### Scenario: Expansión que supera el máximo

- **WHEN** un archivo de 300 filas se expande en 620 ítems con un máximo de 500
- **THEN** el sistema rechaza el lote indicando el máximo de 500 y los 620 ítems resultantes, sin clasificar ni revocar nada

#### Scenario: Expansión dentro del máximo

- **WHEN** un archivo de 100 filas se expande en 240 ítems
- **THEN** el sistema acepta el lote de 240 ítems

### Requirement: Revocación de un lote por tramos

El sistema SHALL dividir todo lote de revocación en tramos consecutivos del tamaño configurado, sobre los ítems ya expandidos, y SHALL clasificar y revocar cada tramo por separado y en orden. Cada tramo SHALL ejecutarse como máximo una vez; una petición repetida SHALL devolver el resultado obtenido. Un lote que cabe en un tramo SHALL ejecutarse de una vez.

#### Scenario: Lote de 120 ítems con tramos de 50

- **WHEN** se confirma un lote de 120 revocaciones
- **THEN** el sistema lo revoca en tres tramos de 50, 50 y 20 ítems y el reporte consolidado contiene los 120

#### Scenario: Tramo repetido

- **WHEN** llega por segunda vez la ejecución de un tramo ya ejecutado
- **THEN** el sistema devuelve el mismo resultado y no revoca nada

#### Scenario: Lote detenido tras el primer tramo

- **WHEN** un lote de 120 revocaciones se detiene después del primer tramo
- **THEN** el reporte contiene 50 ítems con su resultado y 70 sin ejecutar, que conservan su privilegio

#### Scenario: Lote del grid de 10 ítems

- **WHEN** se confirma desde el grid un lote de 10 revocaciones
- **THEN** el sistema lo ejecuta en un único tramo
