# Design

## Context

Ver `proposal.md` (Why). Estado actual que condiciona las sondas:

- **Ejecución por ítem.** El pipeline otorga y revoca ítem a ítem, en serie, dentro de una sola petición HTTP. En el plano de datos cada ítem ejecuta una sentencia por la Statement Execution API con la credencial del usuario y luego verifica con `SHOW GRANTS`. El tope vigente es `limite_items_por_lote` = 200; el humano aprobó subirlo a 500 condicionado a esta medición.
- **Sin lectura de archivos.** Ni el frontend ni el runtime de Python tienen biblioteca para `.xlsx`, y el API no recibe archivos. El humano aprobó procesar Excel y CSV en el navegador y enviar las filas como JSON.
- **ABAC.** La documentación (consultada el 2026-12-13) describe `CREATE [OR REPLACE] POLICY`, `DROP POLICY`, `SHOW [EFFECTIVE] POLICIES`, `DESCRIBE POLICY` y la vista `information_schema.abac_policy_definitions`; no existe `ALTER POLICY`. Exige `MANAGE` o propiedad sobre el objeto, `EXECUTE` sobre la función, y governed tags para las condiciones. No se ha comprobado nada de esto en `andresFree`.
- **SDK.** `databricks-sdk` 0.170.0 (el fijado) ya incluye las operaciones de políticas (`create_policy`, `update_policy`, `delete_policy`, `get_policy`, `list_policies`). Falta saber si aceptan la credencial OBO con los scopes actuales de la App (`sql`, `apps`, `catalog.catalogs`, `catalog.schemas`, `catalog.tables`, `catalog.connections`, `workspace.workspace`).
- **Precedente.** Los spikes anteriores viven en `spikes/`, sus sondas son pruebas integrales con marker `free` y su evidencia queda en `results/<change>/`.

## Goals / Non-Goals

**Goals:**

- Un veredicto por incógnita, respaldado por evidencia reproducible guardada en el repositorio.
- Que cada veredicto diga qué decisión de diseño fija en los changes posteriores.
- Dejar los `proposal.md` posteriores ajustados al resultado.

**Non-Goals:**

- Código reutilizable por la App: las sondas son desechables.
- Optimizar el pipeline. Si S1 muestra que 500 ítems no caben en una petición, el spike lo documenta; la solución se diseña en `importacion-otorgamientos`.
- Repetir en `andresAzureDev` lo que `andresFree` ya respondió. Azure se usa solo para lo que Free Edition no permite o limita (D9).

## Decisions

### D1. Change sin specs (`skip_specs: true`)

El change no altera ningún comportamiento especificado. Sus entregables son scripts desechables y un informe. Inventar una capability para el spike dejaría en `openspec/specs/` un requisito que no describe la App.

*Alternativa descartada:* una capability `spike-evidence`. No es comportamiento del sistema.

### D2. Ubicación, configuración y evidencia

- Sondas en `spikes/extension_capacidades/`, con su propio `configuracion_spike.json` (tamaños de muestra, duraciones de la sonda de corte, nombres de los objetos de prueba, bibliotecas candidatas). Ningún valor embebido en el código.
- Pruebas integrales de spike en `tests/integrales/test_spike_extension_<tema>_andresfree.py`, marker `free`. Las sondas que pasen a Azure por D9 van en el gemelo `test_spike_extension_<tema>_andresazuredev.py`, marker `azure_approval`.
- Cada dato de la evidencia indica el workspace donde se midió.
- Evidencia en `results/spikes-extension-capacidades/`: un JSON por spike (`s1_tiempos.json`, `s2_excel.json`, `s3_abac_sql.json`, `s4_abac_sdk.json`), los JUnit XML y `informe_veredictos.md`.
- Una sonda que no pudo ejecutarse (falta un secreto, una habilitación o un despliegue) se registra como **no evaluada**, nunca como superada.
- Sin secretos ni tokens en la evidencia ni en el repositorio.

### D3. Veredictos y criterios

Cada spike cierra con uno de tres veredictos y con la decisión que fija:

| Spike | `GO` | `GO con condiciones` | `NO-GO` |
|---|---|---|---|
| S1 | 500 ítems proyectados caben en una petición con margen | No caben: confirmación por tramos con avance, con el tamaño de tramo medido | Ni por tramos es viable: se mantiene 200 y se eleva al humano |
| S2 | Una biblioteca cumple todos los criterios | Cumple con una limitación documentada (por ejemplo, solo `.xlsx`, no `.xls`) | Ninguna cumple: se eleva al humano la alternativa de solo CSV |
| S3 | Todo el ciclo funciona por SQL con la credencial del usuario sobre los cinco tipos de objeto | Funciona con excepciones documentadas (un tipo de objeto, una cláusula) | ABAC no funciona tampoco en `andresAzureDev`, o el humano no autoriza probarlo allí: se eleva al humano |
| S4 | El SDK opera con la credencial del usuario, también en la App desplegada | Opera solo en local, o exige un scope o versión distintos | No opera con la credencial del usuario: ABAC queda solo por SQL |

El margen de S1 es un valor de `configuracion_spike.json` (proporción del corte medido que puede ocupar un lote).

Una limitación de Free Edition no produce por sí sola un `NO-GO`: primero se aplica D9. El veredicto indica en qué workspace se obtuvo.

### D4. S1: medir con las piezas reales

- **Tiempo por ítem.** Se mide con el canal SQL real y la sesión remota real (Statement Execution API, perfil `andresFree`), sobre objetos desechables, separando otorgar, verificar y revocar. Se mide también un tipo del plano de control. La muestra (cantidad de ítems y de objetos distintos) sale de la configuración. Se reportan mediana, percentil 95 y la proyección a 500 ítems.
- **Clasificación previa.** Se mide aparte, porque lee los privilegios de cada objeto distinto y un archivo importado puede traer muchos objetos.
- **Corte de petición.** Se añade a la App de spike un endpoint que retiene la respuesta el tiempo indicado, y se llama con duraciones crecientes hasta encontrar el corte. Es la única forma de conocer el límite real de la plataforma; no se asume un valor.

*Alternativa descartada:* estimar con tiempos de las pruebas integrales existentes. No separan las fases ni miden el corte.

### D5. S2: comparación en escritorio y prueba real

1. **Comparación previa, sin instalar nada:** candidatas con licencia, último lanzamiento, peso, y si leen y escriben `.xlsx`. De ahí salen como máximo dos finalistas.
2. **Instalación, solo con aprobación del humano**, dentro de `spikes/extension_capacidades/excel/` con su propio `package.json`.
3. **Prueba con archivos reales** del formato `principal,tipo_objeto,objeto,privilegio`:
   - `.xlsx` guardado desde Excel, con celdas con formato, fórmulas, varias hojas y filas vacías;
   - `.csv` con UTF-8 con y sin BOM, separador coma y punto y coma (el que escribe Excel en configuración regional en español), saltos CRLF y valores entre comillas;
   - un archivo de 500 filas, para medir el tiempo de lectura;
   - generación del archivo de errores con la columna `motivo` en el mismo formato del archivo importado.

El resultado fija también reglas del formato estricto: qué separadores y codificaciones se aceptan y qué hoja se lee.

### D6. S3: matriz de sondas ABAC por SQL

Todas con la credencial del usuario, por el SQL warehouse, sobre un esquema desechable con una tabla delta, una streaming table y una vista materializada, y con funciones de filtro y de máscara creadas por la propia sonda (la App no las gestionará; aquí son solo fixtures).

| Sonda | Qué responde |
|---|---|
| Disponibilidad | Si `CREATE POLICY` se acepta en el workspace y en el warehouse |
| Governed tags | Si existen, cómo se listan con la credencial del usuario y si la condición `has_tag` / `has_tag_value` los reconoce |
| Alcance | Crear una política de filtro y una de máscara sobre catálogo, esquema, tabla delta, streaming table y vista materializada |
| Lectura | Columnas y formato de `SHOW POLICIES`, `SHOW EFFECTIVE POLICIES`, `DESCRIBE POLICY` y `information_schema.abac_policy_definitions`; cuál sirve para reconstruir una política completa |
| Idempotencia | Error al crear un nombre que ya existe, efecto de `CREATE OR REPLACE`, eliminar una política inexistente y si hay `IF EXISTS` / `IF NOT EXISTS` |
| Funciones candidatas | Cómo listar las funciones sobre las que el usuario tiene `EXECUTE` y distinguir las válidas para filtro (devuelven BOOLEAN) de las de máscara |
| Errores | Texto y código al superar una cuota (principals por política, condiciones de columna), al faltar `MANAGE` y al faltar `EXECUTE` |
| Conflictos | Qué información permite detectar dos filtros o dos máscaras que aplican al mismo usuario y tabla, para que la App avise |

La sonda de `MANAGE` faltante usa el service principal restringido como segundo llamante.

### D7. S4: SDK con la credencial del usuario

- En local, con el perfil `andresFree`: listar, crear, leer, actualizar y eliminar una política con el SDK.
- En la App de spike desplegada, con el token OBO reenviado: las mismas operaciones de lectura y una de escritura, más una sentencia `CREATE POLICY` por SQL (scope `sql`). Se registra qué scope falta si alguna se rechaza.

El respaldo por SDK también se ejecuta con la credencial del usuario: ABAC es plano de datos y el service principal de la App no interviene (decisión del humano del 2026-12-13).

### D8. Seguridad de las sondas

- Solo crean, modifican y eliminan objetos propios, bajo un esquema desechable del catálogo de la configuración, y los eliminan al terminar aunque la sonda falle.
- Solo lectura sobre lo preexistente. Ninguna política se crea sobre un catálogo o esquema que tenga datos ajenos al spike: para el nivel catálogo se usa un catálogo desechable si el usuario puede crearlo; si no, la sonda queda como no evaluada.
- El secreto del service principal restringido llega por variable de entorno y se guarda fuera del repositorio.

### D9. Regla de workspace: `andresFree` primero, `andresAzureDev` con autorización previa

Regla del humano (2026-12-13): las sondas que no puedan hacerse en `andresFree` por limitaciones de Databricks Free Edition, o que muestren limitaciones mayores por esa edición, se hacen en `andresAzureDev`, siempre pidiendo antes su autorización.

- **Cuándo aplica.** Una sonda pasa a Azure cuando en `andresFree`:
  - la función no existe o no puede habilitarse (por ejemplo, políticas ABAC o governed tags);
  - un objeto necesario no puede crearse (por ejemplo, una streaming table, una vista materializada o un catálogo desechable);
  - un límite de la edición impide completarla o deforma el resultado (cuotas, cómputo, tamaño de muestra).
- **Cuándo no aplica.** Un fallo que no se debe a la edición (un error de la sonda, un secreto vencido, un permiso que falta) se corrige en `andresFree`.
- **Procedimiento.**
  1. La sonda se intenta en `andresFree` y la limitación queda registrada en la evidencia, con el error o el límite observado.
  2. La IA pide autorización al humano, nombrando las sondas concretas y la limitación de cada una.
  3. Solo con la autorización, esas sondas se ejecutan en `andresAzureDev` con el marker `azure_approval`. No se ejecuta ninguna otra.
  4. La autorización se registra en la tabla de aprobaciones con fecha y sondas cubiertas. Vale para esas sondas; una limitación nueva exige pedirla otra vez.
- **Sin autorización.** La sonda queda como «no evaluada» y el veredicto lo dice.
- **Mismas reglas en Azure.** Aplican D7 y D8: credencial del usuario, objetos desechables bajo el catálogo que la configuración asigna a ese workspace, limpieza al terminar y solo lectura sobre lo preexistente. Las sondas que necesiten la App de spike desplegada en Azure requieren además que el humano abra esa ventana de despliegue.

*Alternativa descartada:* ejecutar todos los spikes en ambos workspaces. Duplica el trabajo y usa Azure sin necesidad.

## Risks / Trade-offs

- **`andresFree` puede no tener ABAC o governed tags** → se aplica D9: las sondas afectadas se hacen en `andresAzureDev` con autorización previa. Sin ella quedan como no evaluadas.
- **Los tiempos de `andresFree` pueden no representar producción** → el informe los presenta como referencia de ese workspace. Si un límite de Free Edition deforma la medición, se aplica D9; en otro caso el informe recomienda repetirla en el entorno real antes de fijar el tamaño de tramo definitivo.
- **Crear governed tags es de nivel cuenta** → puede requerir una acción del humano; sin ella las sondas de condiciones quedan como no evaluadas.
- **Las streaming tables y vistas materializadas necesitan un pipeline** → si `andresFree` no permite crearlas, se aplica D9 para esa fila de la matriz.
- **Un veredicto obtenido en Azure no puede probarse después en `andresFree`** → los changes de ABAC tendrían que ejecutar sus pruebas integrales en `andresAzureDev`; el informe lo señala para que el humano lo decida al planificar esos changes.
- **El redespliegue de la App de spike puede pedir un nuevo consentimiento de scopes** → acción humana prevista en las tareas.
- **Una biblioteca de Excel puede traer riesgos de licencia o de seguridad** → la comparación previa los revisa antes de pedir la instalación.

## Open Questions

- **Vistas SQL en ABAC.** El alcance probado es catálogo, esquema, tabla delta, streaming table y vista materializada, como lo pidió el humano. Las vistas SQL quedan fuera salvo que el humano indique lo contrario; no cambia las tareas de este change.
