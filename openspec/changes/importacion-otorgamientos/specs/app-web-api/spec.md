# Spec Delta

## ADDED Requirements

### Requirement: Validación de las filas importadas

El servicio SHALL ofrecer una operación de solo lectura que reciba filas importadas y devuelva, por cada una y en el mismo orden, si es válida, el tipo identificado del principal y del objeto y, si no lo es, su motivo. SHALL rechazar la solicitud entera cuando supere el máximo de filas por petición configurado, indicando el máximo.

#### Scenario: Filas con resultados distintos

- **WHEN** la interfaz envía diez filas de las que dos nombran un principal inexistente
- **THEN** el servicio responde con diez resultados en el mismo orden, ocho válidos y dos con su motivo

#### Scenario: Petición por encima del máximo

- **WHEN** la interfaz envía más filas que el máximo por petición
- **THEN** el servicio la rechaza indicando el máximo y la cantidad recibida, sin consultar el workspace

#### Scenario: Validación sin efectos

- **WHEN** se validan filas importadas
- **THEN** ningún permiso resulta otorgado, revocado ni modificado

### Requirement: Apertura de un lote

El servicio SHALL permitir abrir un lote a partir de una selección de producto cruzado o de una lista de ítems. Al abrirlo SHALL validar la solicitud y sus límites, fijar el orden de los ítems y devolver un identificador opaco del lote, el total de ítems y el total de tramos. Abrir un lote SHALL NO clasificar ni ejecutar nada.

#### Scenario: Apertura de un lote por lista de ítems

- **WHEN** la interfaz abre un lote con 120 ítems importados
- **THEN** el servicio responde con el identificador del lote, 120 ítems y 3 tramos

#### Scenario: Apertura por encima del límite

- **WHEN** la interfaz intenta abrir un lote con más ítems que el límite configurado
- **THEN** el servicio lo rechaza indicando el límite y la cantidad, y no crea el lote

### Requirement: Previsualización de un lote por tramos

El servicio SHALL clasificar un lote tramo a tramo, a petición de la interfaz, y devolver las filas de cada tramo. La previsualización SHALL ser de solo lectura. El lote SHALL quedar confirmable únicamente cuando todos sus tramos hayan sido clasificados.

#### Scenario: Clasificación de un tramo

- **WHEN** la interfaz pide la previsualización del segundo tramo de un lote abierto
- **THEN** el servicio devuelve las filas de ese tramo con su estado y motivo, sin modificar ningún permiso

#### Scenario: Confirmación con tramos sin clasificar

- **WHEN** la interfaz pide ejecutar un tramo de un lote que aún tiene tramos sin previsualizar
- **THEN** el servicio lo rechaza indicando que la previsualización está incompleta

### Requirement: Confirmación de un lote por tramos

El servicio SHALL ejecutar un lote confirmado tramo a tramo, bajo un único identificador de lote. Cada ejecución de tramo SHALL exigir que el lote pertenezca al llamante, siga vigente y conserve la huella de lo previsualizado, y SHALL cumplir la protección de las operaciones que modifican permisos. Cada tramo SHALL revalidar la autorización antes de ejecutar.

#### Scenario: Ejecución de un tramo

- **WHEN** la interfaz envía la ejecución del primer tramo de un lote vigente y completamente previsualizado
- **THEN** el servicio ejecuta los ítems ejecutables de ese tramo y devuelve su resultado por ítem

#### Scenario: Lote de otro llamante

- **WHEN** un usuario envía la ejecución de un tramo de un lote abierto por otro llamante
- **THEN** el servicio la rechaza indicando que no hay lote vigente para él y no ejecuta nada

#### Scenario: Huella distinta

- **WHEN** la ejecución de un tramo llega con una huella que no corresponde a lo previsualizado
- **THEN** el servicio la rechaza y no ejecuta nada

#### Scenario: Tramo sin la marca de la interfaz

- **WHEN** llega la ejecución de un tramo sin la marca de petición propia de la interfaz
- **THEN** el servicio la rechaza sin ejecutar la operación

### Requirement: Vigencia de un lote renovada mientras avanza

La vigencia de un lote SHALL contarse desde su última actividad: cada tramo previsualizado o ejecutado SHALL renovarla. Un lote sin actividad durante el tiempo de vigencia configurado SHALL caducar, y sus tramos pendientes SHALL rechazarse. El servicio SHALL NO conservar credenciales del llamante entre tramos.

#### Scenario: Lote más largo que la vigencia

- **WHEN** el décimo tramo de un lote llega veinte minutos después de la apertura, con una vigencia de quince minutos y un tramo ejecutado cada dos minutos
- **THEN** el servicio lo ejecuta

#### Scenario: Lote sin actividad

- **WHEN** llega un tramo de un lote cuya última actividad es anterior al tiempo de vigencia
- **THEN** el servicio lo rechaza indicando que debe previsualizarse de nuevo

#### Scenario: Reinicio de la aplicación durante un lote

- **WHEN** la aplicación se reinicia entre dos tramos de un lote
- **THEN** el tramo siguiente se rechaza indicando que debe previsualizarse de nuevo, y lo ya aplicado conserva su registro en la bitácora

### Requirement: Cierre de un lote

El servicio SHALL permitir a la interfaz cerrar un lote, terminado o detenido, y SHALL devolver sus totales consolidados. Un lote cerrado SHALL NO admitir más tramos.

#### Scenario: Cierre de un lote detenido

- **WHEN** la interfaz cierra un lote después de ejecutar dos de sus cinco tramos
- **THEN** el servicio devuelve los totales de los dos tramos, indica cuántos ítems quedaron sin ejecutar y rechaza cualquier tramo posterior

### Requirement: Duración de cada petición por debajo del corte

Ninguna operación de validación, previsualización o ejecución SHALL depender de una única petición que procese más ítems que el tamaño de tramo configurado, de modo que cada petición termine por debajo del tiempo máximo que la plataforma concede a una petición.

#### Scenario: Lote de 500 ítems

- **WHEN** se previsualiza y se ejecuta un lote de 500 ítems
- **THEN** ninguna petición procesa más de un tramo y todas responden antes del corte de la plataforma
