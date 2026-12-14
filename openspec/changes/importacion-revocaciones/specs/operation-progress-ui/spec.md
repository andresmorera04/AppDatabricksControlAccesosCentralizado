# Spec Delta

## ADDED Requirements

### Requirement: Ventana de progreso en la revocación

Mientras se aplica una revocación, desde el grid o importada, la interfaz SHALL mostrar la ventana de progreso con una etiqueta que indique que se está aplicando, con el mismo comportamiento que en el otorgamiento: avance por tramos, modo indeterminado para un solo tramo, detener después del tramo en curso, fallo de un tramo y cierre al terminar.

#### Scenario: Revocación de un lote de varios tramos

- **WHEN** el usuario confirma la revocación de 120 privilegios y termina el primer tramo
- **THEN** la ventana muestra «50 de 120» y «Tramo 2 de 3»

#### Scenario: Revocación de una sola fila del grid

- **WHEN** el usuario confirma la revocación de un privilegio
- **THEN** la ventana muestra la barra en modo indeterminado hasta que llega el resultado

### Requirement: Avance medido sobre los ítems expandidos

En una revocación importada, el total de la barra SHALL ser la cantidad de privilegios ya expandidos, no la de filas del archivo.

#### Scenario: Archivo con filas ALL

- **WHEN** se confirma una importación de 10 filas que se expandieron en 64 privilegios
- **THEN** la ventana cuenta el avance sobre 64
