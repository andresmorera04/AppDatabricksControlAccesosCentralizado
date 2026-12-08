# Spec Delta

## ADDED Requirements

### Requirement: Resolución de objetos sin tipo indicado

El sistema SHALL poder resolver nombres de objetos sin que se indique su tipo, comprobando cada nombre contra todos los tipos de objeto cuyo formato corresponde a su cantidad de partes. El resultado SHALL ser válido, con el objeto y su tipo real, cuando coincide con un único objeto; ambiguo, con los candidatos y el tipo de cada uno, cuando coincide con objetos de más de un tipo; e inexistente cuando no coincide con ninguno.

#### Scenario: Nombre de tres partes que es una tabla

- **WHEN** se resuelve `ventas.core.clientes` sin indicar tipo y existe una tabla con ese nombre, pero no un volumen ni un modelo de ML
- **THEN** el resultado es válido, con el objeto y su tipo real de tabla

#### Scenario: Nombre de dos partes

- **WHEN** se resuelve `ventas.core` sin indicar tipo y existe ese esquema
- **THEN** el resultado es válido, con el esquema

#### Scenario: Nombre simple que coincide con objetos de tipos distintos

- **WHEN** se resuelve un nombre simple que corresponde a un catálogo y a un SQL warehouse
- **THEN** el resultado es ambiguo y lista los dos candidatos, cada uno con su tipo

#### Scenario: Nombre que no coincide con ningún tipo

- **WHEN** se resuelve sin indicar tipo un nombre bien formado que no corresponde a ningún objeto visible
- **THEN** el resultado es inexistente

### Requirement: Reglas comunes en la resolución sin tipo

La resolución sin tipo SHALL aplicar las mismas reglas de normalización, de máximo de nombres por operación y de visibilidad del llamante que la resolución con tipo. Un nombre cuya cantidad de partes no corresponde a ningún tipo, o con una parte vacía, SHALL devolverse como formato inválido. Cuando la comprobación de algún tipo falla y los demás no encuentran el nombre, SHALL devolverse como no verificable y SHALL NO presentarse como inexistente.

#### Scenario: Cantidad de partes que no corresponde a ningún tipo

- **WHEN** se resuelve sin indicar tipo un nombre de cuatro partes
- **THEN** el resultado es formato inválido e indica los formatos admitidos

#### Scenario: Objeto que el llamante no puede ver

- **WHEN** se resuelve sin indicar tipo el nombre de una tabla existente que el llamante no puede ver
- **THEN** el resultado es inexistente y no revela que la tabla existe

#### Scenario: Fallo al comprobar uno de los tipos

- **WHEN** la comprobación de uno de los tipos compatibles falla por un error del workspace y los demás no encuentran el nombre
- **THEN** el resultado es no verificable con su motivo, y los demás nombres de la lista conservan su propio resultado

#### Scenario: Lista por encima del máximo

- **WHEN** se solicita resolver sin tipo más nombres que el máximo configurado por operación
- **THEN** el sistema rechaza la solicitud indicando el máximo y la cantidad recibida, sin consultar el workspace
