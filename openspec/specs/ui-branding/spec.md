# ui-branding Specification

## Purpose

Define la marca visual de la interfaz (paleta de colores, tipografía y logo) como configuración del archivo de propiedades, de modo que la aplicación adapte su apariencia a esos valores sin cambios de código, con contraste legible garantizado y degradación controlada ante valores o recursos inválidos.

## Requirements

### Requirement: Marca visual resuelta desde el archivo de propiedades

La interfaz SHALL tomar su paleta de colores, su tipografía y su logo exclusivamente de `config/app_properties.json`. Un cambio de esos valores SHALL reflejarse en toda la interfaz al reiniciar la aplicación, sin modificar código ni recompilar el frontend. La interfaz SHALL NO contener colores, familias tipográficas ni logos embebidos fuera de esa configuración.

#### Scenario: Cambio del color primario

- **WHEN** se cambia el color de rol `primario` en el archivo de propiedades y se reinicia la aplicación
- **THEN** todos los elementos que usan el color primario (encabezado, acciones principales, selección activa) muestran el nuevo color sin cambios de código

#### Scenario: Cambio de la tipografía de cuerpo

- **WHEN** se cambia la familia de rol `cuerpo` en el archivo de propiedades y se reinicia la aplicación
- **THEN** los textos de la interfaz se presentan con la nueva familia

#### Scenario: Cambio del logo

- **WHEN** se cambia la referencia del logo en el archivo de propiedades y se reinicia la aplicación
- **THEN** la interfaz muestra el nuevo logo en el encabezado y en el menú principal

### Requirement: Paleta de colores como lista con roles

La paleta SHALL declararse como una lista de uno o varios elementos, cada uno con un rol y un color. El rol `primario` SHALL ser obligatorio. Los roles admitidos SHALL ser `primario`, `secundario`, `acento`, `fondo`, `superficie`, `texto`, `exito`, `advertencia` y `error`. El orden de la lista SHALL NO alterar el resultado.

#### Scenario: Paleta de un solo elemento

- **WHEN** la paleta declara únicamente el rol `primario`
- **THEN** la interfaz se presenta completa y legible, con los demás roles derivados

#### Scenario: Paleta de varios elementos

- **WHEN** la paleta declara `primario`, `secundario` y `fondo`
- **THEN** la interfaz usa esos tres colores en sus roles y deriva los restantes

#### Scenario: Orden distinto de los elementos

- **WHEN** la misma paleta se declara con sus elementos en otro orden
- **THEN** la apariencia de la interfaz es idéntica

### Requirement: Derivación de los roles de color ausentes

Para todo rol de color no declarado, la interfaz SHALL derivar un valor a partir del color primario y de valores neutros, de forma determinista: la misma paleta SHALL producir siempre la misma apariencia. Los estados de interacción (activo, enfocado, deshabilitado) SHALL derivarse del color de su rol.

#### Scenario: Derivación determinista

- **WHEN** la aplicación se reinicia dos veces con la misma paleta
- **THEN** los colores derivados son exactamente los mismos en ambas ejecuciones

#### Scenario: Estado activo de una acción principal

- **WHEN** el usuario pasa el cursor sobre una acción principal
- **THEN** la acción muestra una variante del color primario distinguible del estado en reposo

### Requirement: Contraste legible garantizado

La interfaz SHALL calcular el color del texto y de los iconos que se muestran sobre cada color de la paleta de modo que la relación de contraste sea al menos 4,5 a 1 para texto normal y 3 a 1 para texto grande e iconos. Cuando un par declarado de `texto` y `fondo` no alcance ese contraste, la interfaz SHALL ajustar el texto para alcanzarlo y SHALL dejar constancia del ajuste en la bitácora de errores.

#### Scenario: Primario oscuro

- **WHEN** el color primario declarado es oscuro
- **THEN** el texto mostrado sobre él es claro y alcanza la relación de contraste mínima

#### Scenario: Primario claro

- **WHEN** el color primario declarado es claro
- **THEN** el texto mostrado sobre él es oscuro y alcanza la relación de contraste mínima

#### Scenario: Texto y fondo declarados sin contraste suficiente

- **WHEN** la paleta declara un `texto` y un `fondo` cuya relación de contraste es inferior a 4,5 a 1
- **THEN** la interfaz presenta el texto con un color ajustado que alcanza el mínimo y registra el ajuste

### Requirement: Tipografía como lista con roles

La tipografía SHALL declararse como una lista de uno o varios elementos, cada uno con un rol y una familia. El rol `cuerpo` SHALL ser obligatorio; los roles admitidos SHALL ser `cuerpo`, `titulos` y `monoespaciada`. Un rol no declarado SHALL heredar la familia de `cuerpo`. Toda familia SHALL aplicarse con familias genéricas de respaldo, de modo que el texto sea legible aunque la familia declarada no esté disponible.

#### Scenario: Tipografía de un solo elemento

- **WHEN** la tipografía declara únicamente el rol `cuerpo`
- **THEN** títulos y textos usan esa familia

#### Scenario: Títulos con familia propia

- **WHEN** la tipografía declara `cuerpo` y `titulos` con familias distintas
- **THEN** los títulos usan la familia de `titulos` y el resto de los textos la de `cuerpo`

#### Scenario: Familia declarada no disponible

- **WHEN** la familia declarada no puede cargarse en el navegador del usuario
- **THEN** el texto se presenta con una familia genérica de respaldo y la interfaz sigue siendo utilizable

### Requirement: Logo único con referencia remota o local

La marca SHALL admitir exactamente un logo, referenciado por una URL `https` o por una ruta local de Unity Catalog (ruta de Volumes o ubicación `abfss`). Un logo local SHALL obtenerse con la identidad de la App y servirse desde la propia aplicación, sin exponer al navegador la ruta de almacenamiento ni credencial alguna. El logo SHALL presentarse con un texto alternativo configurable.

#### Scenario: Logo por URL

- **WHEN** la configuración referencia el logo con una URL `https`
- **THEN** la interfaz muestra ese logo

#### Scenario: Logo en un volumen

- **WHEN** la configuración referencia el logo con una ruta de Volumes legible por la identidad de la App
- **THEN** la interfaz muestra ese logo servido por la aplicación, sin revelar la ruta al navegador

#### Scenario: Logo en una ubicación abfss

- **WHEN** la configuración referencia el logo con una ubicación `abfss` legible por la identidad de la App
- **THEN** la interfaz muestra ese logo servido por la aplicación, sin revelar la ubicación al navegador

#### Scenario: Más de un logo declarado

- **WHEN** la configuración declara el logo como una lista o con más de una referencia
- **THEN** la aplicación reporta un error explícito de configuración que indica que el logo es único

### Requirement: Degradación controlada ante un logo no disponible

Cuando el logo no pueda obtenerse o no sea una imagen admitida, la interfaz SHALL presentar el nombre de la aplicación en su lugar, SHALL seguir operando con normalidad y SHALL registrar el fallo en la bitácora de errores. La interfaz SHALL NO mostrar una imagen rota ni detener su carga por el logo.

#### Scenario: Logo remoto inaccesible

- **WHEN** la URL del logo no responde o es bloqueada por la red del usuario
- **THEN** la interfaz muestra el nombre de la aplicación en el lugar del logo y el resto de la pantalla funciona

#### Scenario: Logo local sin permiso de lectura

- **WHEN** la identidad de la App no puede leer la ruta local del logo
- **THEN** la interfaz muestra el nombre de la aplicación en el lugar del logo y el fallo queda registrado sin exponer credenciales

#### Scenario: Recurso que no es una imagen admitida

- **WHEN** la referencia del logo apunta a un recurso que no es SVG, PNG, JPEG ni WebP, o supera el tamaño máximo configurado
- **THEN** la interfaz no lo muestra, presenta el nombre de la aplicación y registra el motivo

### Requirement: Validación de la configuración de marca

La aplicación SHALL validar la configuración de marca al cargarla y SHALL reportar un error explícito que identifique el atributo y el motivo cuando falte un rol obligatorio, un color no sea un valor hexadecimal válido, un rol no esté admitido o se repita, o una lista esté vacía. Ante una configuración de marca inválida, la aplicación SHALL NO aplicar valores parciales.

#### Scenario: Falta el rol primario

- **WHEN** la paleta no declara el rol `primario`
- **THEN** la aplicación reporta un error explícito que indica el rol obligatorio faltante

#### Scenario: Color con formato inválido

- **WHEN** un elemento de la paleta declara un color que no es un valor hexadecimal válido
- **THEN** la aplicación reporta un error explícito que identifica el rol y el valor recibido

#### Scenario: Rol repetido

- **WHEN** dos elementos de la paleta o de la tipografía declaran el mismo rol
- **THEN** la aplicación reporta un error explícito que identifica el rol repetido

#### Scenario: Rol no admitido

- **WHEN** un elemento declara un rol fuera de los admitidos
- **THEN** la aplicación reporta un error explícito que indica el rol recibido y los roles admitidos

#### Scenario: Falta el rol cuerpo

- **WHEN** la tipografía no declara el rol `cuerpo`
- **THEN** la aplicación reporta un error explícito que indica el rol obligatorio faltante

### Requirement: Presentación cuidada y coherente

La interfaz SHALL aplicar la marca de forma coherente en todas sus pantallas: mismos espaciados, alineaciones, radios de borde y jerarquía tipográfica, con una composición simétrica y equilibrada. Los elementos decorativos SHALL derivarse de la paleta configurada y SHALL NO reducir la legibilidad ni ocultar controles.

#### Scenario: Coherencia entre pantallas

- **WHEN** el usuario navega del menú principal a una función y regresa
- **THEN** encabezado, espaciados, tipografía y colores se mantienen coherentes en ambas pantallas

#### Scenario: Elementos decorativos con otra paleta

- **WHEN** se cambia el color primario en la configuración y se reinicia la aplicación
- **THEN** los elementos decorativos adoptan la nueva paleta y los textos y controles siguen siendo legibles

#### Scenario: Encabezado legible al desplazar

- **WHEN** el usuario desplaza una pantalla y el contenido pasa por debajo del encabezado fijo
- **THEN** el encabezado es opaco, con el color de fondo de la paleta, y el contenido no se transparenta junto al logo ni a la identidad
