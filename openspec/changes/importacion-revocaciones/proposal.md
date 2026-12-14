# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S1, tiempo por ítem y corte de petición; S2, Excel y CSV en el navegador) y según lo que resulte de `importacion-otorgamientos`. Los demás artefactos (specs, design, tasks) no se crean hasta entonces.

## Why

Revocar accesos hoy exige buscar por principal y desmarcar privilegios uno a uno en el grid. Quien necesita retirar muchos accesos de principals y objetos distintos, o todos los de un principal sobre un objeto, necesita cargarlos desde un archivo y saber fila por fila qué no pudo revocarse y por qué.

## What Changes

- **Modo «Importar» en Revocar accesos.** Un botón abre la misma ventana emergente de `importacion-otorgamientos`, que pide un archivo Excel (`.xlsx`) o CSV leído en el navegador.
- **Mismo formato estricto:** encabezado `principal,tipo_objeto,objeto,privilegio`, una terna por fila.
- **Comodín `ALL` en la columna `privilegio`.** Indica revocar todos los privilegios directos vigentes de ese principal sobre ese objeto:
  - se expande en la previsualización a una fila por cada privilegio real;
  - se revoca exactamente lo previsualizado: un privilegio otorgado después no se toca, y uno que desapareció se informa como ya no vigente;
  - el tope de ítems por lote aplica a los ítems expandidos; si se supera, el lote se rechaza antes de clasificar, indicando cuántos ítems resultarían;
  - una fila `ALL` sin privilegios directos es un error con su motivo.
- **Validación fila por fila:** principal, objeto y su tipo, y privilegio a revocar; además, que el privilegio esté vigente y sea directo. Los heredados y la propiedad siguen sin poder revocarse, como hoy.
- **Revisión en tabla** de las filas importadas, igual a la de Otorgar, en lugar del diálogo de confirmación del grid, con el estado «error de validación».
- **«Descargar errores»** en el mismo formato del archivo importado más la columna `motivo`. Un privilegio bloqueado de una fila `ALL` se descarga con su nombre específico, para poder reimportarlo.
- Tras la revisión, el flujo sigue como hoy: confirmación explícita (reforzada desde el umbral configurado), revocación ítem a ítem, verificación y bitácora.

Reglas que se mantienen: el plano de datos se ejecuta con la credencial del usuario y el plano de control con el service principal de la App tras validar la autoridad del llamante; no se ejecuta nada si el privilegio ya no está vigente; estilo y formato de la App. El modo actual por filtros y grid no cambia.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `grant-file-import`: el formato y la validación admiten la operación de revocar y el comodín `ALL`. (Capability creada por `importacion-otorgamientos`.)
- `grant-revocation`: expansión de `ALL` a los privilegios directos vigentes y su relación con el tope de ítems por lote.
- `revocation-ui`: modo «Importar», revisión en tabla de las filas importadas y acción «Descargar errores».
- `app-web-api`: entrada para validar y expandir las filas importadas de revocación.

## Impact

- **Frontend:** `frontend/src/revocar/` (pantalla y revisión nueva); reutiliza la ventana emergente, el lector de archivos y la descarga de errores de `importacion-otorgamientos`.
- **Servidor:** rutas y pipeline de revocación; reutiliza el inventario de privilegios directos para expandir `ALL`, la resolución de nombres y la clasificación previa de revocación.
- **Depende de:** `spikes-extension-capacidades` (S1 y S2) e `importacion-otorgamientos`.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| «Allá» es el comodín `ALL`; «carpeta motivo» es una columna `motivo`. | Formato del archivo y del archivo de errores |
| Opción A para `ALL`: expandir en la previsualización, con el tope sobre los ítems expandidos. | Expansión, tope y errores |
| Opción A de pantalla, aplicada también a Revocar: revisión en tabla alimentada por la importación. | Diseño de la interfaz |
| Excel y CSV se procesan en el navegador y se envían como JSON. | Lectura del archivo |
| Tope de 500 ítems, con medición previa; por tramos si no caben en una petición. | Confirmación |
| Plano de datos con la credencial del usuario; plano de control con el service principal de la App. | Sin cambios en la identidad de ejecución |
