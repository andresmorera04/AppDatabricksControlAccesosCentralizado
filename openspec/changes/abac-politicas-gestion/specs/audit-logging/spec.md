# Spec Delta

## ADDED Requirements

### Requirement: Registro de los cambios sobre políticas ABAC

Cada creación, modificación, eliminación y reversión de una política ABAC SHALL registrarse en la bitácora de eventos con datos consultables por campo: la operación, el nombre de la política, su tipo, el objeto con su nombre completo y su tipo, el usuario que la provoca, el resultado y la marca de tiempo, además de la sentencia ejecutada. Añadir estos datos SHALL NO alterar los eventos ya registrados.

#### Scenario: Creación registrada

- **WHEN** se crea una política
- **THEN** la bitácora registra un evento con la operación crear política, su nombre, su tipo, el objeto, el usuario llamante, el resultado y la sentencia

#### Scenario: Modificación registrada con la definición anterior

- **WHEN** se modifica una política
- **THEN** el evento conserva además la sentencia equivalente a la definición anterior, de modo que pueda restaurarse

#### Scenario: Reversión registrada

- **WHEN** el usuario revierte una política que dejó una tabla sin lectura
- **THEN** la bitácora registra el evento de la reversión, relacionado con el del cambio revertido

#### Scenario: Consulta por objeto

- **WHEN** se consultan los eventos de un objeto
- **THEN** los cambios de sus políticas pueden obtenerse filtrando por el campo de objeto y por la operación

### Requirement: Cambios de políticas no completados registrados

Un cambio sobre una política que no se completa SHALL registrarse con su resultado y su motivo: ya existía, ya no existe, privilegios insuficientes, bloqueado por columnas ambiguas en la confirmación o fallido. Los errores SHALL registrarse además en la bitácora de errores con el usuario llamante y el detalle estructurado.

#### Scenario: Creación rechazada por privilegios

- **WHEN** Databricks rechaza una creación por falta de privilegios
- **THEN** la bitácora de eventos registra la creación con el resultado privilegios insuficientes y la bitácora de errores registra el detalle

#### Scenario: Previsualización bloqueada

- **WHEN** una previsualización se bloquea por columnas ambiguas y el usuario no llega a confirmar
- **THEN** no se registra ningún evento de cambio de política

### Requirement: Lectura que queda impedida registrada

Cuando la verificación posterior detecte que una tabla dejó de poder leerse por una política, la bitácora de eventos SHALL registrarlo con la política, la tabla y el usuario, haya o no reversión.

#### Scenario: Tabla sin lectura y sin reversión

- **WHEN** una política deja una tabla sin lectura y el usuario decide no revertir
- **THEN** la bitácora conserva un evento que relaciona la política con la tabla afectada
