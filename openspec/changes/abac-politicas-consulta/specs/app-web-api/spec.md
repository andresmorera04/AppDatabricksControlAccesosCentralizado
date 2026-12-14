# Spec Delta

## ADDED Requirements

### Requirement: Operaciones de consulta de políticas ABAC

El servicio SHALL ofrecer operaciones de solo lectura para obtener las políticas de un objeto con su procedencia, el detalle de las políticas indicadas, las governed tags disponibles, los valores asignados de una etiqueta y las funciones disponibles. Todas SHALL exigir la identidad on-behalf-of del usuario y validar sus entradas en el servidor.

#### Scenario: Políticas de un objeto

- **WHEN** la interfaz pide las políticas de una tabla
- **THEN** el servicio responde con la lista de políticas, cada una con su procedencia, y con el estado de la consulta

#### Scenario: Tipo de objeto no admitido

- **WHEN** la interfaz pide las políticas de un objeto de un tipo no admitido
- **THEN** el servicio responde con un error de validación que nombra los tipos admitidos

#### Scenario: Petición sin identidad

- **WHEN** llega una consulta de políticas sin la identidad on-behalf-of
- **THEN** el servicio la rechaza sin consultar el workspace

#### Scenario: Consulta sin efectos

- **WHEN** se invoca cualquier operación de consulta de políticas, etiquetas o funciones
- **THEN** ninguna política, función ni etiqueta resulta creada, modificada o eliminada

### Requirement: Estado de la consulta en la respuesta

Las respuestas de consulta de políticas SHALL indicar por separado el estado de cada parte (propias, heredadas, detalle, etiquetas): consultada, sin permiso o no pudo consultarse, con su motivo. Una parte fallida SHALL NO devolverse como una lista vacía sin estado.

#### Scenario: Heredadas fallidas

- **WHEN** las políticas propias se obtienen y las heredadas fallan
- **THEN** la respuesta contiene las propias, y el estado de las heredadas es «no pudo consultarse» con su motivo

#### Scenario: Etiquetas desde el respaldo

- **WHEN** las governed tags se obtienen de la fuente de respaldo
- **THEN** la respuesta lo indica en su estado
