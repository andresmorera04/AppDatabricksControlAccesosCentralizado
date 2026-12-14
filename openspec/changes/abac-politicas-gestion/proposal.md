# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S3, políticas ABAC por SQL; S4, políticas ABAC por SDK) y según lo que resulte de `abac-politicas-consulta`. Los demás artefactos (specs, design, tasks) no se crean hasta entonces.

## Why

Con las políticas ABAC visibles en la App (`abac-politicas-consulta`), falta poder gestionarlas desde ella: crear una política sobre un catálogo, esquema o tabla eligiendo una función de filtro o de máscara existente, modificarla y eliminarla, con la misma previsualización, confirmación y registro que la App ya aplica a los privilegios.

## What Changes

- **Crear una política** de filtro de fila o de máscara de columna sobre un catálogo, un esquema o una tabla (tabla delta, streaming table o vista materializada). El objeto se elige al crear: una política nace sobre un objeto y no se mueve, así que «asignarla» es parte de crearla.
- **Elegir la función** entre las existentes sobre las que el usuario tiene `EXECUTE`, según el tipo de política, y mapear sus argumentos.
- **Definir a quién aplica:** principals incluidos y exceptuados, condición sobre los governed tags del objeto y condiciones sobre los de las columnas.
- **Modificar una política** como acción separada de crear. Crear nunca sobrescribe: si el nombre ya existe sobre ese objeto, la App lo informa y no ejecuta. Modificar reemplaza la definición completa y muestra antes qué cambia.
- **Eliminar una política**, con confirmación explícita.
- **Previsualización y confirmación de un solo uso** antes de cualquier cambio, con la sentencia que se va a ejecutar, igual que en otorgar y revocar.
- **Avisos, sin bloqueo:**
  - cuando la política nueva o modificada puede entrar en conflicto con otro filtro o máscara que aplica al mismo usuario y tabla, la App lo notifica;
  - en streaming tables y vistas materializadas, la App recuerda que el dueño del pipeline debe estar exceptuado (observación; en producción ya lo está por defecto).
- **Cuotas.** La App no las valida por su cuenta: gestiona el error de Databricks y aclara al usuario que se superó la cuota.
- **Idempotencia.** Repetir una creación o una eliminación ya aplicada no produce un segundo cambio ni un error sin explicar.
- **Bitácora.** Cada creación, modificación y eliminación se registra con el usuario que la provoca; los errores, en la bitácora de errores.
- **Identidad.** Todo se ejecuta con la credencial del usuario, por Databricks SQL y con el SDK como respaldo. El service principal de la App no interviene.

Fuera del alcance: crear, modificar o eliminar funciones de filtro o de máscara; asignar governed tags a objetos; políticas a nivel de metastore; políticas de tipo GRANT o DENY; vistas SQL (salvo decisión distinta del humano).

## Capabilities

### New Capabilities

- `abac-policy-management`: creación, modificación y eliminación de políticas ABAC con previsualización, confirmación, verificación, avisos de conflicto, tratamiento de errores e idempotencia.

### Modified Capabilities

- `abac-policy-ui`: formularios de creación y de modificación, eliminación, previsualización y avisos. (Capability creada por `abac-politicas-consulta`.)
- `channel-adapters`: operaciones de escritura del canal de políticas ABAC.
- `audit-logging`: eventos de creación, modificación y eliminación de políticas.
- `app-web-api`: entradas para previsualizar y confirmar cambios sobre políticas.

## Impact

- **Frontend:** formularios y diálogos nuevos en el módulo Políticas ABAC; reutiliza el selector inteligente y el diálogo de confirmación.
- **Servidor:** escritura en el canal de políticas, servicio de previsualización y confirmación (reutiliza el almacén de confirmaciones), traducción de errores de Databricks y bitácora.
- **Persistencia:** nuevos tipos de evento en la bitácora; si exige columnas nuevas, se añaden de forma idempotente.
- **Depende de:** `spikes-extension-capacidades` (S3 y S4) y `abac-politicas-consulta`.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| «Asignar» es parte de crear la política. | Flujo de creación |
| Crear y editar son acciones separadas, porque `CREATE OR REPLACE` sobrescribe en silencio. | Crear nunca sobrescribe |
| Conflictos entre filtros o máscaras: en esta versión la App solo notifica e informa. | Avisos sin bloqueo |
| Cuotas: la App gestiona el error de Databricks y aclara que se superó la cuota. | Traducción de errores |
| Streaming tables y vistas materializadas: el enmascarado permanente es una observación; en producción el service principal ya está exceptuado. | Aviso informativo, sin guardrail |
| Databricks SQL como vía principal; el SDK como respaldo. | Canal de políticas |
| Plano de datos con la credencial del usuario, sin respaldo al service principal de la App. | Identidad de toda operación |
| Queda fuera del alcance crear, modificar o eliminar funciones de filtro o de máscara, y asignar governed tags. | Alcance |
