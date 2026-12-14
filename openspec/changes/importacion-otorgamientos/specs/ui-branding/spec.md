# Spec Delta

## ADDED Requirements

### Requirement: Aspecto de la barra de progreso en la marca visual

La marca visual del archivo de propiedades SHALL admitir un bloque opcional para la barra de progreso con el color del relleno, el color de la pista, la forma (redondeada o recta), el alto, la animación (rayas o ninguna) y qué datos se muestran (porcentaje, conteo y tramo). Cada color SHALL poder indicarse como un rol de la paleta o como un valor hexadecimal. Un cambio SHALL reflejarse al reiniciar la aplicación.

#### Scenario: Color tomado de un rol de la paleta

- **WHEN** el bloque indica como color del relleno el rol `secundario` y se reinicia la aplicación
- **THEN** la barra se rellena con el color de ese rol

#### Scenario: Porcentaje oculto

- **WHEN** el bloque indica que no se muestre el porcentaje
- **THEN** la ventana de progreso muestra el conteo y el tramo, sin porcentaje

### Requirement: Valores por defecto de la barra de progreso

Cuando el bloque de la barra de progreso falta, o le falta algún atributo, la aplicación SHALL usar valores por defecto coherentes con la marca: relleno con el color primario, pista derivada de la paleta, forma redondeada, animación activa y todos los datos visibles.

#### Scenario: Marca sin bloque de barra

- **WHEN** la marca visual no define el bloque de la barra de progreso
- **THEN** la barra usa el color primario y los demás valores por defecto, y la aplicación arranca sin error

### Requirement: Validación del aspecto de la barra de progreso

La aplicación SHALL validar el bloque de la barra de progreso al cargarlo y SHALL reportar un error explícito que identifique el atributo y el motivo cuando un color no sea un rol declarado ni un hexadecimal válido, la forma o la animación no estén admitidas, el alto esté fuera del rango admitido o aparezca un atributo desconocido. SHALL NO aplicar valores parciales.

#### Scenario: Color que no es rol ni hexadecimal

- **WHEN** el color del relleno es `azulado`
- **THEN** la aplicación reporta un error explícito que nombra el atributo y el valor recibido

#### Scenario: Forma no admitida

- **WHEN** la forma es `ovalada`
- **THEN** la aplicación reporta un error explícito con las formas admitidas

#### Scenario: Atributo desconocido

- **WHEN** el bloque contiene un atributo que no existe
- **THEN** la aplicación reporta un error explícito que nombra ese atributo
