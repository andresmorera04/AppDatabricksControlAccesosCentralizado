# Prueba de uso real en `andresFree` (tarea 9.3)

- Fechas: 2026-12-05 (primer despliegue y hallazgos H1–H6) y 2026-12-07 (validación tras corregirlos y puntos 4 a 13).
- Ejecutó: el humano, desde la App desplegada en `andresFree`, con su usuario de workspace.
- Evidencia: capturas enviadas en la conversación, la consulta a `control.control_acceso_app.bitacora_eventos` y `SHOW GRANTS` sobre las tablas de prueba.
- Objetos de prueba: esquema `control.prueba_revocar` (tablas `t1` a `t4`), grupo `Desarrollador`, service principal `PruebasGenerales` y el SQL warehouse `c7db457bb4259e70` («Serverless Starter Warehouse»).

## Hallazgos y su resolución

| Id | Hallazgo (2026-12-05) | Resolución | Validado por el humano |
|---|---|---|---|
| H1 | El plano de datos tardaba ~38 s y aparecía después del de control | Los dos planos se muestran juntos, sin la petición duplicada, y las lecturas van en paralelo (máximo 8) | Sí: ~18 s, 86 privilegios juntos |
| H2 | En pantalla estrecha, la columna Origen quedaba fuera y los nombres se partían a mitad de palabra | Columnas fijas, cortes solo en separadores y filas tipo tarjeta en teléfono | Sí; ver la observación aceptada |
| H3 | El warehouse se mostraba por su identificador | Muestra el nombre y, debajo, el identificador | Sí |
| H4 | El filtro y la ficha del selector no seguían el estilo del tema | Estilo corregido y prueba que rechaza variables CSS no definidas | Sí |
| H5 | El texto de inicio no mencionaba la revocación | «el otorgamiento y la revocación de accesos» | Sí |
| H6 | Un 502 aislado en `objetos-candidatos` | Solo se anotó: no se repitió | — |

## Puntos de la prueba

| Punto | Qué se probó | Resultado |
|---|---|---|
| 1–3 | Búsqueda por principal y por objetos, nombres del plano de control | Correcto |
| 4 | Ordenar por Privilegio (ascendente y descendente) y filtrar por «MODIFY» | Correcto: «1 de 2 privilegios directos» |
| 5 | Lote de 10 filas: un solo diálogo, con la confirmación escribiendo 10 | Correcto; se respondió No y no se retiró nada. Escape equivale a No |
| 6 | Cambiar la búsqueda con filas pendientes | Correcto: pide confirmar si se descartan |
| 7 | Retirar un privilegio externo (`Desarrollador` · MODIFY · `t1`) | Revocado |
| 8 | Retirar un privilegio otorgado por la App (`PruebasGenerales` · SELECT · `t1`) | Revocado |
| 9 | Lote con los dos planos (MODIFY y SELECT en `t4`, CAN_USE sobre el warehouse) | «Revocados: 3»; el contador baja de 86 a 82 |
| 10 | Propiedad del objeto (IS_OWNER del warehouse) | Bloqueado con el motivo |
| 11 | Retirar un privilegio propio | Aviso «Es un privilegio tuyo…»; se respondió No |
| 12 | Retirar un privilegio ya revocado por fuera (SELECT en `t3`) sin actualizar | No se ejecutó nada; motivo «se hereda del catálogo `control`», correcto porque `Desarrollador` tiene SELECT en el catálogo |
| 13 | Actualizar | La fila desaparece: «1 de 81» |

## Bitácora (eventos de revocación del 2026-12-07, en UTC)

| Hora | Principal | Objeto | Privilegio | Identidad de ejecución | Origen | Resultado |
|---|---|---|---|---|---|---|
| 21:42:41 | Desarrollador (grupo) | `control.prueba_revocar.t1` | MODIFY | llamante | externo | revocado |
| 21:42:43 | — (resumen del lote) | — | — | — | — | revocado=1, fallido=0, privilegios_insuficientes=0 |
| 21:45:33 | `PruebasGenerales` (service principal) | `control.prueba_revocar.t1` | SELECT | llamante | app | revocado |
| 21:45:35 | — (resumen del lote) | — | — | — | — | revocado=1, fallido=0, privilegios_insuficientes=0 |
| 21:48:12 | Desarrollador (grupo) | `control.prueba_revocar.t4` | MODIFY | llamante | externo | revocado |
| 21:48:14 | Desarrollador (grupo) | `control.prueba_revocar.t4` | SELECT | llamante | externo | revocado |
| 21:48:16 | Desarrollador (grupo) | `c7db457bb4259e70` (sql_warehouse) | CAN_USE | app | app | revocado |
| 21:48:17 | — (resumen del lote) | — | — | — | — | revocado=3, fallido=0, privilegios_insuficientes=0 |

En todos los eventos, `usuario` es el usuario del humano. El plano de datos se ejecutó con la credencial del llamante. El plano de control se ejecutó con la identidad de la App (modo broker). Los puntos 5, 11 y 12 no dejaron eventos de revocación, como se esperaba.

## Verificación con `SHOW GRANTS`

- `t1`: ya no aparecen el MODIFY directo de `Desarrollador` ni el SELECT de `PruebasGenerales`. Sigue el SELECT directo de `Desarrollador`, que no se retiró en la prueba.
- `t4`: no quedan privilegios directos; solo los heredados del catálogo `control`.

Observación: `Desarrollador` conserva MODIFY, SELECT, APPLY TAG y REFRESH a nivel del catálogo `control`. Retirar el privilegio directo es lo que pide el diseño (el inventario muestra privilegios directos), pero el acceso efectivo a las tablas sigue por herencia. Es el mismo caso que el punto 12 informó.

## Observaciones aceptadas (2026-12-07)

- En teléfono, sin zoom con los dedos, parte del contenido se desplaza a la derecha. El humano lo deja así de momento.
- La selección del punto 5 incluía `READ METADATA` sobre `oro.lab1.resumen_integral_cliente`, que no es un objeto de prueba. No se retiró.

## Limpieza

Hecha por el humano el 2026-12-07: `DROP SCHEMA control.prueba_revocar CASCADE` y `REVOKE SELECT, MODIFY, APPLY TAG, REFRESH ON CATALOG control FROM `Desarrollador`` (privilegios dados solo para la prueba).
