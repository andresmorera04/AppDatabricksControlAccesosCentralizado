# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S1, tiempo por ítem y corte de petición; S2, Excel y CSV en el navegador). Los demás artefactos (specs, design, tasks) no se crean hasta que ese change termine.
>
> **Actualización del 2026-12-14.** El change `spikes-extension-capacidades` terminó y el humano aprobó sus veredictos. Le afectan S1 (`GO con tramos`: 50 ítems fijos por tramo, corte de petición a los 300 s en `andresFree` y en `andresAzureDev`) y S2 (`GO` con SheetJS CE 0.20.3). Evidencia: `results/spikes-extension-capacidades/informe_veredictos.md`. Esta propuesta ya incorpora esos resultados (secciones del 2026-12-14); sigue siendo editable hasta crear sus specs, design y tasks.
>
> **Artefactos completos (2026-12-14).** Con los veredictos aprobados se crearon `specs/`, `design.md` y `tasks.md` de este change. La propuesta deja de ser preliminar; los detalles menores que resolvió la IA están en la sección «Supuestos registrados» de `design.md`.

## Why

Otorgar accesos hoy exige elegir principals, objetos y privilegios a mano, y solo admite un producto cruzado de un mismo tipo de objeto. Quien ya tiene la lista de accesos en una hoja de cálculo necesita cargarla tal cual, con objetos de tipos distintos, y saber fila por fila qué no pudo otorgarse y por qué.

## What Changes

- **Modo «Importar» en Otorgar accesos.** Un botón abre una ventana emergente que pide un archivo Excel (`.xlsx`) o CSV. El archivo se lee en el navegador y las filas se envían al servidor como JSON.
- **Formato estricto del archivo.** Encabezado obligatorio y exacto `principal,tipo_objeto,objeto,privilegio`, una terna por fila. `tipo_objeto` puede ir vacío para que la App lo identifique. Un archivo que no cumple el formato se rechaza completo con el motivo. Las reglas de separador, codificación y hoja leída quedaron fijadas por S2 (sección «Reglas del formato estricto»): primera hoja con el encabezado exacto; CSV en UTF-8 con o sin BOM, separador `,` o `;`, CRLF o LF; se lee el valor mostrado de cada celda.
- **Validación fila por fila en el servidor:** el principal existe y se identifica su tipo; el objeto existe y se identifica su tipo; el privilegio es coherente con el objeto y su tipo. Un nombre ambiguo, inexistente o no verificable deja la fila como error con su motivo.
- **Previsualizador actual alimentado por la importación.** Al terminar la validación, la ventana se cierra y se muestra la revisión de hoy con las filas del archivo, incluido el estado nuevo «error de validación». Los selectores se sustituyen por un resumen de la importación con la acción de descartarla y volver al modo manual.
- **«Descargar errores»**, junto a la acción de quitar las filas con errores: descarga las filas que fallaron en el mismo formato del archivo importado, más la columna `motivo`. El archivo puede corregirse y volver a importarse.
- **Lote por ítems.** El servidor acepta previsualizar y confirmar una lista de ternas de tipos y planos distintos. La regla de producto cruzado del modo manual no cambia.
- **Tope de 500 ítems por lote** (`limite_items_por_lote` pasa de 200 a 500), **ejecutado por tramos de 50 ítems fijos** (veredicto de S1: 500 ítems tardan hasta 15 min y una petición a la App se corta a los 300 s, en `andresFree` y en `andresAzureDev`). El navegador conduce los tramos, uno por petición, con una sola confirmación del usuario para todo el lote. Un lote de 50 ítems o menos se ejecuta de una vez. La previsualización de lotes de más de 50 ítems también se pide al servidor por tramos del mismo tamaño (clasificar 50 objetos distintos tarda unos 28 s). **El tramo no limita lo que se muestra:** la revisión presenta siempre el lote completo en una sola tabla (hasta 500 filas), y esa tabla aparece solo cuando terminaron todos los tramos, para que no pueda confirmarse un lote a medio clasificar. Mientras tanto se ve la ventana de progreso («Preparando la revisión… 150 de 500»). Si un tramo de la previsualización falla, no se muestra una revisión parcial: se ofrece reintentarlo o descartar. Aplica al modo importar y al modo manual.
- **Ventana de progreso.** Mientras se aplica un lote, una ventana emergente muestra una barra de progreso con la etiqueta «Aplicando», enlazada con el avance de los tramos, en lugar del texto «Otorgando…» de hoy. No puede cerrarse mientras aplica; al terminar, se cierra y se muestra el reporte de siempre. Es un componente compartido (`VentanaProgreso`) que reutilizan revocar y la gestión de políticas ABAC. Su aspecto (colores, forma, alto, animación y qué se muestra) se configura en el archivo de propiedades y sigue el estilo de la App.
- Tras la revisión, el flujo sigue como hoy: confirmación explícita, ejecución ítem a ítem, verificación y bitácora.

Reglas que se mantienen: el plano de datos se ejecuta con la credencial del usuario y el plano de control con el service principal de la App tras validar la autoridad del llamante; idempotencia y guardrails del pipeline actual; estilo y formato de la App.

## Capabilities

### New Capabilities

- `grant-file-import`: formato estricto del archivo de importación, validación fila por fila con su motivo, y archivo de errores descargable en el mismo formato.
- `operation-progress-ui`: ventana emergente de progreso compartida por otorgar, revocar, las importaciones y la gestión de políticas ABAC: avance por tramos, modo indeterminado, comportamiento ante fallos y accesibilidad.

### Modified Capabilities

- `grant-management-ui`: modo «Importar» con ventana emergente, revisión alimentada por la importación, estado «error de validación» y acción «Descargar errores»; la confirmación (manual o importada) muestra la ventana de progreso y se ejecuta por tramos.
- `batch-grant-operations`: lote definido por una lista de ítems con objetos de tipos distintos, además del producto cruzado actual.
- `app-web-api`: entradas para validar las filas importadas y para previsualizar y confirmar un lote por ítems; confirmación de un lote por tramos (un identificador, cada tramo una sola vez, vigencia renovada mientras avanza).
- `app-configuration`: nuevo valor del tope de ítems por lote (500), el tamaño de tramo de la confirmación (50) y el bloque de la barra de progreso.
- `ui-branding`: la marca visual incluye el aspecto de la barra de progreso, validado y entregado como el resto del tema.
- `audit-logging`: un lote ejecutado por tramos se registra como un solo lote, con sus tramos.

## Impact

- **Frontend:** `frontend/src/otorgar/` (pantalla, revisión, ventana emergente de importación), el componente compartido `VentanaProgreso` (sobre `@radix-ui/react-dialog`, ya instalado), el tema, textos en español, y una dependencia nueva: **SheetJS CE 0.20.3**, instalada desde el tarball oficial de `cdn.sheetjs.com` (nunca el paquete `xlsx` de npm). Su instalación en `frontend/` requiere una aprobación propia del humano.
- **Servidor:** rutas de otorgamiento, esquemas de entrada, servicio de previsualización y huella de confirmación; almacén de previsualizaciones (confirmación por tramos y renovación de la vigencia); validación de la marca visual (barra de progreso); bitácora. Reutiliza la resolución de nombres, la matriz de privilegios y el pipeline.
- **Configuración:** `config/app_properties.json`.
- **Depende de:** `spikes-extension-capacidades` (S1 y S2).
- **Lo usan:** `importacion-revocaciones`, que reutiliza el formato, la ventana emergente de importación, la descarga de errores, los tramos y `VentanaProgreso`; y `abac-politicas-gestion`, que reutiliza `VentanaProgreso`.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| «Carpeta motivo» es una columna `motivo` del archivo de errores. | Formato del archivo de errores |
| Excel y CSV se procesan en el navegador y se envían como JSON. | Lectura del archivo, sin subida al servidor |
| Opción A de pantalla: misma pantalla, la importación alimenta el previsualizador actual. | Diseño de la interfaz |
| Tope de 500 ítems, con medición previa; por tramos si no caben en una petición. **Resuelta el 2026-12-14: no caben; tramos de 50.** | Configuración y confirmación |
| Plano de datos con la credencial del usuario; plano de control con el service principal de la App. | Sin cambios en la identidad de ejecución |

## Decisiones aprobadas por el humano (2026-12-14, resultados de los spikes)

| Decisión | Efecto en este change |
|---|---|
| S1 (`GO con tramos`): 500 ítems no caben en una petición (p95 de 15 min frente a un corte de 300 s). Tramos conducidos por el navegador, con una sola confirmación por lote; tramos de 50 ítems fijos; un lote de 50 o menos se ejecuta de una vez. | Confirmación por tramos; `limite_items_por_lote` sube a 500 |
| La previsualización de 500 objetos distintos tarda unos 4,7 min: también va por tramos, del mismo tamaño (50). | Previsualización |
| La revisión muestra siempre el lote completo; la tabla aparece al terminar todos los tramos de la previsualización. | Previsualización |
| Botón «Detener después de este tramo» en la ventana de progreso, con reporte parcial. | Ventana de progreso |
| Avance con una **barra de progreso en una ventana emergente**, con etiqueta tipo «Aplicando», enlazada con los tramos; en lugar de ir mostrando los privilegios aplicados. Aplica también al otorgamiento manual. Estilo de la App y configurable desde el archivo de propiedades. | Componente compartido `VentanaProgreso`, que este change crea |
| S2 (`GO`): SheetJS CE 0.20.3, instalada desde el tarball oficial de `cdn.sheetjs.com` (nunca el paquete `xlsx` de npm). | Dependencia del frontend (su instalación requiere otra aprobación) |
| S2 se probó en Node con la API del navegador, no en un navegador real. La primera tarea de este change lee los 9 archivos de prueba del spike desde la App real (navegador y empaquetado del frontend). | Primera tarea de implementación |
| Orden de implementación: `importacion-otorgamientos` → `importacion-revocaciones` → `abac-politicas-consulta` → `abac-politicas-gestion`. Todos con TDD. | Este change va primero |

### Reglas del formato estricto (veredicto de S2)

Evidencia: `results/spikes-extension-capacidades/s2_excel.json` e `informe_veredictos.md`.

1. Se lee la primera hoja cuyo encabezado es exactamente `principal`, `tipo_objeto`, `objeto`, `privilegio`. Si ninguna coincide, el archivo se rechaza con su motivo.
2. CSV en UTF-8, con o sin BOM; separador `,` o `;` detectado en el encabezado; CRLF o LF; comillas dobles. Se decodifica siempre con `TextDecoder('utf-8')` antes de pasarlo a SheetJS (sin eso, un CSV sin BOM corrompe la `ñ`).
3. Se lee el valor mostrado de cada celda: las fórmulas cuentan por su resultado y las filas vacías se ignoran.
4. El archivo de errores sale en el mismo formato que el original (en CSV: mismo separador, BOM y salto), con la columna `motivo` al final.
5. SheetJS se carga con import dinámico (84 KB en gzip la versión mínima), solo al abrir «Importar».

### Ventana de progreso: qué se necesita (análisis del 2026-12-14)

Estado actual: al confirmar, «Otorgar» solo cambia el texto del botón a «Otorgando…» y «Revocar» marca las filas como «en curso». La confirmación es una sola petición y no informa avance.

**Componente (frontend)**

- Un componente compartido, `VentanaProgreso`, que usan otorgar, revocar, las importaciones y la gestión de políticas ABAC.
- Se construye sobre `@radix-ui/react-dialog`, que la App ya usa: **no hace falta instalar nada**.
- Contenido: etiqueta («Aplicando…»), barra, conteo («150 de 500»), tramo («Tramo 3 de 10») y porcentaje.
- Mientras se aplica no se cierra con Escape ni pulsando fuera, y retiene el foco.
- Accesibilidad: `role="progressbar"` con sus valores, anuncio por `aria-live` y respeto de «reducir movimiento».
- Al terminar se cierra sola y la pantalla muestra el reporte de siempre (por ítem, con sus motivos).

**De dónde sale el avance**

- El avance real son los tramos: ítems terminados entre ítems totales. La barra avanza cuando responde cada tramo.
- Un lote que cabe en un solo tramo no tiene avance intermedio: la barra se muestra en modo indeterminado (animada, sin porcentaje) hasta que responde. No se inventa un porcentaje.
- Una operación única (crear, modificar o eliminar una política ABAC) usa también el modo indeterminado.
- **Tamaño de tramo: 50 ítems fijos** (decisión del humano, 2026-12-14). Un lote de 50 o menos se ejecuta de una vez, con la barra en modo indeterminado. Con más de 50, la barra avanza al responder cada tramo (unos 1–2 minutos por tramo).

**Servidor**

- Hoy la confirmación es de un solo uso y ejecuta el lote entero. Hace falta una confirmación de lote por tramos: un solo identificador, cada tramo se consume una vez, con la misma huella y el mismo llamante.
- La vigencia de la previsualización (15 min) no alcanza para 500 ítems (10–15 min): se renueva mientras los tramos avanzan.
- Un tramo repetido no se ejecuta dos veces (idempotencia), para poder reintentar tras un fallo de red.
- La bitácora registra el lote como uno solo, con sus tramos.
- El almacén en memoria sigue valiendo: la App ya se sirve con un único proceso de trabajo.

**Fallos y salida**

- Si un tramo falla, la barra se detiene y ofrece «Reintentar» o «Detener»; lo ya aplicado se reporta como lote parcial.
- Botón **«Detener después de este tramo»** (aprobado por el humano, 2026-12-14): termina el tramo en curso, no envía los siguientes y muestra el reporte parcial con lo aplicado y lo que quedó sin ejecutar. Nunca interrumpe un tramo a la mitad.
- Aviso del navegador si el usuario intenta cerrar la pestaña con un lote en curso.

**Configuración (archivo de propiedades, JSON)**

- Bloque nuevo dentro de `marca_visual`, por ejemplo `barra_progreso`: color del relleno y de la pista (un rol de la paleta o un color hexadecimal), forma (redondeada o recta), alto, animación (rayas o ninguna) y qué se muestra (porcentaje, conteo, tramo).
- El servidor lo valida con las mismas reglas estrictas de la marca y lo entrega por la operación de marca; el frontend lo aplica como variables de estilo. Por defecto usa el color primario, así sigue el estilo de la App sin configurar nada.
- `tamano_tramo_confirmacion` = 50 como propiedad aparte, editable solo si cambian las mediciones de S1.
- Se edita el archivo y se reinicia la App; no hace falta redesplegar.

**Pruebas (TDD)**

- Componente: avance por tramos, modo indeterminado, no se cierra mientras aplica, fallo de un tramo, «Detener después de este tramo» con reporte parcial, accesibilidad.
- Previsualización: un lote de 120 ítems muestra las 120 filas en una sola tabla; la tabla no aparece hasta el último tramo; un tramo fallido no deja una revisión parcial.
- Configuración: valores por defecto, color o forma inválidos rechazados con mensaje claro.
- Servidor: tramo repetido, tramo fuera de orden, huella distinta, vigencia renovada, lote parcial.
- Integral en `andresFree`: un lote de varios tramos con el reporte completo.
