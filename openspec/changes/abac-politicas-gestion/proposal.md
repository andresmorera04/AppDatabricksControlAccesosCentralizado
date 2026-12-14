# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S3, políticas ABAC por SQL; S4, políticas ABAC por SDK) y según lo que resulte de `abac-politicas-consulta`. Los demás artefactos (specs, design, tasks) no se crean hasta entonces.
>
> **Actualización del 2026-12-14.** El change `spikes-extension-capacidades` terminó y el humano aprobó sus veredictos. Le afectan S3 (`GO`, con el hallazgo crítico de columnas ambiguas) y S4 (`NO-GO` para el SDK dentro de la App, sin impacto: solo SQL, probado en los dos workspaces). Evidencia: `results/spikes-extension-capacidades/informe_veredictos.md`. Esta propuesta ya incorpora esos resultados (secciones del 2026-12-14); sigue siendo editable hasta crear sus specs, design y tasks.
>
> **Artefactos completos (2026-12-14).** Con los veredictos aprobados se crearon `specs/`, `design.md` y `tasks.md` de este change. La propuesta deja de ser preliminar; los detalles menores que resolvió la IA están en la sección «Supuestos registrados» de `design.md`.

## Why

Con las políticas ABAC visibles en la App (`abac-politicas-consulta`), falta poder gestionarlas desde ella: crear una política sobre un catálogo, esquema o tabla eligiendo una función de filtro o de máscara existente, modificarla y eliminarla, con la misma previsualización, confirmación y registro que la App ya aplica a los privilegios.

## What Changes

- **Crear una política** de filtro de fila o de máscara de columna sobre un catálogo, un esquema o una tabla (tabla delta, streaming table o vista materializada). El objeto se elige al crear: una política nace sobre un objeto y no se mueve, así que «asignarla» es parte de crearla.
- **Elegir la función** entre las existentes sobre las que el usuario tiene `EXECUTE`, según el tipo de política, y mapear sus argumentos.
- **Definir a quién aplica:** principals incluidos y exceptuados (solo grupos de cuenta: Databricks rechaza los grupos locales del workspace), condición sobre los governed tags del objeto y condiciones sobre los de las columnas (15 como máximo). El valor de cada etiqueta se indica en un mismo control con lista desplegable (los valores ya asignados) y edición libre.
- **Modificar una política** como acción separada de crear. Crear nunca sobrescribe: si el nombre ya existe sobre ese objeto, la App lo informa y no ejecuta. Modificar reemplaza la definición completa y muestra antes qué cambia.
- **Eliminar una política**, con confirmación explícita.
- **Previsualización y confirmación de un solo uso** antes de cualquier cambio, con la sentencia que se va a ejecutar, igual que en otorgar y revocar.
- **Bloqueo por columnas ambiguas.** Databricks crea sin error una política cuya condición de columnas coincide con más de una columna de una tabla, y desde entonces ninguna consulta sobre esa tabla funciona para los usuarios a los que aplica (`UC_ABAC_AMBIGUOUS_COLUMN_MATCH`). Por eso:
  - antes de crear o modificar, la App cuenta las columnas que coinciden en cada tabla afectada y **no ejecuta** si alguna tiene más de una, indicando la tabla y las columnas. Cuentan las condiciones cuyo resultado se pasa a la función (`USING COLUMNS`), que es el caso observado; si la columna enmascarada (`ON COLUMN`) provoca lo mismo se comprueba en la tarea 1.2 y se decide en la 1.3;
  - después de crear o modificar, verifica con una consulta mínima que cada tabla afectada se puede leer; si no, avisa y ofrece revertir (eliminar la política nueva o restaurar la definición anterior).
- **Ventana de progreso.** Crear, modificar y eliminar muestran la ventana `VentanaProgreso` (creada en `importacion-otorgamientos`) con la etiqueta «Aplicando», en modo indeterminado o por pasos (ejecutar y verificar).
- **Avisos, sin bloqueo:**
  - cuando la política nueva o modificada puede entrar en conflicto con otro filtro o máscara que aplica al mismo usuario y tabla, la App lo notifica;
  - en streaming tables y vistas materializadas, la App recuerda que el dueño del pipeline debe estar exceptuado (observación; en producción ya lo está por defecto).
- **Cuotas.** La App no las valida por su cuenta: gestiona el error de Databricks y aclara al usuario que se superó la cuota.
- **Idempotencia.** Repetir una creación o una eliminación ya aplicada no produce un segundo cambio ni un error sin explicar. Databricks no admite `IF NOT EXISTS`, `IF EXISTS` ni `ALTER POLICY` (S3): la App comprueba la existencia antes y traduce `POLICY_ALREADY_EXISTS` y `POLICY_NOT_FOUND`. Modificar se hace con `CREATE OR REPLACE` (el `update_policy` del SDK no es alcanzable por OBO).
- **Bitácora.** Cada creación, modificación y eliminación se registra con el usuario que la provoca; los errores, en la bitácora de errores.
- **Identidad.** Todo se ejecuta con la credencial del usuario, por Databricks SQL. El SDK de políticas no es alcanzable con el token del usuario dentro de una Databricks App (S4, 2026-12-14). El service principal de la App no interviene.

Fuera del alcance: crear, modificar o eliminar funciones de filtro o de máscara; asignar governed tags a objetos; políticas a nivel de metastore; políticas de tipo GRANT o DENY; vistas SQL (salvo decisión distinta del humano).

## Capabilities

### New Capabilities

- `abac-policy-management`: creación, modificación y eliminación de políticas ABAC con previsualización, confirmación, bloqueo por columnas ambiguas, verificación posterior de lectura con opción de revertir, avisos de conflicto, tratamiento de errores e idempotencia.

### Modified Capabilities

- `abac-policy-ui`: formularios de creación y de modificación (con el control de lista desplegable y edición libre para el valor de la etiqueta), eliminación, previsualización, bloqueos y avisos. (Capability creada por `abac-politicas-consulta`.)
- `operation-progress-ui`: uso de la ventana de progreso en las operaciones sobre políticas. (Capability creada por `importacion-otorgamientos`.)
- `channel-adapters`: operaciones de escritura del canal de políticas ABAC.
- `audit-logging`: eventos de creación, modificación y eliminación de políticas.
- `app-web-api`: entradas para previsualizar y confirmar cambios sobre políticas.

## Impact

- **Frontend:** formularios y diálogos nuevos en el módulo Políticas ABAC; reutiliza el selector inteligente, el diálogo de confirmación y `VentanaProgreso`.
- **Servidor:** escritura en el canal de políticas (solo SQL), servicio de previsualización y confirmación (reutiliza el almacén de confirmaciones), conteo previo de columnas coincidentes (`information_schema.column_tags`), verificación posterior de lectura y reversión, traducción de errores de Databricks y bitácora.
- **Persistencia:** nuevos tipos de evento en la bitácora; si exige columnas nuevas, se añaden de forma idempotente.
- **Depende de:** `spikes-extension-capacidades` (S3 y S4), `abac-politicas-consulta` e `importacion-otorgamientos` (que crea `VentanaProgreso` y su configuración). Este change se implementa después de esos dos.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| «Asignar» es parte de crear la política. | Flujo de creación |
| Crear y editar son acciones separadas, porque `CREATE OR REPLACE` sobrescribe en silencio. | Crear nunca sobrescribe |
| Conflictos entre filtros o máscaras: en esta versión la App solo notifica e informa. | Avisos sin bloqueo |
| Cuotas: la App gestiona el error de Databricks y aclara que se superó la cuota. | Traducción de errores |
| Streaming tables y vistas materializadas: el enmascarado permanente es una observación; en producción el service principal ya está exceptuado. | Aviso informativo, sin guardrail |
| Databricks SQL como vía principal; el SDK como respaldo. **Revisada (2026-12-14): se retira el SDK; solo SQL. Confirmado por el humano tras probar que SQL basta, también por OBO (`s4_abac_solo_sql.json`).** | Canal de políticas |
| Plano de datos con la credencial del usuario, sin respaldo al service principal de la App. | Identidad de toda operación |
| Queda fuera del alcance crear, modificar o eliminar funciones de filtro o de máscara, y asignar governed tags. | Alcance |

## Decisiones aprobadas por el humano (2026-12-14, resultados de los spikes S3 y S4)

| Decisión | Efecto en este change |
|---|---|
| Orden de implementación: `importacion-otorgamientos` → `importacion-revocaciones` → `abac-politicas-consulta` → `abac-politicas-gestion`. Todos con TDD. | Cuarto en el orden de implementación |
| ~~Para leer la definición actual antes de modificar se usa el SDK.~~ **Corregida el 2026-12-14:** se lee con `DESCRIBE POLICY`, que devuelve la política completa (la conclusión anterior salió de una evidencia recortada). | Previsualización de la modificación |
| Los hallazgos de idempotencia y de errores del spike se tienen en cuenta en el diseño y como casos de prueba TDD. | Pruebas (ver abajo) |
| ABAC se prueba en `andresFree`. Confirmado también en `andresAzureDev` (sondas AZ-5 a AZ-7). | Pruebas integrales en `andresFree`; en Azure, solo con autorización |
| Solo SQL: se retira el SDK. Probado con un ciclo de 33 pasos (crear, reconstruir, modificar, conflictos, eliminar), local y por OBO, en los dos workspaces. | Canal de políticas; sin scopes nuevos |
| Columnas ambiguas: bloquear antes de ejecutar y verificar después, ofreciendo revertir. | Bloqueo por columnas ambiguas |
| Valor de la etiqueta: un mismo control con lista desplegable y edición libre. | Formulario de condiciones |
| Barra de progreso en ventana emergente también para las operaciones ABAC. | Ventana de progreso |

### Casos de prueba que se derivan del spike (TDD)

Evidencia: `results/spikes-extension-capacidades/s3_abac_sql.json`, `s4_abac_sdk.json` y `s4_abac_solo_sql.json`.

- Crear con un nombre que ya existe sobre el objeto → Databricks responde `POLICY_ALREADY_EXISTS`; la App lo detecta antes y no ejecuta, y si aun así llega el error, lo traduce.
- Eliminar una política inexistente → `POLICY_NOT_FOUND`; repetir una eliminación ya aplicada se informa como «ya no existe», no como fallo sin explicar.
- `CREATE POLICY IF NOT EXISTS`, `DROP POLICY IF EXISTS` y `ALTER POLICY` dan `PARSE_SYNTAX_ERROR`: la App nunca los genera.
- `CREATE OR REPLACE` reemplaza en silencio: solo se usa en la acción «Modificar», nunca en «Crear».
- Un principal que es grupo local del workspace → `POLICY_PRINCIPAL_DOES_NOT_EXIST` («use an account-level group»): la App lo explica y, si puede, solo ofrece grupos de cuenta.
- Sin `MANAGE` sobre el objeto o sin `EXECUTE` sobre la función → `PERMISSION_DENIED` con el privilegio que falta en el texto; la App lo muestra tal cual en español.
- Un filtro nuevo puede sumarse a otro heredado del esquema o del catálogo sin error de Databricks: la App lo detecta con `SHOW EFFECTIVE POLICIES` y avisa (sin bloquear).
- Cuotas: la de principals no se alcanzó con los 9–10 principals que existen en cada workspace; la de condiciones es de **15 `MATCH COLUMNS` como máximo** (`INVALID_PARAMETER_VALUE`, en los dos workspaces). La App traduce ese error.

### Ventana de progreso (decisión del humano, 2026-12-14)

Crear, modificar y eliminar una política muestran la misma barra de progreso en ventana emergente que otorgar y revocar (`VentanaProgreso`, creada en `importacion-otorgamientos`), con la etiqueta «Aplicando». Como cada operación es una sola sentencia, la barra va en modo indeterminado; si la operación tiene pasos (ejecutar y verificar), se muestran como pasos. Sigue el estilo de la App y la misma configuración del archivo de propiedades.

### Hallazgo crítico de Azure (2026-12-14): una política válida puede bloquear la lectura de la tabla

Evidencia: `s3_abac_sql.json`, `workspaces.andresAzureDev.conflictos`.

- Una política con `MATCH COLUMNS has_tag_value(...) AS c USING COLUMNS (c)` **se crea sin error** aunque la condición coincida con dos columnas de la tabla.
- Pero desde ese momento **toda consulta sobre la tabla falla**, para cualquier usuario al que aplique la política: `INVALID_PARAMETER_VALUE.UC_ABAC_AMBIGUOUS_COLUMN_MATCH` («Using alias 'c' had 2 matches, exactly 1 match is allowed»).
- Lo mismo pasa con una política heredada del esquema o del catálogo: basta que una tabla del ámbito tenga dos columnas con la etiqueta.
- El riesgo es de disponibilidad, no de seguridad: Databricks no falla al crear, sino al leer.

Decisión del humano (2026-12-14): se aplica la recomendación, con **bloqueo** (no solo aviso):

- **Antes de crear o modificar:** contar, con `information_schema.column_tags`, cuántas columnas de cada tabla afectada cumplen cada `MATCH COLUMNS`. Si alguna tabla tiene más de una, **la App no ejecuta** y explica qué tabla y qué columnas coinciden.
- **Después de crear o modificar:** verificar con una consulta mínima sobre cada tabla afectada (por ejemplo `SELECT * FROM t LIMIT 0`) y, si falla con `UC_ABAC_AMBIGUOUS_COLUMN_MATCH`, avisar y ofrecer revertir (eliminar la política recién creada o restaurar la definición anterior).
- Casos de prueba TDD: condición con 0, 1 y 2 columnas coincidentes; política a nivel de tabla, de esquema y de catálogo.
- Esta regla es distinta de la de conflictos entre filtros o máscaras, que sigue siendo «solo notificar» (decisión del 2026-12-13).
- El valor de la etiqueta en cada condición se elige con el control de lista desplegable y edición libre de este change, alimentado por los valores que entrega `abac-politicas-consulta`. Un valor escrito a mano que no esté asignado a ninguna columna da 0 coincidencias: la App lo avisa antes de ejecutar.
