# Informe de fuentes, alcance y roles: spike de `fronted-mejorado-revocar`

Spike del grupo 1, ejecutado el 2026-12-03 en `andresFree` con
`tests/integrales/test_revocar_spike_fuentes_andresfree.py` (7 en verde, sin
estado residual). Evidencia completa en `spike_fuentes.json`. El segundo
llamante es el service principal restringido `PruebasGenerales`
(`1738687d-4838-49ef-83fd-521f935a9ec2`), sin privilegios administrativos.

## 1. Fuente por tipo de objeto (plano de datos)

| Tipo | Vista de `system.information_schema` | Consultable sin ser administrador | Rama |
|---|---|---|---|
| Catálogo | `catalog_privileges` | Sí (filtrada por la plataforma) | Vista |
| Esquema | `schema_privileges` | Sí | Vista |
| Tablas / Vistas | `table_privileges` | Sí | Vista |
| Volumen | `volume_privileges` | Sí | Vista |
| External location | `external_location_privileges` | Sí | Vista |
| Connection | `connection_privileges` | Sí | Vista |
| Modelo de ML | No existe | — | Consulta por objeto (`SHOW GRANTS`) sobre los candidatos |

Todas las vistas tienen `grantor`, `grantee`, `privilege_type`, `is_grantable` e
`inherited_from`. Las columnas de propietario están en `catalogs`, `schemata`,
`tables`, `volumes`, `external_locations` y `connections`.

## 2. Criterio de «directo» y formato del beneficiario

| Fuente | Directo | Heredado |
|---|---|---|
| Vistas de `system` | `inherited_from = 'NONE'` | `inherited_from` = `CATALOG` o `SCHEMA` (nunca nulo) |
| `SHOW GRANTS` | `ObjectKey` igual al objeto consultado | Fila con `ObjectType`/`ObjectKey` del contenedor |

- Beneficiario: usuario por correo, grupo por nombre y service principal por
  `application_id`, igual que en `caller-privilege-resolution`.
- `SHOW GRANTS` escribe `APPLY TAG` donde las vistas escriben `APPLY_TAG`: se
  normaliza con `NormalizarPrivilegio`.

## 3. Plano de control

La Permissions API marca `inherited` (booleano) en cada permiso, con
`inherited_from_object` cuando es heredado, en los cuatro recursos leídos:

| Recurso | Lectura (s) | Observación |
|---|---|---|
| `sql/warehouses` | 0,51 | `admins` `CAN_MANAGE` heredado; propietario y `CAN_USE` directos |
| `serverless-compute` | 0,65 | Solo `admins` heredado |
| `apps` | 0,52 | `admins` heredado; `CAN_MANAGE` directo del creador |
| `authorization/tokens` | 0,74 | `admins` `CAN_MANAGE` directo |

Se confirma D3: directo = `inherited` falso.

## 4. Propietario del metastore

| Vía | Usuario administrador del workspace | SP restringido |
|---|---|---|
| SQL, vista `metastores` (credencial propia) | `System user` | `System user` |
| SDK `metastores.summary()` | `System user` | `System user` |
| `is_account_group_member(<propietario>)` | `false` | — |

Rama elegida: vista `metastores` por SQL con la credencial OBO más
`is_account_group_member` para los grupos (resuelve la anidación); respaldo por
SDK con la identidad de la App. En `andresFree` el metastore es de sistema y
**nadie** es administrador del metastore.

## 5. Alcance por condición (segundo llamante)

| Condición del SP | Vista `table_privileges` | `SHOW GRANTS` |
|---|---|---|
| (a) Solo otorgante (otorgó con `MANAGE` y lo perdió) | Ninguna fila | `PERMISSION_DENIED` |
| (a2) Otorgante con `SELECT` sobre el objeto | Solo su propio privilegio | Solo su propio privilegio |
| (b) Propietario del objeto | Todas las filas directas | Todas (directas y heredadas) |
| (c) Propietario del esquema contenedor | Todas las filas directas | Todas |
| (d) `MANAGE` sobre el objeto | Todas las filas directas | Todas |
| (e) Sin condición | Ninguna fila | `PERMISSION_DENIED` |

Conclusiones:

- La condición «otorgante» no es observable con la credencial del llamante.
  **Decisión del humano del 2026-12-03: se retira de la regla de alcance.**
- Propietario, propietario del contenedor y `MANAGE` reciben las filas
  completas por la vista. La advertencia de la documentación sobre `MANAGE`
  no se reprodujo; se conserva la rama de `SHOW GRANTS` por objeto como
  respaldo con tope y aviso.

| Condición | Rama |
|---|---|
| Administrador del metastore | Vista de `system` |
| Propietario (objeto o contenedor) | Vista de `system` |
| `MANAGE` | Vista de `system`; respaldo `SHOW GRANTS` por objeto con tope |

## 6. Rol de administrador de la cuenta (informativo)

`/api/2.0/preview/scim/v2/Me` no devuelve roles de cuenta (`roles` nulo); solo
entitlements y grupos del workspace. La regla no depende de él.

## 7. Costo de la consulta objeto por objeto

30 vistas de un esquema de prueba, en secuencia por la Statement Execution API
desde el CLI: 26,9 s en total, mediana 0,88 s y máximo 1,26 s por objeto; una
consulta a la vista de `system` del esquema completo: 1,12 s.

Valor inicial propuesto: `maximo_objetos_consulta_por_objeto = 100`, con
lecturas concurrentes acotadas por `maximo_lecturas_concurrentes_inventario = 8`
(del orden de 10 a 15 s en el peor caso). La vista de `system` es la fuente
preferente siempre que exista.

## 8. Gemelo en `andresAzureDev` (tarea 10.3, 2026-12-08)

`test_revocar_spike_fuentes_andresazuredev.py`: 7 de 7 en verde, con el
service principal de aislamiento (`2044d2f2-…`) como segundo llamante y el
catálogo `control_dev`. Evidencia en `spike_fuentes_azure.json`.

Coincide con Free en todo lo que decide una rama: las mismas vistas de
`system.information_schema` por tipo de objeto, el mismo formato del
beneficiario, la misma marca de herencia en la Permissions API y el mismo
alcance por condición (otorgante sin otra condición no ve; propietario del
objeto, propietario del contenedor y `MANAGE` sí ven; sin condición, nada).
**Ninguna rama cambia.**

Diferencias que no cambian el diseño:

- **Propietario del metastore:** en Azure es el usuario del perfil
  (`portaladminownlab30@…`); en Free es `System user`. En Azure el usuario del
  perfil ve todo como administrador del metastore, y en Free no. La detección
  en ejecución cubre los dos casos.
- **Entradas de las ACL del plano de control:** cambian según el workspace
  (por ejemplo, `users` con `CAN_USE` sobre el cómputo serverless de Azure),
  pero las marcas `inherited` se leen igual.
- **Recuentos de filas visibles para quien no es administrador:** distintos
  (60 esquemas y 237 tablas en Azure, frente a 75 y 268 en Free), porque cada
  workspace tiene otros datos.
