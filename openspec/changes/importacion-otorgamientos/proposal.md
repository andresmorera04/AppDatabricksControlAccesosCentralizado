# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S1, tiempo por ítem y corte de petición; S2, Excel y CSV en el navegador). Los demás artefactos (specs, design, tasks) no se crean hasta que ese change termine.

## Why

Otorgar accesos hoy exige elegir principals, objetos y privilegios a mano, y solo admite un producto cruzado de un mismo tipo de objeto. Quien ya tiene la lista de accesos en una hoja de cálculo necesita cargarla tal cual, con objetos de tipos distintos, y saber fila por fila qué no pudo otorgarse y por qué.

## What Changes

- **Modo «Importar» en Otorgar accesos.** Un botón abre una ventana emergente que pide un archivo Excel (`.xlsx`) o CSV. El archivo se lee en el navegador y las filas se envían al servidor como JSON.
- **Formato estricto del archivo.** Encabezado obligatorio y exacto `principal,tipo_objeto,objeto,privilegio`, una terna por fila. `tipo_objeto` puede ir vacío para que la App lo identifique. Un archivo que no cumple el formato se rechaza completo con el motivo. Las reglas de separador, codificación y hoja leída se fijan con el veredicto de S2.
- **Validación fila por fila en el servidor:** el principal existe y se identifica su tipo; el objeto existe y se identifica su tipo; el privilegio es coherente con el objeto y su tipo. Un nombre ambiguo, inexistente o no verificable deja la fila como error con su motivo.
- **Previsualizador actual alimentado por la importación.** Al terminar la validación, la ventana se cierra y se muestra la revisión de hoy con las filas del archivo, incluido el estado nuevo «error de validación». Los selectores se sustituyen por un resumen de la importación con la acción de descartarla y volver al modo manual.
- **«Descargar errores»**, junto a la acción de quitar las filas con errores: descarga las filas que fallaron en el mismo formato del archivo importado, más la columna `motivo`. El archivo puede corregirse y volver a importarse.
- **Lote por ítems.** El servidor acepta previsualizar y confirmar una lista de ternas de tipos y planos distintos. El modo manual y su regla de producto cruzado no cambian.
- **Tope de 500 ítems por lote** (`limite_items_por_lote` pasa de 200 a 500). Si el veredicto de S1 indica que 500 no caben en una petición, la confirmación se ejecuta por tramos con avance visible.
- Tras la revisión, el flujo sigue como hoy: confirmación explícita, ejecución ítem a ítem, verificación y bitácora.

Reglas que se mantienen: el plano de datos se ejecuta con la credencial del usuario y el plano de control con el service principal de la App tras validar la autoridad del llamante; idempotencia y guardrails del pipeline actual; estilo y formato de la App.

## Capabilities

### New Capabilities

- `grant-file-import`: formato estricto del archivo de importación, validación fila por fila con su motivo, y archivo de errores descargable en el mismo formato.

### Modified Capabilities

- `grant-management-ui`: modo «Importar» con ventana emergente, revisión alimentada por la importación, estado «error de validación» y acción «Descargar errores».
- `batch-grant-operations`: lote definido por una lista de ítems con objetos de tipos distintos, además del producto cruzado actual.
- `app-web-api`: entradas para validar las filas importadas y para previsualizar y confirmar un lote por ítems.
- `app-configuration`: nuevo valor del tope de ítems por lote y, si S1 lo exige, el tamaño de tramo de la confirmación.

## Impact

- **Frontend:** `frontend/src/otorgar/` (pantalla, revisión, ventana emergente nueva), textos en español, y una dependencia nueva para leer y escribir `.xlsx` que el humano aprueba e instala.
- **Servidor:** rutas de otorgamiento, esquemas de entrada, servicio de previsualización y huella de confirmación; reutiliza la resolución de nombres, la matriz de privilegios y el pipeline.
- **Configuración:** `config/app_properties.json`.
- **Depende de:** `spikes-extension-capacidades` (S1 y S2).
- **Lo usa:** `importacion-revocaciones`, que reutiliza el formato, la ventana emergente y la descarga de errores.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| «Carpeta motivo» es una columna `motivo` del archivo de errores. | Formato del archivo de errores |
| Excel y CSV se procesan en el navegador y se envían como JSON. | Lectura del archivo, sin subida al servidor |
| Opción A de pantalla: misma pantalla, la importación alimenta el previsualizador actual. | Diseño de la interfaz |
| Tope de 500 ítems, con medición previa; por tramos si no caben en una petición. | Configuración y confirmación |
| Plano de datos con la credencial del usuario; plano de control con el service principal de la App. | Sin cambios en la identidad de ejecución |
