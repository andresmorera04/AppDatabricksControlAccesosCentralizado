# Spec Delta

## MODIFIED Requirements

### Requirement: Reflejo del resultado de la revocación

Tras confirmar, cada fila SHALL reflejar su propio resultado: con `revocado` queda desmarcada e identificada como revocada, sin poder volver a marcarse; si no se completa, vuelve a quedar marcada con su motivo. La pantalla SHALL mostrar los totales por resultado. Mientras el lote está en curso, la pantalla SHALL mostrar la ventana de progreso y SHALL NO admitir otra revocación.

#### Scenario: Revocación completada

- **WHEN** la revocación de una fila termina con estado `revocado`
- **THEN** la fila queda desmarcada e identificada como revocada, y la pantalla confirma la operación

#### Scenario: Lote con resultado mixto

- **WHEN** un lote de cuatro filas termina con tres revocadas y una fallida
- **THEN** tres filas quedan como revocadas, la fallida vuelve a quedar marcada con su motivo y la pantalla muestra los totales tres y una

#### Scenario: Revocación fallida

- **WHEN** la revocación de una fila termina con estado `fallido`
- **THEN** la casilla vuelve a quedar marcada y la pantalla muestra el motivo en español

#### Scenario: Sin autoridad para revocar

- **WHEN** la revocación de una fila termina con estado `privilegios_insuficientes`
- **THEN** la casilla vuelve a quedar marcada y la pantalla explica la autoridad que falta

#### Scenario: Privilegio que ya no estaba vigente

- **WHEN** el privilegio de una fila había sido retirado por otro medio antes de confirmar
- **THEN** la pantalla informa que ya no estaba vigente y la fila deja de mostrarse como activa

#### Scenario: Fila revocada no reactivable

- **WHEN** el usuario intenta marcar de nuevo la casilla de una fila revocada
- **THEN** la casilla no cambia y la pantalla indica que los privilegios se otorgan desde Otorgar accesos

#### Scenario: Lote en curso

- **WHEN** un lote de revocación está en curso
- **THEN** la ventana de progreso muestra el avance y la pantalla no admite desmarcar ni retirar hasta que termine

#### Scenario: Lote detenido antes de terminar

- **WHEN** el usuario detiene un lote después de un tramo
- **THEN** las filas de los tramos no enviados vuelven a quedar marcadas, identificadas como «sin ejecutar», y los totales lo indican

## ADDED Requirements

### Requirement: Modo Importar en Revocar accesos

La pantalla de revocación SHALL ofrecer una acción «Importar» que abre la misma ventana emergente de importación que Otorgar accesos, e indica además el uso del comodín `ALL`. Si el archivo se rechaza, SHALL mostrar el motivo y permitir elegir otro. Importar SHALL advertir antes de descartar las filas pendientes de retirar del grid.

#### Scenario: Apertura de la ventana de importación

- **WHEN** el usuario pulsa «Importar» en Revocar accesos
- **THEN** se abre la ventana que pide un archivo `.xlsx` o CSV, con el encabezado exigido y la explicación de `ALL`

#### Scenario: Importar con filas pendientes en el grid

- **WHEN** el usuario pulsa «Importar» con filas pendientes de retirar
- **THEN** la pantalla le advierte que las pendientes se descartarán y espera su respuesta

### Requirement: Revisión en tabla de las revocaciones importadas

Al terminar la validación, la pantalla SHALL sustituir los filtros y el grid por un resumen de la importación y una tabla de revisión con todas las filas ya expandidas: principal, objeto, privilegio, estado (ejecutable, bloqueada o error de validación) y motivo. SHALL ofrecer descartar la importación y volver al modo por filtros.

#### Scenario: Importación con una fila ALL

- **WHEN** termina la validación de un archivo de 10 filas en el que una es `ALL` con tres privilegios
- **THEN** la tabla muestra 12 filas y el resumen indica 10 filas leídas y 12 privilegios a retirar

#### Scenario: Revisión con los tres estados

- **WHEN** la importación tiene filas ejecutables, bloqueadas por falta de autoridad y con error de validación
- **THEN** la tabla muestra los tres grupos con su motivo y sus totales

#### Scenario: Descartar la importación

- **WHEN** el usuario descarta la importación
- **THEN** la pantalla vuelve al modo por filtros y grid, sin revocar nada

#### Scenario: Expansión por encima del máximo

- **WHEN** las filas expandidas superan el máximo de ítems por lote
- **THEN** la pantalla no muestra la revisión e indica el máximo y cuántos ítems resultarían

### Requirement: Confirmación de una revocación importada

La tabla de revisión SHALL ofrecer la acción «Retirar N privilegios», con N igual a las filas ejecutables, deshabilitada si no hay ninguna. La confirmación SHALL ser explícita, con la opción segura enfocada, y SHALL exigir escribir la cantidad cuando N alcance el umbral de confirmación reforzada. La lista de privilegios SHALL ser la propia tabla, no un diálogo aparte.

#### Scenario: Importación de 80 privilegios ejecutables

- **WHEN** el usuario pulsa «Retirar 80 privilegios» con un umbral de 10
- **THEN** la pantalla exige escribir 80 antes de habilitar la confirmación

#### Scenario: Respuesta No

- **WHEN** el usuario no confirma
- **THEN** no se revoca nada y la revisión se conserva

#### Scenario: Sin filas ejecutables

- **WHEN** ninguna fila de la importación es ejecutable
- **THEN** la acción de retirar está deshabilitada

### Requirement: Quitar las filas con errores y descargar errores al revocar

Junto a la revisión de una revocación importada, la pantalla SHALL ofrecer quitar de una vez las filas con error o bloqueadas y la acción «Descargar errores», en el formato del archivo importado con la columna `motivo`. La descarga SHALL seguir disponible después de quitarlas y después de ejecutar el lote.

#### Scenario: Descarga de errores

- **WHEN** el usuario pulsa «Descargar errores» en una importación con dos filas con error y una bloqueada
- **THEN** el navegador descarga un archivo con esas tres filas y su motivo

#### Scenario: Importación sin errores

- **WHEN** ninguna fila tiene error ni está bloqueada
- **THEN** la descarga de errores no se ofrece

### Requirement: Resultado de una revocación importada

Tras ejecutar, la tabla de revisión SHALL mostrar el resultado de cada fila (revocado, fallido, privilegios insuficientes, ya no vigente o sin ejecutar) con su motivo y los totales por resultado, en el orden de la revisión.

#### Scenario: Lote importado con resultado mixto

- **WHEN** un lote importado de 120 privilegios termina con 117 revocados, 2 fallidos y 1 ya no vigente
- **THEN** la tabla muestra el resultado de las 120 filas y los totales 117, 2 y 1

### Requirement: Clasificación por tramos de las filas pendientes del grid

Cuando las filas pendientes de retirar del grid superen el tamaño de tramo, la pantalla SHALL obtener su clasificación previa por tramos mostrando el avance, y SHALL abrir el mensaje de confirmación solo cuando todos hayan terminado. Si un tramo falla, SHALL NO abrir el mensaje y SHALL ofrecer reintentar.

#### Scenario: 120 filas pendientes

- **WHEN** el usuario pulsa «Retirar 120 privilegios»
- **THEN** la pantalla muestra el avance de la clasificación y abre un único mensaje de confirmación con las 120 filas al terminar

#### Scenario: Tramo de clasificación fallido

- **WHEN** falla uno de los tramos de la clasificación
- **THEN** el mensaje de confirmación no se abre y la pantalla ofrece reintentar
