# Informe de veredictos: spikes-extension-capacidades

> Estado: **completo y aprobado por el humano el 2026-12-14 (tarea 7.3)**. Toda cifra indica el workspace donde se obtuvo. Sin secretos ni tokens.

## Resumen

| Spike | Veredicto | Workspace | Decisión que fija |
|---|---|---|---|
| S1. Tiempo por ítem y corte de petición | **GO con tramos** (50 ítems fijos) | `andresFree` y `andresAzureDev` | `limite_items_por_lote` 500 solo con ejecución y previsualización por tramos |
| S2. Excel y CSV en el navegador | **GO** (SheetJS CE 0.20.3) | no aplica (navegador) | Biblioteca y reglas del formato estricto de `importacion-otorgamientos` e `importacion-revocaciones` |
| S3. ABAC por SQL | **GO** (con hallazgo crítico de columnas ambiguas) | `andresFree` y `andresAzureDev` | SQL para crear, reemplazar, eliminar, listar y leer el detalle; errores como casos TDD |
| S4. ABAC por SDK | **NO-GO dentro de la App** (sin impacto: SQL basta, probado) | `andresFree` y `andresAzureDev` | Los changes ABAC usan solo SQL con el token del usuario; sin scopes nuevos |

## S1. Tiempo por ítem y corte de petición

Workspace: `andresFree`, 2026-12-14. Piezas reales de producción: `CanalSqlDatos` + `SesionSqlRemota` (Statement Execution API), `CanalControlComputo` + `ClientePermisosSdk`, y `PreFlight.Clasificar` con las políticas de autoridad de la App. Muestra: 20 ítems. Detalle en `s1_tiempos.json`.

| Medida (por ítem u objeto) | Mediana | Percentil 95 | Proyección a 500 (p95) |
|---|---|---|---|
| Plano de datos: otorgar + verificar | 1,12 s | 1,80 s | 15,0 min |
| Plano de datos: revocar + verificar | 1,09 s | 1,55 s | 12,9 min |
| Plano de control (SQL warehouse): otorgar + verificar | 0,76 s | 1,03 s | 8,5 min |
| Clasificación previa, por objeto distinto | 0,56 s | — | 4,7 min |

**Corte de petición en la App** (endpoint de retención de la App de spike, token del usuario):

| Duración pedida | Respuesta |
|---|---|
| 30, 60, 90, 120, 180 y 240 s | HTTP 200 |
| 300 s | **HTTP 504** a los 300,5 s |

El corte del proxy de Databricks Apps es de **unos 300 s** (5 min). Un primer intento dio 502 a los 58,5 s porque la App se redesplegó durante la medición; se repitió con la App estable y ese dato se descartó.

### Veredicto S1: **GO con ejecución por tramos**

- 500 ítems en una sola petición no caben: el percentil 95 da 15 min frente a un corte de 5 min. La previsualización de 500 objetos distintos (4,7 min) tampoco cabe con el margen.
- Presupuesto por petición con el margen de la configuración (0,5): **150 s**.
- Coste por ítem en el peor caso (p95 de otorgar + verificar, más la clasificación del objeto): unos 2,4 s. Caben unos 62 ítems por petición. **Tramo recomendado: 50 ítems**, que en el p95 serían unos 120 s.
- 500 ítems = 10 tramos, unos 10–15 min en total con avance visible.
- El tamaño del tramo debe ser una propiedad editable en `app_properties.json`, no un valor fijo en el código.
- La forma de conducir los tramos queda a decisión del humano (ver la recomendación en la conversación del 2026-12-14).

## S2. Excel y CSV en el navegador

### Comparación en escritorio (tarea 3.1, 2026-12-13)

Sin instalar nada. Fuentes: el registro de npm, la GitHub Advisory Database y el `package.json` del tarball oficial de SheetJS. Detalle en `s2_excel.json`.

| Candidata | Versión (fecha) | Licencia | Peso desempaquetado | Lee `.xlsx` | Escribe `.xlsx` | CSV en el navegador | Avisos de seguridad | Finalista |
|---|---|---|---|---|---|---|---|---|
| `exceljs` | 4.4.0 (2023-10) | MIT | 21,8 MB, 9 dependencias | Sí | Sí | No (usa streams de Node) | Solo uno antiguo (< 1.6.0); dependencias de Node con avisos propios | No: sin lanzamientos desde 2023 y sin CSV en el navegador |
| `xlsx` (SheetJS en npm) | 0.18.5 (2022-03) | Apache-2.0 | 7,5 MB | Sí | Sí | Sí | **CVE-2023-30533 y CVE-2024-22363, ambas altas** | No: abandonada en npm y vulnerable |
| SheetJS CE (cdn.sheetjs.com) | 0.20.3 (2024) | Apache-2.0 | 2,4 MB comprimido, 0 dependencias | Sí | Sí | Sí | Ninguno vigente: corrige las dos CVE anteriores | **Sí** |
| `@e965/xlsx` | 0.20.3 (2024-07) | Apache-2.0 | 8,1 MB | Sí | Sí | Sí | Ninguno | No: reempaquetado de un tercero, riesgo de cadena de suministro |
| `read-excel-file` + `write-excel-file` + `papaparse` | 9.3.27 / 4.1.13 / 5.7.1 (2026-11/12) | MIT | 5,4 MB en total | Sí | Sí | Sí (`papaparse`) | Solo uno antiguo de `papaparse` (< 5.2.0) | **Sí** |

**Finalistas:**

1. **SheetJS CE 0.20.3**, instalada desde el tarball oficial de `cdn.sheetjs.com`. Es una sola biblioteca, sin dependencias, que lee y escribe `.xlsx` y `.csv`. Como contrapartida, se instala por URL y no desde el registro de npm.
2. **`read-excel-file` + `write-excel-file` + `papaparse`**: los tres con licencia MIT y mantenimiento activo. `read-excel-file` publica casi a diario, así que hay que fijar la versión exacta.

El peso real en el bundle del navegador se mide en la tarea 3.4.

### Prueba con SheetJS CE 0.20.3 (tarea 3.4, 2026-12-14)

Única finalista instalada: el humano no autorizó la segunda (queda «no evaluada»). La sonda (`spikes/extension_capacidades/excel/sonda_sheetjs.mjs`, prueba `tests/unitarias/test_spike_extension_sheetjs.py`) usa solo la API que existe en el navegador: los bytes entran como `ArrayBuffer` y el archivo de errores sale como bytes. Se ejecutó en Node v26.13.1; no aplica workspace. Los tres `.xlsx` fueron guardados con Excel para Mac.

| Archivo | Hoja leída | Filas | CSV detectado | Lectura (ms, mediana de 5) | Resultado |
|---|---|---|---|---|---|
| `formato_completo.xlsx` | Otorgamientos | 9 | — | 0.68 | ok |
| `hoja_datos_segunda.xlsx` | Otorgamientos | 8 | — | 0.34 | ok |
| `grande_500_filas.xlsx` | Otorgamientos | 500 | — | 3.22 | ok |
| `grande_500_filas.csv` | Sheet1 | 500 | `,`, con BOM, CRLF | 0.52 | ok |
| `csv_utf8_bom_coma_crlf.csv` | Sheet1 | 9 | `,`, con BOM, CRLF | 0.04 | ok |
| `csv_utf8_sin_bom_coma_lf.csv` | Sheet1 | 9 | `,`, sin BOM, LF | 0.03 | ok |
| `csv_utf8_bom_punto_y_coma_crlf.csv` | Sheet1 | 9 | `;`, con BOM, CRLF | 0.02 | ok |
| `csv_utf8_sin_bom_punto_y_coma_crlf.csv` | Sheet1 | 9 | `;`, sin BOM, CRLF | 0.02 | ok |
| `csv_comillas_siempre_coma_crlf.csv` | Sheet1 | 9 | `,`, sin BOM, CRLF | 0.05 | ok |

Resultados:

- Las 9 lecturas coinciden fila a fila con el contenido esperado, incluida la fila con `ñ`, comillas, coma y punto y coma.
- La celda con fórmula se lee por su valor (`SELECT`), no por la fórmula.
- Las filas vacías intermedias se descartan y las hojas de notas se ignoran.
- El archivo de errores, con la columna `motivo`, se genera en el mismo formato: `.xlsx` → `.xlsx`; `.csv` con el mismo separador, BOM y salto de línea. Al volver a leerlo, sale el mismo número de filas.
- **Tiempo con 500 filas:** 3.22 ms para `.xlsx` y 0.52 ms para `.csv`. Es despreciable.
- **Peso para el navegador:** `xlsx.mini.min.js` pesa 273 KB (84 KB en gzip) y cubre `.xlsx` y `.csv`; `xlsx.full.min.js`, 930 KB (327 KB en gzip). Con import dinámico solo se descarga al abrir «Importar».
- **Cuidado con la codificación:** si un CSV **sin BOM** se pasa a SheetJS como bytes, sin decodificarlo, sale `Ã±` en lugar de `ñ`. Hay que decodificarlo antes con `TextDecoder('utf-8')`. Con BOM, cualquiera de las dos vías funciona.

### Veredicto S2: **GO con SheetJS CE 0.20.3**

Reglas del formato estricto que se derivan:

1. **Hoja leída:** la primera hoja cuyo encabezado coincide exactamente con `principal`, `tipo_objeto`, `objeto`, `privilegio` (en ese orden). Si ninguna coincide, el archivo se rechaza con su motivo.
2. **CSV:** codificación UTF-8, con o sin BOM; separador `,` o `;`, detectado en el encabezado; salto CRLF o LF; comillas dobles según RFC 4180. Se decodifica siempre con `TextDecoder('utf-8')` antes de pasarlo a SheetJS.
3. **Celdas:** se lee el valor mostrado (`raw: false`). Las fórmulas cuentan por su valor calculado y las filas vacías se ignoran.
4. **Archivo de errores:** mismo formato que el original (en CSV: mismo separador, BOM y salto), con la columna `motivo` al final.
5. **Instalación:** desde el tarball oficial `https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz`, con la versión fija y nunca el paquete `xlsx` de npm. Para el frontend real hará falta otra aprobación del humano (`frontend/package.json` queda fuera de este change).

## S3. ABAC por SQL

Workspace: `andresFree`, 2026-12-14. ABAC habilitado. Se usó el governed tag de prueba `spike_ext_clasificacion` = `confidencial`, creado para el spike y eliminado al terminar. Detalle en `s3_abac_sql.json`.

**Matriz de alcance** (crear y eliminar por SQL con la credencial del usuario):

| Objeto | Filtro sin etiquetas | Filtro con etiquetas (`MATCH COLUMNS`) | Máscara con etiquetas |
|---|---|---|---|
| Catálogo | ok | ok | ok |
| Esquema | ok | ok | ok |
| Tabla delta | ok | ok | ok |
| Streaming table | ok | ok | ok |
| Vista materializada | ok | ok | ok |

**Lectura:**
- **`DESCRIBE POLICY` devuelve la política completa**, una fila por propiedad: nombre, objeto, comentario, principals, `Match Columns`, tipo, `Function Name`, `Using Columns` (filtros) u `On Column` (máscaras), governed tags y fechas. Con eso se reconstruye la política entera por SQL.
- `SHOW POLICIES` y `SHOW EFFECTIVE POLICIES` sirven para listar (nombre, tipo, objeto y nivel donde está definida). No traen la función.
- `information_schema.abac_policy_definitions` trae principals, condiciones y governed tags, pero no la función.
- Patrón de lectura: listar con `SHOW EFFECTIVE POLICIES` y pedir el detalle de cada política con `DESCRIBE POLICY` (una sentencia por política).
- No se probó una política con principals exceptuados (`EXCEPT`); queda como caso de prueba del change de consulta.

> **Corrección (2026-12-14).** Una versión anterior de este informe decía que ninguna lectura SQL devolvía la función. Era un error del análisis: la evidencia guardaba solo las 5 primeras filas de las 12 que devuelve `DESCRIBE POLICY`. La sonda ahora guarda la salida completa.

**Idempotencia:**
- Nombre repetido → `POLICY_ALREADY_EXISTS`.
- Eliminar una política que no existe → `POLICY_NOT_FOUND`.
- `CREATE OR REPLACE` funciona.
- `IF NOT EXISTS`, `IF EXISTS` y `ALTER POLICY` dan `PARSE_SYNTAX_ERROR`: no existen.

**Funciones candidatas:** `system.information_schema.routines` lista las funciones y su tipo de retorno. Las de filtro devuelven `BOOLEAN`; las de máscara, el tipo de la columna.

**Errores:**
- Grupo local del workspace como principal → `POLICY_PRINCIPAL_DOES_NOT_EXIST` (solo se admiten grupos de cuenta).
- Sin `MANAGE` sobre el objeto, o sin `EXECUTE` sobre la función → `PERMISSION_DENIED`, y el texto nombra el privilegio que falta.
- Cuota de principals: no se alcanzó con los 10 principals que existen.
- **Cuota de condiciones: como máximo 15 `MATCH COLUMNS`** (`INVALID_PARAMETER_VALUE`).

**Conflictos:** dos filtros, o dos máscaras, pueden aplicar a la vez a la misma tabla (uno propio y otro heredado). Databricks no da error, y `SHOW EFFECTIVE POLICIES` muestra ambos: es la fuente para el aviso de conflicto.

### Veredicto S3: **GO**

SQL sirve para todo: crear, reemplazar, eliminar, listar y leer el detalle completo (`DESCRIBE POLICY`). Los errores anteriores son casos de prueba TDD de los changes ABAC.

## S4. ABAC por SDK

Workspace: `andresFree`, 2026-12-14. SDK `databricks-sdk` 0.170.0. Detalle en `s4_abac_sdk.json`.

| Operación | SDK en local (usuario del perfil) | SDK en la App (token OBO) | SQL en la App (token OBO) |
|---|---|---|---|
| Listar | ok | **403** | ok (`SHOW POLICIES`, ver S3) |
| Crear | ok | **403** | ok (`CREATE POLICY`) |
| Leer el detalle | ok | **403** | ok (`DESCRIBE POLICY`, 12 propiedades) |
| Actualizar | ok (`update_policy`) | no probado (misma API) | `CREATE OR REPLACE` (ver S3) |
| Eliminar | ok | **403** | ok (`DROP POLICY`) |

- El 403 dice `Invalid scope, required scopes: unity-catalog`.
- **Databricks Apps no admite ese scope.** Al pedirlo para la App de spike, la plataforma respondió: «The specified scope unity-catalog is not a valid scope». La documentación de scopes admitidos tampoco lo lista, ni ningún otro que cubra la API de políticas.
- La App de spike quedó con los mismos 7 scopes. La App real no se tocó.

### Veredicto S4: **NO-GO para el SDK dentro de la App; sin impacto, porque SQL lo cubre todo (probado)**

- El SDK de políticas funciona con la credencial directa de un usuario, pero no con el token OBO de una Databricks App. Hoy no puede ser respaldo dentro de la App.
- No hace falta: por SQL, con el token del usuario y el scope `sql` que la App ya tiene, se crea, se reemplaza, se elimina, se lista y se lee el detalle completo.
- La App real **no necesita scopes nuevos** y los usuarios no tienen que volver a consentir.
- Usar el service principal de la App para llamar al SDK queda descartado: viola la regla de identidad del plano de datos.
- **Decisión del humano (2026-12-14):** se retira el SDK de los changes ABAC y se usa solo SQL, con la condición de probar antes que basta.

### Prueba de suficiencia «solo SQL» (2026-12-14)

Ciclo de `spikes/arquitectura/ciclo_sql_abac.py`, prueba `tests/integrales/test_spike_extension_abac_solo_sql_andresfree.py`, evidencia `s4_abac_solo_sql.json`. Se ejecutó dos veces en `andresFree`: con la credencial local del usuario y **con el token OBO dentro de la App de spike (solo el scope `sql`)**. En las dos vías, los **33 pasos** dieron el resultado esperado.

| Necesidad de los changes ABAC | Sentencia SQL | Resultado |
|---|---|---|
| Funciones candidatas (filtro devuelve `BOOLEAN`; máscara, el tipo de la columna) | `system.information_schema.routines` | ok |
| Parámetros de la función, para mapear argumentos | `system.information_schema.parameters` | ok |
| Etiquetas asignadas a columnas y a la tabla (para armar condiciones) | `<catálogo>.information_schema.column_tags` / `table_tags` | ok |
| Definiciones de governed tags | `system.tags.governed_tags` | ok, con límites (ver abajo) |
| Comprobar que el nombre está libre antes de crear | `SHOW POLICIES` | ok |
| Crear un filtro con `EXCEPT`, `WHEN`, `MATCH COLUMNS` y `USING COLUMNS` | `CREATE POLICY` | ok |
| Crear una máscara con `ON COLUMN` | `CREATE POLICY` | ok |
| Nombre repetido | `CREATE POLICY` | `POLICY_ALREADY_EXISTS` (esperado) |
| Leer el detalle completo | `DESCRIBE POLICY` (incluye `Except Principals` y `When Condition`) | ok |
| **Reconstrucción exacta:** recrear la política desde lo leído y obtener una definición idéntica | `DESCRIBE` → `CREATE OR REPLACE` → `DESCRIBE` | ok (filtro y máscara) |
| Modificar y mostrar qué cambia | `CREATE OR REPLACE` + comparación de `DESCRIBE` | ok: solo `Comment` y `Except Principals` |
| Conflicto con un filtro heredado del esquema | `SHOW EFFECTIVE POLICIES` | ok: muestra los dos filtros y el nivel de cada uno |
| Separar propias de heredadas | `SHOW POLICIES` | ok |
| Eliminar | `DROP POLICY` | ok |
| Eliminar una política inexistente | `DROP POLICY` | `POLICY_NOT_FOUND` (esperado) |
| Sin residuos | `SHOW EFFECTIVE POLICIES` | ok |

Los errores de permisos (`PERMISSION_DENIED` sin `MANAGE` o sin `EXECUTE`) y el de grupo local ya se probaron por SQL en S3.

**Límites de `system.tags.governed_tags`:**
- Trae solo la clave de cada governed tag, no sus valores permitidos.
- Conserva los tags borrados (columna `deleted_at`), así que hay que filtrarlos.
- Se sincroniza con retraso: un tag recién creado tardó en aparecer, y en la primera consulta del día la tabla aún no estaba disponible.
- Es una tabla de sistema: el usuario necesita permiso de lectura sobre `system.tags`.

Para armar condiciones, la fuente fiable son las etiquetas ya asignadas a columnas y tablas (`information_schema`), que se leen sin retraso. Es una decisión de diseño para `abac-politicas-consulta`.

**Conclusión: SQL basta.** Con el token del usuario y el scope `sql` que la App ya tiene, se cubre todo lo que necesitan los dos changes ABAC.

## Sondas en Azure (grupo 6)

Ninguna sonda quedó limitada por Free Edition. Aun así, el humano autorizó el 2026-12-14 confirmar los datos en `andresAzureDev`: sondas AZ-1 a AZ-7, warehouse `2b158cb5e1e89d2d` («SQL Warehouse Corporativo»), App de spike propia (separada de la App real `securitymanager`, que no se tocó) y governed tag de prueba. Los gemelos `tests/integrales/test_spike_extension_*_andresazuredev.py` (marker `azure_approval`) ejecutan las mismas sondas con el perfil, el catálogo (`control_dev`), el warehouse y el service principal restringido de Azure. La evidencia está en los mismos JSON, bajo `workspaces.andresAzureDev`.

| Sonda | `andresFree` | `andresAzureDev` | ¿Cambia el veredicto? |
|---|---|---|---|
| AZ-1: datos, otorgar + verificar (mediana / p95) | 1,12 s / 1,80 s | 1,18 s / 1,51 s | No |
| AZ-1: datos, revocar + verificar | 1,09 s / 1,55 s | 1,13 s / 1,29 s | No |
| AZ-2: control (warehouse), otorgar + verificar | 0,76 s / 1,03 s | 0,90 s / 0,95 s | No |
| AZ-3: clasificación previa por objeto | 0,56 s | 0,56 s | No |
| AZ-4: corte de petición de la App | 504 a los 300 s | **504 a los 300 s** | No: mismo corte |
| AZ-5: matriz ABAC (5 tipos × 3 clases) | 15/15 ok | 15/15 ok (con catálogo desechable) | No |
| AZ-5: idempotencia | mismos errores | mismos errores | No |
| AZ-5: cuota de condiciones | máx. 15 `MATCH COLUMNS` | igual | No |
| AZ-5: sin `MANAGE` / sin `EXECUTE` | `PERMISSION_DENIED` | `PERMISSION_DENIED` (SP restringido de Azure) | No |
| AZ-6: ciclo solo SQL, local | 33 pasos ok | 33 pasos ok | No |
| AZ-7: ciclo solo SQL por OBO en la App | 33 pasos ok | 33 pasos ok | No |
| `system.tags.governed_tags` | disponible con retraso | **no existe** (`TABLE_OR_VIEW_NOT_FOUND`) | Refuerza usar `information_schema.column_tags` / `table_tags` |

### Hallazgo crítico (observado en Azure): una política válida puede impedir leer la tabla

En AZ-5, la sonda de conflictos falló al consultar la tabla. La causa fue una política con `MATCH COLUMNS ... AS c USING COLUMNS (c)`, creada antes en la misma prueba: **se creó sin error**, pero la condición coincidía con dos columnas etiquetadas. Desde entonces, **toda consulta sobre la tabla falla** con `INVALID_PARAMETER_VALUE.UC_ABAC_AMBIGUOUS_COLUMN_MATCH` («Using alias 'c' had 2 matches, exactly 1 match is allowed»).

- Es comportamiento del motor de ABAC, no de la edición. En `andresFree` no se vio solo porque allí ninguna consulta coincidió con esa política.
- Riesgo para `abac-politicas-gestion`: la App podría crear, con éxito aparente, una política que bloquee la lectura de una o muchas tablas (si se define a nivel de esquema o de catálogo).
- **Decisión del humano (2026-12-14):** antes de crear o modificar, la App cuenta las columnas que coinciden por tabla y no ejecuta si alguna tiene más de una; después de crear, verifica con una consulta mínima y, si la tabla no se puede leer, avisa y ofrece revertir. Anotada en `abac-politicas-gestion/proposal.md`.

### Veredictos revisados con la evidencia de Azure

S1, S3 y S4 se confirman sin cambios: los datos de Azure coinciden con los de `andresFree`. S2 no depende del workspace.

## Comprobación de limpieza

`andresFree`, 2026-12-14, tras la última sonda.

| Comprobación | Resultado |
|---|---|
| Catálogos `spike_ext_cat_*` | Ninguno |
| Esquemas `spike_ext_*` en `control` | Ninguno |
| Políticas ABAC sobre el catálogo `control` | Ninguna |
| Governed tag `spike_ext_clasificacion` | Eliminado (se creó dos veces para las sondas y se borró las dos) |
| ACL del SQL warehouse | Restaurada por la sonda de S1 (`ACLRestaurada`) |
| Privilegios del service principal restringido sobre `control` | Ninguno |
| App de spike `securitymanager-spike-api` | **Detenida** (sigue creada, con sus 7 scopes) |

Nota sobre el service principal restringido: en las primeras ejecuciones, la sonda de «falta de `MANAGE`» le otorgó y le retiró `USE CATALOG` sobre `control` sin comprobar antes si ya lo tenía. La sonda se corrigió: ahora anota el estado previo y solo retira lo que ella otorgó (en la ejecución corregida, el estado previo era «no lo tenía»). El estado final, sin ese privilegio, es el que esperan las demás pruebas integrales del proyecto, pero el estado anterior a la primera ejecución no quedó registrado.


`andresAzureDev`, 2026-12-14, tras la última sonda:

| Comprobación | Resultado |
|---|---|
| Catálogos `spike_ext_*` | Ninguno |
| Esquemas `spike_ext_*` en `control_dev` | Ninguno |
| Políticas ABAC en `control_dev` (con heredadas) | Ninguna |
| Governed tag `spike_ext_clasificacion` | Eliminado |
| Privilegios del service principal restringido sobre `control_dev` | Ninguno (no tenía `USE CATALOG` antes; la sonda lo registró y no lo dejó) |
| ACL del warehouse `2b158cb5e1e89d2d` | Restaurada (`ACLRestaurada`) |
| App de spike `securitymanager-spike-api` en Azure | **Detenida** (decisión del humano: detener, no borrar) |
| App real `securitymanager` | No se tocó (detenida desde el 2026-12-09) |

Fuera del workspace:

- SheetJS CE 0.20.3 instalada en `spikes/extension_capacidades/excel/node_modules/` (ignorada por git).
- Los secretos de los service principals restringidos están fuera del repositorio: `~/.secretos/sp_restringido_free` (vence el 2026-12-17) y `~/.secretos/sp_restringido_azure` (vence hoy, 2026-12-14). Se pueden borrar.

## Decisiones del humano sobre los veredictos (tarea 7.3, 2026-12-14)

| Tema | Decisión |
|---|---|
| Los cuatro veredictos | Visto bueno y aprobación |
| S1 | Tramos de 50 ítems fijos, conducidos por el navegador, con una sola confirmación; lotes de 50 o menos, de una vez. Barra de progreso en ventana emergente, configurable desde el archivo de propiedades |
| S4 | Se retira el SDK de los changes ABAC; solo SQL |
| Columnas ambiguas | Bloquear antes de ejecutar y verificar después, ofreciendo revertir |
| Governed tags | `system.tags.governed_tags` donde exista; `information_schema` como fallback |
| Valor de la etiqueta | Lista desplegable y edición libre en el mismo control |

Las cuatro propuestas posteriores (`importacion-otorgamientos`, `importacion-revocaciones`, `abac-politicas-consulta` y `abac-politicas-gestion`) citan su veredicto y recogen estas decisiones.
