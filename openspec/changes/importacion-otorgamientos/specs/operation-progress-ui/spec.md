# Spec Delta

## Purpose

Define la ventana emergente de progreso que la aplicación muestra mientras aplica cambios de acceso, para que el usuario vea en todo momento que la operación sigue en curso y cuánto falta.

## ADDED Requirements

### Requirement: Ventana emergente mientras se aplica una operación

Mientras se aplica un otorgamiento, manual o importado, la interfaz SHALL mostrar una ventana emergente con una etiqueta que indique que se está aplicando y una barra de progreso. La ventana SHALL aparecer al confirmar y SHALL permanecer visible hasta que la operación termine, se detenga o falle.

#### Scenario: Confirmación de un otorgamiento

- **WHEN** el usuario confirma un otorgamiento
- **THEN** aparece la ventana emergente con la etiqueta «Aplicando» y la barra de progreso

#### Scenario: Operación terminada

- **WHEN** termina el último tramo del lote
- **THEN** la ventana se cierra y la pantalla muestra el reporte por ítem

### Requirement: Avance enlazado con los tramos

Para un lote de más de un tramo, la barra SHALL avanzar cada vez que un tramo termina y la ventana SHALL mostrar los ítems procesados sobre el total, el tramo en curso sobre el total de tramos y el porcentaje. El avance SHALL corresponder a ítems realmente procesados; la interfaz SHALL NO mostrar un avance estimado.

#### Scenario: Lote de varios tramos

- **WHEN** termina el tercer tramo de un lote de 500 ítems en tramos de 50
- **THEN** la ventana muestra «150 de 500», «Tramo 4 de 10» y un 30 %

#### Scenario: Tramo en curso

- **WHEN** un tramo está en ejecución y aún no ha respondido
- **THEN** la barra conserva el avance del último tramo terminado y muestra una animación que indica actividad

### Requirement: Modo indeterminado

Para una operación de un solo tramo, la barra SHALL mostrarse en modo indeterminado, animada y sin porcentaje, hasta que la operación responda.

#### Scenario: Lote de un solo tramo

- **WHEN** el usuario confirma un lote de 20 ítems
- **THEN** la ventana muestra la barra animada sin porcentaje ni número de tramo hasta que llega el resultado

### Requirement: Ventana no descartable mientras aplica

Mientras una operación está en curso, la ventana SHALL NO cerrarse con la tecla Escape ni al pulsar fuera de ella, SHALL retener el foco, y la interfaz SHALL avisar al usuario si intenta cerrar o recargar la pestaña.

#### Scenario: Escape durante la aplicación

- **WHEN** el usuario pulsa Escape con un tramo en curso
- **THEN** la ventana sigue abierta y la operación continúa

#### Scenario: Cierre de la pestaña con un lote en curso

- **WHEN** el usuario intenta cerrar la pestaña con un lote en curso
- **THEN** el navegador le pide confirmación antes de salir

### Requirement: Detener después del tramo en curso

En un lote de más de un tramo, la ventana SHALL ofrecer la acción «Detener después de este tramo». Al usarla, el tramo en curso SHALL terminar, los tramos siguientes SHALL NO enviarse y la pantalla SHALL mostrar un reporte parcial con lo aplicado y lo que quedó sin ejecutar. La acción SHALL NO interrumpir un tramo a la mitad.

#### Scenario: Detención solicitada durante el tercer tramo

- **WHEN** el usuario pulsa «Detener después de este tramo» mientras se ejecuta el tercer tramo de diez
- **THEN** el tercer tramo termina, no se envía el cuarto y el reporte muestra los ítems de los tres primeros tramos con su resultado y los restantes como «sin ejecutar»

#### Scenario: Lote de un solo tramo

- **WHEN** la operación tiene un solo tramo
- **THEN** la ventana no ofrece la acción de detener

### Requirement: Fallo de un tramo

Cuando un tramo no puede completarse por un fallo de comunicación o del servicio, la barra SHALL detenerse y la ventana SHALL explicar el fallo y ofrecer «Reintentar» y «Detener». Reintentar SHALL NO aplicar dos veces un ítem ya aplicado. Detener SHALL mostrar el reporte parcial.

#### Scenario: Fallo de red en un tramo

- **WHEN** la petición de un tramo falla por un error de red
- **THEN** la ventana muestra el fallo con las acciones «Reintentar» y «Detener», y no se envían más tramos

#### Scenario: Reintento de un tramo que sí se había aplicado

- **WHEN** el usuario reintenta un tramo cuya respuesta se perdió pero que el servidor ya había ejecutado
- **THEN** recibe el resultado de ese tramo sin que sus ítems se apliquen de nuevo, y el lote continúa

#### Scenario: Detener tras un fallo

- **WHEN** el usuario elige «Detener» después de un fallo
- **THEN** la ventana se cierra y el reporte muestra lo aplicado y lo que quedó sin ejecutar

### Requirement: Progreso al preparar la revisión

Cuando la previsualización de un lote se obtiene en más de un tramo, la interfaz SHALL mostrar la misma ventana con una etiqueta que indique que se está preparando la revisión y el avance por ítems, hasta que todos los tramos estén clasificados.

#### Scenario: Previsualización de un lote grande

- **WHEN** el usuario pide previsualizar un lote de 500 ítems y han respondido tres tramos
- **THEN** la ventana muestra «Preparando la revisión» y «150 de 500»

### Requirement: Ventana accesible y en español

La ventana de progreso SHALL exponer su avance a las tecnologías de asistencia, anunciar los cambios de tramo, el fallo y el final, respetar la preferencia de reducir el movimiento y presentar todos sus textos en español.

#### Scenario: Lector de pantalla

- **WHEN** un usuario con lector de pantalla confirma un lote de varios tramos
- **THEN** el lector anuncia la etiqueta de la operación y el avance al terminar cada tramo

#### Scenario: Movimiento reducido

- **WHEN** el sistema del usuario pide reducir el movimiento
- **THEN** la barra no muestra animaciones y sigue informando el avance

### Requirement: Aspecto de la barra según la marca visual

La ventana y la barra SHALL seguir el estilo de la aplicación y tomar su aspecto de la marca visual configurada, sin colores ni formas embebidos.

#### Scenario: Aspecto por defecto

- **WHEN** la configuración no personaliza la barra
- **THEN** la barra usa el color primario de la aplicación y el resto de valores por defecto

#### Scenario: Aspecto personalizado

- **WHEN** la configuración define otro color de relleno y una forma recta y se reinicia la aplicación
- **THEN** la barra se muestra con ese color y esa forma
