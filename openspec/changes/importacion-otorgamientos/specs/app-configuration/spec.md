# Spec Delta

## ADDED Requirements

### Requirement: Tope de ítems por lote y tamaño de tramo configurables

El archivo de propiedades SHALL definir el tope de ítems por lote y el tamaño de tramo. La aplicación SHALL rechazar al arrancar, con un error explícito que nombre el atributo, un valor ausente, no entero o menor que uno, y un tamaño de tramo mayor que el tope de ítems.

#### Scenario: Valores entregados con el change

- **WHEN** la aplicación arranca con el archivo de propiedades entregado
- **THEN** el tope de ítems por lote es 500 y el tamaño de tramo es 50

#### Scenario: Tamaño de tramo inválido

- **WHEN** el tamaño de tramo es cero, negativo o no es un entero
- **THEN** la aplicación reporta un error explícito que nombra el atributo y no arranca con un valor por defecto

#### Scenario: Cambio del tamaño de tramo

- **WHEN** se edita el tamaño de tramo en el archivo de propiedades y se reinicia la aplicación
- **THEN** los lotes se dividen con el nuevo tamaño, sin redesplegar

### Requirement: Reglas de lote entregadas a la interfaz

La aplicación SHALL entregar a la interfaz el tope de ítems por lote, el tamaño de tramo y el máximo de filas por petición de validación tal como están configurados. La interfaz SHALL NO contener esos valores.

#### Scenario: Interfaz tras un cambio de configuración

- **WHEN** se cambia el tope de ítems por lote y se reinicia la aplicación
- **THEN** la interfaz avisa del exceso de filas con el nuevo tope sin haberse recompilado
