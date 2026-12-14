# Spec Delta

## ADDED Requirements

### Requirement: Ventana de progreso en las operaciones sobre políticas

Mientras se crea, modifica, elimina o revierte una política, la interfaz SHALL mostrar la ventana de progreso con una etiqueta que indique que se está aplicando. La barra SHALL mostrarse en modo indeterminado y la ventana SHALL indicar el paso en curso: aplicar el cambio o verificar la lectura. La ventana SHALL NO ofrecer detener la operación.

#### Scenario: Creación de una política

- **WHEN** el usuario confirma la creación de una política
- **THEN** aparece la ventana con la etiqueta «Aplicando», la barra animada sin porcentaje y el paso «Aplicando el cambio»

#### Scenario: Paso de verificación

- **WHEN** la política ya se creó y se está comprobando la lectura de las tablas
- **THEN** la ventana indica el paso «Verificando la lectura»

#### Scenario: Operación terminada

- **WHEN** la operación termina, bien o con error
- **THEN** la ventana se cierra y la pantalla muestra el resultado
