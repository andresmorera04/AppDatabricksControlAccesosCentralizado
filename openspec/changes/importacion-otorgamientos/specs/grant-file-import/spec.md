# Spec Delta

## Purpose

Define el archivo Excel o CSV con el que un usuario carga una lista de accesos, cómo se valida fila por fila y cómo se devuelven las filas que fallaron para corregirlas y volver a importarlas.

## ADDED Requirements

### Requirement: Formato estricto del archivo de importación

El sistema SHALL aceptar como archivo de importación un Excel `.xlsx` o un CSV cuyo encabezado sea exactamente `principal`, `tipo_objeto`, `objeto`, `privilegio`, en ese orden, con una terna por fila. Un archivo que no cumpla el formato SHALL rechazarse completo, indicando el motivo, sin validar ni importar ninguna fila.

#### Scenario: Archivo con el encabezado exacto

- **WHEN** el usuario elige un archivo cuyo encabezado es `principal`, `tipo_objeto`, `objeto`, `privilegio`
- **THEN** el sistema lo acepta y pasa sus filas a validación

#### Scenario: Encabezado con una columna que falta o sobra

- **WHEN** el usuario elige un archivo sin la columna `privilegio` o con una columna no prevista
- **THEN** el sistema rechaza el archivo completo e indica qué encabezado esperaba y cuál encontró

#### Scenario: Columnas en otro orden

- **WHEN** el encabezado contiene las cuatro columnas en un orden distinto
- **THEN** el sistema rechaza el archivo completo indicando el orden esperado

#### Scenario: Archivo de un tipo no admitido

- **WHEN** el usuario elige un archivo que no es `.xlsx` ni CSV
- **THEN** el sistema lo rechaza indicando los formatos admitidos

#### Scenario: Archivo sin filas de datos

- **WHEN** el archivo tiene el encabezado correcto y ninguna fila con datos
- **THEN** el sistema lo rechaza indicando que no contiene filas

### Requirement: Columna motivo admitida al reimportar

El sistema SHALL aceptar un archivo cuyo encabezado sea el exacto seguido de una quinta columna `motivo`, e ignorar el contenido de esa columna, de modo que un archivo de errores corregido pueda importarse sin quitarle la columna.

#### Scenario: Reimportación de un archivo de errores corregido

- **WHEN** el usuario corrige las filas de un archivo de errores descargado y lo importa con su columna `motivo`
- **THEN** el sistema lo acepta, ignora la columna `motivo` y valida las filas

### Requirement: Hoja y celdas leídas de un Excel

De un Excel, el sistema SHALL leer la primera hoja cuyo encabezado sea el exacto, y de cada celda el valor mostrado. Las fórmulas SHALL contar por su resultado, los formatos y estilos SHALL ignorarse y las filas completamente vacías SHALL omitirse.

#### Scenario: Datos en la segunda hoja

- **WHEN** la primera hoja del libro no tiene el encabezado exacto y la segunda sí
- **THEN** el sistema lee la segunda hoja

#### Scenario: Ninguna hoja con el encabezado

- **WHEN** ninguna hoja del libro tiene el encabezado exacto
- **THEN** el sistema rechaza el archivo indicando que no encontró una hoja con el formato

#### Scenario: Celda con fórmula

- **WHEN** una celda de `objeto` contiene una fórmula que da como resultado un nombre
- **THEN** el sistema usa el nombre resultante y no el texto de la fórmula

#### Scenario: Filas en blanco intercaladas

- **WHEN** la hoja tiene filas completamente vacías entre filas con datos
- **THEN** el sistema las omite y no las cuenta como filas ni como errores

### Requirement: Variantes de CSV admitidas

El sistema SHALL leer CSV en UTF-8, con o sin marca de orden de bytes, con separador coma o punto y coma detectado en el encabezado, con saltos de línea CRLF o LF y con valores entre comillas dobles. Los caracteres propios del español SHALL conservarse en todas las variantes.

#### Scenario: CSV con punto y coma

- **WHEN** el usuario importa un CSV cuyo encabezado usa punto y coma como separador
- **THEN** el sistema lo lee con ese separador y obtiene las mismas filas que su equivalente con coma

#### Scenario: CSV sin marca de orden de bytes

- **WHEN** el usuario importa un CSV en UTF-8 sin marca de orden de bytes con un nombre que contiene `ñ`
- **THEN** el nombre se lee con la `ñ` intacta

#### Scenario: Valor con el separador dentro de comillas

- **WHEN** un valor entre comillas dobles contiene el separador
- **THEN** el sistema lo lee como un solo valor

### Requirement: Lectura del archivo sin subirlo al servidor

El archivo SHALL leerse en el navegador del usuario. Al servidor SHALL llegar únicamente la lista de filas leídas, nunca el archivo; el servidor SHALL NO conservar el archivo ni sus filas más allá de la operación.

#### Scenario: Importación de un archivo

- **WHEN** el usuario importa un archivo válido
- **THEN** el servidor recibe las filas como datos estructurados y ninguna petición contiene el archivo original

### Requirement: Límite de filas del archivo

El sistema SHALL rechazar completo, antes de validar ninguna fila, un archivo cuyas filas con datos superen el tope de ítems por lote configurado, indicando el tope y la cantidad encontrada.

#### Scenario: Archivo dentro del tope

- **WHEN** el archivo tiene tantas filas con datos como el tope configurado
- **THEN** el sistema lo acepta y valida sus filas

#### Scenario: Archivo por encima del tope

- **WHEN** el archivo tiene una fila más que el tope configurado
- **THEN** el sistema lo rechaza completo indicando el tope y la cantidad de filas encontrada

### Requirement: Validación fila por fila con su motivo

El sistema SHALL validar cada fila por separado: que el principal exista, identificando su tipo; que el objeto exista, identificando su tipo; y que el privilegio sea válido para ese tipo de objeto. Una fila que no supere la validación SHALL quedar como error de validación con un motivo comprensible, sin impedir la validación de las demás.

#### Scenario: Fila válida

- **WHEN** una fila nombra un principal y un objeto existentes y un privilegio válido para el tipo del objeto
- **THEN** la fila queda válida, con el tipo del principal y el tipo real del objeto identificados

#### Scenario: Principal inexistente

- **WHEN** una fila nombra un principal que no existe
- **THEN** la fila queda como error de validación con el motivo «el principal no existe» y las demás filas conservan su propio resultado

#### Scenario: Nombre ambiguo

- **WHEN** el principal o el objeto de una fila coincide con más de un candidato
- **THEN** la fila queda como error de validación y el motivo nombra los candidatos

#### Scenario: Privilegio no válido para el tipo de objeto

- **WHEN** una fila pide `SELECT` sobre un SQL warehouse
- **THEN** la fila queda como error de validación y el motivo indica que el privilegio no aplica a ese tipo de objeto

#### Scenario: Celda obligatoria vacía

- **WHEN** una fila tiene vacía la celda `principal`, `objeto` o `privilegio`
- **THEN** la fila queda como error de validación indicando la columna que falta

#### Scenario: Nombre que no pudo comprobarse

- **WHEN** la comprobación de un nombre falla por un error del workspace
- **THEN** la fila queda como error de validación con el motivo «no pudo verificarse» y nunca se trata como válida

### Requirement: Tipo de objeto opcional

La columna `tipo_objeto` SHALL poder ir vacía; en ese caso el sistema SHALL identificar el tipo del objeto por su nombre. Cuando se indica, SHALL aceptarse el identificador o el nombre visible de un tipo de objeto de la aplicación, sin distinguir mayúsculas, y el objeto SHALL buscarse solo en ese tipo.

#### Scenario: Tipo vacío e identificable

- **WHEN** una fila deja vacío `tipo_objeto` y su objeto coincide con un único objeto
- **THEN** la fila queda válida con el tipo real del objeto

#### Scenario: Tipo vacío y nombre de varios tipos

- **WHEN** una fila deja vacío `tipo_objeto` y el nombre corresponde a un catálogo y a un SQL warehouse
- **THEN** la fila queda como error de validación y el motivo pide indicar el tipo, nombrando los candidatos

#### Scenario: Tipo indicado que no corresponde

- **WHEN** una fila indica un tipo y no existe un objeto de ese tipo con ese nombre
- **THEN** la fila queda como error de validación con el motivo «el objeto no existe para el tipo indicado»

#### Scenario: Tipo no reconocido

- **WHEN** una fila indica un tipo que no es un tipo de objeto de la aplicación
- **THEN** la fila queda como error de validación y el motivo lista los tipos admitidos

### Requirement: Validación con la visibilidad del llamante

La validación de las filas SHALL hacerse con la identidad y la visibilidad del usuario que importa. Un principal o un objeto que el usuario no puede ver SHALL informarse como inexistente, sin revelar que existe.

#### Scenario: Objeto que el usuario no puede ver

- **WHEN** una fila nombra una tabla existente que el usuario no puede ver
- **THEN** la fila queda como error de validación con el motivo «el objeto no existe»

### Requirement: Filas repetidas

Cuando el archivo contiene varias filas con el mismo principal, objeto y privilegio, el sistema SHALL tratarlas como un solo ítem y SHALL informar cuántas filas repetidas unió.

#### Scenario: Dos filas iguales

- **WHEN** el archivo contiene dos filas con la misma terna
- **THEN** la revisión muestra un solo ítem y el resumen de la importación indica que se unió una fila repetida

### Requirement: Archivo de errores descargable

El sistema SHALL ofrecer la descarga de las filas con error de validación o bloqueadas en un archivo con el mismo formato del importado, con sus valores originales y una columna `motivo` al final. Para un CSV SHALL conservar el separador, la marca de orden de bytes y el salto de línea del original.

#### Scenario: Descarga tras importar un Excel

- **WHEN** el usuario descarga los errores de una importación hecha desde un `.xlsx`
- **THEN** obtiene un `.xlsx` con el encabezado exacto más `motivo` y una fila por cada fila fallida, con su motivo

#### Scenario: Descarga tras importar un CSV con punto y coma

- **WHEN** el usuario descarga los errores de una importación hecha desde un CSV con punto y coma y saltos CRLF
- **THEN** obtiene un CSV con punto y coma y saltos CRLF, con la columna `motivo` al final

#### Scenario: Importación sin errores

- **WHEN** ninguna fila tiene error ni está bloqueada
- **THEN** la descarga de errores no se ofrece
