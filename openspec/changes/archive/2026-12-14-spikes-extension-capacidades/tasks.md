# Tasks

> **Naturaleza del change.** Solo evidencia y veredictos. Ninguna tarea modifica `control_accesos/`, `frontend/`, `config/app_properties.json`, `requirements.txt` ni `frontend/package.json`. Las sondas viven en `spikes/extension_capacidades/` y en `tests/integrales/`.

> **Convenciones.** Las del proyecto: Python con constantes `NOMBRE_CONSTANTE`, variables `snake_case`, clases, funciones y métodos `PascalCase`; SQL en mayúsculas; todo en español; ningún valor embebido (los parámetros de las sondas salen de `spikes/extension_capacidades/configuracion_spike.json`); errores con `try/except`. Comandos `python`/`pytest` tras `source ~/.venv/bin/activate`.

> **Seguridad de las sondas.** Solo crean, modifican y eliminan objetos propios y los eliminan al terminar (`design.md` D8). Solo lectura sobre lo preexistente.

> **Regla de workspace (`design.md` D9).** Toda sonda se intenta primero en `andresFree`. Las que no puedan hacerse allí por limitaciones de Databricks Free Edition, o que muestren limitaciones mayores por esa edición, se hacen en `andresAzureDev`, **siempre pidiendo antes la autorización del humano**, nombrando las sondas y su limitación. Sin autorización quedan como «no evaluadas». La autorización vale para las sondas nombradas.

> **Instalaciones.** La IA no instala nada sin aprobación expresa. Las bibliotecas candidatas de S2 se instalan únicamente en la carpeta del spike.

> **Resultados.** Evidencia y JUnit XML en `results/spikes-extension-capacidades/`. Una sonda que no pudo ejecutarse queda como «no evaluada», nunca como superada. Sin secretos en la evidencia.

## Aprobaciones y decisiones del humano

Se registra aquí cada aprobación o decisión que cambie el alcance, el diseño o el plan. Las de la extensión v3 se tomaron en la exploración del 2026-12-13 y aplican a los cinco changes.

| Fecha | Decisión | Dónde se aplica |
|---|---|---|
| 2026-12-13 | En la petición original, «carpeta motivo» es una **columna** `motivo` del archivo de errores y «allá» es el comodín **`ALL`**. | `importacion-otorgamientos`, `importacion-revocaciones` |
| 2026-12-13 | Excel y CSV se procesan en el navegador y se envían al servidor como JSON; el servidor valida todo. La misma técnica para ambos formatos. | S2 (`design.md` D5), `importacion-otorgamientos` |
| 2026-12-13 | Se mantiene la regla de identidad: el plano de datos se procesa con los privilegios del usuario que usa la App; el plano de control, con el service principal de la App. Sin respaldo al service principal en el plano de datos ni en ABAC. | `design.md` D7, los cuatro changes posteriores |
| 2026-12-13 | Pantalla de importación: opción A. Misma pantalla; «Importar» abre la ventana emergente y la importación alimenta el previsualizador actual, con el estado «error de validación» y la descarga de errores. El modo manual no cambia. | `importacion-otorgamientos`, `importacion-revocaciones` |
| 2026-12-13 | Subir `limite_items_por_lote` de 200 a 500, midiendo antes el tiempo real en `andresFree`. Si 500 no caben en una petición, la confirmación se ejecuta por tramos con avance visible; se decide con la medición. | S1 (`design.md` D4), `importacion-otorgamientos` |
| 2026-12-13 | Comodín `ALL`: opción A. Se expande en la previsualización a los privilegios directos vigentes; se revoca exactamente lo previsualizado; el tope aplica a los ítems expandidos; `ALL` sin privilegios directos es error con motivo. | `importacion-revocaciones` |
| 2026-12-13 | ABAC: «asignar» es parte de crear la política (una política nace sobre un objeto y no se mueve). | `abac-politicas-gestion` |
| 2026-12-13 | ABAC: crear y editar son acciones separadas, porque `CREATE OR REPLACE` sobrescribe en silencio. | `abac-politicas-gestion`, S3 (sonda de idempotencia) |
| 2026-12-13 | ABAC: la App lee los governed tags para armar la política; asignar tags a objetos queda fuera del alcance. | `abac-politicas-consulta`, S3 |
| 2026-12-13 | ABAC en streaming tables y vistas materializadas: en producción el service principal que procesa ya está en `EXCEPT` por defecto; el enmascarado permanente queda como observación, sin guardrail. | `abac-politicas-gestion` |
| 2026-12-13 | ABAC, conflictos entre filtros o máscaras: en esta versión la App solo notifica e informa al usuario cuando los detecta; no bloquea. | `abac-politicas-gestion`, S3 (sonda de conflictos) |
| 2026-12-13 | ABAC, cuotas: la App no las valida por su cuenta; gestiona el error de Databricks y aclara al usuario que se superó la cuota. | `abac-politicas-gestion`, S3 (sonda de errores) |
| 2026-12-13 | ABAC: Databricks SQL como vía principal; el SDK, aprobado como respaldo. | S3, S4, `abac-politicas-consulta`, `abac-politicas-gestion` |
| 2026-12-13 | Autorizado un change previo de spikes, y pedido que los changes posteriores consideren pruebas tipo spike antes. | Este change |
| 2026-12-13 | Regla nueva: las pruebas tipo spike que no puedan hacerse en `andresFree` por limitaciones de Databricks Free Edition, o que muestren limitaciones mayores por esa edición, deben realizarse en `andresAzureDev`, siempre pidiendo antes la autorización del humano. Ejemplo dado: las políticas ABAC, si no están disponibles en Free Edition. | `proposal.md`, `design.md` D3 y D9, tarea 1.4 y grupo 6 |
| 2026-12-13 | Crear este change completo y, para los changes posteriores, solo `proposal.md` con la nota de que es editable según el resultado de este change. | Los cuatro changes posteriores |
| 2026-12-14 | Tarea 1.2: el humano regeneró el secreto del service principal restringido de `andresFree` (vigente 3 días; se elimina solo). Se guarda fuera del repositorio (`~/.secretos/sp_restringido_free`, permisos 600) y se carga en `CONTROL_ACCESOS_SP_CLIENT_SECRET` solo al ejecutar. Autenticación OAuth M2M verificada. | Tarea 1.2, sondas de falta de `MANAGE` (4.6) |
| 2026-12-14 | Tarea 1.4: autorizado crear con el SDK el governed tag de prueba `spike_ext_clasificacion` (valor `confidencial`) en `andresFree` y borrarlo al terminar las sondas. | Tarea 1.4, sondas con etiquetas de 4.2 y 4.6 |
| 2026-12-14 | Tarea 2.4: autorizado crear y desplegar la App de spike `securitymanager-spike-api` en `andresFree` con los 7 scopes de la App real. | Tareas 2.4, 2.5 y 5.2 |
| 2026-12-14 | Tarea 3.2: autorizada solo la instalación de SheetJS CE 0.20.3 (desde cdn.sheetjs.com) dentro de `spikes/extension_capacidades/excel/`. No se autorizó la segunda finalista (`read-excel-file` + `write-excel-file` + `papaparse`): S2 evalúa solo SheetJS. Si hace falta `pip`, primero se activa `~/.venv`. | Tareas 3.2, 3.4 y 3.5 |
| 2026-12-14 | Los tres `.xlsx` de prueba fueron abiertos y guardados por el humano con Excel para Mac, sin cambiar datos ni nombres. No se deben regenerar con el script, porque se perdería esa versión. | Tarea 3.3, S2 |
| 2026-12-14 | S3: aprobado que la consulta de políticas ABAC use el SDK (`get_policy`/`list_policies`) como vía **necesaria** para reconstruir una política completa, porque `SHOW POLICIES`, `DESCRIBE POLICY` e `information_schema.abac_policy_definitions` no devuelven la función. SQL sigue siendo la vía principal para crear y eliminar. | `abac-politicas-consulta`, `abac-politicas-gestion` |
| 2026-12-14 | S3: los hallazgos de idempotencia (`POLICY_ALREADY_EXISTS`, `POLICY_NOT_FOUND`, sin `IF [NOT] EXISTS` ni `ALTER POLICY`) y de errores (solo grupos de cuenta, `PERMISSION_DENIED` sin `MANAGE`/`EXECUTE`, filtros acumulados por herencia) deben tomarse en cuenta en el diseño y como casos de prueba TDD de los changes ABAC. | `abac-politicas-consulta`, `abac-politicas-gestion` |
| 2026-12-14 | ABAC: se prueba en `andresFree` (funciona en los cinco tipos de objeto). | S3, S4, grupo 6 |
| 2026-12-14 | S1: aprobados los tramos conducidos por el navegador, de 50 ítems, con una sola confirmación por lote. | `importacion-otorgamientos`, `importacion-revocaciones`, veredicto S1 |
| 2026-12-14 | Avance de la ejecución: en lugar de ir mostrando los privilegios aplicados, una **barra de progreso en una ventana emergente** con una etiqueta tipo «Aplicando», enlazada con los tramos y su avance. Aplica a otorgar accesos, revocar accesos, importación por Excel o CSV (otorgar y revocar) y gestión de políticas ABAC. Sigue el estilo de la App y es configurable (colores, forma, etc.) desde el archivo de propiedades JSON. Antes de diseñarla se analiza qué necesita. | `importacion-otorgamientos`, `importacion-revocaciones`, `abac-politicas-gestion`, flujos actuales de otorgar y revocar |
| 2026-12-14 | S4: autorizado agregar el scope `unity-catalog` a la App de spike `securitymanager-spike-api` en `andresFree`, redesplegarla y repetir las sondas OBO, como prueba de spike. Se debe analizar si ese scope compromete algo de la App e informar qué. | Tareas 5.2 y 5.3 |
| 2026-12-14 | **Corrección de la IA, pendiente de confirmación del humano.** La decisión «el SDK es vía necesaria para el detalle de una política» se aprobó sobre un hallazgo erróneo: la evidencia recortaba `DESCRIBE POLICY` a 5 de 12 filas. Con la salida completa, `DESCRIBE POLICY` devuelve la política entera, también con el token OBO en la App. Además, Databricks Apps rechazó el scope `unity-catalog` («not a valid scope»), así que el SDK de políticas no es alcanzable por OBO. Las propuestas ABAC se corrigieron a «solo SQL»; la App real no necesita scopes nuevos. | `abac-politicas-consulta`, `abac-politicas-gestion`, veredictos S3 y S4 |
| 2026-12-14 | S4: confirmado retirar el SDK de los changes ABAC y usar solo Databricks SQL, **con la condición de probar antes, solo con SQL, que de verdad es suficiente**. | `abac-politicas-consulta`, `abac-politicas-gestion`, veredicto S4 |
| 2026-12-14 | Tramos: **50 ítems fijos**. Si el lote tiene menos de 50, se ejecuta todo de una vez. | `importacion-otorgamientos`, `importacion-revocaciones`, ventana de progreso |
| 2026-12-14 | Azure: autorizado hacer pruebas en `andresAzureDev`; la IA debe decir qué necesita además de la autorización. | Grupo 6 |
| 2026-12-14 | El visto bueno del informe (7.3) se pide después de terminar las pruebas pendientes. | Tareas 7.3 y 7.4 |
| 2026-12-14 | Tarea 6.2: autorizadas en `andresAzureDev` las sondas **AZ-1** (tiempos del plano de datos, S1), **AZ-2** (tiempos del plano de control, con la ACL del warehouse restaurada), **AZ-3** (clasificación previa), **AZ-4** (corte de petición con la App de spike), **AZ-5** (S3 completo), **AZ-6** (ciclo solo SQL local) y **AZ-7** (ciclo solo SQL por OBO en la App de spike). | Grupo 6 |
| 2026-12-14 | Azure: autorizado crear la App de spike `securitymanager-spike-api` en `andresAzureDev` (separada de la App real `securitymanager`, que no se toca), crear y borrar el governed tag `spike_ext_clasificacion` en la cuenta de Azure y crear catálogos desechables `spike_ext_cat_*`. Al terminar, la IA **detiene** la App de spike (no la borra). | Grupo 6 |
| 2026-12-14 | Azure: warehouse autorizado, id `2b158cb5e1e89d2d` («SQL Warehouse Corporativo», serverless). | Grupo 6 |
| 2026-12-14 | Azure: el humano entregó el secreto del service principal restringido `2044d2f2-…` (vigente solo hoy; se elimina solo). Se guarda fuera del repositorio (`~/.secretos/sp_restringido_azure`, permisos 600) y se carga en `CONTROL_ACCESOS_SP_AZURE_CLIENT_SECRET` solo al ejecutar. Autenticación OAuth M2M verificada. | AZ-5 (falta de `MANAGE` y de `EXECUTE`) |
| 2026-12-14 | **Tarea 7.3: visto bueno y aprobación de los cuatro veredictos**: S1 `GO con tramos` (50 fijos), S2 `GO` con SheetJS CE 0.20.3, S3 `GO` (con el hallazgo de columnas ambiguas) y S4 `NO-GO` para el SDK dentro de la App, sin impacto (solo SQL). | `informe_veredictos.md`, los cuatro changes posteriores |
| 2026-12-14 | ABAC, columnas ambiguas: aprobada la recomendación. Antes de crear o modificar, la App cuenta las columnas que coinciden por tabla y **no ejecuta** si alguna tiene más de una; después de crear, verifica con una consulta mínima que la tabla se puede leer y, si no, avisa y ofrece revertir. | `abac-politicas-gestion` |
| 2026-12-14 | ABAC, governed tags: la tabla de sistema `system.tags.governed_tags` no existe en Azure; el humano pidió «anotarlo como fallback». Interpretación de la IA: fuente principal, `system.tags.governed_tags` donde exista; **fallback, `information_schema.column_tags` / `table_tags`** cuando no exista o no responda. | `abac-politicas-consulta` |
| 2026-12-14 | ABAC, valor de la etiqueta en una condición: un mismo control visual de la App con lista desplegable (valores ya asignados en columnas y tablas) **y** edición libre. | `abac-politicas-consulta`, `abac-politicas-gestion` |
| 2026-12-14 | Aprobadas las 15 revisiones de coherencia de los cuatro `proposal.md` posteriores (cuerpo principal alineado con los veredictos), la capability nueva `operation-progress-ui` y la interpretación del fallback de governed tags. La IA queda autorizada a corregir nuevas contradicciones según los resultados de este change; las que exijan decidir, las consulta con contexto y sugerencia. | Los cuatro changes posteriores |
| 2026-12-14 | Aclaración aprobada: el tramo no limita lo que se ve; la revisión muestra siempre el lote completo y la tabla aparece al terminar todos los tramos de la previsualización. Aprobado el botón «Detener después de este tramo», con reporte parcial. | `importacion-otorgamientos`, `importacion-revocaciones` |
| 2026-12-14 | S2 se probó en Node con la API del navegador, no en un navegador real: aprobado que la primera tarea de `importacion-otorgamientos` sea leer los 9 archivos de prueba desde la App real. | `importacion-otorgamientos` |
| 2026-12-14 | Las Apps de spike quedan detenidas en los dos workspaces; el humano las borrará cuando sea necesario. El `USE CATALOG` del service principal restringido en `andresFree` queda como está (sin el privilegio). | Cierre del change |
| 2026-12-14 | Orden de implementación aprobado: `importacion-otorgamientos` → `importacion-revocaciones` → `abac-politicas-consulta` → `abac-politicas-gestion`. Los cuatro changes usan TDD. Autorizado crear todos sus artefactos con `openspec-propose`. | Los cuatro changes posteriores |

## 1. Preparación

- [x] 1.1 Crear `spikes/extension_capacidades/` con `configuracion_spike.json` (tamaños de muestra, duraciones de la sonda de corte, margen de S1, nombres de los objetos de prueba) y `results/spikes-extension-capacidades/`. Verificar que una prueba unitaria carga la configuración y falla con un mensaje claro si falta un atributo.
- [x] 1.2 **(Acción humana)** Regenerar el secreto del service principal restringido de `andresFree` (venció el 2026-12-09) y entregarlo por variable de entorno. Verificar con una autenticación correcta de ese service principal, sin dejar el secreto en el repositorio ni en la evidencia; registrar la entrega en la tabla de aprobaciones.
- [x] 1.3 Comprobar, en solo lectura, si `andresFree` tiene ABAC habilitado y algún governed tag visible para el usuario. Verificar con el resultado anotado en `results/spikes-extension-capacidades/s3_abac_sql.json` (sección `disponibilidad_previa`).
- [x] 1.4 **(Acción humana, solo si 1.3 lo indica)** Si ABAC o los governed tags pueden habilitarse en `andresFree`, habilitarlos o crear un governed tag de prueba a nivel de cuenta, y verificar repitiendo 1.3. Si Free Edition no lo permite, anotar las sondas afectadas en la lista de sondas trasladables del grupo 6 y registrar la limitación en la evidencia.

## 2. S1: tiempo por ítem y corte de petición

- [x] 2.1 Escribir `tests/integrales/test_spike_extension_tiempos_andresfree.py` (marker `free`) con las fixtures desechables y la medición por fases (otorgar, verificar, revocar) sobre el canal SQL real y un tipo del plano de control (`design.md` D4). Verificar que se ejecuta, limpia sus objetos y escribe mediana, percentil 95 y proyección a 500 ítems en `s1_tiempos.json`.
- [x] 2.2 Medir la clasificación previa con la cantidad de objetos distintos de la configuración. Verificar con el tiempo por objeto y la proyección registrados en `s1_tiempos.json`.
- [x] 2.3 Añadir a la App de spike (`spikes/arquitectura`) un endpoint que retiene la respuesta el tiempo indicado. Verificar en local que responde tras la duración pedida.
- [x] 2.4 **(Acción humana)** Aprobar el redespliegue de la App de spike en `andresFree` y consentir los scopes si la plataforma lo pide. Verificar con la App en estado operativo y la aprobación registrada en la tabla.
- [x] 2.5 Llamar al endpoint desplegado con las duraciones crecientes de la configuración hasta encontrar el corte. Verificar con el corte medido (o «sin corte hasta N segundos») en `s1_tiempos.json`.
- [x] 2.6 Emitir el veredicto de S1 con los criterios de `design.md` D3, incluido el tamaño de tramo si aplica. Verificar que queda en `informe_veredictos.md` con los datos que lo sustentan.

## 3. S2: Excel y CSV en el navegador

- [x] 3.1 Comparar en escritorio, sin instalar nada, las bibliotecas candidatas (licencia, último lanzamiento, peso, lectura y escritura de `.xlsx`, avisos de seguridad conocidos) y proponer como máximo dos finalistas. Verificar con la tabla comparativa en `s2_excel.json` y en el informe.
- [x] 3.2 **(Acción humana)** Aprobar la instalación de las finalistas dentro de `spikes/extension_capacidades/excel/`. Verificar con la aprobación registrada en la tabla; sin ella no se instala nada.
- [x] 3.3 Preparar los archivos de prueba de `design.md` D5 (`.xlsx` con formato, fórmulas, varias hojas y filas vacías; `.csv` con y sin BOM, coma y punto y coma, CRLF y comillas; un archivo de 500 filas). Verificar que están en la carpeta del spike y no contienen datos reales.
- [x] 3.4 Probar con cada finalista la lectura de todos los archivos y la generación del archivo de errores con la columna `motivo` en el mismo formato. Verificar con el resultado por archivo y el tiempo de lectura de 500 filas en `s2_excel.json`.
- [x] 3.5 Emitir el veredicto de S2: biblioteca recomendada y reglas del formato estricto que se derivan (separadores, codificaciones, hoja leída). Verificar que queda en `informe_veredictos.md`.

## 4. S3: políticas ABAC por SQL

- [x] 4.1 Escribir `tests/integrales/test_spike_extension_abac_sql_andresfree.py` (marker `free`) con las fixtures desechables: esquema, tabla delta, streaming table, vista materializada y funciones de filtro y de máscara. Verificar que se crean y se eliminan aunque una sonda falle; lo que no pueda crearse queda como «no evaluado» con su causa.
- [x] 4.2 Sondas de disponibilidad, governed tags y alcance sobre los cinco tipos de objeto. Verificar con el resultado por tipo de objeto y por tipo de política en `s3_abac_sql.json`.
- [x] 4.3 Sondas de lectura: `SHOW POLICIES`, `SHOW EFFECTIVE POLICIES`, `DESCRIBE POLICY` e `information_schema.abac_policy_definitions`. Verificar con las columnas y un ejemplo de salida registrados, y con la conclusión de cuál permite reconstruir una política completa.
- [x] 4.4 Sondas de idempotencia: nombre duplicado, `CREATE OR REPLACE`, eliminar una política inexistente, `IF EXISTS` / `IF NOT EXISTS`. Verificar con el comportamiento y el error exacto de cada caso en `s3_abac_sql.json`.
- [x] 4.5 Sonda de funciones candidatas: listar las funciones con `EXECUTE` del usuario y distinguir las de filtro de las de máscara. Verificar con la consulta usada y su salida registradas.
- [x] 4.6 Sondas de errores y de conflictos: cuota superada, falta de `MANAGE` (con el service principal restringido), falta de `EXECUTE`, y dos filtros o máscaras sobre el mismo usuario y tabla. Verificar con el texto y el código de cada error, y con la información disponible para detectar el conflicto.
- [x] 4.7 Emitir el veredicto de S3. Verificar que queda en `informe_veredictos.md` con la matriz completa y las sondas no evaluadas señaladas.

## 5. S4: políticas ABAC por SDK

- [x] 5.1 Escribir `tests/integrales/test_spike_extension_abac_sdk_andresfree.py` (marker `free`): listar, crear, leer, actualizar y eliminar una política con el SDK y el perfil `andresFree`, sobre las fixtures de S3. Verificar con el resultado por operación en `s4_abac_sdk.json`.
- [x] 5.2 Añadir a la App de spike las sondas OBO: las operaciones del SDK y una sentencia `CREATE POLICY` por SQL con el token reenviado. Verificar tras el redespliegue (misma aprobación de 2.4) con el resultado por operación y el scope que falta si alguna se rechaza.
- [x] 5.3 Emitir el veredicto de S4. Verificar que queda en `informe_veredictos.md`.

## 6. Sondas en `andresAzureDev` por limitaciones de Free Edition

Este grupo aplica la regla de workspace (`design.md` D9). Si ninguna sonda quedó limitada por Free Edition, las tareas 6.2 a 6.4 se cierran anotando «no aplica» en el informe.

- [x] 6.1 Reunir las sondas de los grupos 1 a 5 que no pudieron hacerse en `andresFree` o quedaron limitadas por Free Edition, cada una con el error o el límite observado. Verificar con la lista en `informe_veredictos.md` (sección «Sondas trasladables a Azure»), separando las limitaciones de la edición de los fallos que deben corregirse en `andresFree`.
- [x] 6.2 **(Acción humana)** Pedir al humano la autorización para ejecutar en `andresAzureDev` las sondas de 6.1, nombrándolas una a una, y la apertura de la ventana de despliegue de la App de spike en Azure si alguna la necesita. Verificar con la autorización registrada en la tabla de aprobaciones (fecha y sondas cubiertas); sin ella no se ejecuta nada en Azure y las sondas quedan «no evaluadas».
- [x] 6.3 Escribir los gemelos `tests/integrales/test_spike_extension_<tema>_andresazuredev.py` (marker `azure_approval`) solo con las sondas autorizadas, con fixtures desechables bajo el catálogo que la configuración asigna a ese workspace. Verificar que sin el marker no se recogen y que limpian sus objetos aunque una sonda falle.
- [x] 6.4 Ejecutar las sondas autorizadas en `andresAzureDev` y guardar la evidencia indicando el workspace. Verificar con los resultados en los JSON de cada spike y con la comprobación de que no quedó ningún objeto de prueba en `andresAzureDev`.
- [x] 6.5 Revisar los veredictos de los spikes afectados con la evidencia de Azure. Verificar que cada veredicto de `informe_veredictos.md` indica en qué workspace se obtuvo cada dato.

## 7. Cierre

- [x] 7.1 Completar `results/spikes-extension-capacidades/informe_veredictos.md`: un veredicto por spike, la evidencia que lo sustenta, el workspace de cada dato, las sondas no evaluadas y la decisión de diseño que fija en cada change posterior. Verificar que los cuatro spikes tienen veredicto y que el informe no contiene secretos.
- [x] 7.2 Comprobar que no quedó ningún objeto de prueba en `andresFree` ni en `andresAzureDev` (si se usó) y detener la App de spike. Verificar con las consultas de comprobación registradas en el informe.
- [x] 7.3 **(Acción humana)** Revisar el informe y decidir sobre cada veredicto que no sea `GO`. Verificar con la decisión registrada en la tabla de aprobaciones.
- [x] 7.4 Actualizar los `proposal.md` de `importacion-otorgamientos`, `importacion-revocaciones`, `abac-politicas-consulta` y `abac-politicas-gestion` con los resultados y las decisiones de 7.3. Verificar que cada uno cita el veredicto que lo afecta y que `openspec validate spikes-extension-capacidades` pasa.

## Workflow follow-up

- Archivar este change cuando el humano haya revisado el informe.
- Completar después los artefactos restantes de los cuatro changes posteriores, en el orden que el humano elija.
