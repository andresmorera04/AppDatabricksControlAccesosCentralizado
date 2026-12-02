# grant-management-ui Specification

## Purpose

Proporciona una interfaz web minimalista para otorgar privilegios con la autorización del usuario llamante (identidad OBO y privilegios efectivos), ejecutando con su credencial OBO donde es viable y con la identidad de la App en modo broker donde OBO es inviable, guiando la selección de principals, objetos y privilegios, mostrando antes de ejecutar qué ítems están autorizados y presentando después un reporte completo por ítem.

## Requirements

### Requirement: Autenticación on-behalf-of y aislamiento del llamante

La Databricks App SHALL autenticar al usuario mediante su contexto on-behalf-of y SHALL evaluar toda autorización con su identidad y privilegios efectivos. La ejecución SHALL usar su credencial OBO donde es viable (grants UC vía SQL y ACL de Apps) y la identidad de la App en modo broker donde OBO es inviable (SCIM y ACL del plano de control), únicamente tras validar la autoridad del llamante conforme a `app-broker-grants`. SHALL NO compartir credenciales ni autorizaciones entre sesiones.

#### Scenario: Usuario autenticado correctamente

- **WHEN** un usuario accede con un contexto on-behalf-of válido
- **THEN** la interfaz muestra su identidad resuelta y habilita el flujo de selección usando sus privilegios

#### Scenario: Contexto o token no válido

- **WHEN** la invocación no incluye un contexto on-behalf-of válido o su token está expirado
- **THEN** la interfaz deshabilita previsualización y ejecución, muestra un mensaje controlado y registra el error sin realizar cambios

#### Scenario: Dos usuarios con privilegios distintos

- **WHEN** dos usuarios utilizan la App con privilegios efectivos diferentes
- **THEN** cada sesión autoriza exclusivamente con la identidad y privilegios de su propio llamante, y cualquier ejecución con la identidad de la App queda condicionada a esa autorización

#### Scenario: No herencia de credenciales de la App en runtime

- **WHEN** el runtime de la App expone en el entorno las credenciales OAuth de su propio service principal
- **THEN** la composición OBO fija el método de autenticación explícito al token del llamante, la identidad de la App jamás se usa para evaluar autorización ni se mezcla con el token OBO, y la ejecución con el SP solo ocurre en modo broker tras validar la autoridad del llamante

#### Scenario: Ejecución broker autorizada en el plano de control

- **WHEN** el llamante tiene validado el privilegio efectivo requerido sobre un warehouse, cluster, serverless compute object o los tokens
- **THEN** la operación sobre la ACL se ejecuta con la identidad de la App y el evento de bitácora registra el usuario OBO del llamante

#### Scenario: Bloqueo sin autoridad aunque el SP pueda ejecutar

- **WHEN** el llamante carece del privilegio efectivo requerido sobre un objeto del plano de control
- **THEN** el ítem queda bloqueado con su motivo y no se ejecuta con la identidad de la App, aunque el service principal tenga privilegios suficientes para realizarlo

### Requirement: Descubrimiento de principals y objetos

La interfaz SHALL ofrecer usuarios, grupos, service principals y objetos de todos los tipos que permite elegir, incluidos volúmenes, external locations y todos los serverless compute objects. Los SHALL descubrir con la credencial OBO del llamante (Unity Catalog, SQL warehouses y Databricks Apps) o, para SCIM y cómputo, sin scopes OBO, con la identidad de la App en modo broker. Un fallo de descubrimiento SHALL mostrarse de forma controlada, sin elevar privilegios ni parecer una lista vacía.

#### Scenario: Opciones descubiertas para el tipo elegido

- **WHEN** el usuario selecciona un tipo de principal u objeto y el workspace permite listarlo
- **THEN** la interfaz presenta las entradas descubiertas con identificadores utilizables para construir la solicitud

#### Scenario: Listados SCIM y de cómputo con la identidad de la App

- **WHEN** la interfaz necesita opciones de usuarios, grupos, service principals, clusters o serverless compute objects
- **THEN** los listados se obtienen con la identidad de la App en modo broker y se presentan como opciones, sin que ello habilite ejecución alguna sin la autorización del llamante

#### Scenario: Descubrimiento denegado o no disponible

- **WHEN** el workspace deniega o falla el listado de un tipo de principal u objeto
- **THEN** la interfaz informa que no pudo descubrir esas opciones, registra el error y no habilita una ejecución basada en datos incompletos

#### Scenario: Volúmenes de un esquema

- **WHEN** el usuario elige el tipo volumen, un catálogo y un esquema que contiene volúmenes visibles para el llamante
- **THEN** la interfaz lista esos volúmenes con la credencial OBO del llamante

#### Scenario: External locations

- **WHEN** el usuario elige el tipo external location y el llamante puede ver external locations
- **THEN** la interfaz las lista con la credencial OBO del llamante

#### Scenario: Serverless compute interactivo y automatizado

- **WHEN** el usuario elige el tipo cómputo serverless en un workspace que tiene los objetos «Default Interactive Compute» y «Default Automated Compute»
- **THEN** la interfaz ofrece ambos como opciones

### Requirement: Selección de privilegios guiada por la matriz

La interfaz SHALL presentar como seleccionables únicamente los privilegios válidos para el tipo de objeto elegido. Al cambiar el tipo, SHALL descartar selecciones incompatibles antes de permitir la previsualización.

#### Scenario: Privilegios filtrados por tipo

- **WHEN** el usuario selecciona un tipo de objeto
- **THEN** las opciones de privilegio contienen exactamente las combinaciones válidas declaradas para ese tipo y ninguna de otro tipo

#### Scenario: Cambio de tipo con selección previa

- **WHEN** el usuario cambia el tipo de objeto después de seleccionar privilegios
- **THEN** la interfaz elimina los privilegios incompatibles y exige una nueva previsualización antes de ejecutar

### Requirement: Disponibilidad según privilegios efectivos

En el plano de control, la interfaz SHALL evaluar la autoridad de administración del llamante y marcar como no disponibles, con su motivo, las combinaciones que no pueda otorgar; una opción inhabilitada SHALL NO poder enviarse a ejecución. En el plano de datos SHALL mostrar una indicación orientativa de la autoridad y SHALL NO inhabilitar combinaciones por una regla propia: decide Unity Catalog al ejecutar con la credencial del llamante.

#### Scenario: Objeto sin autorización para el privilegio elegido

- **WHEN** un objeto descubierto del plano de control no tiene la autoridad de administración del llamante requerida para una selección del usuario
- **THEN** esa combinación aparece no disponible con el mensaje de privilegios insuficientes y no puede confirmarse para ejecución

#### Scenario: Selección con disponibilidad mixta

- **WHEN** en una selección 1 a N algunos objetos son autorizados y otros no para los privilegios elegidos
- **THEN** la interfaz distingue visualmente ambos grupos y conserva sus motivos para la previsualización

#### Scenario: Administrador del workspace sobre un objeto del plano de control

- **WHEN** un administrador del workspace selecciona un SQL warehouse, un serverless compute object, una Databricks App o el uso de tokens
- **THEN** las combinaciones aparecen disponibles, sin un bloqueo por falta de `CAN_MANAGE`

#### Scenario: Objeto del plano de datos sin otorgamiento visible

- **WHEN** el llamante es propietario de una tabla o administrador del metastore y la consulta de otorgamientos no lo muestra con el privilegio elegido
- **THEN** la combinación aparece disponible con la indicación «no determinada; decide Unity Catalog» y puede enviarse a ejecución

### Requirement: Cardinalidades admitidas por la interfaz

La interfaz SHALL admitir solicitudes 1 a 1, 1 a N y N a 1, con uno o varios privilegios, y SHALL rechazar N a M antes de consultar o ejecutar grants. Cada solicitud SHALL usar un único tipo de objeto para que el filtrado de privilegios sea inequívoco.

#### Scenario: Flujo 1 a 1

- **WHEN** el usuario selecciona un principal, uno o varios privilegios y un objeto
- **THEN** la interfaz admite la solicitud y genera un ítem por privilegio para su previsualización

#### Scenario: Flujo 1 a N

- **WHEN** el usuario selecciona un principal, uno o varios privilegios y varios objetos del mismo tipo
- **THEN** la interfaz admite la solicitud y genera ítems por cada combinación objeto-privilegio

#### Scenario: Flujo N a 1

- **WHEN** el usuario selecciona varios principals, uno o varios privilegios y un objeto
- **THEN** la interfaz admite la solicitud y genera ítems por cada combinación principal-privilegio

#### Scenario: Cardinalidad N a M rechazada

- **WHEN** el usuario intenta seleccionar varios principals y varios objetos simultáneamente
- **THEN** la interfaz muestra que N a M está fuera de alcance y no genera previsualización ni ejecuta operación alguna

### Requirement: Validación de la solicitud antes de previsualizar

La interfaz SHALL exigir al menos un principal, un privilegio y un objeto, además de identificadores válidos, antes de iniciar la previsualización. Una solicitud incompleta SHALL producir un mensaje específico sin invocar operaciones de grant.

#### Scenario: Conjunto obligatorio vacío

- **WHEN** el usuario solicita previsualizar sin seleccionar alguno de los conjuntos obligatorios
- **THEN** la interfaz identifica el conjunto faltante y no inicia pre-flight ni ejecución

#### Scenario: Identificador inválido

- **WHEN** una entrada contiene un identificador vacío o no válido para el dominio
- **THEN** la interfaz muestra el error de validación correspondiente sin ejecutar ningún cambio

### Requirement: Previsualización del split ejecutable y bloqueado

Antes de habilitar la ejecución, la interfaz SHALL mostrar todos los ítems planificados como ejecutables o bloqueados, con principal, privilegio, objeto, estado y motivo. La previsualización SHALL ser de solo lectura y SHALL NO otorgar, revocar ni modificar permisos. En el plano de datos SHALL ser orientativa: muestra los ítems como ejecutables con la indicación de autoridad y deja la decisión a Unity Catalog, conservando el bloqueo por la matriz de compatibilidad.

#### Scenario: Previsualización con resultado mixto

- **WHEN** una solicitud contiene ítems ejecutables e ítems bloqueados por matriz o privilegios insuficientes
- **THEN** la previsualización incluye ambos grupos con su motivo y no modifica ningún grant

#### Scenario: Todos los ítems bloqueados

- **WHEN** ningún ítem supera la clasificación previa
- **THEN** la interfaz muestra todos los bloqueos y no habilita la ejecución

#### Scenario: Ítem del plano de datos con autoridad no determinada

- **WHEN** un ítem del plano de datos es válido según la matriz y los otorgamientos consultados no confirman la autoridad del llamante
- **THEN** la previsualización lo muestra como ejecutable con la indicación «no determinada; decide Unity Catalog» y la ejecución queda habilitada

#### Scenario: Ítem del plano de datos incompatible con la matriz

- **WHEN** un ítem del plano de datos combina un privilegio no válido para su tipo de objeto
- **THEN** la previsualización lo muestra bloqueado por la matriz, con independencia de la indicación de autoridad

### Requirement: Confirmación explícita y revalidación al ejecutar

La interfaz SHALL exigir una confirmación posterior a una previsualización vigente antes de ejecutar. Al confirmar, SHALL repetir la clasificación de autorización; un cambio en el formulario o una previsualización ya consumida SHALL invalidar la confirmación anterior. La previsualización vigente SHALL conservarse en el servidor, asociada a su llamante, con caducidad configurable y de un solo uso; SHALL NO conservar credenciales.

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
- **THEN** la solicitud se ejecuta una sola vez y la segunda confirmación indica que debe previsualizarse de nuevo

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

### Requirement: Resultados parciales y reporte final por ítem

Tras ejecutar, la interfaz SHALL presentar todos los ítems con estado `otorgado`, `fallido` o `privilegios_insuficientes` y su detalle, sin ocultar bloqueados ni detenerse por fallos parciales. Para lotes SHALL incluir totales por estado y conservar el orden de planificación.

#### Scenario: Reporte con resultados parciales

- **WHEN** una ejecución termina con ítems otorgados, fallidos y con privilegios insuficientes
- **THEN** el reporte muestra los tres estados, el detalle de cada ítem y los bloqueados que no llegaron a ejecución

#### Scenario: Totales de un lote

- **WHEN** finaliza una solicitud 1 a N o N a 1
- **THEN** la interfaz muestra el total de ítems y los totales por estado coherentes con el detalle presentado

### Requirement: Errores controlados, auditoría y protección de secretos

Los errores de interfaz, descubrimiento y ejecución SHALL capturarse y registrarse con el usuario llamante cuando esté disponible. Tokens, encabezados de autorización y secretos SHALL NO mostrarse ni registrarse; un fallo de bitácora SHALL NO ocultar el reporte ya obtenido.

#### Scenario: Error controlado con identidad conocida

- **WHEN** ocurre un error durante una acción de la interfaz con identidad OBO resuelta
- **THEN** el sistema muestra un mensaje comprensible, registra el error con ese usuario y evita una excepción no controlada

#### Scenario: Fallo de bitácora después de procesar

- **WHEN** el pipeline produjo un reporte pero la escritura de auditoría falla
- **THEN** la interfaz conserva y muestra el reporte y deja constancia del fallo sin exponer credenciales

### Requirement: Interfaz y mensajes en español

Todos los controles, estados, instrucciones y mensajes visibles de la interfaz SHALL presentarse en español y usar el vocabulario del dominio. Los mensajes de privilegios insuficientes SHALL identificar objeto, plano, privilegio requerido y privilegio faltante, y SHALL nombrar la autoridad que realmente se evaluó: el nivel de administración y la pertenencia al grupo de administradores en el plano de control, o el motivo reportado por Unity Catalog en el plano de datos.

#### Scenario: Flujo completo comprensible en español

- **WHEN** un usuario recorre selección, previsualización, confirmación y reporte
- **THEN** encuentra instrucciones y estados en español sin necesidad de interpretar errores técnicos del transporte

#### Scenario: Mensaje de privilegios insuficientes

- **WHEN** la interfaz presenta un ítem bloqueado por falta de privilegios
- **THEN** el mensaje identifica el objeto, su plano, el privilegio requerido y el privilegio faltante

#### Scenario: Mensaje de bloqueo en el plano de control

- **WHEN** la interfaz presenta un ítem del plano de control bloqueado por falta de autoridad
- **THEN** el mensaje indica que el llamante no tiene nivel de administración sobre el objeto, ni directo ni heredado, y que no es administrador del workspace

#### Scenario: Mensaje de rechazo en el plano de datos

- **WHEN** la interfaz presenta un ítem del plano de datos rechazado por Unity Catalog
- **THEN** el mensaje presenta el motivo reportado por Unity Catalog y no afirma que al llamante le falte `MANAGE`

### Requirement: Despliegue multi-entorno Free y Azure Databricks

La App `securitymanager` (título `SecurityManager`) SHALL poder desplegarse y operar tanto en `andresFree` como en `andresAzureDev` (dominio real), con la configuración de cada entorno resuelta desde `config/app_properties.json` (incluido `IdWarehouse`). En Azure, la App SHALL permanecer detenida fuera de las ejecuciones de prueba para evitar costos.

#### Scenario: Ejecución en Free

- **WHEN** la App se despliega en `andresFree`
- **THEN** el flujo completo opera con la configuración de ese entorno y su `IdWarehouse` correspondiente

#### Scenario: Ejecución en Azure Databricks

- **WHEN** la App se despliega en `andresAzureDev`
- **THEN** el flujo completo opera con la configuración de ese entorno, incluida la verificación de aislamiento con un segundo llamante real

#### Scenario: App detenida fuera de pruebas en Azure

- **WHEN** no hay ejecuciones de prueba en curso en Azure
- **THEN** la App permanece detenida y solo se arranca para ejecutar las pruebas, deteniéndose al terminar

### Requirement: Selección de contenedores en cascada

La interfaz SHALL ofrecer los contenedores de un objeto de Unity Catalog como listas desplegables de selección única encadenadas (catálogo, luego esquema), pobladas con las opciones descubiertas para el llamante, y SHALL ofrecer los objetos finales como lista de selección múltiple. La interfaz SHALL NO pedir el nombre de un catálogo ni de un esquema como texto libre.

#### Scenario: Selección de un esquema

- **WHEN** el usuario elige el tipo de objeto esquema
- **THEN** la interfaz muestra una lista desplegable de catálogos de selección única y, al elegir uno, lista sus esquemas como opciones de selección múltiple

#### Scenario: Selección de una tabla, vista, volumen o modelo

- **WHEN** el usuario elige un tipo de objeto contenido en un esquema
- **THEN** la interfaz muestra la lista de catálogos, al elegir uno la lista de sus esquemas, y al elegir un esquema los objetos de ese tipo como opciones de selección múltiple

#### Scenario: Cambio del contenedor padre

- **WHEN** el usuario cambia el catálogo después de haber elegido esquema u objetos
- **THEN** la interfaz descarta el esquema y los objetos elegidos, vuelve a poblar las listas dependientes e invalida la previsualización anterior

#### Scenario: Contenedor sin opciones

- **WHEN** el contenedor elegido no tiene objetos del tipo solicitado
- **THEN** la interfaz indica que no hay opciones para ese contenedor, sin ofrecer una entrada ficticia seleccionable

#### Scenario: Tipo de objeto sin contenedor

- **WHEN** el usuario elige un tipo de objeto que no pertenece a un catálogo o esquema
- **THEN** la interfaz no muestra listas de contenedores y lista directamente los objetos de ese tipo

### Requirement: Privilegios coherentes mientras se listan las opciones

Al elegir un tipo de objeto, la interfaz SHALL ofrecer los privilegios de ese tipo sin esperar a que terminen los listados de contenedores y objetos, SHALL NO ofrecer los de otro tipo mientras tanto y SHALL indicar que está listando.

#### Scenario: Privilegios del tipo elegido durante el listado

- **WHEN** el usuario cambia el tipo de objeto y los listados aún no han terminado
- **THEN** los privilegios ofrecidos son los del tipo recién elegido y la interfaz indica que está listando las opciones

### Requirement: Aviso de un objeto previsualizado que deja de estar disponible

Cuando un objeto previsualizado, o su contenedor, deje de figurar entre las opciones descubiertas, la interfaz SHALL invalidar la previsualización sin ejecutar nada y SHALL avisar nombrando el objeto. SHALL NO mostrar ese aviso cuando el usuario cambia la selección ni cuando falla el listado.

#### Scenario: Objeto eliminado antes de confirmar

- **WHEN** un objeto previsualizado deja de existir y el usuario pulsa confirmar
- **THEN** no se ejecuta nada, la previsualización queda invalidada y la interfaz avisa nombrando el objeto

#### Scenario: Contenedor eliminado antes de confirmar

- **WHEN** el catálogo o el esquema de un objeto previsualizado deja de existir
- **THEN** la interfaz avisa nombrando el objeto y exige una nueva previsualización

#### Scenario: Cambio de selección hecho por el usuario

- **WHEN** el usuario quita un objeto o cambia de contenedor y el objeto sigue existiendo
- **THEN** la previsualización se invalida sin el aviso de objeto no disponible

### Requirement: Filtro del principal por tipo y uso del principal elegido

La interfaz SHALL listar como principals seleccionables únicamente los del tipo de principal elegido y SHALL construir la solicitud exactamente con los principals que el usuario seleccionó. La interfaz SHALL NO sustituir la selección del usuario por otro principal del mismo tipo.

#### Scenario: Lista filtrada por tipo

- **WHEN** el usuario elige el tipo de principal grupo
- **THEN** la lista de principals contiene solo grupos y ningún usuario ni service principal

#### Scenario: Principal elegido usado en la solicitud

- **WHEN** el usuario elige un principal que no es el primero de la lista y previsualiza
- **THEN** todos los ítems de la previsualización y de la ejecución nombran ese principal

#### Scenario: Cambio del tipo de principal

- **WHEN** el usuario cambia el tipo de principal después de elegir principals
- **THEN** la interfaz descarta los principals elegidos del tipo anterior e invalida la previsualización anterior

#### Scenario: Varios principals sobre un objeto

- **WHEN** el usuario elige varios principals del mismo tipo y un único objeto
- **THEN** la interfaz admite la solicitud N a 1 y genera ítems para cada principal elegido

#### Scenario: Tipo de principal sin opciones

- **WHEN** el workspace no tiene principals del tipo elegido
- **THEN** la interfaz indica que no hay opciones y no permite previsualizar con un principal ficticio

### Requirement: Motivo comprensible en los ítems no otorgados

Todo ítem que la interfaz reporte con un estado distinto de `otorgado` SHALL mostrar un motivo en español que identifique el objeto, la operación intentada y la causa, y SHALL distinguir un rechazo por autoridad de un fallo técnico. La interfaz SHALL NO presentar como único detalle el nombre de una excepción ni un código de transporte.

#### Scenario: Otorgamiento rechazado sobre un SQL warehouse

- **WHEN** el otorgamiento de `CAN_USE` sobre un SQL warehouse no se aplica
- **THEN** el reporte muestra el ítem con su estado y un motivo legible que identifica el warehouse y la causa

#### Scenario: Selección incompleta al previsualizar

- **WHEN** el usuario intenta previsualizar con una selección incompleta o inválida
- **THEN** la interfaz explica en español qué falta o qué es inválido, sin mostrar el nombre de una excepción

### Requirement: Respuesta ágil de la interfaz

La interfaz SHALL reutilizar durante la sesión los listados ya descubiertos, sin volver a consultarlos en cada interacción, y SHALL ofrecer una acción para actualizarlos. Las interacciones que no requieren datos nuevos del servidor SHALL responder de inmediato. Mientras una consulta está en curso, la interfaz SHALL indicarlo en el control afectado sin bloquear el resto de la pantalla.

#### Scenario: Regreso a un tipo de objeto ya listado

- **WHEN** el usuario elige un tipo de objeto, cambia a otro y vuelve al primero
- **THEN** las opciones del primero aparecen sin una nueva espera de listado

#### Scenario: Actualización manual de las opciones

- **WHEN** el usuario pulsa la acción de actualizar un listado
- **THEN** la interfaz vuelve a descubrir esas opciones y muestra las vigentes

#### Scenario: Consulta en curso

- **WHEN** un listado está en curso
- **THEN** el control afectado indica que está listando y los demás controles de la pantalla siguen respondiendo

#### Scenario: Listado extenso

- **WHEN** un listado contiene cientos de opciones
- **THEN** la lista se desplaza y se filtra con fluidez, sin congelar la pantalla

### Requirement: Listados reutilizados sin mezclar llamantes

Los listados que dependen de lo que el llamante puede ver SHALL reutilizarse únicamente para ese mismo llamante. La reutilización de listados SHALL NO sustituir la evaluación de autorización, que se realiza en cada previsualización y en cada confirmación.

#### Scenario: Dos usuarios con visibilidad distinta

- **WHEN** dos usuarios que ven catálogos distintos usan la aplicación a la vez
- **THEN** cada uno recibe únicamente los catálogos visibles para él

#### Scenario: Autorización siempre vigente

- **WHEN** un objeto figura en un listado reutilizado pero el llamante perdió autoridad sobre él
- **THEN** la previsualización y la confirmación evalúan la autoridad vigente y no la que existía al listar
