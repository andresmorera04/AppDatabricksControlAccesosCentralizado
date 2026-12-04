# Spec Delta

## ADDED Requirements

### Requirement: Privilegios seleccionables de un grupo de tipos

La matriz SHALL poder devolver, para un grupo de tipos de objeto, la unión de los privilegios válidos de los tipos que lo componen, sin repeticiones y sin privilegios de tipos ajenos al grupo. La validación de compatibilidad SHALL seguir haciéndose por el tipo real de cada objeto: que un privilegio figure en la unión del grupo SHALL NO hacerlo válido para un tipo del grupo que no lo declara.

#### Scenario: Unión de privilegios de Tablas / Vistas

- **WHEN** se solicitan los privilegios seleccionables del grupo «Tablas / Vistas»
- **THEN** la matriz devuelve la unión de los privilegios de tabla delta, streaming table, vista SQL y vista materializada, cada uno una sola vez

#### Scenario: Sin privilegios de otros tipos

- **WHEN** se solicitan los privilegios seleccionables del grupo «Tablas / Vistas»
- **THEN** la lista no incluye privilegios exclusivos de catálogos, volúmenes ni tipos del plano de control

#### Scenario: Privilegio de la unión inválido para una variante

- **WHEN** se valida contra el tipo vista SQL un privilegio que figura en la unión del grupo pero que la matriz no declara para vistas SQL
- **THEN** la matriz responde que la combinación es inválida y el mensaje lista los privilegios válidos de vista SQL

#### Scenario: Grupo de un solo tipo

- **WHEN** se solicitan los privilegios seleccionables de un tipo que forma un grupo por sí mismo
- **THEN** la matriz devuelve exactamente los privilegios válidos de ese tipo
