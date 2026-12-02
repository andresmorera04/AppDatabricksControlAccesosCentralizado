# app-web-api Specification

## Purpose

Define el contrato de servicio entre la interfaz web y el backend de la aplicación: cada petición se autentica con el contexto on-behalf-of del llamante, las operaciones que modifican permisos están protegidas contra invocaciones ajenas a la propia interfaz, los errores se devuelven de forma controlada y sin secretos, y la plataforma puede verificar la salud del servicio.

## Requirements

### Requirement: Autenticación on-behalf-of en cada petición

Toda petición a una operación del servicio SHALL resolverse con el contexto on-behalf-of presente en esa misma petición. El servicio SHALL NO reutilizar la credencial de una petición anterior ni la de otro llamante, y SHALL NO conservar tokens entre peticiones. Una petición sin contexto on-behalf-of válido SHALL rechazarse sin ejecutar la operación.

#### Scenario: Petición con contexto válido

- **WHEN** llega una petición con un contexto on-behalf-of válido
- **THEN** la operación se evalúa con la identidad y los privilegios de ese llamante

#### Scenario: Petición sin contexto on-behalf-of

- **WHEN** llega una petición a una operación sin contexto on-behalf-of o con un token expirado
- **THEN** el servicio la rechaza con una respuesta de no autenticado, no ejecuta la operación y registra el error sin el token

#### Scenario: Dos llamantes simultáneos

- **WHEN** dos usuarios con privilegios distintos invocan la misma operación al mismo tiempo
- **THEN** cada respuesta refleja exclusivamente la identidad y los privilegios de su propio llamante

### Requirement: Protección de las operaciones que modifican permisos

Las operaciones que otorgan, revocan o modifican permisos SHALL aceptarse únicamente cuando provienen de la propia interfaz de la aplicación: SHALL exigir un método de escritura, un cuerpo JSON y la marca de petición propia de la interfaz, y SHALL rechazar las que procedan de otro origen. Las operaciones de solo lectura SHALL NO modificar permisos.

#### Scenario: Confirmación desde la propia interfaz

- **WHEN** la interfaz envía la confirmación de una previsualización vigente
- **THEN** el servicio la acepta y la procesa

#### Scenario: Invocación desde otro origen

- **WHEN** una página de otro origen intenta invocar una operación que modifica permisos usando la sesión del usuario
- **THEN** el servicio la rechaza y no modifica ningún permiso

#### Scenario: Operación de escritura sin la marca de la interfaz

- **WHEN** llega una petición de escritura sin la marca de petición propia de la interfaz o con un cuerpo que no es JSON
- **THEN** el servicio la rechaza sin ejecutar la operación

#### Scenario: Lectura sin efectos

- **WHEN** se invoca cualquier operación de listado, descubrimiento o previsualización
- **THEN** ningún permiso resulta otorgado, revocado ni modificado

### Requirement: Respuestas de error controladas y sin secretos

Todo error del servicio SHALL devolverse con una estructura uniforme que incluya un código estable y un mensaje comprensible en español, y SHALL registrarse en la bitácora de errores con el usuario llamante cuando esté disponible. Ninguna respuesta ni registro SHALL contener tokens, encabezados de autorización, secretos ni trazas internas.

#### Scenario: Error de validación de la solicitud

- **WHEN** la interfaz envía una solicitud incompleta o con valores inválidos
- **THEN** el servicio responde con un error de validación que explica en español qué falta o qué es inválido

#### Scenario: Error inesperado

- **WHEN** ocurre un error no previsto durante una operación
- **THEN** el servicio responde con un mensaje controlado en español, registra el error con su detalle estructurado y no expone la traza ni credenciales en la respuesta

#### Scenario: Error que contiene un token

- **WHEN** el mensaje de un error del sistema externo incluye un token o un encabezado de autorización
- **THEN** la respuesta y el registro presentan el mensaje con ese valor suprimido

### Requirement: Validación de las entradas en el servidor

El servicio SHALL validar en el servidor todas las entradas que recibe, con independencia de las validaciones que haga la interfaz, y SHALL aplicar los límites configurados de tamaño y cantidad. Una entrada que no cumpla SHALL rechazarse antes de consultar o modificar permisos.

#### Scenario: Entrada manipulada

- **WHEN** llega una solicitud construida fuera de la interfaz con un tipo de objeto o un privilegio no admitido
- **THEN** el servicio la rechaza con un error de validación y no ejecuta ninguna operación de grant

#### Scenario: Solicitud por encima del límite

- **WHEN** llega una solicitud cuyo número de ítems supera el límite configurado
- **THEN** el servicio la rechaza con un mensaje que indica el límite y la cantidad recibida

### Requirement: Entrega de la interfaz y verificación de salud

El servicio SHALL entregar la interfaz web de la aplicación y SHALL exponer una verificación de salud que la plataforma pueda consultar sin autenticación de usuario. La verificación de salud SHALL NO revelar configuración, identidades ni datos del workspace.

#### Scenario: Apertura de la aplicación

- **WHEN** un usuario abre la dirección de la aplicación
- **THEN** recibe la interfaz web

#### Scenario: Consulta de salud por la plataforma

- **WHEN** la plataforma consulta la verificación de salud
- **THEN** el servicio responde que está operativo sin incluir configuración ni datos del workspace

#### Scenario: Dirección inexistente del servicio

- **WHEN** se invoca una operación que no existe
- **THEN** el servicio responde con un error controlado de recurso no encontrado, sin entregar la interfaz como si fuera la respuesta de la operación

### Requirement: Estabilidad del contrato para la interfaz

Los nombres de los campos que el servicio intercambia con la interfaz SHALL ser estables y en español. Un cambio incompatible del contrato SHALL acompañarse del cambio correspondiente de la interfaz en el mismo despliegue, de modo que nunca queden desplegadas una interfaz y un servicio incompatibles.

#### Scenario: Interfaz y servicio del mismo despliegue

- **WHEN** se despliega una nueva versión de la aplicación
- **THEN** la interfaz entregada corresponde a la misma versión del servicio y sus intercambios son compatibles
