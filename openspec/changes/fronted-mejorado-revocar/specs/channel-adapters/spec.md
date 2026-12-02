# Spec Delta

## ADDED Requirements

### Requirement: Contrato de revocación por canal

Cada canal SHALL exponer una operación de revocación que reciba un ítem ya validado (principal, privilegio, objeto) y devuelva un resultado por ítem con estado `revocado`, `fallido` o `privilegios_insuficientes`, sin propagar excepciones al llamador. La revocación SHALL retirar únicamente el privilegio del ítem y SHALL conservar los demás privilegios del mismo principal y los de los demás principals sobre el objeto.

#### Scenario: Revocación exitosa por contrato

- **WHEN** un canal recibe un ítem válido y lo revoca sin errores
- **THEN** el canal devuelve un resultado por ítem con estado `revocado`

#### Scenario: Fallo de revocación reportado por contrato

- **WHEN** un canal recibe un ítem válido pero la revocación falla (por ejemplo, el objeto no existe)
- **THEN** el canal devuelve un resultado por ítem con estado `fallido` y el detalle del error, sin propagar la excepción

#### Scenario: Permiso denegado al revocar

- **WHEN** el sistema externo responde con permiso denegado para el ejecutor de la revocación
- **THEN** el canal devuelve el resultado con estado `privilegios_insuficientes`, distinguible de un fallo genérico

#### Scenario: Otros permisos intactos en el plano de control

- **WHEN** se revoca el permiso de un principal sobre un objeto del plano de control que tiene permisos de otros principals
- **THEN** los permisos de los demás principals permanecen sin cambios

#### Scenario: Canal simulado de revocación

- **WHEN** el flujo de revocación se ejecuta contra una implementación simulada configurada para éxito o para permiso denegado
- **THEN** el ítem reporta `revocado` o `privilegios_insuficientes` sin conexión a sistema externo alguno

### Requirement: Privilegios directos distinguibles de los heredados

Al listar los privilegios vigentes de un objeto, cada canal SHALL permitir distinguir los otorgados directamente sobre ese objeto de los heredados, de modo que la verificación de una revocación y el inventario operen solo sobre los directos.

#### Scenario: Listado del plano de datos con herencia

- **WHEN** se listan los privilegios vigentes de una tabla que hereda un otorgamiento del catálogo
- **THEN** el listado permite distinguir el privilegio heredado de los otorgados directamente en la tabla

#### Scenario: Listado del plano de control con herencia

- **WHEN** se listan los permisos de un SQL warehouse que tiene entradas heredadas
- **THEN** el listado permite distinguir las entradas heredadas de las directas
