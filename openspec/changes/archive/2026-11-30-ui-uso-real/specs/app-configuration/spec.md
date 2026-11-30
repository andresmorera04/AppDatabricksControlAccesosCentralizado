# Spec Delta

## MODIFIED Requirements

### Requirement: Atributo catalogo

El sistema SHALL exponer `catalogo`, el catálogo de Unity Catalog donde vive el esquema dedicado. El archivo distribuido SHALL definirlo con el valor por defecto `control` y su ausencia SHALL ser un error explícito. Cuando el host del workspace termine en un sufijo declarado en la configuración, el sistema SHALL exponer el catálogo asociado a ese sufijo.

#### Scenario: Lectura del catálogo configurado

- **WHEN** un componente consulta el atributo `catalogo`
- **THEN** el sistema devuelve el valor definido en el archivo de propiedades

#### Scenario: Atributo catalogo ausente

- **WHEN** el archivo de propiedades no define el atributo `catalogo`
- **THEN** el sistema reporta un error explícito que indica el atributo obligatorio faltante

#### Scenario: Catálogo propio de un entorno

- **WHEN** el host del workspace termina en un sufijo que la configuración asocia a otro catálogo
- **THEN** el sistema expone ese catálogo y las bitácoras se escriben en él

#### Scenario: Host sin catálogo propio

- **WHEN** no hay host del workspace o este no termina en ningún sufijo declarado
- **THEN** el sistema expone el catálogo por defecto

#### Scenario: Correspondencia de catálogos mal formada

- **WHEN** la configuración declara la correspondencia de catálogos con sufijos o nombres vacíos o de otro tipo
- **THEN** el sistema reporta un error explícito de configuración y no usa valor alguno
