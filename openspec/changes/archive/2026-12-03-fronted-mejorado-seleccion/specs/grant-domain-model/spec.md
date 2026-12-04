# Spec Delta

## MODIFIED Requirements

### Requirement: Solicitud de grant cardinalidad 1 a 1

El sistema SHALL aceptar una solicitud de grant compuesta exactamente por: un principal, uno o más privilegios y un objeto (cardinalidad 1 a 1), unidad interna de ejecución de todo grant. Las cardinalidades 1 a N, N a 1 y N a M de un mismo tipo de objeto se aceptan como solicitudes por lote (capability `batch-grant-operations`) normalizadas a ítems atómicos 1 a 1. Una solicitud N a M con objetos de tipos distintos se rechaza con mensaje explícito antes de cualquier ejecución.

#### Scenario: Solicitud válida

- **WHEN** se crea una solicitud con un principal, dos privilegios y un objeto
- **THEN** el sistema acepta la solicitud y la deja lista para su procesamiento

#### Scenario: Solicitud sin privilegios

- **WHEN** se crea una solicitud cuya lista de privilegios está vacía
- **THEN** el sistema rechaza la solicitud con un error explícito antes de ejecutar cualquier operación

#### Scenario: Solicitud con cardinalidad 1 a N

- **WHEN** se crea una solicitud con un principal, uno o más privilegios y varios objetos
- **THEN** el sistema la acepta como solicitud por lote, lista para su normalización en ítems atómicos 1 a 1

#### Scenario: Solicitud con cardinalidad N a 1

- **WHEN** se crea una solicitud con varios principals, uno o más privilegios y un objeto
- **THEN** el sistema la acepta como solicitud por lote, lista para su normalización en ítems atómicos 1 a 1

#### Scenario: Solicitud con cardinalidad N a M

- **WHEN** se crea una solicitud con varios principals y varios objetos que pertenecen todos a un mismo tipo de objeto
- **THEN** el sistema la acepta como solicitud por lote, lista para su normalización en ítems atómicos 1 a 1

#### Scenario: Solicitud con cardinalidad N a M de tipos distintos

- **WHEN** se crea una solicitud que involucra varios principals y varios objetos de tipos de objeto distintos
- **THEN** el sistema rechaza la solicitud con un mensaje explícito que indica que una solicitud N a M admite un único tipo de objeto y nombra los tipos recibidos

## ADDED Requirements

### Requirement: Grupo de tipos de objeto

El sistema SHALL definir grupos de tipos de objeto que, para la selección y para la regla de un único tipo por solicitud, se tratan como un mismo tipo. El grupo «Tablas / Vistas» SHALL contener tabla delta, streaming table, vista SQL y vista materializada. Todo tipo que no pertenezca a un grupo SHALL formar un grupo por sí mismo. La pertenencia a un grupo SHALL NO cambiar el tipo real de cada objeto ni su plano.

#### Scenario: Tipos de un mismo grupo

- **WHEN** se compara una tabla delta con una vista materializada para la regla de un único tipo
- **THEN** el sistema las considera del mismo tipo de objeto

#### Scenario: Tipos de grupos distintos

- **WHEN** se compara una tabla delta con un volumen
- **THEN** el sistema las considera de tipos de objeto distintos

#### Scenario: Tipo real conservado

- **WHEN** un objeto pertenece al grupo «Tablas / Vistas»
- **THEN** el objeto conserva su tipo real (por ejemplo, vista SQL) y su plano de datos en la validación, la ejecución y el reporte
