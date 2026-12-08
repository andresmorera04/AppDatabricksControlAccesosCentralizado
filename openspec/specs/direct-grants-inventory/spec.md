# direct-grants-inventory Specification

## Purpose

Responde qué privilegios directos tiene vigentes un principal, y qué privilegios directos existen sobre un conjunto de objetos, leyendo el estado real de cada plano, indicando el origen de cada privilegio y mostrando a cada llamante únicamente lo que su alcance le permite ver, para que la revocación opere sobre lo que de verdad está en vigor.

## Requirements

### Requirement: Privilegios directos vigentes de un principal

El sistema SHALL devolver, para un principal, sus privilegios directos vigentes sobre los objetos de los tipos que la App gestiona que queden dentro del alcance de visibilidad del llamante, cada uno con principal, objeto con su nombre completo y su tipo, privilegio específico y origen. El detalle SHALL ser granular: una entrada por cada privilegio sobre cada objeto.

#### Scenario: Principal con privilegios en ambos planos

- **WHEN** un llamante con alcance sobre todos esos objetos consulta un usuario que tiene `SELECT` sobre dos tablas y `CAN_USE` sobre un SQL warehouse
- **THEN** el resultado contiene tres entradas, una por cada privilegio sobre cada objeto, con el nombre completo de cada objeto

#### Scenario: Varios privilegios sobre un mismo objeto

- **WHEN** un principal tiene `SELECT` y `MODIFY` sobre una misma tabla que está dentro del alcance del llamante
- **THEN** el resultado contiene dos entradas para esa tabla, una por privilegio

#### Scenario: Principal sin privilegios directos

- **WHEN** se consulta un principal que no tiene privilegios directos dentro del alcance del llamante
- **THEN** el resultado está vacío y lo indica como tal, distinto de un fallo de consulta

### Requirement: Exclusión de los privilegios heredados

El inventario SHALL contener únicamente privilegios otorgados directamente al principal consultado sobre el objeto mostrado. SHALL NO incluir los que el principal obtiene por pertenecer a un grupo, ni los que provienen de un otorgamiento en un objeto contenedor, ni los permisos heredados de la lista de permisos de un objeto del plano de control.

#### Scenario: Usuario con privilegios propios y de grupo

- **WHEN** se consulta un usuario que tiene `SELECT` directo sobre una tabla y pertenece a un grupo con `MODIFY` sobre la misma tabla
- **THEN** el resultado incluye `SELECT` y no incluye `MODIFY`

#### Scenario: Consulta del grupo

- **WHEN** se consulta ese grupo
- **THEN** el resultado incluye `MODIFY` sobre la tabla y no incluye los privilegios directos de sus miembros

#### Scenario: Otorgamiento en el catálogo

- **WHEN** un principal tiene `SELECT` otorgado en un catálogo
- **THEN** el resultado muestra una entrada sobre el catálogo y ninguna sobre las tablas que lo heredan

#### Scenario: Permiso heredado en el plano de control

- **WHEN** un principal figura en los permisos de un SQL warehouse solo por herencia
- **THEN** el resultado no incluye esa entrada

### Requirement: Estado vigente leído del sistema real

El inventario SHALL obtener los privilegios vigentes del sistema real de cada plano: las tablas de privilegios del catálogo `system` para Unity Catalog y el REST API de permisos para los objetos del plano de control. La bitácora de la App SHALL NO usarse para afirmar que un privilegio está vigente.

#### Scenario: Privilegio otorgado por la App y retirado por fuera

- **WHEN** la bitácora registra que la App otorgó un privilegio y ese privilegio fue retirado después por otro medio
- **THEN** el inventario no lo muestra

#### Scenario: Privilegio otorgado por fuera de la App

- **WHEN** un privilegio vigente fue otorgado por un medio distinto de la App y está dentro del alcance del llamante
- **THEN** el inventario lo muestra

#### Scenario: Objeto del plano de control

- **WHEN** se consulta un principal con permisos directos sobre un cómputo, un SQL warehouse, una Databricks App o el uso de tokens que el llamante administra
- **THEN** el inventario los obtiene del REST API de permisos y los muestra

### Requirement: Respaldo entre fuentes

Cuando la fuente principal de un tipo de objeto no esté disponible, no cubra ese tipo o no devuelva al llamante las filas que su alcance le permite ver, el sistema SHALL consultar los privilegios objeto por objeto sobre los objetos candidatos. La bitácora de la App SHALL aportar los objetos candidatos que deben consultarse primero. El resultado SHALL indicar qué tipos no pudieron consultarse.

#### Scenario: Tablas de system no disponibles para el llamante

- **WHEN** las tablas de privilegios de `system` no pueden consultarse
- **THEN** el inventario consulta objeto por objeto los objetos candidatos y advierte que el resultado puede no incluir objetos que la App no conoce

#### Scenario: Tipo sin cobertura en las tablas de system

- **WHEN** un tipo de objeto de Unity Catalog no tiene tabla de privilegios en `system`
- **THEN** el inventario obtiene sus privilegios objeto por objeto sobre los objetos candidatos

#### Scenario: Filas que la fuente principal no devuelve al llamante

- **WHEN** el llamante tiene `MANAGE` sobre un objeto y las tablas de privilegios de `system` no le devuelven los privilegios que otros otorgaron sobre él
- **THEN** el inventario los obtiene consultando ese objeto directamente

#### Scenario: Fallo parcial de una fuente

- **WHEN** falla la consulta de un tipo de objeto y las demás se completan
- **THEN** el inventario devuelve lo obtenido, indica qué tipo no pudo consultarse y registra el error, sin presentar el fallo como ausencia de privilegios

### Requirement: Origen de cada privilegio

Cada entrada del inventario SHALL indicar su origen: «App» cuando la bitácora registra que la App otorgó ese privilegio a ese principal sobre ese objeto y no registra una revocación posterior, y «Externo» en cualquier otro caso. La falta de registro SHALL tratarse como «Externo» y SHALL NO impedir que la entrada se muestre ni que pueda revocarse.

#### Scenario: Privilegio otorgado por la App

- **WHEN** la bitácora registra el otorgamiento de un privilegio vigente
- **THEN** la entrada tiene origen «App»

#### Scenario: Privilegio sin registro en la bitácora

- **WHEN** un privilegio vigente no figura en la bitácora
- **THEN** la entrada tiene origen «Externo»

#### Scenario: Otorgado por la App, revocado por la App y vuelto a otorgar por fuera

- **WHEN** la bitácora registra un otorgamiento y una revocación posterior del mismo privilegio, y el privilegio está vigente
- **THEN** la entrada tiene origen «Externo»

#### Scenario: Bitácora no disponible

- **WHEN** la bitácora no puede consultarse
- **THEN** el inventario se devuelve igualmente, con el origen indicado como no determinado, y el fallo queda registrado

### Requirement: Privilegios directos sobre un conjunto de objetos

El sistema SHALL devolver los privilegios directos vigentes sobre uno o varios objetos dados, dentro del alcance de visibilidad del llamante. Con un principal indicado, SHALL devolver solo los de ese principal sobre esos objetos; sin principal, SHALL devolver los de todos los principals sobre esos objetos.

#### Scenario: Principal y objetos

- **WHEN** se consulta un principal y dos objetos
- **THEN** el resultado contiene únicamente los privilegios directos de ese principal sobre esos dos objetos que el llamante puede ver

#### Scenario: Solo objetos

- **WHEN** un llamante con alcance completo sobre dos objetos los consulta sin indicar principal
- **THEN** el resultado contiene los privilegios directos de todos los principals sobre esos dos objetos

#### Scenario: Objeto sin privilegios directos

- **WHEN** se consulta un objeto sobre el que ningún principal tiene privilegios directos
- **THEN** el resultado no contiene entradas para ese objeto

### Requirement: Objetos candidatos para el filtro

El sistema SHALL ofrecer la lista de objetos sobre los que buscar: con un principal indicado, los objetos sobre los que ese principal tiene privilegios directos vigentes dentro del alcance del llamante; sin principal, los objetos con accesos registrados por la App que el llamante puede ver o administra. En ambos casos SHALL poder resolverse por nombre cualquier objeto visible de los tipos que la App gestiona.

#### Scenario: Objetos de un principal

- **WHEN** se piden los objetos candidatos para un principal
- **THEN** la lista contiene exactamente los objetos de las entradas que el inventario muestra al llamante para ese principal

#### Scenario: Objetos sin principal

- **WHEN** se piden los objetos candidatos sin indicar principal
- **THEN** la lista contiene los objetos con accesos registrados por la App que el llamante puede ver o administra

#### Scenario: Objeto registrado por la App que el llamante no puede ver

- **WHEN** la bitácora registra accesos sobre una tabla que el llamante no puede ver
- **THEN** la lista no incluye esa tabla ni revela que existe

#### Scenario: Objeto no registrado por la App

- **WHEN** se escribe el nombre de un objeto existente y visible que la App nunca gestionó
- **THEN** el objeto se resuelve como válido y puede usarse como filtro

### Requirement: Alcance de visibilidad en el plano de datos

En el plano de datos, un llamante que es administrador del metastore SHALL ver todos los privilegios directos. Cualquier otro llamante SHALL ver los privilegios directos de un objeto solo si cumple al menos una condición: es propietario del objeto; es propietario del catálogo o del esquema que lo contiene; o tiene `MANAGE` sobre el objeto. Haber otorgado un privilegio SHALL NO bastar para verlo. Ser administrador del workspace o de la cuenta SHALL NO ampliar este alcance.

#### Scenario: Administrador del metastore

- **WHEN** un administrador del metastore consulta un principal
- **THEN** el inventario muestra todos los privilegios directos de ese principal en el plano de datos, los haya otorgado quien los haya otorgado

#### Scenario: Privilegio otorgado por el llamante sobre un objeto que ya no administra

- **WHEN** un llamante que no es administrador del metastore consulta un principal al que él mismo otorgó `SELECT` sobre una tabla de la que no es propietario ni tiene `MANAGE`
- **THEN** el inventario no muestra esa entrada

#### Scenario: Privilegio otorgado por otro usuario sobre un objeto ajeno

- **WHEN** ese llamante consulta un principal al que otro usuario otorgó `SELECT` sobre una tabla de la que el llamante no es propietario ni tiene `MANAGE`
- **THEN** el inventario no muestra esa entrada

#### Scenario: Propietario del objeto

- **WHEN** el llamante es propietario de una tabla sobre la que otro usuario otorgó privilegios
- **THEN** el inventario muestra todos los privilegios directos sobre esa tabla

#### Scenario: Propietario del catálogo o del esquema contenedor

- **WHEN** el llamante es propietario del catálogo o del esquema que contiene una tabla
- **THEN** el inventario muestra todos los privilegios directos sobre esa tabla

#### Scenario: Llamante con MANAGE

- **WHEN** el llamante tiene `MANAGE` sobre una tabla sobre la que otro usuario otorgó privilegios
- **THEN** el inventario muestra todos los privilegios directos sobre esa tabla

#### Scenario: Administrador del workspace sin otra condición

- **WHEN** un administrador del workspace que no es administrador del metastore consulta un principal
- **THEN** en el plano de datos ve únicamente los privilegios de los objetos que posee, directamente o por su catálogo o esquema, o sobre los que tiene `MANAGE`

#### Scenario: Administrador de la cuenta que no administra el metastore

- **WHEN** un administrador de la cuenta que no es administrador del metastore consulta un principal
- **THEN** su alcance en el plano de datos es el de cualquier otro llamante, sin ampliación por ese rol

### Requirement: Condiciones de alcance obtenidas por grupo o por contenedor

La propiedad de un objeto o de su contenedor, el privilegio `MANAGE` y el rol de administrador del metastore SHALL reconocerse también cuando el llamante los tiene por pertenecer a un grupo, directa o anidadamente. `MANAGE` SHALL contar tanto si está otorgado sobre el objeto como si se hereda de su catálogo o de su esquema.

#### Scenario: Propietario que es un grupo del llamante

- **WHEN** el propietario de una tabla es un grupo al que pertenece el llamante
- **THEN** el inventario muestra todos los privilegios directos sobre esa tabla

#### Scenario: MANAGE otorgado en el catálogo

- **WHEN** el llamante tiene `MANAGE` otorgado en un catálogo
- **THEN** el inventario muestra los privilegios directos sobre los objetos de ese catálogo

#### Scenario: Grupo del llamante sin condición sobre el objeto

- **WHEN** el llamante pertenece a un grupo que no es propietario del objeto ni de su contenedor y no tiene `MANAGE` sobre él
- **THEN** el inventario no muestra los privilegios directos de ese objeto

### Requirement: Determinación del administrador del metastore

El sistema SHALL determinar si el llamante es administrador del metastore comparando el propietario del metastore con el llamante y con sus grupos, en cada consulta del inventario y sin reutilizar el resultado obtenido para otro llamante. Cuando no pueda determinarlo, SHALL tratar al llamante como no administrador y SHALL advertirlo en el resultado.

#### Scenario: El propietario del metastore es el llamante

- **WHEN** el propietario del metastore es el propio llamante
- **THEN** el llamante se trata como administrador del metastore

#### Scenario: El propietario del metastore es un grupo del llamante

- **WHEN** el propietario del metastore es un grupo al que el llamante pertenece
- **THEN** el llamante se trata como administrador del metastore

#### Scenario: El llamante no es propietario ni miembro

- **WHEN** el propietario del metastore es otro usuario o un grupo al que el llamante no pertenece
- **THEN** el llamante se trata como no administrador

#### Scenario: Rol no determinable

- **WHEN** el propietario del metastore no puede consultarse
- **THEN** el llamante se trata como no administrador y el resultado advierte que su alcance pudo quedar reducido

#### Scenario: Dos llamantes consecutivos

- **WHEN** un administrador del metastore y un usuario que no lo es consultan el inventario uno después del otro
- **THEN** cada uno recibe el alcance de su propio rol

### Requirement: Alcance de visibilidad en el plano de control

En el plano de control, el inventario SHALL incluir los permisos directos de un objeto solo cuando el llamante tiene sobre él autoridad de administración, directa o heredada, o es administrador del workspace; en ese caso SHALL incluir los de todos los principals, sin filtrar por quién los otorgó. Como la lectura se hace con la identidad de la App, el sistema SHALL NO devolver permisos de objetos que el llamante no administra.

#### Scenario: Objeto del plano de control sin autoridad del llamante

- **WHEN** el principal consultado tiene un permiso sobre un SQL warehouse que el llamante no administra
- **THEN** el inventario no muestra esa entrada

#### Scenario: Objeto administrado por el llamante

- **WHEN** el llamante tiene autoridad de administración sobre un SQL warehouse con permisos directos de varios principals
- **THEN** el inventario muestra los permisos directos de todos ellos, sin importar quién los otorgó

#### Scenario: Administrador del workspace

- **WHEN** un administrador del workspace consulta un principal
- **THEN** el inventario muestra los permisos directos de ese principal sobre todos los objetos del plano de control

### Requirement: La visibilidad no concede autoridad

El alcance de visibilidad SHALL determinar únicamente qué entradas se muestran. Que una entrada sea visible SHALL NO autorizar su revocación: la autoridad se valida al revocar conforme a `grant-revocation`. El inventario SHALL ser de solo lectura y SHALL NO mostrar más entradas que las que permite el alcance del llamante, aunque la fuente consultada devuelva más.

#### Scenario: Consulta de solo lectura

- **WHEN** se consulta el inventario
- **THEN** ningún permiso resulta otorgado, revocado ni modificado

#### Scenario: La fuente devuelve filas fuera del alcance

- **WHEN** la fuente consultada devuelve a un llamante que no es administrador del metastore un privilegio que no cumple ninguna condición de su alcance
- **THEN** el inventario no muestra esa entrada

#### Scenario: Objeto de Unity Catalog no visible para el llamante

- **WHEN** el principal consultado tiene privilegios sobre una tabla que el llamante no puede ver
- **THEN** el inventario no muestra esa entrada

#### Scenario: Entrada visible cuya autoridad cambió

- **WHEN** una entrada se mostró al llamante y este perdió después la condición que le daba autoridad sobre el objeto
- **THEN** la revocación se decide con la autoridad vigente al revocar y no con la visibilidad anterior

### Requirement: Aviso de resultado posiblemente incompleto

Cuando el sistema no pueda garantizar que obtuvo todas las entradas que el alcance del llamante permite ver, SHALL devolver las obtenidas y SHALL indicar que el resultado puede estar incompleto y por qué. SHALL NO presentar un resultado incompleto como completo.

#### Scenario: Contenedor con más objetos que el máximo de consulta

- **WHEN** el llamante tiene `MANAGE` sobre un catálogo con más objetos que el máximo configurado de consultas objeto por objeto
- **THEN** el inventario devuelve lo obtenido e indica que puede estar incompleto para ese catálogo

#### Scenario: Resultado completo

- **WHEN** todas las fuentes responden y cubren el alcance del llamante
- **THEN** el inventario se devuelve sin aviso de resultado incompleto

### Requirement: Inventario actualizado tras una revocación

Después de una revocación, la siguiente consulta del inventario SHALL reflejar el estado vigente y SHALL NO devolver el privilegio revocado desde un resultado reutilizado.

#### Scenario: Consulta posterior a una revocación

- **WHEN** se revoca un privilegio y se vuelve a consultar el inventario del mismo principal
- **THEN** el privilegio revocado no aparece
