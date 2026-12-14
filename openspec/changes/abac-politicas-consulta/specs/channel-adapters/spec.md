# Spec Delta

## ADDED Requirements

### Requirement: Canal de lectura de políticas ABAC

El sistema SHALL disponer de un canal del plano de datos para leer políticas ABAC mediante Databricks SQL: listar las definidas sobre un objeto, listar las efectivas sobre una tabla y leer el detalle de una política. El canal SHALL ejecutar con la credencial del usuario llamante y SHALL devolver resultados estructurados, sin que quien lo usa conozca las sentencias.

#### Scenario: Listado de las políticas de un objeto

- **WHEN** se piden al canal las políticas definidas sobre un esquema
- **THEN** el canal devuelve una entrada por política con su nombre, su tipo, el objeto y su comentario

#### Scenario: Detalle de una política

- **WHEN** se pide al canal el detalle de una política
- **THEN** el canal devuelve sus propiedades con nombres normalizados, con independencia del orden y de los espacios con que el sistema las reporta

### Requirement: Nombres seguros en las sentencias de políticas

El canal SHALL construir sus sentencias a partir de nombres validados y delimitados, de modo que el nombre de un objeto o de una política nunca pueda alterar la sentencia. Un nombre que no supere la validación SHALL rechazarse antes de ejecutar.

#### Scenario: Nombre con caracteres especiales

- **WHEN** se consulta un objeto cuyo nombre contiene un guion o un espacio
- **THEN** el canal lo delimita y la consulta se ejecuta sobre ese objeto

#### Scenario: Nombre que intenta alterar la sentencia

- **WHEN** llega un nombre de política con un delimitador de cierre y texto adicional
- **THEN** el canal lo rechaza sin ejecutar ninguna sentencia

### Requirement: Errores del canal de políticas identificables

El canal de políticas SHALL distinguir, sin propagar excepciones, al menos estos resultados: política inexistente, objeto inexistente, privilegios insuficientes y fallo del workspace, conservando el detalle del error original.

#### Scenario: Política inexistente

- **WHEN** se pide el detalle de una política que no existe
- **THEN** el canal devuelve un resultado de política inexistente

#### Scenario: Privilegios insuficientes

- **WHEN** el sistema rechaza la lectura por falta de privilegios
- **THEN** el canal devuelve un resultado de privilegios insuficientes con el detalle del error

### Requirement: Canal de políticas simulable

El canal de políticas SHALL tener una implementación simulada con el mismo contrato, que permita probar la consulta sin un workspace, incluidos sus fallos.

#### Scenario: Prueba sin workspace

- **WHEN** una prueba usa el canal simulado con dos políticas cargadas
- **THEN** el listado y el detalle responden con esas políticas sin ejecutar ninguna operación externa
