# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
