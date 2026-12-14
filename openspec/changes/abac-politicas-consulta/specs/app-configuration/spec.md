# Spec Delta

## ADDED Requirements

### Requirement: Configuración del módulo de políticas ABAC

El archivo de propiedades SHALL definir, para el módulo de políticas ABAC, los tipos de objeto admitidos, el máximo de detalles por operación, la ubicación del registro de governed tags y las rutas de sus operaciones. La aplicación SHALL rechazar al arrancar, con un error explícito que nombre el atributo, un valor ausente o no válido.

#### Scenario: Máximo de detalles no válido

- **WHEN** el máximo de detalles por operación es cero o no es un entero
- **THEN** la aplicación reporta un error explícito que nombra el atributo

#### Scenario: Cambio de la ubicación del registro de governed tags

- **WHEN** se cambia en el archivo de propiedades la ubicación del registro de governed tags y se reinicia la aplicación
- **THEN** la aplicación consulta la nueva ubicación como fuente principal, sin cambios de código

#### Scenario: Reglas entregadas a la interfaz

- **WHEN** la interfaz carga el módulo
- **THEN** obtiene de la aplicación los tipos de objeto admitidos y el máximo de detalles, sin tenerlos embebidos
