# ui-navigation Specification

## Purpose

Define la estructura de navegación de la aplicación: un menú principal que explica qué hace la App y ofrece sus funciones, un menú de hamburguesa siempre accesible, la identidad del llamante a la vista y un comportamiento que se adapta al ancho de la pantalla, para que el usuario final se oriente sin instrucciones.

## Requirements

### Requirement: Menú principal con descripción y funciones

Al entrar, la aplicación SHALL presentar un menú principal con el logo, el nombre de la aplicación, una breve descripción de su propósito y una entrada por cada función disponible, cada una con su nombre y una frase que explique para qué sirve. La función **Otorgar accesos** SHALL estar disponible. Elegir una entrada SHALL llevar a la pantalla de esa función.

#### Scenario: Entrada a la aplicación

- **WHEN** un usuario autenticado abre la aplicación
- **THEN** ve el menú principal con el logo, el nombre, la descripción de la aplicación y la función Otorgar accesos con su explicación

#### Scenario: Acceso a una función

- **WHEN** el usuario elige Otorgar accesos en el menú principal
- **THEN** la aplicación muestra la pantalla de otorgamiento

### Requirement: Menú de hamburguesa

Todas las pantallas SHALL ofrecer un menú de hamburguesa que, al abrirse, liste el inicio y las funciones disponibles, indique cuál es la pantalla actual y permita ir a cualquiera de ellas. El menú SHALL poder abrirse y cerrarse con el ratón y con el teclado, y SHALL cerrarse al elegir un destino o al pulsar fuera de él.

#### Scenario: Apertura y navegación

- **WHEN** el usuario abre el menú de hamburguesa desde la pantalla de otorgamiento y elige Inicio
- **THEN** la aplicación muestra el menú principal y el menú de hamburguesa se cierra

#### Scenario: Pantalla actual identificada

- **WHEN** el usuario abre el menú de hamburguesa
- **THEN** la entrada de la pantalla actual aparece destacada frente a las demás

#### Scenario: Uso con teclado

- **WHEN** el usuario enfoca el botón del menú, lo abre con el teclado, recorre las entradas y pulsa la tecla de escape
- **THEN** el menú se abre, las entradas son recorribles con el teclado y el menú se cierra devolviendo el foco al botón

### Requirement: Identidad del llamante siempre visible

Todas las pantallas SHALL mostrar la identidad resuelta del usuario llamante. Cuando no haya identidad on-behalf-of válida, la aplicación SHALL indicarlo de forma visible y SHALL NO ofrecer acceso a las funciones.

#### Scenario: Identidad resuelta

- **WHEN** un usuario con contexto on-behalf-of válido usa cualquier pantalla
- **THEN** la pantalla muestra su identidad

#### Scenario: Sin identidad válida

- **WHEN** la aplicación se abre sin un contexto on-behalf-of válido
- **THEN** muestra un mensaje controlado que lo explica y las funciones no son accesibles

### Requirement: Navegación sin pérdida de trabajo no advertida

Cuando el usuario intente abandonar una pantalla con una selección en curso o una previsualización vigente, la aplicación SHALL pedir confirmación antes de descartarla. La dirección de cada pantalla SHALL poder abrirse directamente y recargarse sin error.

#### Scenario: Salida con selección en curso

- **WHEN** el usuario tiene principals, objetos o privilegios seleccionados y elige otro destino en el menú
- **THEN** la aplicación pregunta si desea descartar la selección y solo navega si el usuario lo confirma

#### Scenario: Recarga de una pantalla

- **WHEN** el usuario recarga el navegador estando en la pantalla de otorgamiento
- **THEN** la aplicación vuelve a mostrar esa pantalla, sin error y con el formulario vacío

### Requirement: Adaptación al ancho de la pantalla

La interfaz SHALL ser utilizable en anchos de pantalla de escritorio, portátil, tableta y teléfono: los contenidos SHALL reorganizarse sin desbordes horizontales de la página, sin controles ocultos o inalcanzables y conservando la simetría de la composición. En el ancho de un teléfono, las tablas de la previsualización y del resultado SHALL presentar cada fila como una tarjeta apilada con el nombre de cada dato, de modo que se lea completa sin desplazamiento horizontal.

#### Scenario: Pantalla ancha

- **WHEN** la aplicación se usa en una pantalla de escritorio
- **THEN** el contenido se presenta centrado con un ancho máximo de lectura y márgenes simétricos

#### Scenario: Pantalla estrecha

- **WHEN** la aplicación se usa con el ancho de una tableta
- **THEN** los controles se apilan sin desborde horizontal y todos siguen siendo alcanzables

#### Scenario: Resultado en un teléfono

- **WHEN** el usuario consulta la previsualización o el resultado con el ancho de un teléfono
- **THEN** cada fila se presenta como una tarjeta con el nombre de cada dato, se lee completa sin desplazamiento horizontal y los totales siguen visibles

### Requirement: Navegación y textos en español

Todas las entradas de menú, títulos, descripciones y avisos de navegación SHALL presentarse en español y con el vocabulario del dominio. Los textos visibles SHALL provenir de la configuración o de un catálogo de textos único, no de literales dispersos.

#### Scenario: Menú en español

- **WHEN** el usuario recorre el menú principal y el menú de hamburguesa
- **THEN** todas las entradas y descripciones están en español

### Requirement: Función Revocar accesos en la navegación

El menú principal y el menú de hamburguesa SHALL ofrecer la función **Revocar accesos** junto a **Otorgar accesos**, cada una con su nombre y una frase que explique para qué sirve. Elegir Revocar accesos SHALL llevar a la pantalla de revocación.

#### Scenario: Dos funciones en el menú principal

- **WHEN** un usuario autenticado abre la aplicación
- **THEN** el menú principal ofrece Otorgar accesos y Revocar accesos, cada una con su explicación

#### Scenario: Acceso a la pantalla de revocación

- **WHEN** el usuario elige Revocar accesos en el menú principal o en el menú de hamburguesa
- **THEN** la aplicación muestra la pantalla de revocación

#### Scenario: Pantalla actual destacada

- **WHEN** el usuario abre el menú de hamburguesa desde la pantalla de revocación
- **THEN** la entrada Revocar accesos aparece destacada
