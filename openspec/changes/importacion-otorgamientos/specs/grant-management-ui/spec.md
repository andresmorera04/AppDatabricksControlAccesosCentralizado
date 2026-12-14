# Spec Delta

## MODIFIED Requirements

### Requirement: Cardinalidades admitidas por la interfaz

La interfaz SHALL admitir solicitudes 1 a 1, 1 a N, N a 1 y N a M, con uno o varios privilegios, que se aplican por igual a todos los principals sobre todos los objetos. Cada solicitud del modo manual SHALL usar un único tipo de objeto, donde las variantes de «Tablas / Vistas» cuentan como un mismo tipo; SHALL NO admitir objetos de tipos distintos en una misma acción manual. El modo «Importar» SHALL admitir filas con objetos de tipos distintos.

#### Scenario: Flujo 1 a 1

- **WHEN** el usuario selecciona un principal, uno o varios privilegios y un objeto
- **THEN** la interfaz admite la solicitud y genera un ítem por privilegio para su previsualización

#### Scenario: Flujo 1 a N

- **WHEN** el usuario selecciona un principal, uno o varios privilegios y varios objetos del mismo tipo
- **THEN** la interfaz admite la solicitud y genera ítems por cada combinación objeto-privilegio

#### Scenario: Flujo N a 1

- **WHEN** el usuario selecciona varios principals, uno o varios privilegios y un objeto
- **THEN** la interfaz admite la solicitud y genera ítems por cada combinación principal-privilegio

#### Scenario: Flujo N a M sobre tablas y vistas

- **WHEN** el usuario selecciona cinco usuarios, el privilegio `SELECT`, cinco tablas delta y dos vistas materializadas
- **THEN** la interfaz admite la solicitud y genera treinta y cinco ítems, uno por cada combinación principal-objeto

#### Scenario: Flujo N a M con principals de tipos mixtos

- **WHEN** el usuario selecciona dos grupos y dos usuarios, un privilegio y dos SQL warehouses
- **THEN** la interfaz admite la solicitud y genera ocho ítems

#### Scenario: Cardinalidad N a M rechazada

- **WHEN** llega una solicitud con varios principals y varios objetos de tipos de objeto distintos
- **THEN** la interfaz la rechaza con un mensaje que indica que una acción admite un único tipo de objeto, y no genera previsualización ni ejecuta operación alguna

#### Scenario: Objetos de tipos distintos en una misma acción

- **WHEN** el usuario intenta combinar en una misma solicitud tablas delta con cómputos clásicos
- **THEN** la interfaz no lo permite: al cambiar el tipo de objeto descarta los objetos del tipo anterior y sus privilegios, y nunca envía a previsualizar objetos de dos tipos

#### Scenario: Importación con objetos de tipos distintos

- **WHEN** el usuario importa un archivo con una fila sobre un catálogo, otra sobre una tabla delta y otra sobre un SQL warehouse
- **THEN** la interfaz admite las tres filas en una misma revisión y cada una se clasifica según su propio tipo

### Requirement: Confirmación explícita y revalidación al ejecutar

La interfaz SHALL exigir una confirmación posterior a una previsualización vigente antes de ejecutar. Al confirmar, SHALL repetir la clasificación de autorización; un cambio en el formulario o una previsualización ya consumida SHALL invalidar la confirmación anterior. La previsualización vigente SHALL conservarse en el servidor, asociada a su llamante, con caducidad configurable y cada tramo de un solo uso; SHALL NO conservar credenciales.

#### Scenario: Ejecución confirmada por el usuario

- **WHEN** el usuario confirma una previsualización vigente con al menos un ítem ejecutable
- **THEN** la interfaz procesa la solicitud una sola vez y presenta el reporte resultante

#### Scenario: Formulario modificado tras previsualizar

- **WHEN** el usuario cambia principals, privilegios u objetos después de previsualizar
- **THEN** la previsualización anterior queda invalidada y la ejecución exige una nueva revisión

#### Scenario: Privilegios modificados entre revisión y ejecución

- **WHEN** la autorización del llamante cambia después de la previsualización
- **THEN** la ejecución vuelve a clasificar los ítems y el reporte refleja la autorización vigente al confirmar

#### Scenario: Confirmación en una interacción posterior

- **WHEN** el usuario previsualiza y, en una interacción posterior de la pantalla, confirma sin haber cambiado la selección
- **THEN** la interfaz conserva la previsualización vigente y ejecuta la solicitud una sola vez, sin conservar credenciales entre interacciones

#### Scenario: Confirmación repetida

- **WHEN** la misma confirmación se envía dos veces, por doble clic o por repetición de la petición
- **THEN** la solicitud se ejecuta una sola vez y la segunda confirmación devuelve el resultado ya obtenido, sin aplicar de nuevo ningún ítem

#### Scenario: Previsualización caducada

- **WHEN** el usuario confirma después de vencido el tiempo de vigencia configurado de la previsualización
- **THEN** no se ejecuta nada y la interfaz indica que debe previsualizar de nuevo

#### Scenario: Reinicio de la aplicación entre revisión y confirmación

- **WHEN** la aplicación se reinicia después de una previsualización y el usuario confirma
- **THEN** no se ejecuta nada y la interfaz indica que debe previsualizar de nuevo

#### Scenario: Previsualización de otro llamante

- **WHEN** un usuario intenta confirmar una previsualización obtenida por otro llamante
- **THEN** no se ejecuta nada y la interfaz indica que no hay previsualización vigente para él

#### Scenario: Dos pestañas del mismo usuario

- **WHEN** el mismo usuario previsualiza solicitudes distintas en dos pestañas y confirma una de ellas
- **THEN** se ejecuta únicamente la solicitud de esa pestaña y la previsualización de la otra sigue vigente

#### Scenario: Una sola confirmación para un lote de varios tramos

- **WHEN** el usuario confirma un lote de 120 ítems ejecutables
- **THEN** la interfaz ejecuta los tres tramos uno tras otro sin pedir otra confirmación y presenta un único reporte

#### Scenario: Lote que tarda más que la vigencia inicial

- **WHEN** un lote de varios tramos sigue ejecutándose pasado el tiempo de vigencia configurado desde la previsualización
- **THEN** los tramos siguientes se ejecutan, porque cada tramo terminado renueva la vigencia

#### Scenario: Lote abandonado

- **WHEN** el usuario deja de enviar tramos y transcurre el tiempo de vigencia configurado desde el último tramo
- **THEN** los tramos pendientes ya no pueden ejecutarse y la interfaz indica que debe previsualizar de nuevo

## ADDED Requirements

### Requirement: Modo Importar en Otorgar accesos

La pantalla de otorgamiento SHALL ofrecer una acción «Importar» que abre una ventana emergente para elegir un archivo Excel o CSV. La ventana SHALL indicar el formato exigido. Si el archivo se rechaza, SHALL mostrar el motivo y permitir elegir otro sin perder la selección manual existente.

#### Scenario: Apertura de la ventana de importación

- **WHEN** el usuario pulsa «Importar» en Otorgar accesos
- **THEN** se abre una ventana emergente que pide un archivo `.xlsx` o CSV y muestra el encabezado exigido

#### Scenario: Archivo rechazado

- **WHEN** el usuario elige un archivo que no cumple el formato
- **THEN** la ventana muestra el motivo del rechazo y sigue abierta para elegir otro archivo

#### Scenario: Importación cancelada

- **WHEN** el usuario cierra la ventana sin importar
- **THEN** la pantalla conserva la selección manual que tenía

### Requirement: Revisión alimentada por la importación

Al terminar la validación de un archivo, la ventana SHALL cerrarse y la pantalla SHALL mostrar la revisión habitual con las filas importadas. Los selectores manuales SHALL sustituirse por un resumen de la importación (nombre del archivo, filas leídas, válidas, con error y repetidas) con la acción de descartarla y volver al modo manual.

#### Scenario: Importación validada

- **WHEN** termina la validación de un archivo de 40 filas con 3 errores
- **THEN** la ventana se cierra y la pantalla muestra el resumen «40 filas, 37 válidas, 3 con error» y la revisión con las 40 filas

#### Scenario: Descartar la importación

- **WHEN** el usuario descarta la importación
- **THEN** la revisión desaparece, los selectores manuales vuelven a mostrarse vacíos y no se ejecuta nada

#### Scenario: Navegación con una importación sin confirmar

- **WHEN** el usuario intenta salir de la pantalla con una importación revisada y sin confirmar
- **THEN** la interfaz le advierte que perderá la importación antes de salir

### Requirement: Estado error de validación en la revisión

La revisión SHALL mostrar las filas importadas que no superaron la validación con el estado «error de validación» y su motivo, distinguidas de las ejecutables y de las bloqueadas. Las filas con error de validación SHALL NO ejecutarse, y la confirmación SHALL quedar deshabilitada mientras no haya al menos una fila ejecutable.

#### Scenario: Revisión con los tres estados

- **WHEN** una importación tiene filas ejecutables, bloqueadas por autorización y con error de validación
- **THEN** la revisión muestra los tres grupos con su motivo y sus totales

#### Scenario: Confirmación con filas con error

- **WHEN** el usuario confirma una importación que conserva filas con error de validación
- **THEN** solo se ejecutan las filas ejecutables y el reporte conserva las filas con error con su motivo

#### Scenario: Todas las filas con error

- **WHEN** ninguna fila de la importación es ejecutable
- **THEN** la confirmación no se habilita

### Requirement: Quitar las filas con errores y descargar errores

Junto a la revisión de una importación, la interfaz SHALL ofrecer quitar de una vez las filas con error o bloqueadas, y la acción «Descargar errores», que descarga esas filas con su motivo en el formato del archivo importado. La descarga SHALL seguir disponible después de quitarlas y después de ejecutar el lote.

#### Scenario: Descarga de errores

- **WHEN** el usuario pulsa «Descargar errores» en una importación con 3 filas con error
- **THEN** el navegador descarga un archivo con esas 3 filas y su motivo

#### Scenario: Quitar y luego descargar

- **WHEN** el usuario quita las filas con errores y después pulsa «Descargar errores»
- **THEN** la revisión ya no las muestra y la descarga contiene igualmente las filas quitadas

### Requirement: Revisión siempre con el lote completo

La revisión SHALL mostrar todos los ítems del lote en una sola tabla, sea cual sea su tamaño. Cuando la previsualización se obtiene en varios tramos, la tabla SHALL aparecer solo cuando todos han terminado; si un tramo falla, la interfaz SHALL NO mostrar una revisión parcial y SHALL ofrecer reintentarlo o descartar.

#### Scenario: Lote de 120 ítems

- **WHEN** el usuario previsualiza un lote de 120 ítems
- **THEN** la revisión muestra las 120 filas en una sola tabla, con sus totales

#### Scenario: Previsualización a medias

- **WHEN** han respondido dos de los tres tramos de la previsualización
- **THEN** la tabla aún no se muestra y la confirmación no está disponible

#### Scenario: Tramo de previsualización fallido

- **WHEN** falla uno de los tramos de la previsualización
- **THEN** la interfaz no muestra ninguna fila y ofrece reintentar ese tramo o descartar

### Requirement: Ejecución por tramos con avance visible

Al confirmar, la interfaz SHALL enviar el lote en tramos del tamaño configurado, uno tras otro, con una sola confirmación del usuario, y SHALL mostrar el avance en la ventana de progreso. Un lote que cabe en un tramo SHALL ejecutarse de una vez. Aplica al modo manual y al modo importar. La pantalla SHALL NO limitarse a cambiar el texto del botón.

#### Scenario: Lote de 500 ítems

- **WHEN** el usuario confirma un lote de 500 ítems con tramos de 50
- **THEN** la interfaz envía diez tramos consecutivos, la ventana de progreso avanza con cada uno y al final se muestra un único reporte de 500 ítems

#### Scenario: Lote de 50 ítems

- **WHEN** el usuario confirma un lote de 50 ítems
- **THEN** la interfaz lo ejecuta en una sola petición, con la barra en modo indeterminado

#### Scenario: Lote manual de más de un tramo

- **WHEN** el usuario confirma en el modo manual una selección que produce 80 ítems
- **THEN** la interfaz la ejecuta en dos tramos, igual que un lote importado

### Requirement: Reporte de un lote detenido o incompleto

Cuando un lote por tramos se detiene antes del último tramo, el reporte SHALL mostrar los ítems ya procesados con su resultado y los no enviados con el estado «sin ejecutar», con sus totales, y SHALL indicar que el lote quedó incompleto.

#### Scenario: Lote detenido por el usuario

- **WHEN** el usuario detiene un lote de 200 ítems después del segundo tramo
- **THEN** el reporte muestra 100 ítems con su resultado, 100 como «sin ejecutar» y el aviso de lote incompleto
