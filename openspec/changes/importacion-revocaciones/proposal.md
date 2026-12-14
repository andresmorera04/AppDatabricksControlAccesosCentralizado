# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S1, tiempo por ítem y corte de petición; S2, Excel y CSV en el navegador) y según lo que resulte de `importacion-otorgamientos`. Los demás artefactos (specs, design, tasks) no se crean hasta entonces.
>
> **Actualización del 2026-12-14.** El change `spikes-extension-capacidades` terminó y el humano aprobó sus veredictos. Le afectan S1 (`GO con tramos`: 50 ítems fijos por tramo) y S2 (`GO` con SheetJS CE 0.20.3). Evidencia: `results/spikes-extension-capacidades/informe_veredictos.md`. Esta propuesta ya incorpora esos resultados (secciones del 2026-12-14); sigue siendo editable hasta crear sus specs, design y tasks.
>
> **Artefactos completos (2026-12-14).** Con los veredictos aprobados se crearon `specs/`, `design.md` y `tasks.md` de este change. La propuesta deja de ser preliminar; los detalles menores que resolvió la IA están en la sección «Supuestos registrados» de `design.md`.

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
- **Ejecución por tramos de 50 ítems fijos** (veredicto de S1: revocar y verificar tarda 1,1 s por ítem y una petición a la App se corta a los 300 s). El navegador conduce los tramos con una sola confirmación del usuario para todo el lote; un lote de 50 ítems o menos se ejecuta de una vez. Los tramos cuentan los ítems ya expandidos de `ALL`. Aplica al modo importar y al modo por filtros y grid.
- **Ventana de progreso.** Mientras se revoca, la ventana emergente `VentanaProgreso` (creada en `importacion-otorgamientos`) muestra la barra con la etiqueta «Aplicando», enlazada con los tramos, en lugar de marcar las filas como «en curso». Al terminar, cada fila muestra su resultado como hoy.
- Tras la revisión, el flujo sigue como hoy: confirmación explícita (reforzada desde el umbral configurado), revocación ítem a ítem, verificación y bitácora.

Reglas que se mantienen: el plano de datos se ejecuta con la credencial del usuario y el plano de control con el service principal de la App tras validar la autoridad del llamante; no se ejecuta nada si el privilegio ya no está vigente; estilo y formato de la App. El modo actual por filtros y grid conserva su selección y su diálogo de confirmación; solo cambia cómo muestra el avance (ventana de progreso) y que los lotes de más de 50 ítems van por tramos.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `grant-file-import`: el formato y la validación admiten la operación de revocar y el comodín `ALL`. (Capability creada por `importacion-otorgamientos`.)
- `grant-revocation`: expansión de `ALL` a los privilegios directos vigentes y su relación con el tope de ítems por lote; revocación de un lote por tramos.
- `revocation-ui`: modo «Importar», revisión en tabla de las filas importadas y acción «Descargar errores»; la revocación (por grid o importada) muestra la ventana de progreso.
- `app-web-api`: entrada para validar y expandir las filas importadas de revocación; confirmación de la revocación por tramos.
- `operation-progress-ui`: uso de la ventana de progreso en la revocación. (Capability creada por `importacion-otorgamientos`.)
- `audit-logging`: un lote de revocación ejecutado por tramos se registra como un solo lote.

## Impact

- **Frontend:** `frontend/src/revocar/` (pantalla y revisión nueva); reutiliza de `importacion-otorgamientos` la ventana emergente de importación, el lector de archivos (SheetJS CE 0.20.3, sin dependencias nuevas), la descarga de errores, la conducción de tramos y `VentanaProgreso`.
- **Servidor:** rutas y pipeline de revocación, con la confirmación por tramos; reutiliza el inventario de privilegios directos para expandir `ALL`, la resolución de nombres y la clasificación previa de revocación.
- **Depende de:** `spikes-extension-capacidades` (S1 y S2) e `importacion-otorgamientos`.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| «Allá» es el comodín `ALL`; «carpeta motivo» es una columna `motivo`. | Formato del archivo y del archivo de errores |
| Opción A para `ALL`: expandir en la previsualización, con el tope sobre los ítems expandidos. | Expansión, tope y errores |
| Opción A de pantalla, aplicada también a Revocar: revisión en tabla alimentada por la importación. | Diseño de la interfaz |
| Excel y CSV se procesan en el navegador y se envían como JSON. | Lectura del archivo |
| Tope de 500 ítems, con medición previa; por tramos si no caben en una petición. **Resuelta el 2026-12-14: no caben; tramos de 50.** | Confirmación |
| Plano de datos con la credencial del usuario; plano de control con el service principal de la App. | Sin cambios en la identidad de ejecución |

## Decisiones aprobadas por el humano (2026-12-14, resultados de los spikes)

| Decisión | Efecto en este change |
|---|---|
| Orden de implementación: `importacion-otorgamientos` → `importacion-revocaciones` → `abac-politicas-consulta` → `abac-politicas-gestion`. Todos con TDD. | Segundo en el orden de implementación |
| S1 (`GO con tramos`): revocar y verificar tarda 1,09 s por ítem (p95 1,55 s). Mismos tramos conducidos por el navegador, con una sola confirmación por lote. | Confirmación de la revocación por tramos |
| Avance con la barra de progreso en ventana emergente, enlazada con los tramos. Aplica también a la revocación manual, en lugar de marcar las filas «en curso». | Reutiliza `VentanaProgreso` de `importacion-otorgamientos` |
| S2 (`GO`): mismo formato estricto y misma biblioteca (SheetJS CE 0.20.3) que la importación de otorgamientos. | Lectura del archivo y archivo de errores |

El análisis de la ventana de progreso y las reglas del formato estricto están en `importacion-otorgamientos/proposal.md`. Valen igual aquí: la revisión muestra siempre el lote completo (los tramos solo dividen las peticiones) y la ventana incluye «Detener después de este tramo». La expansión del comodín `ALL` cuenta para el total de la barra: el avance se mide sobre los ítems ya expandidos.
