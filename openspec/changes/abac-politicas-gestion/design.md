# Design

## Context

Motivación y alcance: ver `proposal.md`. Evidencia: `results/spikes-extension-capacidades/` (`s3_abac_sql.json`, `s4_abac_solo_sql.json`, `informe_veredictos.md`).

Este change se implementa el último. Reutiliza:

- de `abac-politicas-consulta`: `CanalPoliticas` (lectura), `control_accesos/politicas/` (modelos, lector de políticas, de etiquetas con valores y de funciones), el delimitado de nombres, las rutas de consulta y la pantalla del módulo;
- de `importacion-otorgamientos`: `VentanaProgreso` y `AlmacenLotes` (confirmaciones de un solo uso con resultado guardado);
- del código anterior: `SesionSqlRemota`, el selector de principals, el diálogo de confirmación y la bitácora.

Hechos probados por los spikes, en los dos workspaces y por OBO con el scope `sql`:

- Sintaxis: `CREATE [OR REPLACE] POLICY <n> ON {CATALOG|SCHEMA|TABLE} <obj> COMMENT '<c>' {ROW FILTER <fn> | COLUMN MASK <fn>} TO <principals> [EXCEPT <principals>] FOR TABLES [WHEN <cond>] [MATCH COLUMNS <cond> AS <alias> [, …]] [USING COLUMNS (<alias>, …)] [ON COLUMN <alias>]`, y `DROP POLICY <n> ON <tipo> <obj>`.
- `IF NOT EXISTS`, `IF EXISTS` y `ALTER POLICY` dan `PARSE_SYNTAX_ERROR`. `CREATE OR REPLACE` reemplaza en silencio.
- Errores: `POLICY_ALREADY_EXISTS`, `POLICY_NOT_FOUND`, `POLICY_PRINCIPAL_DOES_NOT_EXIST` (grupo local), `PERMISSION_DENIED` (el texto nombra `MANAGE` o `EXECUTE`), `INVALID_PARAMETER_VALUE` con más de 15 `MATCH COLUMNS`.
- **Hallazgo crítico:** una política con `MATCH COLUMNS … AS c USING COLUMNS (c)` se crea aunque la condición coincida con dos columnas de una tabla, y desde entonces toda consulta sobre esa tabla falla para los usuarios a los que aplica (`INVALID_PARAMETER_VALUE.UC_ABAC_AMBIGUOUS_COLUMN_MATCH`: «Using alias 'c' had 2 matches, exactly 1 match is allowed»).
- Un ciclo completo (crear, describir, reconstruir, modificar, eliminar) funciona solo con SQL.

## Goals / Non-Goals

**Goals:**

- Escribir políticas solo por SQL, con la credencial del usuario, sin scopes nuevos.
- Que la sentencia previsualizada sea, byte a byte, la que se ejecuta.
- Impedir desde la App el caso conocido que deja tablas sin lectura, y detectarlo después si aun así ocurre.
- Poder deshacer el último cambio.

**Non-Goals:**

- Crear o modificar funciones, o asignar governed tags.
- Evaluar por adelantado cuotas o privilegios (decide Databricks; la App traduce el error).
- Operaciones masivas sobre varias políticas a la vez.
- Historial de versiones de una política más allá de la bitácora.

## Decisions

### D1. Definición estructurada y un único generador de sentencias

`control_accesos/politicas/definicion.py`: `DefinicionPolitica` (nombre, tipo, objeto, función, principals, exceptuados, condición de objeto, condiciones de columnas con alias, asociación de parámetros, columna enmascarada, comentario). `control_accesos/politicas/generador_sql.py` produce la sentencia a partir de ella; es el único lugar que arma SQL de políticas.

- La previsualización guarda la sentencia generada; la confirmación ejecuta esa cadena guardada, no vuelve a generarla.
- `DetallePolitica` (de `abac-politicas-consulta`) se convierte a `DefinicionPolitica`; así modificar y revertir usan el mismo generador. La prueba de ida y vuelta (crear → describir → generar → comparar) fija esa equivalencia con los casos reales del spike.
- Los alias de las condiciones los asigna el generador (`c1`, `c2`…), no el usuario.
- Las condiciones se construyen con piezas cerradas: `has_tag('<clave>')` o `has_tag_value('<clave>', '<valor>')`, unidas por `AND`. El usuario no escribe expresiones libres.

Seguridad: nombres delimitados con acentos graves (función de `abac-politicas-consulta`); textos libres como literales con la comilla simple duplicada y sin caracteres de control; longitudes según `limites_entrada`.

*Alternativa:* permitir una expresión libre en `WHEN` y `MATCH COLUMNS`. Descartada en esta versión: impediría el recuento de columnas de D4 y abre la puerta a inyección de SQL.

### D2. Crear, modificar y eliminar

| Acción | Antes de ejecutar | Sentencia | Si Databricks responde… |
|---|---|---|---|
| Crear | `SHOW POLICIES` sobre el objeto: el nombre no debe existir | `CREATE POLICY` (nunca `OR REPLACE`) | `POLICY_ALREADY_EXISTS` → «ya existía», sin reemplazar |
| Modificar | `DESCRIBE POLICY`: debe existir y coincidir con la definición leída al previsualizar | `CREATE OR REPLACE POLICY` | — |
| Eliminar | — | `DROP POLICY` | `POLICY_NOT_FOUND` → «ya no existe» |

Usar `CREATE POLICY` sin `OR REPLACE` hace que la carrera entre comprobación y ejecución la resuelva Databricks a favor de la política existente. En modificar queda una ventana mínima entre el `DESCRIBE` y el reemplazo; se acepta y se anota como riesgo.

### D3. Previsualización y confirmación con `AlmacenLotes`

Un cambio de política es un lote de operación `politica` con un solo tramo. Se reutiliza de `AlmacenLotes` el llamante, la huella (de la sentencia), la vigencia, el uso único y la devolución del resultado guardado ante una confirmación repetida. La operación del lote impide usar una confirmación de otorgar o revocar para una política.

La entrada guarda además la definición anterior (en modificar) para poder revertir, y tras ejecutar queda disponible para la reversión durante la misma vigencia.

### D4. Bloqueo por columnas ambiguas (antes de ejecutar)

Solo cuentan las condiciones de columnas cuyo alias se pasa a la función (`USING COLUMNS`): son las que Databricks exige que coincidan con exactamente una columna.

1. **Tablas afectadas:** la propia tabla; o las tablas del esquema o del catálogo. Si la política tiene condición de objeto (`WHEN`), solo las tablas cuyas etiquetas la cumplen (`information_schema.table_tags`).
2. **Recuento:** una consulta por catálogo a `information_schema.column_tags`, agrupada por tabla, por cada condición; las claves y los valores van como parámetros de la sentencia.
3. **Resultado por condición y tabla:** 0 columnas → aviso «no tendrá efecto» (si es 0 en todas); 1 → correcto; más de 1 → **bloqueo**, con la tabla y las columnas.
4. Si el recuento falla, la previsualización se bloquea como «no pudo comprobarse».

El recuento se repite en la confirmación, justo antes de ejecutar; si ahora hay ambigüedad, no se ejecuta.

El alias de `ON COLUMN` de una máscara (la columna enmascarada) no entra en el bloqueo: el error observado se refiere al alias usado como argumento. La primera tarea del change comprueba en `andresFree` qué ocurre cuando ese alias coincide con dos columnas; si también deja la tabla sin lectura, el bloqueo se extiende a ese alias (queda como tarea y como decisión a registrar).

*Alternativa:* crear y confiar solo en la verificación posterior. Descartada por decisión del humano (2026-12-14): bloquear antes.

### D5. Verificación de lectura (después de ejecutar)

`SELECT * FROM <tabla> LIMIT 0` con la credencial del usuario, sobre las tablas afectadas, hasta `politicas_abac.maximo_tablas_verificacion` (20), priorizando las que tienen columnas con las etiquetas de la política. Resultados: `legible`, `ambigua` (`UC_ABAC_AMBIGUOUS_COLUMN_MATCH`), `no_verificada` (sin permiso de lectura, u otro fallo).

Límite conocido: el error solo aparece para los usuarios a los que aplica la política. Si quien la crea está exceptuado o fuera de los principals, su consulta no falla. Por eso el resultado dice «no verificada» cuando el llamante no está entre los principals a los que aplica, en lugar de «legible». La protección principal es D4; D5 es la segunda red.

La primera tarea comprueba además si `LIMIT 0` basta para provocar el error o hace falta `LIMIT 1`; el valor queda en configuración (`filas_consulta_verificacion`).

### D6. Reversión

Ofrecida cuando D5 da `ambigua`; el usuario la confirma. Crear → `DROP POLICY`. Modificar → `CREATE OR REPLACE` con la definición anterior guardada. Una sola vez, por el mismo llamante, dentro de la vigencia. Pasado ese tiempo, el usuario deshace con «Modificar» o «Eliminar». Eliminar no tiene reversión automática: la sentencia de la definición eliminada queda en la bitácora.

### D7. Avisos sin bloqueo

- **Conflicto:** `SHOW EFFECTIVE POLICIES` sobre la tabla (o, para esquema y catálogo, las políticas propias y heredadas del objeto): si ya hay otra del mismo tipo, aviso con su nombre y su procedencia.
- **Streaming tables y vistas materializadas:** aviso fijo cuando el objeto es de esos tipos, o cuando la política de esquema o catálogo alcanza alguna.
- **Condición sin coincidencias** (D4).

### D8. Traducción de errores

`control_accesos/politicas/errores.py` clasifica por código de error de Databricks y conserva el texto original:

| Código | Resultado | Explicación |
|---|---|---|
| `POLICY_ALREADY_EXISTS` | `ya_existia` | Ya hay una política con ese nombre en el objeto |
| `POLICY_NOT_FOUND` | `ya_no_existe` | La política ya no existe |
| `POLICY_PRINCIPAL_DOES_NOT_EXIST` | `principal_no_admitido` | Solo se admiten grupos de cuenta |
| `PERMISSION_DENIED` | `privilegios_insuficientes` | Se muestra el privilegio que nombra Databricks |
| `INVALID_PARAMETER_VALUE` (límite) | `cuota_superada` | Se superó la cuota de Databricks |
| `PARSE_SYNTAX_ERROR` | `fallido` | Error interno: se registra en la bitácora de errores |
| otro | `fallido` | Texto original |

### D9. API (`control_accesos/api/rutas_politicas.py`)

| Ruta (atributo en `api`) | Efecto |
|---|---|
| `ruta_politicas_previsualizacion` | Solo lectura. Devuelve sentencia, diferencias, bloqueos, avisos e `id_confirmacion` |
| `ruta_politicas_confirmacion` | Escritura protegida. Ejecuta y verifica; devuelve resultado, verificación y si se ofrece reversión |
| `ruta_politicas_reversion` | Escritura protegida. Revierte el cambio indicado |

La confirmación responde en una sola petición: una sentencia más, como mucho, 20 consultas mínimas, muy por debajo del corte de 300 s.

### D10. Bitácora

Columnas nuevas y anulables en `bitacora_eventos`: `nombre_politica` (STRING), `tipo_politica` (STRING), `sentencia` (STRING), `sentencia_anterior` (STRING) e `id_evento_relacionado` (STRING, para enlazar una reversión con su cambio). Operaciones nuevas: `crear_politica`, `modificar_politica`, `eliminar_politica`, `revertir_politica`, `lectura_impedida`. Las sentencias no contienen secretos: solo nombres, principals y etiquetas.

Requiere ejecutar la inicialización de persistencia en cada workspace antes de desplegar (acción humana).

### D11. Frontend (`frontend/src/politicas/`)

- `FormularioPolitica.tsx` (crear y modificar, con el modo como propiedad), `CondicionEtiqueta.tsx`, `AsociacionParametros.tsx`, `PrevisualizacionPolitica.tsx`, `ResultadoPolitica.tsx` y `DialogoEliminarPolitica.tsx`.
- **Control del valor de la etiqueta:** un cuadro combinado (campo de texto con lista de sugerencias) construido sobre `@radix-ui/react-popover`, que ya es dependencia; sigue el patrón accesible de cuadro combinado. Sin biblioteca nueva.
- Principals: el selector inteligente existente.
- Progreso: `VentanaProgreso` en modo indeterminado, con el texto del paso; sin la acción de detener.

### D12. Configuración

En `politicas_abac`: `maximo_tablas_verificacion` (20), `filas_consulta_verificacion` (0), `maximo_tablas_recuento` (2000, con aviso si el ámbito lo supera) y `longitud_maxima_comentario` (1000). En `api`: las tres rutas de D9. La vigencia reutiliza `minutos_vigencia_previsualizacion`.

### D13. Pruebas y resultados (TDD)

Rojo → verde → refactor en cada tarea. Resultados en `results/abac-politicas-gestion/`. Los casos TDD de la sección «Casos de prueba que se derivan del spike» de `proposal.md` se convierten, uno a uno, en pruebas unitarias del canal y del servicio y en la integral de Free. Las integrales crean y destruyen todo lo que usan; el governed tag de prueba se crea y se borra solo si no existía.

## Risks / Trade-offs

- **[El recuento previo no cubre algún caso que deja una tabla sin lectura]** (por ejemplo, etiquetas asignadas después de crear la política) → la verificación posterior, el registro `lectura_impedida` y la documentación: quien asigna etiquetas fuera de la App puede provocar el mismo efecto; la App no lo puede impedir.
- **[La verificación posterior no detecta el problema si al creador no le aplica la política]** → resultado «no verificada» explícito; el bloqueo previo es la protección principal.
- **[Carrera entre `DESCRIBE` y `CREATE OR REPLACE` al modificar]** → ventana de milisegundos; la definición anterior queda en la bitácora.
- **[Política de catálogo con miles de tablas]** → una sola consulta agregada por condición; `maximo_tablas_recuento` con aviso.
- **[Databricks cambia la sintaxis o los códigos de error]** → un único generador y una única tabla de errores; la integral de Free ejecuta el ciclo completo.
- **[Eliminar una política abre datos]** → confirmación con advertencia y foco en «No»; la sentencia eliminada queda en la bitácora.
- **[Grupos locales indistinguibles de los de cuenta en el selector]** → la App explica el error de Databricks; si el descubrimiento de principals permite distinguirlos, se filtran.

## Migration Plan

1. Requiere `abac-politicas-consulta` e `importacion-otorgamientos` archivados y desplegados.
2. Ejecutar la inicialización de persistencia (columnas nuevas de la bitácora).
3. Desplegar la App. Sin scopes nuevos.
4. Vuelta atrás: redesplegar la versión anterior. Las políticas creadas siguen existiendo en Unity Catalog y se gestionan por SQL.

## Supuestos registrados

- El nombre, el objeto y el tipo de una política no se cambian al modificar.
- Las condiciones se arman con etiquetas (clave, y valor opcional) unidas por `AND`; no hay expresiones libres.
- Las políticas heredadas se gestionan desde el objeto donde están definidas.
- La reversión es del último cambio, por su autor y dentro de la vigencia.
- Eliminar no ofrece reversión automática.
- El bloqueo por ambigüedad aplica a los alias que recibe la función; el de la columna enmascarada se decide con la comprobación de la tarea 1.2.
