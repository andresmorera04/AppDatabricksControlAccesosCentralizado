# Prueba de uso real en `andresAzureDev` (tarea 10.5)

- Fecha: 2026-12-08.
- Ejecutó: el humano, desde la App desplegada en `andresAzureDev` (`securitymanager`), con su usuario de workspace, que es además el propietario del metastore.
- Evidencia: 32 capturas enviadas en la conversación, la consulta a `control_dev.control_acceso_app.bitacora_eventos` (comprobada también por la IA) y `SHOW GRANTS` sobre `t1` y `t4`.
- Objetos de prueba: esquema `control_dev.prueba_revocar` (tablas `t1` a `t4`), grupo `desarrollo_regional`, service principal `SP-PruebasGenerales` (`2044d2f2-…`) y el SQL warehouse `20db986a31e1b7a8` («Serverless Starter Warehouse»).
- Pasos: los mismos de 9.3 (`prueba_uso_real_free.md`).

## Puntos de la prueba

| Punto | Capturas | Qué se probó | Resultado |
|---|---|---|---|
| 1 | 1–4 | Búsqueda por principal y por objetos; los dos planos juntos | Correcto: ~10 s, 79 privilegios directos |
| 2 | 5–6 | Nombres del plano de control (el warehouse por su nombre, con el identificador debajo) | Correcto |
| 3 | 7 | Estilo del filtro y de la ficha del selector | Correcto |
| 4 | 8–11 | Ordenar por Privilegio (ascendente y descendente) y filtrar | Correcto |
| 5 | 12–13 | Lote de varias filas: un solo diálogo, con la confirmación escribiendo el número | Correcto; se respondió No y no se retiró nada |
| 6 | 14–15 | Cambiar la búsqueda con filas pendientes | Correcto: pide confirmar si se descartan; se descartaron |
| 7 | 16–17 | Retirar un privilegio externo (`desarrollo_regional` · MODIFY · `t1`) | Revocado |
| 8 | 18–19 | Retirar un privilegio otorgado por la App (`SP-PruebasGenerales` · SELECT · `t1`) | Revocado |
| 9 | 20–23 | Lote con los dos planos (SELECT y MODIFY en `t4`, CAN_USE sobre el warehouse) | «Revocados: 3» |
| 10 | 24 | Propiedad del objeto (IS_OWNER del warehouse) | Bloqueado con el motivo |
| 11 | 25–26 | Retirar un privilegio propio (SELECT del usuario sobre `t2`) | Aviso «Es un privilegio tuyo: retirarlo puede dejarte sin acceso…»; se respondió No |
| 12 | 27–31 | Retirar un privilegio ya revocado por fuera (`REVOKE SELECT ON TABLE … t3 FROM desarrollo_regional` en el editor SQL) sin actualizar | No se ejecutó nada: «Ninguno de los privilegios pendientes puede retirarse», motivo «lo hereda del catalogo `control_dev`». Es correcto: `desarrollo_regional` tiene SELECT en el catálogo. Al cerrar, la fila vuelve a quedar marcada |
| 13 | 32 | Actualizar | La fila desaparece: «1 de 74 privilegios directos» (antes 2 de 75) |

## Bitácora (eventos de revocación del 2026-12-08, en UTC)

| Hora | Principal | Objeto | Privilegio | Identidad de ejecución | Origen | Resultado |
|---|---|---|---|---|---|---|
| 16:45:33 | `desarrollo_regional` (grupo) | `control_dev.prueba_revocar.t1` | MODIFY | llamante | externo | revocado |
| 16:45:38 | — (resumen del lote) | — | — | — | — | revocado=1, fallido=0, privilegios_insuficientes=0 |
| 16:47:15 | `2044d2f2-…` (service principal) | `control_dev.prueba_revocar.t1` | SELECT | llamante | app | revocado |
| 16:47:18 | — (resumen del lote) | — | — | — | — | revocado=1, fallido=0, privilegios_insuficientes=0 |
| 16:51:38 | `desarrollo_regional` (grupo) | `control_dev.prueba_revocar.t4` | SELECT | llamante | externo | revocado |
| 16:51:40 | `desarrollo_regional` (grupo) | `control_dev.prueba_revocar.t4` | MODIFY | llamante | externo | revocado |
| 16:51:42 | `desarrollo_regional` (grupo) | `20db986a31e1b7a8` (sql_warehouse) | CAN_USE | app | app | revocado |
| 16:51:44 | — (resumen del lote) | — | — | — | — | revocado=3, fallido=0, privilegios_insuficientes=0 |

En todos los eventos, `usuario` es el usuario del humano. El plano de datos se ejecutó con la credencial del llamante; el plano de control, con la identidad de la App (modo broker). Las horas en UTC coinciden con el reloj real, lo que confirma la corrección de 7.16 en la App desplegada. Los puntos 5, 6, 11 y 12 no dejaron eventos, como se esperaba.

## Verificación con `SHOW GRANTS`

- `t1`: queda solo el SELECT directo de `desarrollo_regional`, que no se retiró en la prueba.
- `t4`: no quedan privilegios directos.

## Observaciones

- En los puntos 5 y 6, la selección incluía filas reales que no son objetos de prueba: privilegios de `desarrollo_regional` a nivel de catálogo (MODIFY sobre `plata_dev`, `bronce_dev` y `control_dev`; WRITE VOLUME sobre `oro_dev`). Se respondió No o se descartaron, así que no se retiró nada real. La bitácora lo confirma: no hay eventos fuera de los objetos de prueba.
- `desarrollo_regional` conserva sus privilegios de catálogo previos en `control_dev`; el acceso efectivo a las tablas sigue por herencia (igual que en Free, punto 12).
- Sin hallazgos nuevos: no se crean tareas.

## Limpieza

Hecha por el humano el 2026-12-08: `DROP SCHEMA control_dev.prueba_revocar CASCADE` y `databricks apps stop securitymanager --profile andresAzureDev` (10.6). Comprobado por la IA: el esquema ya no aparece en `control_dev.information_schema.schemata` y `databricks apps get` muestra `compute_status.state = STOPPED`. Los privilegios de catálogo previos de `desarrollo_regional` no se tocaron, porque no se dieron para la prueba.
