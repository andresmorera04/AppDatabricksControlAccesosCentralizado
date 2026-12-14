# Spec Delta

## ADDED Requirements

### Requirement: Operaciones de escritura del canal de políticas

El canal de políticas ABAC SHALL exponer operaciones para crear, reemplazar y eliminar una política a partir de una definición estructurada, y para generar la sentencia correspondiente sin ejecutarla. La sentencia generada para previsualizar SHALL ser exactamente la que se ejecuta. El canal SHALL ejecutar con la credencial del usuario llamante.

#### Scenario: Sentencia de creación

- **WHEN** se pide al canal la sentencia de un filtro con principals, exceptuados, condición de objeto y condición de columnas
- **THEN** el canal devuelve una única sentencia con todas esas partes, sin ejecutarla

#### Scenario: Previsualización igual a la ejecución

- **WHEN** se ejecuta una definición ya previsualizada
- **THEN** la sentencia ejecutada es idéntica a la previsualizada

### Requirement: Crear y reemplazar como operaciones distintas

El canal SHALL usar una sentencia que falla si la política existe para crear, y una sentencia de reemplazo únicamente para modificar. SHALL NO generar formas condicionales de creación o eliminación ni sentencias de alteración parcial, que Databricks no admite.

#### Scenario: Creación sobre un nombre existente

- **WHEN** se ejecuta la creación de una política cuyo nombre ya existe sobre el objeto
- **THEN** el canal devuelve un resultado de política ya existente y la política previa queda intacta

#### Scenario: Reemplazo

- **WHEN** se ejecuta el reemplazo de una política existente
- **THEN** la política queda con la nueva definición completa

### Requirement: Definición reconstruible

A partir del detalle leído de una política, el canal SHALL poder generar una sentencia equivalente a la que la creó, de modo que una política pueda restaurarse a una definición anterior.

#### Scenario: Ida y vuelta

- **WHEN** se crea una política, se lee su detalle y se genera la sentencia a partir de él
- **THEN** ejecutar esa sentencia como reemplazo deja la política con la misma definición

### Requirement: Valores seguros en las sentencias de escritura

El canal SHALL delimitar los nombres de política, objeto, función, columna y principal, y SHALL escapar los textos libres (comentario, clave y valor de etiqueta), de modo que ningún dato del usuario pueda alterar la sentencia. Un dato que no supere la validación SHALL rechazarse antes de ejecutar.

#### Scenario: Comentario con comilla

- **WHEN** el comentario de la política contiene una comilla simple
- **THEN** la política se crea con ese comentario íntegro

#### Scenario: Valor de etiqueta que intenta alterar la sentencia

- **WHEN** el valor de una etiqueta contiene una comilla de cierre y texto adicional
- **THEN** el valor se trata como texto y la sentencia conserva su estructura

### Requirement: Errores de escritura identificables

El canal SHALL distinguir, sin propagar excepciones, al menos estos resultados de escritura: política ya existente, política inexistente, principal no admitido, privilegios insuficientes, cuota superada, sintaxis rechazada y fallo del workspace, conservando el texto del error original.

#### Scenario: Principal no admitido

- **WHEN** Databricks rechaza la política por un grupo local del workspace
- **THEN** el canal devuelve un resultado de principal no admitido con el texto original

#### Scenario: Privilegios insuficientes

- **WHEN** Databricks rechaza la escritura por falta de privilegios
- **THEN** el canal devuelve un resultado de privilegios insuficientes con el texto original, que nombra el privilegio que falta

### Requirement: Comprobación de lectura de una tabla

El canal SHALL poder comprobar con una consulta mínima, sin devolver datos, si una tabla puede leerse con la credencial del usuario, y SHALL distinguir tabla legible, lectura impedida por una coincidencia ambigua de columnas, falta de permiso y otro fallo.

#### Scenario: Tabla legible

- **WHEN** se comprueba una tabla que el usuario puede leer
- **THEN** el canal devuelve un resultado de tabla legible sin devolver filas

#### Scenario: Coincidencia ambigua

- **WHEN** la consulta mínima falla por una coincidencia ambigua de columnas de una política
- **THEN** el canal devuelve ese resultado con el texto original
