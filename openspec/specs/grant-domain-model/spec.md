# grant-domain-model Specification

## Purpose

Define el vocabulario único del sistema de grants: principals, objetos securables tipados por plano (datos/control), privilegios, solicitudes de grant con cardinalidad 1 a 1 y resultados por ítem. Todos los cambios posteriores (C2 a C10) construyen sobre este modelo.

## Requirements

### Requirement: Representación de principals

El sistema SHALL representar a todo principal (entidad que recibe o pierde privilegios) con un identificador único y un tipo que será uno de: usuario, grupo o service principal. Un valor de tipo fuera de esa enumeración será rechazado.

#### Scenario: Principal de usuario válido

- **WHEN** se registra el principal `usuario_demo` con tipo `usuario`
- **THEN** el sistema acepta el principal y lo identifica por su identificador y su tipo

#### Scenario: Tipo de principal no soportado

- **WHEN** se registra un principal con tipo no perteneciente a la enumeración (usuario, grupo, service principal)
- **THEN** el sistema rechaza el principal con un error explícito que indica el tipo recibido y los tipos válidos

#### Scenario: Principal sin identificador

- **WHEN** se registra un principal cuyo identificador está vacío o es nulo
- **THEN** el sistema rechaza el principal con un error explícito

### Requirement: Representación de objetos securables tipados

El sistema SHALL representar a todo objeto securable con: un tipo de objeto de la enumeración soportada por el sistema, su plano (datos o control) derivado del tipo, y su identificación completa (por ejemplo, nombre calificado del objeto). Un tipo de objeto no soportado será rechazado.

#### Scenario: Objeto del plano de datos

- **WHEN** se registra un objeto de tipo `catalogo` (perteneciente al plano de datos)
- **THEN** el sistema acepta el objeto y lo clasifica automáticamente en el plano de datos

#### Scenario: Objeto del plano de control

- **WHEN** se registra un objeto de tipo `sql_warehouse` (perteneciente al plano de control)
- **THEN** el sistema acepta el objeto y lo clasifica automáticamente en el plano de control

#### Scenario: Tipo de objeto no soportado

- **WHEN** se registra un objeto cuyo tipo no pertenece a la enumeración de tipos soportados
- **THEN** el sistema rechaza el objeto con un error explícito que indica el tipo recibido y la lista de tipos soportados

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

### Requirement: Resultado por ítem

El sistema SHALL producir un resultado por cada ítem procesado (par principal-privilegio-objeto), con un estado final que será uno de: otorgado, revocado, fallido o privilegios insuficientes, junto con el detalle del ítem procesado y, cuando aplique, el detalle del error ocurrido. El estado `otorgado` SHALL usarse solo en operaciones de otorgamiento y el estado `revocado` solo en operaciones de revocación.

#### Scenario: Ítem otorgado

- **WHEN** un ítem de grant se procesa y el canal de ejecución confirma el otorgamiento
- **THEN** el resultado del ítem registra el estado `otorgado` con la referencia completa al principal, privilegio y objeto

#### Scenario: Ítem fallido

- **WHEN** un ítem de grant se procesa y el canal de ejecución reporta un error
- **THEN** el resultado del ítem registra el estado `fallido` con el detalle del error ocurrido

#### Scenario: Ítem con privilegios insuficientes

- **WHEN** un ítem de grant se procesa y el ejecutor carece de privilegios para otorgarlo
- **THEN** el resultado del ítem registra el estado `privilegios_insuficientes` con el detalle de la causa

#### Scenario: Ítem revocado

- **WHEN** un ítem de revocación se procesa y se verifica que el privilegio dejó de estar vigente
- **THEN** el resultado del ítem registra el estado `revocado` con la referencia completa al principal, privilegio y objeto

#### Scenario: Revocación que nunca se reporta como otorgado

- **WHEN** una operación de revocación termina sin error
- **THEN** el estado del resultado es `revocado` y no `otorgado`

#### Scenario: Estado no soportado

- **WHEN** se intenta registrar un resultado con un estado fuera de la enumeración
- **THEN** el sistema lo rechaza con un error explícito que indica el estado recibido y los estados válidos

### Requirement: Normalización de identificadores de objetos

El sistema SHALL normalizar la identificación de un objeto securable de forma que dos referencias al mismo objeto con distinta escritura (por ejemplo, mayúsculas/minúsculas en componentes del nombre calificado) se resuelvan al mismo objeto dentro de una misma solicitud y de sus resultados.

#### Scenario: Dos referencias al mismo catálogo

- **WHEN** una referencia usa `Control` y otra usa `control` para el mismo catálogo dentro del procesamiento de una solicitud
- **THEN** el sistema las trata como el mismo objeto securable en la validación y en el reporte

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
