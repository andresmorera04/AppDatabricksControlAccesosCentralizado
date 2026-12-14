# Tasks

> **Convenciones.** Las del proyecto: Python con constantes `NOMBRE_CONSTANTE`, variables `snake_case`, clases, funciones y métodos `PascalCase`; SQL en mayúsculas; TypeScript con la convención híbrida verificada por ESLint; todo en español; ningún valor embebido; errores con `try/except` y bitácora. Comandos `python`/`pytest` tras `source ~/.venv/bin/activate`.

> **TDD obligatorio.** Cada tarea de implementación sigue rojo → verde → refactor. La verificación indicada es la prueba en verde.

> **Prerrequisitos.** `importacion-otorgamientos` (por `VentanaProgreso` y `AlmacenLotes`) y `abac-politicas-consulta` (canal, modelos, lectores y pantalla) archivados. La tarea 1.1 lo comprueba.

> **Seguridad de las pruebas.** Las integrales crean su propio esquema, tablas, funciones, etiquetas y políticas, y los destruyen al terminar. Nunca crean, modifican ni eliminan políticas sobre objetos preexistentes. El secreto del service principal restringido llega por variable de entorno.

> **Resultados.** JUnit XML por capa en `results/abac-politicas-gestion/`.

> **Instalaciones y scopes.** Ninguna biblioteca nueva y ningún scope OBO nuevo.

> **Azure (`azure_approval`).** Solo con autorización expresa del humano, después de los gates de `andresFree` (grupo 10). El hallazgo de columnas ambiguas se observó allí, así que este change recomienda ejecutarlo.

## Aprobaciones y decisiones del humano

Las del 2026-12-13 y del 2026-12-14 están en `proposal.md`.

| Fecha | Decisión | Dónde se aplica |
|---|---|---|
| 2026-12-14 | Creación de todos los artefactos de este change con `openspec-propose`, con TDD. | Este archivo |

## 1. Preparación y comprobaciones previas en `andresFree`

- [ ] 1.1 Comprobar que `importacion-otorgamientos` y `abac-politicas-consulta` están archivados y que sus piezas reutilizables existen con el contrato de sus `design.md`; revisar estos artefactos contra ese código y registrar cualquier ajuste en la tabla de aprobaciones. Verificar con `openspec list` y con la nota de revisión añadida a esta tarea.
- [ ] 1.2 Crear `tests/integrales/test_abac_gestion_sondas_andresfree.py` (marker `free`, objetos propios y desechables) con tres comprobaciones que el spike dejó abiertas: (a) reproducir en `andresFree` el bloqueo de lectura con dos columnas que cumplen una condición usada en `USING COLUMNS`; (b) qué ocurre cuando el alias de `ON COLUMN` de una máscara coincide con dos columnas; (c) si `SELECT … LIMIT 0` basta para provocar `UC_ABAC_AMBIGUOUS_COLUMN_MATCH` o hace falta `LIMIT 1`. Verificar con la evidencia en `results/abac-politicas-gestion/sondas_previas.json` y sin estado residual.
- [ ] 1.3 **(Decisión humana, solo si 1.2 (b) deja la tabla sin lectura)** Decidir si el bloqueo se extiende al alias de la columna enmascarada. Verificar con la decisión registrada en la tabla de aprobaciones y, si cambia el comportamiento, con la spec `abac-policy-management` y `design.md` D4 actualizados antes de seguir.
- [ ] 1.4 Añadir a `config/app_properties.json` los atributos de `politicas_abac` (`maximo_tablas_verificacion`, `filas_consulta_verificacion` según 1.2 (c), `maximo_tablas_recuento`, `longitud_maxima_comentario`) y las tres rutas nuevas, con su validación escrita primero en rojo. Verificar con las unitarias de configuración en verde.

## 2. Definición y generador de sentencias (`channel-adapters`)

- [ ] 2.1 Escribir en rojo las unitarias de `DefinicionPolitica`: datos obligatorios, función no booleana en un filtro, parámetro sin asociar, más columnas que parámetros, función sin parámetros, máscara sin columna enmascarada, mismo principal incluido y exceptuado, tipo de objeto no admitido. Implementar `control_accesos/politicas/definicion.py`. Verificar con las pruebas en verde.
- [ ] 2.2 Escribir en rojo las unitarias del generador con las sentencias reales de `results/spikes-extension-capacidades/s4_abac_solo_sql.json` como resultado esperado: filtro con `EXCEPT`, `WHEN`, `MATCH COLUMNS` y `USING COLUMNS`; máscara con `ON COLUMN`; política sobre esquema y sobre catálogo; `CREATE`, `CREATE OR REPLACE` y `DROP`. Verificar con las pruebas en rojo.
- [ ] 2.3 Implementar `control_accesos/politicas/generador_sql.py`. Verificar con 2.2 en verde y con una prueba que recorre el código y falla si alguna sentencia de políticas se arma fuera del generador o contiene `IF NOT EXISTS`, `IF EXISTS` o `ALTER POLICY`.
- [ ] 2.4 Escribir en rojo y luego implementar el escapado: comentario con comilla simple, valor de etiqueta con comilla de cierre y texto adicional, nombre con acento grave, carácter de control rechazado, longitudes máximas. Verificar con las unitarias en verde.
- [ ] 2.5 Escribir en rojo y luego implementar la conversión `DetallePolitica` → `DefinicionPolitica` y la prueba de ida y vuelta (definición → sentencia → filas de `DESCRIBE` del spike → definición igual). Verificar con las unitarias en verde.

## 3. Escritura en el canal y errores (`channel-adapters`)

- [ ] 3.1 Escribir en rojo las unitarias del canal real con una sesión SQL falsa: crear, reemplazar, eliminar, comprobación de lectura (legible, ambigua, sin permiso, otro fallo) y la clasificación de `POLICY_ALREADY_EXISTS`, `POLICY_NOT_FOUND`, `POLICY_PRINCIPAL_DOES_NOT_EXIST`, `PERMISSION_DENIED` por `MANAGE` y por `EXECUTE`, límite de 15 `MATCH COLUMNS`, `PARSE_SYNTAX_ERROR` y fallo del workspace, con el texto original conservado y sin propagar excepciones. Verificar con las pruebas en rojo.
- [ ] 3.2 Ampliar `CanalPoliticas` y `canal_sql_politicas.py` con la escritura y la comprobación de lectura, e implementar `control_accesos/politicas/errores.py`. Verificar con 3.1 en verde.
- [ ] 3.3 Ampliar el canal simulado con la escritura y sus fallos configurables. Verificar con la prueba de contrato común en verde.

## 4. Servicio de gestión (`abac-policy-management`)

- [ ] 4.1 Escribir en rojo y luego implementar el recuento de columnas por condición y tabla (`design.md` D4): tabla única, esquema, catálogo, tablas limitadas por la condición de objeto, 0, 1 y 2 coincidencias, varias condiciones, recuento fallido, valores como parámetros de la sentencia. Verificar con las unitarias en verde.
- [ ] 4.2 Escribir en rojo y luego implementar la previsualización de crear: nombre ya usado (bloqueo, con oferta de modificar), columnas ambiguas (bloqueo con tabla y columnas), condición sin coincidencias (aviso), conflicto con otro filtro o máscara propio o heredado (aviso), recordatorio en streaming tables y vistas materializadas, sentencia devuelta y ausencia de efectos. Verificar con las unitarias en verde.
- [ ] 4.3 Escribir en rojo y luego implementar la previsualización de modificar y de eliminar: diferencias por parte, sin cambios (no confirmable), nombre, objeto y tipo inmutables, definición vigente no legible. Verificar con las unitarias en verde.
- [ ] 4.4 Escribir en rojo y luego implementar la confirmación sobre `AlmacenLotes` con la operación `politica`: uso único, resultado guardado ante repetición, otro llamante, caducada, definición distinta, confirmación de otorgar o revocar rechazada, recuento repetido antes de ejecutar, crear que nunca reemplaza, modificar con la política cambiada o eliminada en el intervalo, eliminar una política que ya no existe. Verificar con las unitarias en verde.
- [ ] 4.5 Escribir en rojo y luego implementar la verificación de lectura (`design.md` D5): legible, ambigua, no verificada cuando al llamante no le aplica la política o no puede leer, máximo de tablas con prioridad para las etiquetadas y recuento de las no verificadas. Verificar con las unitarias en verde.
- [ ] 4.6 Escribir en rojo y luego implementar la reversión: de una creación, de una modificación con la definición anterior, una sola vez, solo su autor, fuera de plazo, reversión fallida con su mensaje. Verificar con las unitarias en verde.
- [ ] 4.7 Prueba de identidad: ninguna operación de gestión usa la credencial de la App. Verificar con la unitaria que falla si el servicio recibe o construye el contexto del service principal.

## 5. Bitácora (`audit-logging`)

- [ ] 5.1 Escribir en rojo y luego añadir a `bitacora_eventos` las columnas `nombre_politica`, `tipo_politica`, `sentencia`, `sentencia_anterior` e `id_evento_relacionado`, y las operaciones nuevas. Verificar con las unitarias de DDL idempotente y con los eventos anteriores leídos con esos campos sin valor.
- [ ] 5.2 Escribir en rojo y luego registrar cada cambio completado y no completado, la reversión enlazada con su cambio, la lectura impedida y los errores en `bitacora_errores`; una previsualización bloqueada no registra evento. Verificar con las unitarias en verde y con una prueba que comprueba que ninguna sentencia registrada contiene el token del llamante.

## 6. API (`app-web-api`)

- [ ] 6.1 Escribir en rojo las pruebas funcionales de previsualizar, confirmar y revertir con el canal simulado, incluidos todos los rechazos de la spec (sin la marca de la interfaz, sin identidad, confirmación repetida, reversión fuera de plazo). Verificar con las pruebas en rojo.
- [ ] 6.2 Implementar las tres rutas en `control_accesos/api/rutas_politicas.py` con sus esquemas de entrada y la protección de escritura. Verificar con 6.1 en verde.

## 7. Pantalla (`abac-policy-ui`, `operation-progress-ui`)

- [ ] 7.1 Escribir en rojo y luego implementar `CondicionEtiqueta.tsx` con el control de valor (lista desplegable con el número de columnas y edición libre en el mismo control): valor elegido, valor escrito, etiqueta sin valores, valor vacío, teclado y lector de pantalla. Verificar con las pruebas de Vitest en verde.
- [ ] 7.2 Escribir en rojo las pruebas de Vitest del formulario de creación: funciones según el tipo, cambio de tipo que descarta la función, asociación de parámetros, principals de tipos mixtos, mismo principal incluido y exceptuado, dato obligatorio ausente, error junto a su campo y aviso al salir con cambios. Implementar `FormularioPolitica.tsx` y `AsociacionParametros.tsx`. Verificar con las pruebas en verde.
- [ ] 7.3 Escribir en rojo y luego implementar el modo modificar del formulario: apertura con la definición vigente, nombre, objeto y tipo bloqueados, definición no disponible. Verificar con las pruebas de Vitest en verde.
- [ ] 7.4 Escribir en rojo y luego implementar `PrevisualizacionPolitica.tsx`: sentencia, diferencias, bloqueo que deshabilita la confirmación, avisos que la permiten, invalidación al cambiar el formulario. Verificar con las pruebas de Vitest en verde.
- [ ] 7.5 Escribir en rojo y luego implementar `DialogoEliminarPolitica.tsx` (advertencia, foco en «No») y las acciones del módulo: «Crear política», «Modificar» y «Eliminar» en las propias, e «ir al objeto» en las heredadas. Retirar la restricción de solo lectura de la pantalla. Verificar con las pruebas de Vitest en verde.
- [ ] 7.6 Escribir en rojo y luego integrar `VentanaProgreso` en modo indeterminado con los pasos «Aplicando el cambio» y «Verificando la lectura», sin la acción de detener, e implementar `ResultadoPolitica.tsx` con los resultados en español, «no verificada», la tabla sin lectura destacada y «Revertir». Verificar con las pruebas de Vitest en verde.
- [ ] 7.7 Prueba de Playwright con el servidor simulado: crear una política, ver el bloqueo por columnas ambiguas, corregir la condición, confirmar, modificarla viendo las diferencias, eliminarla; y un caso de tabla sin lectura con reversión. Verificar con `npm run pruebas:navegador` en verde.

## 8. Aceptación y documentación

- [ ] 8.1 Escribir las pruebas de aceptación 1:1 de `abac-policy-management` y ampliar las de `abac-policy-ui`, `operation-progress-ui`, `channel-adapters`, `audit-logging` y `app-web-api`. Verificar con `python -m pytest tests/aceptacion -q --junitxml=results/abac-politicas-gestion/aceptacion.xml` en verde.
- [ ] 8.2 Documentar en `README.md` la gestión de políticas: qué privilegios exige Unity Catalog, solo grupos de cuenta, el bloqueo por columnas ambiguas y por qué existe, la verificación de lectura y sus límites, la reversión y el riesgo de asignar etiquetas fuera de la App. Verificar con la revisión del texto contra los escenarios de las specs, anotada en la tarea.

## 9. Gates de Free

- [ ] 9.1 Crear `tests/integrales/test_abac_gestion_andresfree.py` (marker `free`) con fixtures autocontenidas y la App compuesta con canales reales: ciclo crear → consultar → modificar → eliminar de un filtro y de una máscara sobre tabla delta, streaming table, vista materializada, esquema y catálogo desechable; nombre repetido; eliminación repetida; grupo local; falta de `MANAGE` y de `EXECUTE` con el service principal restringido; más de 15 condiciones; filtro sumado a uno heredado con su aviso; columnas ambiguas bloqueadas con la tabla aún legible; eventos leídos de la bitácora real. Verificar con `python -m pytest -m free tests/integrales/test_abac_gestion_andresfree.py --junitxml=results/abac-politicas-gestion/integrales-free.xml` en verde y sin estado residual.
- [ ] 9.2 Añadir los módulos integrales de este change a `MODULOS_FREE_DEL_CHANGE` de `tests/unitarias/test_paridad_integrales_azure.py`. Verificar con la prueba de paridad en rojo solo por los gemelos de Azure ausentes.
- [ ] 9.3 **(Acción humana)** Ejecutar la inicialización de persistencia en `andresFree` (columnas nuevas de la bitácora) y desplegar la App. Verificar con `DESCRIBE` de `bitacora_eventos` y la App en ejecución.
- [ ] 9.4 **(Acción humana)** Prueba de uso real en `andresFree` sobre objetos de prueba: crear un filtro y una máscara eligiendo el valor de la etiqueta de la lista y escribiéndolo a mano, ver un bloqueo por columnas ambiguas, modificar, eliminar, provocar un error de privilegios y revisar la bitácora. Verificar con el resultado en `results/abac-politicas-gestion/prueba_uso_real.md` y cada hallazgo convertido en tarea de este change.
- [ ] 9.5 **(Acción humana)** Revisión del camino de escritura de políticas (generador de sentencias, escapado, identidad de ejecución, bloqueo y reversión). Verificar con la aprobación registrada en `results/abac-politicas-gestion/revision_seguridad.md`.
- [ ] 9.6 Ejecutar la regresión completa. Verificar con `python -m pytest -q -m "not azure_approval" --junitxml=results/abac-politicas-gestion/unitarias.xml`, `npm run pruebas`, `npm run pruebas:navegador` y `npm run lint` en verde.

## 10. Azure (`azure_approval`)

- [ ] 10.1 **(Acción humana)** Autorizar las pruebas en `andresAzureDev`, ejecutar la inicialización de persistencia en `control_dev`, desplegar la App y entregar por variable de entorno el secreto del service principal de aislamiento. Verificar con la autorización registrada en la tabla de aprobaciones.
- [ ] 10.2 Crear y ejecutar los gemelos `tests/integrales/test_abac_gestion_sondas_andresazuredev.py` y `test_abac_gestion_andresazuredev.py` (marker `azure_approval`). Verificar con `integrales-azure.xml` en verde, la prueba de paridad en verde y sin estado residual.
- [ ] 10.3 **(Acción humana)** Prueba de uso real en Azure con los pasos de 9.4 y detener la App al terminar. Verificar con `results/abac-politicas-gestion/prueba_uso_real_azure.md` y `databricks apps get` mostrando la App detenida.

## Workflow follow-up

- Validar con `openspec validate abac-politicas-gestion --strict` antes de archivar.
- Es el último de los cuatro changes de la extensión de capacidades v3.
