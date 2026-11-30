# Spec Delta

## ADDED Requirements

### Requirement: Privilegios disponibles de forma general

La matriz SHALL declarar solo privilegios disponibles de forma general: los privilegios en Beta SHALL NO ofrecerse ni validarse como compatibles. Mientras estén en Beta, `INSERT`, `UPDATE` y `DELETE` SHALL NO ser válidos en ningún tipo de objeto, y las escrituras se otorgan con `MODIFY`. La matriz de catálogo SHALL incluir `EXTERNAL USE SCHEMA`.

#### Scenario: Opciones de un objeto que admite escritura

- **WHEN** se solicitan los privilegios seleccionables de catálogo, esquema, tabla delta o streaming table
- **THEN** la lista incluye `MODIFY` y no incluye `INSERT`, `UPDATE` ni `DELETE`

#### Scenario: Solicitud de un privilegio en Beta

- **WHEN** se valida `INSERT`, `UPDATE` o `DELETE` contra un tipo de objeto de datos
- **THEN** la matriz responde que la combinación es inválida y el mensaje lista los privilegios válidos del tipo

#### Scenario: Uso externo de esquemas desde el catálogo

- **WHEN** se solicitan los privilegios seleccionables del tipo catálogo
- **THEN** la lista incluye `EXTERNAL USE SCHEMA`
