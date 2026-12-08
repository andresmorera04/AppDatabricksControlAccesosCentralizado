# name-resolution Specification

## Purpose

Resuelve y valida en lote los nombres de principals y de objetos que el usuario escribe o pega, comprobando su formato y su existencia contra el workspace y devolviendo, para cada nombre, el elemento real al que corresponde o el motivo por el que no es válido, sin depender de los listados acotados de la interfaz.

## Requirements

### Requirement: Resolución en lote con resultado por nombre

El sistema SHALL resolver una lista de nombres en una sola operación y SHALL devolver un resultado por cada nombre, en el orden recibido, con uno de estos estados: válido (con el elemento resuelto), inexistente, formato inválido, ambiguo o no verificable. El fallo de un nombre SHALL NO impedir la resolución de los demás.

#### Scenario: Lista con resultados mixtos

- **WHEN** se resuelve una lista con un nombre existente, uno inexistente y uno mal formado
- **THEN** el resultado contiene tres entradas en el mismo orden, con los estados válido, inexistente y formato inválido

#### Scenario: Nombre no verificable

- **WHEN** la comprobación de un nombre falla por un error del workspace
- **THEN** ese nombre se devuelve como no verificable con su motivo, y los demás conservan su propio resultado

#### Scenario: Lista por encima del máximo

- **WHEN** se solicita resolver más nombres que el máximo configurado por operación
- **THEN** el sistema rechaza la solicitud con un mensaje que indica el máximo y la cantidad recibida, sin consultar el workspace

### Requirement: Formato exigido por tipo de objeto

El sistema SHALL exigir el nombre completo según el tipo: tres partes `catalogo.esquema.objeto` para Tablas / Vistas, volúmenes y modelos de ML; dos partes `catalogo.esquema` para esquemas; y una sola parte para catálogos, external locations, connections y los tipos del plano de control. Un nombre con otra cantidad de partes, o con una parte vacía, SHALL devolverse como formato inválido con el formato esperado.

#### Scenario: Tabla con nombre completo

- **WHEN** se resuelve `ventas.core.clientes` como Tablas / Vistas
- **THEN** el formato es aceptado y se comprueba su existencia

#### Scenario: Tabla sin catálogo ni esquema

- **WHEN** se resuelve `clientes` como Tablas / Vistas
- **THEN** el resultado es formato inválido e indica que se espera `catalogo.esquema.objeto`

#### Scenario: Esquema con nombre completo

- **WHEN** se resuelve `ventas.core` como esquema
- **THEN** el formato es aceptado y se comprueba su existencia

#### Scenario: Esquema con tres partes

- **WHEN** se resuelve `ventas.core.clientes` como esquema
- **THEN** el resultado es formato inválido e indica que se espera `catalogo.esquema`

#### Scenario: Volumen y modelo de ML

- **WHEN** se resuelve un volumen o un modelo de ML con `catalogo.esquema.nombre`
- **THEN** el formato es aceptado y se comprueba su existencia

#### Scenario: Tipo de un solo nombre

- **WHEN** se resuelve el nombre de un SQL warehouse, un cómputo, una Databricks App, una external location o una connection
- **THEN** se acepta el nombre simple y se comprueba su existencia

#### Scenario: Parte vacía

- **WHEN** se resuelve `ventas..clientes`
- **THEN** el resultado es formato inválido

### Requirement: Normalización de los nombres recibidos

Antes de comprobar un nombre, el sistema SHALL recortar los espacios exteriores, SHALL convertir la barra inclinada entre partes en punto, SHALL aceptar las partes delimitadas por acentos graves y SHALL tratar como el mismo elemento dos escrituras que solo difieren en mayúsculas y minúsculas. El nombre resuelto SHALL devolverse en su forma canónica.

#### Scenario: Barra inclinada entre partes

- **WHEN** se resuelve `ventas/core/facturas` como Tablas / Vistas
- **THEN** se comprueba `ventas.core.facturas` y, si existe, se devuelve con ese nombre canónico

#### Scenario: Distinta escritura de mayúsculas

- **WHEN** se resuelve `Ventas.Core.Clientes` y el objeto existe como `ventas.core.clientes`
- **THEN** el resultado es válido y devuelve el nombre canónico del objeto

#### Scenario: Partes entre acentos graves

- **WHEN** se resuelve un nombre cuyas partes vienen delimitadas por acentos graves
- **THEN** se comprueba el nombre sin los delimitadores

#### Scenario: Espacios exteriores

- **WHEN** un nombre llega con espacios al inicio o al final
- **THEN** se comprueba sin esos espacios

### Requirement: Existencia comprobada contra el workspace y no contra los listados

El sistema SHALL comprobar la existencia de cada nombre consultando el workspace por ese nombre. La existencia SHALL NO depender de que el elemento figure en un listado acotado por el límite de descubrimiento.

#### Scenario: Objeto existente fuera del límite de listado

- **WHEN** un esquema contiene más objetos que el límite de descubrimiento y se resuelve uno que queda fuera de las opciones listadas
- **THEN** el resultado es válido

#### Scenario: Principal existente fuera del límite de listado

- **WHEN** el workspace tiene más usuarios que el límite de descubrimiento y se resuelve uno que queda fuera de las opciones listadas
- **THEN** el resultado es válido

#### Scenario: Nombre inexistente

- **WHEN** se resuelve un nombre bien formado que no corresponde a ningún elemento
- **THEN** el resultado es inexistente

### Requirement: Tipo real de los objetos de Tablas / Vistas

Al resolver un nombre como Tablas / Vistas, el sistema SHALL determinar a cuál de sus variantes corresponde el objeto (tabla delta, streaming table, vista SQL o vista materializada) y SHALL devolverlo con ese tipo. Un objeto que existe pero no es de ninguna de esas variantes SHALL devolverse como inexistente para ese tipo.

#### Scenario: Vista materializada

- **WHEN** se resuelve como Tablas / Vistas un nombre que corresponde a una vista materializada
- **THEN** el resultado es válido y el objeto resuelto tiene el tipo vista materializada

#### Scenario: Mezcla de variantes

- **WHEN** se resuelven a la vez una tabla delta, una vista SQL y una streaming table
- **THEN** cada resultado es válido y lleva el tipo real de su objeto

#### Scenario: Objeto de otro tipo

- **WHEN** se resuelve como Tablas / Vistas un nombre que corresponde a un volumen
- **THEN** el resultado indica que no existe una tabla o vista con ese nombre

### Requirement: Resolución de principals de tipos mixtos

El sistema SHALL resolver nombres de principals sin que se indique su tipo: correo o nombre de usuario para usuarios, nombre para grupos, y Client Id o nombre para mostrar para service principals. Cada principal resuelto SHALL devolverse con su tipo y su identificador estable. Un service principal SHALL devolverse con su Client Id como identificador.

#### Scenario: Usuario por correo

- **WHEN** se resuelve el correo de un usuario existente
- **THEN** el resultado es válido con tipo usuario

#### Scenario: Grupo por nombre

- **WHEN** se resuelve el nombre de un grupo existente
- **THEN** el resultado es válido con tipo grupo

#### Scenario: Service principal por Client Id

- **WHEN** se resuelve el Client Id de un service principal existente
- **THEN** el resultado es válido con tipo service principal y su nombre para mostrar

#### Scenario: Service principal por nombre para mostrar

- **WHEN** se resuelve el nombre para mostrar de un único service principal
- **THEN** el resultado es válido con tipo service principal y devuelve su Client Id como identificador

#### Scenario: Lista con los tres tipos

- **WHEN** se resuelve una lista con un usuario, un grupo y un service principal
- **THEN** los tres resultados son válidos, cada uno con su tipo

### Requirement: Nombres ambiguos

Cuando un nombre corresponda a más de un elemento, el sistema SHALL devolverlo como ambiguo con los candidatos, cada uno con su tipo e identificador, y SHALL NO elegir uno por su cuenta.

#### Scenario: Nombre compartido por un grupo y un service principal

- **WHEN** se resuelve un nombre que coincide con el nombre de un grupo y con el nombre para mostrar de un service principal
- **THEN** el resultado es ambiguo y lista ambos candidatos con su tipo

#### Scenario: Dos service principals con el mismo nombre para mostrar

- **WHEN** se resuelve un nombre para mostrar que comparten dos service principals
- **THEN** el resultado es ambiguo y lista ambos con su Client Id

### Requirement: Resolución con la visibilidad del llamante

La resolución de objetos de Unity Catalog SHALL hacerse con la credencial on-behalf-of del llamante: un objeto que el llamante no puede ver SHALL devolverse como inexistente, sin revelar que existe. La resolución de principals y de objetos de cómputo SHALL hacerse con la identidad de la App, como su descubrimiento. La resolución SHALL NO otorgar, revocar ni modificar permisos.

#### Scenario: Objeto no visible para el llamante

- **WHEN** se resuelve el nombre de una tabla que existe pero que el llamante no puede ver
- **THEN** el resultado es inexistente, igual que para un nombre que no existe

#### Scenario: Dos llamantes con visibilidad distinta

- **WHEN** dos usuarios resuelven el mismo nombre y solo uno puede ver el objeto
- **THEN** el primero obtiene válido y el segundo inexistente

#### Scenario: Resolución de solo lectura

- **WHEN** se resuelve cualquier lista de nombres
- **THEN** ningún permiso resulta otorgado, revocado ni modificado

### Requirement: Errores de resolución controlados y registrados

Un fallo del workspace durante la resolución SHALL capturarse, registrarse en la bitácora de errores con el usuario llamante y devolverse como no verificable. El sistema SHALL NO presentar un fallo de consulta como si el nombre no existiera.

#### Scenario: Fallo de la consulta de existencia

- **WHEN** la consulta de existencia falla por un error del workspace
- **THEN** los nombres afectados se devuelven como no verificables y el error queda registrado con el usuario llamante, sin credenciales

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
