# Spec Delta

## Purpose

Permite crear, modificar y eliminar políticas ABAC de Unity Catalog (filtros de fila y máscaras de columna) desde la aplicación, con previsualización, confirmación, comprobaciones que evitan dejar tablas sin lectura, y registro en la bitácora.

## ADDED Requirements

### Requirement: Creación de una política

El sistema SHALL crear una política de filtro de fila o de máscara de columna sobre un catálogo, un esquema o una tabla (tabla delta, streaming table o vista materializada), a partir de su nombre, su función, los principals a los que aplica y los exceptuados, la condición sobre las etiquetas del objeto, las condiciones sobre las columnas y un comentario. El objeto se elige al crear y SHALL NO poder cambiarse después.

#### Scenario: Filtro de fila sobre una tabla

- **WHEN** el usuario confirma la creación de un filtro de fila sobre una tabla con una función que devuelve un booleano y un grupo de cuenta
- **THEN** la política queda creada sobre esa tabla y aparece al consultar sus políticas

#### Scenario: Máscara de columna sobre un esquema

- **WHEN** el usuario confirma la creación de una máscara sobre un esquema, con una condición de columnas por etiqueta
- **THEN** la política queda creada sobre el esquema y aplica a las tablas que contiene

#### Scenario: Tipo de objeto no admitido

- **WHEN** se solicita crear una política sobre una vista SQL
- **THEN** el sistema la rechaza indicando los tipos de objeto admitidos, sin ejecutar nada

#### Scenario: Función no válida para el tipo de política

- **WHEN** se solicita un filtro de fila con una función que no devuelve un booleano
- **THEN** el sistema la rechaza antes de ejecutar, indicando el motivo

### Requirement: Argumentos de la función

Cada parámetro de la función elegida SHALL asociarse a una condición de columnas de la política. El sistema SHALL rechazar, antes de ejecutar, una política que deje un parámetro sin asociar o que asocie más columnas que parámetros tiene la función. Una máscara SHALL indicar además la condición que identifica la columna enmascarada.

#### Scenario: Función con un parámetro

- **WHEN** la función tiene un parámetro y el usuario lo asocia a una condición de columnas
- **THEN** la política se crea pasando esa columna a la función

#### Scenario: Parámetro sin asociar

- **WHEN** la función tiene dos parámetros y solo uno está asociado
- **THEN** el sistema rechaza la solicitud indicando el parámetro que falta

#### Scenario: Función sin parámetros

- **WHEN** el usuario elige para un filtro una función sin parámetros
- **THEN** la política se crea sin condiciones de columnas

### Requirement: Crear nunca sobrescribe

La creación SHALL comprobar antes de ejecutar que no existe una política con ese nombre sobre ese objeto. Si existe, SHALL informarlo y SHALL NO ejecutar nada. Si la política se crea por otro medio entre la comprobación y la ejecución, el sistema SHALL informar que ya existe y SHALL NO reemplazarla.

#### Scenario: Nombre ya usado en el objeto

- **WHEN** el usuario solicita crear una política con un nombre que ya existe sobre ese objeto
- **THEN** el sistema informa que ya existe una política con ese nombre, ofrece modificarla y no ejecuta nada

#### Scenario: Política creada por otro medio en el intervalo

- **WHEN** entre la previsualización y la confirmación otra persona crea una política con ese nombre sobre ese objeto
- **THEN** el sistema informa que la política ya existe y la definición de la otra persona queda intacta

#### Scenario: Creación repetida

- **WHEN** llega por segunda vez la confirmación de una creación ya aplicada
- **THEN** no se produce un segundo cambio y se devuelve el resultado ya obtenido

### Requirement: Modificación de una política

Modificar SHALL ser una acción separada de crear. El sistema SHALL leer la definición vigente, mostrar qué cambia respecto de ella y, tras la confirmación, reemplazar la definición completa. El nombre, el objeto y el tipo de la política SHALL NO poder cambiarse. Si la política ya no existe o cambió desde que se leyó, el sistema SHALL informarlo y SHALL NO ejecutar.

#### Scenario: Cambio de principals

- **WHEN** el usuario quita un principal exceptuado de una política y confirma
- **THEN** la política queda con la nueva lista y el resto de su definición igual

#### Scenario: Diferencias antes de confirmar

- **WHEN** el usuario previsualiza la modificación del comentario y de una condición
- **THEN** la previsualización muestra el valor anterior y el nuevo de esas dos partes, y que las demás no cambian

#### Scenario: Sin cambios

- **WHEN** el usuario previsualiza una modificación que deja la definición igual
- **THEN** el sistema indica que no hay cambios y no habilita la confirmación

#### Scenario: Política cambiada por otro medio

- **WHEN** la definición vigente al confirmar es distinta de la que se leyó al previsualizar
- **THEN** el sistema no ejecuta e indica que debe revisarse de nuevo

#### Scenario: Política eliminada antes de confirmar

- **WHEN** la política se elimina por otro medio antes de confirmar la modificación
- **THEN** el sistema informa que ya no existe y no la vuelve a crear

### Requirement: Eliminación de una política

El sistema SHALL eliminar una política solo tras una confirmación explícita que la identifique por su nombre y su objeto. Eliminar una política que ya no existe SHALL informarse como «ya no existe», sin tratarse como un fallo sin explicar.

#### Scenario: Eliminación confirmada

- **WHEN** el usuario confirma la eliminación de una política
- **THEN** la política deja de existir y ya no aparece al consultar el objeto

#### Scenario: Política eliminada por otro medio

- **WHEN** el usuario confirma la eliminación de una política que otra persona ya eliminó
- **THEN** el sistema informa que la política ya no existe

#### Scenario: Eliminación repetida

- **WHEN** llega por segunda vez la confirmación de una eliminación ya aplicada
- **THEN** no se ejecuta nada y se devuelve el resultado ya obtenido

### Requirement: Previsualización y confirmación de un solo uso

Todo cambio sobre una política SHALL ejecutarse solo tras una previsualización que muestre la sentencia exacta que se va a ejecutar, y una confirmación explícita asociada a esa previsualización y a su llamante, vigente por un tiempo configurable y utilizable una sola vez. La previsualización SHALL ser de solo lectura.

#### Scenario: Sentencia mostrada antes de confirmar

- **WHEN** el usuario previsualiza la creación de una política
- **THEN** ve la sentencia completa que se ejecutará y ninguna política ha cambiado

#### Scenario: Confirmación de otro llamante

- **WHEN** un usuario intenta confirmar una previsualización obtenida por otro
- **THEN** no se ejecuta nada

#### Scenario: Confirmación caducada

- **WHEN** el usuario confirma pasado el tiempo de vigencia
- **THEN** no se ejecuta nada y se indica que debe previsualizar de nuevo

#### Scenario: Definición distinta de la previsualizada

- **WHEN** la confirmación llega con una definición distinta de la previsualizada
- **THEN** no se ejecuta nada

### Requirement: Bloqueo por columnas ambiguas

Antes de crear o modificar una política, el sistema SHALL contar, en cada tabla a la que aplicaría, cuántas columnas cumplen cada condición de columnas cuyo resultado se pasa a la función. Si en alguna tabla una condición coincide con más de una columna, el sistema SHALL NO ejecutar y SHALL indicar la tabla, la condición y las columnas que coinciden.

#### Scenario: Dos columnas con la misma etiqueta en una tabla

- **WHEN** se previsualiza una política sobre una tabla en la que dos columnas tienen la etiqueta de la condición
- **THEN** el sistema bloquea la política, nombra la tabla y las dos columnas, y no ofrece confirmarla

#### Scenario: Política de esquema con una tabla ambigua

- **WHEN** se previsualiza una política sobre un esquema con diez tablas, en una de las cuales la condición coincide con dos columnas
- **THEN** el sistema bloquea la política y nombra esa tabla y sus columnas

#### Scenario: Una columna por tabla

- **WHEN** en todas las tablas afectadas la condición coincide con una sola columna, o con ninguna
- **THEN** el sistema no bloquea la política

#### Scenario: Recuento que no pudo hacerse

- **WHEN** las etiquetas de las columnas no pueden consultarse
- **THEN** el sistema no ejecuta e indica que no pudo comprobar la política, sin tratarla como segura

### Requirement: Condición que no coincide con ninguna columna

Cuando una condición de columnas no coincide con ninguna columna de ninguna tabla afectada, el sistema SHALL avisarlo antes de ejecutar, indicando que la política no tendrá efecto mientras no se asigne la etiqueta, y SHALL permitir continuar.

#### Scenario: Valor escrito a mano que nadie usa

- **WHEN** el usuario escribe un valor de etiqueta que no está asignado a ninguna columna del objeto
- **THEN** la previsualización avisa de que la condición no coincide con ninguna columna y la confirmación sigue disponible

### Requirement: Verificación de lectura tras crear o modificar

Después de crear o modificar una política, el sistema SHALL comprobar con una consulta mínima que las tablas afectadas se pueden leer, hasta el máximo de tablas configurado. Si alguna deja de poder leerse por la política, SHALL informarlo con la tabla y el motivo y SHALL ofrecer revertir. Si no puede comprobarlo, SHALL indicarlo como «no verificada», no como correcta.

#### Scenario: Tabla legible tras crear

- **WHEN** se crea una política y la consulta mínima sobre la tabla afectada responde
- **THEN** el resultado indica la política creada y la lectura verificada

#### Scenario: Tabla que deja de poder leerse

- **WHEN** tras crear la política la consulta mínima falla por una coincidencia ambigua de columnas
- **THEN** el resultado indica la tabla afectada, explica el motivo y ofrece revertir

#### Scenario: Usuario al que la política no aplica

- **WHEN** quien crea la política está exceptuado de ella o no puede leer la tabla
- **THEN** el resultado indica la política creada y la lectura «no verificada», con su motivo

#### Scenario: Más tablas que el máximo

- **WHEN** la política aplica a más tablas que el máximo de verificación configurado
- **THEN** el sistema verifica hasta el máximo, empezando por las que tienen columnas con la etiqueta, e indica cuántas quedaron sin verificar

### Requirement: Reversión ofrecida y confirmada

La reversión SHALL ejecutarse solo si el usuario la confirma. Revertir una creación SHALL eliminar la política recién creada; revertir una modificación SHALL restaurar la definición anterior. El resultado de la reversión SHALL informarse, y si falla SHALL indicarse que la política sigue vigente y cómo eliminarla.

#### Scenario: Reversión de una creación

- **WHEN** el usuario acepta revertir una política recién creada que dejó una tabla sin lectura
- **THEN** la política se elimina y la tabla vuelve a poder leerse

#### Scenario: Reversión de una modificación

- **WHEN** el usuario acepta revertir una modificación
- **THEN** la política vuelve a tener la definición anterior

#### Scenario: Reversión rechazada

- **WHEN** el usuario decide no revertir
- **THEN** la política se conserva y el resultado deja constancia del aviso

### Requirement: Avisos de conflicto sin bloqueo

Cuando la política nueva o modificada se sume a otro filtro de fila o a otra máscara que aplique a la misma tabla, sea propia o heredada, el sistema SHALL notificarlo en la previsualización nombrando las políticas existentes y SHALL permitir continuar.

#### Scenario: Filtro nuevo sobre una tabla con un filtro heredado

- **WHEN** se previsualiza un filtro sobre una tabla a la que ya aplica un filtro heredado de su esquema
- **THEN** la previsualización avisa del filtro existente, con su nombre y su procedencia, y la confirmación sigue disponible

#### Scenario: Sin otras políticas

- **WHEN** a la tabla no le aplica ninguna otra política del mismo tipo
- **THEN** la previsualización no muestra aviso de conflicto

### Requirement: Recordatorio en streaming tables y vistas materializadas

Cuando la política aplique a una streaming table o a una vista materializada, la previsualización SHALL recordar que la identidad que ejecuta su pipeline debe estar exceptuada para que la actualización no quede filtrada o enmascarada. SHALL ser informativo y SHALL NO impedir la confirmación.

#### Scenario: Política sobre una vista materializada

- **WHEN** se previsualiza una política sobre una vista materializada
- **THEN** la previsualización muestra el recordatorio y la confirmación sigue disponible

### Requirement: Errores de Databricks explicados

El sistema SHALL capturar los errores de Databricks al crear, modificar o eliminar una política y explicarlos en español, conservando el texto original: principal que es un grupo local del workspace, falta del privilegio para administrar el objeto, falta de `EXECUTE` sobre la función, cuota superada y cualquier otro fallo. SHALL NO validar las cuotas por su cuenta.

#### Scenario: Grupo local del workspace

- **WHEN** Databricks rechaza la política porque un principal es un grupo local del workspace
- **THEN** el resultado explica que una política solo admite grupos de cuenta y nombra el grupo

#### Scenario: Falta de privilegio sobre el objeto

- **WHEN** Databricks rechaza la creación por falta del privilegio para administrar el objeto
- **THEN** el resultado indica el privilegio que falta y sobre qué objeto, tal como lo informa Databricks

#### Scenario: Falta de EXECUTE sobre la función

- **WHEN** Databricks rechaza la creación por falta de `EXECUTE` sobre la función
- **THEN** el resultado indica que falta `EXECUTE` y sobre qué función

#### Scenario: Cuota superada

- **WHEN** Databricks rechaza la política por superar el máximo de condiciones de columnas
- **THEN** el resultado aclara que se superó la cuota de Databricks e incluye el máximo informado

### Requirement: Identidad de ejecución de las políticas

Toda creación, modificación, eliminación, comprobación y reversión de políticas SHALL ejecutarse con la credencial del usuario llamante. El service principal de la aplicación SHALL NO intervenir, ni como respaldo.

#### Scenario: Usuario sin autoridad

- **WHEN** un usuario sin el privilegio necesario confirma la creación de una política
- **THEN** Unity Catalog la rechaza, la aplicación lo explica y no la intenta con otra identidad

### Requirement: Pruebas integrales de la gestión sobre andresFree

La gestión de políticas SHALL verificarse con pruebas integrales en `andresFree` sobre objetos, funciones, etiquetas y políticas que la propia prueba crea y destruye. Las pruebas SHALL NO crear, modificar ni eliminar políticas sobre objetos preexistentes.

#### Scenario: Ciclo completo sobre objetos de prueba

- **WHEN** la prueba crea una política desde la aplicación, la modifica, la consulta y la elimina sobre una tabla de prueba
- **THEN** cada paso se refleja en el workspace y en la bitácora, y al terminar no queda ningún objeto ni política de prueba

#### Scenario: Columnas ambiguas

- **WHEN** la prueba etiqueta dos columnas de una tabla de prueba con la misma etiqueta y previsualiza una política que la usa
- **THEN** la aplicación bloquea la política y la tabla sigue pudiendo leerse
