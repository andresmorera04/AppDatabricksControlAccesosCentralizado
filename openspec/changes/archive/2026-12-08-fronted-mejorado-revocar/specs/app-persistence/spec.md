# Spec Delta

## ADDED Requirements

### Requirement: Evolución idempotente de columnas

El sistema SHALL poder añadir columnas a una tabla existente de la aplicación al inicializar la persistencia, de forma idempotente: si la columna no existe se añade como anulable; si ya existe, la inicialización completa sin error. Añadir columnas SHALL conservar intactos los registros existentes y las propiedades delta de la tabla.

#### Scenario: Columna nueva sobre tabla con datos

- **WHEN** se inicializa la persistencia y una tabla existente con datos no tiene una columna declarada
- **THEN** el sistema añade la columna, los registros previos permanecen consultables y la columna nueva aparece sin valor en ellos

#### Scenario: Re-ejecución con la columna ya presente

- **WHEN** se inicializa la persistencia y la columna ya existe
- **THEN** la inicialización completa sin error y sin modificar la tabla

#### Scenario: Propiedades delta conservadas

- **WHEN** se añade una columna a una tabla de la aplicación
- **THEN** la tabla conserva liquid clustering, change data feed, optimizeWrite y autoCompact

#### Scenario: Fallo al evolucionar la tabla

- **WHEN** la identidad no tiene privilegios para modificar la tabla
- **THEN** el sistema reporta un error explícito y controlado que indica la tabla y la causa
