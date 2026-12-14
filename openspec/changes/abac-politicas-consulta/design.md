# Design

## Context

Motivación y alcance: ver `proposal.md`. Evidencia: `results/spikes-extension-capacidades/` (`s3_abac_sql.json`, `s4_abac_solo_sql.json` e `informe_veredictos.md`).

Hechos probados por los spikes en `andresFree` y `andresAzureDev`, con la credencial local y con el token del usuario dentro de la App (scope `sql`):

- `SHOW POLICIES ON {CATALOG|SCHEMA|TABLE} <objeto>` lista las políticas definidas sobre el objeto. `SHOW EFFECTIVE POLICIES ON TABLE <tabla>` lista las propias y las heredadas. Columnas de ambas: `Policy Name`, `Policy Type`, `Catalog`, `Schema`, `Table`, `Comment`, `on_securable_type`, `on_securable_fullname`.
- `DESCRIBE POLICY <nombre> ON <tipo> <objeto>` devuelve una fila por propiedad (algunas con dos espacios iniciales: `  Function Name`, `  Using Columns`, `  On Column`), suficiente para reconstruir la sentencia.
- `TABLE` es la palabra para tabla delta, streaming table y vista materializada.
- `system.tags.governed_tags` existe en `andresFree` (solo claves, con `deleted_at`, con retraso de sincronización) y no existe en `andresAzureDev` (`TABLE_OR_VIEW_NOT_FOUND`).
- `<catalogo>.information_schema.column_tags` y `table_tags` devuelven las etiquetas asignadas con su valor. `system.information_schema.routines` y `parameters` devuelven funciones y parámetros.
- El SDK de políticas no es alcanzable por OBO (403; el scope `unity-catalog` no se puede declarar en una Databricks App).

Estado actual del código: no existe nada de políticas. Se reutilizan `control_accesos/canales/reales/sesion_sql_remota.py` (Statement Execution API con el token del usuario), `control_accesos/canales/contratos.py`, la resolución de nombres, `cache_descubrimiento.py` (caché por llamante), la bitácora de errores, y en el frontend la navegación, el selector en cascada y `@tanstack/react-table`.

## Goals / Non-Goals

**Goals:**

- Leer políticas, etiquetas y funciones solo por SQL, con la credencial del usuario.
- Dejar listo para `abac-politicas-gestion` el modelo de una política y los lectores de etiquetas, valores y funciones.
- Que un fallo nunca se confunda con «no hay políticas».

**Non-Goals:**

- Escribir políticas (lo hace `abac-politicas-gestion`).
- Políticas a nivel de metastore, de tipo GRANT o DENY, y vistas SQL.
- Evaluar qué filas o columnas ve un usuario concreto.

## Decisions

### D1. Paquete `control_accesos/politicas/` y canal propio

- `canales/contratos.py`: contrato `CanalPoliticas` (lectura en este change; la escritura se añade en `abac-politicas-gestion`).
- `canales/reales/canal_sql_politicas.py`: implementación sobre `SesionSqlRemota`. `canales/simulados/`: su gemelo en memoria.
- `politicas/modelos.py`: `PoliticaAbac` (nombre, tipo, objeto de definición, comentario, procedencia) y `DetallePolitica` (principals, exceptuados, condición de objeto, condiciones de columnas con alias, función, columnas de la función, columna enmascarada, propiedades no reconocidas).
- `politicas/lector_politicas.py`, `lector_etiquetas.py`, `lector_funciones.py` y `servicio.py`.

*Alternativa:* añadir métodos al `CanalSqlDatos` existente. Descartada: ese canal responde al contrato de otorgar y revocar ítems; mezclarlo con políticas rompería su cohesión y sus simulados.

### D2. Qué sentencia se usa para cada objeto

| Objeto consultado | Propias | Heredadas |
|---|---|---|
| Tabla | `SHOW EFFECTIVE POLICIES ON TABLE` (una sentencia; `on_securable_type` y `on_securable_fullname` separan propias de heredadas) | la misma |
| Esquema | `SHOW POLICIES ON SCHEMA` | `SHOW POLICIES ON CATALOG` del catálogo padre |
| Catálogo | `SHOW POLICIES ON CATALOG` | ninguna |

Solo se usan formas probadas en el spike. `SHOW EFFECTIVE POLICIES` no se probó sobre esquema, por eso allí se componen dos listados; si el de heredadas falla, el resultado es parcial con su estado (spec `app-web-api`).

### D3. Lectura de `DESCRIBE POLICY`

El lector normaliza el nombre de cada propiedad (recorta espacios, pasa a minúsculas) y lo busca en una tabla de correspondencias (`function name` → función, `using columns` → columnas de la función, `on column` → columna enmascarada, `match columns`, `to principals`, `except principals`, `when condition`, `policy type`, `comment`…). No depende del orden. Una propiedad desconocida se guarda en `propiedades_no_reconocidas`. Si falta una propiedad obligatoria para el tipo de política (la función, o la columna en una máscara), el detalle se declara «no disponible»; nunca se devuelve a medias.

Las pruebas unitarias del lector usan como casos las filas reales guardadas en `s4_abac_solo_sql.json` (filtro con `EXCEPT`, `WHEN` y `MATCH COLUMNS`; máscara; política heredada).

### D4. Nombres seguros

Los nombres de catálogo, esquema, tabla y política llegan ya resueltos (el objeto, por la resolución de nombres; la política, de un listado previo). El canal valida cada parte contra los límites de entrada y la delimita con acentos graves, duplicando los que contenga; una parte con salto de línea o carácter de control se rechaza. Los valores de las consultas a `information_schema` van como parámetros de la sentencia, no concatenados.

### D5. Governed tags: principal y respaldo

1. Fuente principal: la tabla indicada por `politicas_abac.tabla_governed_tags` (`system.tags.governed_tags`), filtrando `deleted_at IS NULL`.
2. Si responde `TABLE_OR_VIEW_NOT_FOUND`, falta de permiso de lectura u otro fallo: respaldo con las claves distintas de `column_tags` y `table_tags` del catálogo del objeto elegido. El resultado lleva `fuente: "respaldo"`. No se escribe en la bitácora de errores salvo que fallen las dos.
3. Los valores de una etiqueta salen siempre de `column_tags` y `table_tags`, acotados al objeto elegido (la tabla de sistema no trae valores).

La ausencia de la fuente principal se recuerda por llamante durante `segundos_vigencia_cache_descubrimiento`, para no repetir una sentencia que va a fallar.

### D6. Funciones disponibles

`system.information_schema.routines` y `parameters`, filtradas por el catálogo y el esquema que el usuario elige. `information_schema` ya limita el resultado a lo que el usuario puede ver. Clasificación: `data_type = 'BOOLEAN'` → válida para filtro de fila; cualquier tipo de retorno → candidata a máscara. La comprobación definitiva de `EXECUTE` la hace Unity Catalog al crear (`PERMISSION_DENIED`, ya observado); este change no la anticipa.

### D7. Operaciones del API (todas de solo lectura, en `control_accesos/api/rutas_politicas.py`)

| Ruta (atributo en `api`) | Entrada | Salida |
|---|---|---|
| `ruta_politicas_objeto` | objeto (tipo e identificador) | políticas con procedencia; estado de propias y de heredadas |
| `ruta_politicas_detalle` | objeto y nombres de políticas (hasta `maximo_detalles_por_peticion`) | detalle por política o «no disponible» |
| `ruta_politicas_etiquetas` | objeto | governed tags y fuente |
| `ruta_politicas_valores_etiqueta` | objeto y clave | valores con su número de columnas |
| `ruta_politicas_funciones` | catálogo y esquema | funciones con parámetros y usos válidos |
| `ruta_reglas_politicas` | — | tipos admitidos y máximos |

Usan POST con cuerpo JSON cuando reciben un objeto (como el inventario actual), pero sin la protección de escritura: no modifican nada. Cada estado es `consultada`, `sin_permiso` o `no_pudo_consultarse`, con motivo.

### D8. Configuración (`config/app_properties.json`)

Bloque nuevo `politicas_abac`: `tipos_objeto_admitidos` (`catalogo`, `esquema`, `tabla_delta`, `streaming_table`, `vista_materializada`), `maximo_detalles_por_peticion` (10), `tabla_governed_tags` (`system.tags.governed_tags`), `maximo_politicas_por_objeto` (500) y `maximo_valores_etiqueta` (200). Más las seis rutas en `api`. Validado al arrancar.

### D9. Frontend (`frontend/src/politicas/`)

- `PantallaPoliticas.tsx`: selector de objeto arriba, lista debajo, detalle en un panel lateral (o debajo, en pantallas estrechas).
- `SelectorObjetoPolitica.tsx`: reutiliza la cascada catálogo → esquema → tabla de Otorgar y la resolución de un nombre escrito, limitada a los tipos admitidos.
- `TablaPoliticas.tsx` (`@tanstack/react-table`) y `DetallePolitica.tsx`.
- `datos/politicas.ts` y `datos/tiposPoliticas.ts`; consultas con `@tanstack/react-query`. El detalle se pide al abrir una política.
- Navegación: entrada nueva en `navegacion/funciones.ts` y textos en `textos/es.ts`.

Sin dependencias nuevas.

### D10. Pruebas y resultados (TDD)

Rojo → verde → refactor en cada tarea. Resultados en `results/abac-politicas-consulta/` (`unitarias.xml`, `aceptacion.xml`, `vitest.xml`, `playwright.xml`, `integrales-free.xml`, `integrales-azure.xml`). Las integrales crean esquema, tabla, funciones, etiquetas y políticas propias y lo destruyen todo; el governed tag de prueba se crea y se borra solo si no existía (como en el spike).

## Risks / Trade-offs

- **[Databricks cambia los nombres de las propiedades de `DESCRIBE POLICY`]** → propiedades desconocidas conservadas; propiedad obligatoria ausente = «detalle no disponible», nunca detalle a medias; la integral de Free lo detecta.
- **[Una sentencia por detalle]** → detalle a petición y tope por operación.
- **[El usuario no puede leer `system.tags`]** → respaldo automático, con la fuente indicada.
- **[El respaldo solo ve etiquetas ya asignadas]** → la interfaz de gestión permitirá además escribir el valor a mano (decisión del humano).
- **[`information_schema` no refleja exactamente `EXECUTE`]** → Unity Catalog decide al crear; el error ya se traduce en `abac-politicas-gestion`.
- **[Catálogo con muchas políticas]** → `maximo_politicas_por_objeto` con aviso de lista truncada.

## Migration Plan

1. Sin cambios de persistencia ni scopes nuevos.
2. Desplegar la App con el bloque `politicas_abac` en el archivo de propiedades.
3. Vuelta atrás: redesplegar la versión anterior; el módulo desaparece del menú.

## Supuestos registrados

- La selección del objeto reutiliza la cascada y la resolución de nombres existentes.
- El detalle se muestra en un panel, no en una pantalla aparte.
- Las listas largas se truncan con aviso al llegar al máximo configurado.
- La pantalla la ve cualquier usuario autenticado; qué políticas ve cada uno lo decide Unity Catalog.
