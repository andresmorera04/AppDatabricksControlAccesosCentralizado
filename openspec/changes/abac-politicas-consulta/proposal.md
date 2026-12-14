# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S3, políticas ABAC por SQL; S4, políticas ABAC por SDK). Si S3 resulta `NO-GO`, este change se replantea con el humano. Los demás artefactos (specs, design, tasks) no se crean hasta que ese change termine.
>
> **Actualización del 2026-12-14.** El change `spikes-extension-capacidades` terminó y el humano aprobó sus veredictos. Le afectan S3 (`GO`: SQL sirve para listar y leer el detalle completo) y S4 (`NO-GO` para el SDK dentro de la App, sin impacto: solo SQL, probado en los dos workspaces). Evidencia: `results/spikes-extension-capacidades/informe_veredictos.md`. Esta propuesta ya incorpora esos resultados (secciones del 2026-12-14); sigue siendo editable hasta crear sus specs, design y tasks.
>
> **Artefactos completos (2026-12-14).** Con los veredictos aprobados se crearon `specs/`, `design.md` y `tasks.md` de este change. La propuesta deja de ser preliminar; los detalles menores que resolvió la IA están en la sección «Supuestos registrados» de `design.md`.

## Why

La App centraliza otorgar y revocar privilegios, pero las políticas ABAC de Unity Catalog (filtros de fila y máscaras de columna por atributos) se gestionan fuera de ella. El primer paso para gestionarlas desde la App es poder verlas: qué políticas existen sobre un objeto, de qué tipo son, a quién aplican y qué función usan.

## What Changes

- **Nuevo módulo «Políticas ABAC»** en el menú principal, con el estilo y el formato de la App.
- **Consulta de políticas por objeto.** El usuario elige un catálogo, un esquema o una tabla (tabla delta, streaming table o vista materializada) y ve sus políticas: nombre, tipo (filtro de fila o máscara de columna), objeto sobre el que está definida, principals a los que aplica y exceptuados, condiciones, función usada y comentario.
- **Políticas efectivas.** Para un objeto se distinguen las políticas definidas sobre él de las heredadas de su catálogo o esquema.
- **Lectura de lo necesario para armar una política** (lo usará `abac-politicas-gestion`), todo por SQL:
  - **governed tags:** fuente principal, la tabla de sistema `system.tags.governed_tags` donde exista y el usuario pueda leerla; **fallback**, las etiquetas asignadas a columnas y tablas (`information_schema.column_tags` y `table_tags`) cuando la tabla de sistema no existe (caso de `andresAzureDev`) o no responde. El cambio a la fuente de fallback no se muestra como error;
  - **valores de cada etiqueta:** los ya asignados en las columnas y tablas del objeto elegido, para ofrecerlos en una lista (la tabla de sistema no trae valores);
  - **funciones** sobre las que el usuario tiene `EXECUTE` y sus parámetros, distinguiendo las válidas para filtro (devuelven `BOOLEAN`) de las válidas para máscara.
- **Canal de políticas.** Solo Databricks SQL, con la credencial del usuario: `SHOW POLICIES` y `SHOW EFFECTIVE POLICIES` para listar, y `DESCRIBE POLICY` para el detalle completo de cada política (función, condiciones, columnas y governed tags). El SDK de políticas no es alcanzable con el token del usuario dentro de una Databricks App (S4, 2026-12-14). Es plano de datos: decide Unity Catalog y el service principal de la App no interviene.
- **Solo lectura.** Este change no crea, modifica ni elimina políticas.
- Un fallo de consulta se captura, se registra en la bitácora de errores con el usuario llamante y se muestra como «no pudo consultarse», nunca como «no hay políticas».

Fuera del alcance: crear, modificar o eliminar funciones de filtro o de máscara; asignar governed tags a objetos; políticas a nivel de metastore; políticas de tipo GRANT o DENY; vistas SQL (salvo decisión distinta del humano).

## Capabilities

### New Capabilities

- `abac-policy-inventory`: consulta de las políticas ABAC definidas y efectivas sobre un catálogo, esquema o tabla, con su detalle completo; y de los governed tags (con fuente principal y fallback), sus valores asignados y las funciones disponibles para el usuario.
- `abac-policy-ui`: pantalla del módulo Políticas ABAC; en este change, la selección del objeto y la vista de sus políticas.

### Modified Capabilities

- `ui-navigation`: nueva opción «Políticas ABAC» en el menú principal.
- `channel-adapters`: canal de políticas ABAC del plano de datos (SQL).
- `app-web-api`: entradas de consulta de políticas, governed tags y funciones.
- `app-configuration`: rutas y límites del módulo.

## Impact

- **Frontend:** carpeta nueva para el módulo, navegación y textos en español; reutiliza el selector inteligente y los componentes de tabla.
- **Servidor:** canal nuevo en `control_accesos/canales/`, lector de políticas (una sentencia `DESCRIBE POLICY` por política, con tope configurable), lector de governed tags con fallback y rutas nuevas; reutiliza la sesión SQL remota, la resolución de nombres y la bitácora de errores.
- **Permisos del usuario:** la fuente principal de governed tags exige lectura sobre `system.tags`; sin ella se usa el fallback.
- **Scopes OBO:** ninguno nuevo. Basta el scope `sql` que la App ya tiene (veredicto de S4).
- **Depende de:** `spikes-extension-capacidades` (S3 y S4).
- **Lo usa:** `abac-politicas-gestion`.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| Databricks SQL como vía principal; el SDK como respaldo. **Revisada (2026-12-14): se retira el SDK; solo SQL. Confirmado por el humano tras probar que SQL basta, también por OBO (`s4_abac_solo_sql.json`).** | Canal de políticas |
| Plano de datos con la credencial del usuario, sin respaldo al service principal de la App. | Identidad de toda consulta |
| La App lee los governed tags; asignarlos a objetos queda fuera del alcance. | Lectura de governed tags |
| Queda fuera del alcance crear, modificar o eliminar funciones de filtro o de máscara. | Solo se listan las existentes |

## Decisiones aprobadas por el humano (2026-12-14, resultados de los spikes S3 y S4)

| Decisión | Efecto en este change |
|---|---|
| Orden de implementación: `importacion-otorgamientos` → `importacion-revocaciones` → `abac-politicas-consulta` → `abac-politicas-gestion`. Todos con TDD. | Tercero en el orden de implementación |
| ~~El SDK es vía necesaria para reconstruir una política completa.~~ **Corregida el 2026-12-14:** la decisión se basó en un análisis erróneo de la evidencia (se miraron 5 de las 12 filas de `DESCRIBE POLICY`). `DESCRIBE POLICY` sí devuelve la política completa, también con el token del usuario dentro de la App. | Canal de políticas: el detalle se lee con `DESCRIBE POLICY` |
| ABAC se prueba en `andresFree`: funciona en catálogo, esquema, tabla delta, streaming table y vista materializada. Confirmado también en `andresAzureDev` (sondas AZ-5 a AZ-7). | Pruebas integrales en `andresFree`; en Azure, solo con autorización |
| Solo SQL: se retira el SDK. Probado con un ciclo de 33 pasos, con la credencial local y con el token OBO en la App, en los dos workspaces. | Canal de políticas; sin scopes nuevos |
| Governed tags: `system.tags.governed_tags` como fuente principal donde exista; `information_schema.column_tags` / `table_tags` como fallback. | Lectura de governed tags |
| Valor de la etiqueta en una condición: un mismo control con lista desplegable (valores ya asignados) y edición libre. El control vive en el formulario de `abac-politicas-gestion`; este change entrega los datos de la lista. | Lectura de valores asignados |
| Los hallazgos del spike se convierten en casos de prueba TDD. | Pruebas (ver abajo) |

### Casos de prueba que se derivan del spike (TDD)

Evidencia: `results/spikes-extension-capacidades/s3_abac_sql.json`, `s4_abac_sdk.json` y `s4_abac_solo_sql.json`.

- La vista de una política muestra la función leída con `DESCRIBE POLICY` (fila `Function Name`); si esa lectura falla, la política se muestra como «detalle no disponible» y no con la función vacía.
- `DESCRIBE POLICY` devuelve una fila por propiedad, con nombres como `Match Columns`, `Policy Type`, `  Function Name`, `  Using Columns`, `  On Column` y `Governed Tags` (algunas con dos espacios iniciales): el adaptador las normaliza y no depende del orden.
- `EXCEPT` y `WHEN` se leen con `DESCRIBE POLICY` (propiedades `Except Principals` y `When Condition`), probado en el spike.
- Governed tags: fuente principal disponible; fuente principal inexistente (`TABLE_OR_VIEW_NOT_FOUND`) → fallback sin error visible; tags borrados (`deleted_at`) filtrados; retraso de sincronización de la tabla de sistema (un tag recién creado puede no aparecer todavía).
- Valores de una etiqueta: salen de `information_schema.column_tags` / `table_tags` del objeto elegido.
- Funciones candidatas y sus argumentos: `information_schema.routines` y `information_schema.parameters`.
- El detalle cuesta una sentencia por política: se pide al abrir la política o con un tope configurable, no para toda la lista de golpe.
- `SHOW EFFECTIVE POLICIES` devuelve a la vez las políticas propias y las heredadas del esquema o del catálogo (`on_securable_type` distingue el nivel). La App las separa.
- Dos filtros de fila pueden aplicar a la misma tabla (uno propio y uno heredado). La consulta muestra los dos.
- Columnas reales de cada lectura (fijarlas en las pruebas del adaptador):
  - `SHOW POLICIES` / `SHOW EFFECTIVE POLICIES`: `Policy Name`, `Policy Type`, `Catalog`, `Schema`, `Table`, `Comment`, `on_securable_type`, `on_securable_fullname`;
  - `information_schema.abac_policy_definitions`: `policy_id`, `policy_name`, `policy_type`, `catalog_name`, `schema_name`, `securable_name`, `on_securable_type`, `to_principals`, `except_principals`, `for_securable_type`, `privileges`, `when_condition`, `match_columns`, `governed_tags`, `created_by` (no tiene `table_schema`).
