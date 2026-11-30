# Prueba de uso real en Free (tarea 6.5)

Fecha: 2026-11-29. App `securitymanager` redesplegada en `andresFree` por el humano. **Estado: cerrada (2026-11-29). Las siete observaciones y los hallazgos H-A, H-B y H-C están resueltos y verificados en la App redesplegada.**

| # | Observación | Resultado reportado por el humano | Estado |
|---|---|---|---|
| 1 | Selección en cascada | Listas de catálogo y esquema sin texto libre; solo se ofrecen tablas delta | Resuelta |
| 2 | Falso bloqueo en datos | `SELECT` sobre `control_preprod.cri.core_bancario_transformacion_cri_event_log`: `ejecutable`, indicación «no determinada; decide Unity Catalog»; al ejecutar para el grupo `Desarrollador`: `otorgado` y verificado | Resuelta |
| 3 | Falso bloqueo en control | Cómputo serverless, uso de token y Databricks App: `ejecutable` | Resuelta |
| 4 | Principal filtrado por tipo | Cada tipo lista solo sus principals (6 service principals) | Resuelta |
| 5 | Volúmenes y external locations | Ambos se listan; previsualizados `bronce.lab1.datos_bronce` y `db_s3_external_databricks-s3-ingest-77b6d` | Resuelta, con el hallazgo H-A |
| 6 | Cómputo serverless | Salen el interactivo y el automatizado | Resuelta |
| 7 | `CAN_USE` sobre SQL warehouse | Para el grupo `Desarrollador`: `ejecutable` y, al ejecutar, `otorgado` y verificado | Resuelta |

Comprobado en modo lectura: el service principal de la App tiene `SELECT` y `MODIFY` efectivos sobre las dos bitácoras, y no había errores registrados desde el 2026-11-28.

### Ejecución (2026-11-29)

- La bitácora registra los dos eventos con el usuario llamante y resultado `otorgado`; el del warehouse declara «autoridad: nivel de administración directo».
- El `SELECT` quedó revocado (comprobado en modo lectura).
- El warehouse conserva su propietario y, al momento de la comprobación, `Desarrollador` seguía con `CAN_USE`.

## Hallazgos

### H-A. Privilegios del tipo anterior mientras se listan los objetos

- Reportado: al elegir volumen aparecían los privilegios de catálogo y hubo que buscar `READ VOLUME`.
- Reproducido en Chrome sin ventana con datos simulados: durante el listado, la pantalla conserva (atenuados pero utilizables) «Objeto(s)» y «Privilegios» del tipo anterior. Al terminar la carga la lista es la correcta (6 privilegios de volumen).
- Las pruebas con `AppTest` no lo detectan: solo observan el estado final.
- Corrección candidata probada sobre una copia: pintar los privilegios en una zona fija antes de listar y mostrar un indicador de carga en la zona de objetos. Aprobada el 2026-11-29 y aplicada (tarea 5.5); comprobada en Chrome sin ventana con datos simulados.

### H-B. `INSERT`, `UPDATE` y `DELETE` en la matriz

Contraste con la documentación oficial (consultada el 2026-11-29):

- Son privilegios otorgables en Unity Catalog, en **Beta**. `MODIFY` es el privilegio disponible de forma general y los cubre.
- Exigen Databricks Runtime 18.1 o superior y no funcionan en cómputo en modo de acceso dedicado.
- Otorgar o revocar `MODIFY` no otorga ni revoca los tres concedidos por separado.
- La matriz excluye `CAN_VIEW` por estar en beta, por lo que incluir estos tres es incoherente con ese criterio.
- La documentación no describe una fila propia para streaming tables (no verificado).
- Resto de la matriz: coincide, salvo que en catálogo falta `EXTERNAL USE SCHEMA`.

Fuentes: <https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference>, <https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/fine-grained-dml-privileges> y <https://learn.microsoft.com/en-us/azure/databricks/data-governance/unity-catalog/access-control/privileges-reference>.

Decisión del humano (2026-11-29): quitarlos hasta que sean GA y añadir `EXTERNAL USE SCHEMA`. Aplicada (tarea 7.1). `MODIFY` y `EXTERNAL USE SCHEMA` se otorgaron y verificaron en Free sobre un catálogo temporal, ya eliminado.

### H-C. La bitácora declara «identidad de la App» en otorgamientos hechos con la credencial del llamante

El evento del `SELECT` sobre la tabla dice «ejecución: identidad de la App», pero el plano de datos se ejecuta con la credencial OBO del llamante (la composición usa su sesión SQL). La marca se añade a todo evento del modo broker; por la composición del transporte, tampoco corresponde a Databricks Apps. Es anterior a este change.

Revisión (2026-11-29, aprobada por el humano): confirmado. Además, un ítem bloqueado por la revalidación del broker declaraba identidad y base de autoridad sin haberse escrito nada. Corregido en la tarea 7.3: cada evento declara «identidad de la App» o «credencial del llamante» según quién escribe, y lo bloqueado o rechazado por autoridad no declara ninguna. Verificado con la composición de la App (1197 pruebas en verde) y con las integrales de Free (8 en verde, 1 saltada sin el secret). Los eventos anteriores no se reescriben.

## Verificación en la App redesplegada (2026-11-29)

| Hallazgo | Evidencia aportada por el humano | Resultado |
|---|---|---|
| H-A | Reporta que al elegir volumen solo salen sus privilegios (la captura muestra la pantalla ya cargada) | Verificado |
| H-B | Capturas de catálogo, esquema, tabla delta, streaming table, vista materializada y vista SQL sin `INSERT`, `UPDATE` ni `DELETE`; `EXTERNAL USE SCHEMA` en catálogo | Verificado |
| H-C | Bitácora: el `SELECT` declara «credencial del llamante»; el `CAN_USE` del warehouse, «identidad de la App» con su base de autoridad | Verificado |

El `SELECT` de esta verificación se otorgó sobre `control_preprod.cri.core_bancario_ingesta_cri_event_log`, distinta de la tabla indicada para revocar; al comprobarlo (solo lectura) `Desarrollador` conservaba ese `SELECT` y `CAN_USE` sobre el warehouse.

## Estado del SQL warehouse (2026-11-29, tras la limpieza)

La ACL del warehouse ya no tiene `Desarrollador`, y tampoco `users` con `CAN_USE`, que figuraba antes de la prueba. Ninguna prueba ni evento de la App posterior a la última comprobación en que `users` aún figuraba escribió esa ACL. El humano confirmó que lo quitó manualmente. El service principal restringido de las pruebas usaba ese permiso: necesita `CAN_USE` sobre el warehouse antes de la H.2.
