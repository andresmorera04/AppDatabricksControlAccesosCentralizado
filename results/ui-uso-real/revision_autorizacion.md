# Revisión del camino de autorización (tarea 6.6, D11)

## Aprobación

| Dato | Valor |
|---|---|
| Fecha | 2026-11-30 |
| Aprueba | La persona responsable del proyecto |
| Texto | «Apruebo 6.6» |
| Alcance | Políticas de control y de datos, lectura de ACL para autoridad y broker |

La aprobación se dio **antes** de entregar esta guía, que se pidió en el mismo mensaje. De los puntos de atención de abajo, solo el caso del propietario (punto 1) se había advertido parcialmente. Si alguno cambia la decisión, la revisión puede reabrirse.

## Reglas

| Pregunta | Plano de datos (Unity Catalog) | Plano de control y serverless |
|---|---|---|
| ¿Quién decide? | Unity Catalog, al ejecutar | La App, antes de escribir |
| ¿Con qué credencial se escribe? | La del llamante | Service principal de la App (Databricks Apps: la del llamante) |
| ¿Quién puede? | Quien Unity Catalog acepte: propietario, `MANAGE`, administrador del metastore | `CAN_MANAGE` o `IS_OWNER`, directo o heredado, o miembro de `admins` |
| ¿Si no se puede leer? | No bloquea; decide Unity Catalog | No autoriza a nadie |
| ¿Cuándo se revalida? | Lo hace Unity Catalog en la sentencia | En cada escritura, con una lectura nueva |

La ruta CLI/lote no usa estas políticas: conserva la coincidencia exacta del privilegio.

## Dónde revisarlo

| Archivo (`control_accesos/`) | Qué mirar |
|---|---|
| `resolucion/politicas.py` | `PoliticaAdministracion.Decidir`, `PoliticaDecisionDelegada` |
| `resolucion/resolutor.py` | `ResolverPrivilegiosDeAutoridad` y el emparejamiento con la identidad |
| `canales/reales/cliente_permisos_sdk.py` | `LeerAclParaAutoridad` (con heredados), `LeerAcl` y `EscribirAcl` (sin ellos) |
| `canales/reales/canal_control_computo.py` | `_ComponerEntradas`: cómo se arma la ACL que se escribe |
| `resolucion/autorizador_broker.py` | `ValidarAutoridad`, `_ExigirAutoridad`, `CanalControlBroker` |
| `canales/reales/transporte_permisos_mixto.py` | Qué recurso usa la credencial del llamante |
| `ui/composicion.py` | Que todo lo anterior esté conectado |
| `config/app_properties.json` | Política por plano, niveles de administración y grupo |

## Pruebas que lo respaldan

- `tests/unitarias/test_uso_real_politica_autoridad_control.py` y `..._datos.py`
- `tests/unitarias/test_uso_real_lectura_acl_autoridad.py`
- `tests/unitarias/test_uso_real_autorizador_broker.py`
- `tests/funcionales/test_uso_real_broker_conectado.py` y `..._cableado_autoridad.py`
- `tests/aceptacion/test_aceptacion_ui_uso_real.py`
- `tests/integrales/test_ui_uso_real_andresfree.py` (incluye un llamante sin autoridad)

## Puntos de atención

1. **Otorgar sustituye el nivel que el beneficiario ya tenía.** Comprobado en el código el 2026-11-30: dar `CAN_USE` a un grupo con `CAN_MANAGE` lo deja en `CAN_USE`; dárselo al propietario compone una ACL sin `IS_OWNER`. No se ha comprobado cómo responde Databricks en el caso del propietario. La previsualización no lo advierte. El comportamiento es anterior a este change (canal de C7). **Aceptado sin cambios el 2026-11-30**: la persona responsable lo considera comportamiento de Databricks asumido: el nivel nuevo pasa a ser el del beneficiario y, según indica, un permiso específico de usuario prevalece sobre el del grupo (no se contrastó con documentación).
2. **Hay una ventana entre revalidar y escribir.** Además, la escritura reemplaza las entradas directas sin control de versión: un cambio hecho por otra persona entre la lectura y la escritura puede perderse.
3. **El service principal de la App es administrador del workspace.** En el plano de control, la protección depende de la validación del llamante en el código.
4. **La pertenencia a `admins` se mira en los grupos de la identidad.** Una pertenencia anidada podría no detectarse; el efecto sería negar, no autorizar.
5. **`IS_OWNER` como nivel de administración** se basa en la documentación; no se probó con un propietario que no sea administrador.
6. **Quien administra un objeto puede otorgar cualquier nivel sobre él**, incluido `CAN_MANAGE`, a cualquier principal.
7. **Roles de cuenta y de metastore** no autorizan por sí mismos en el plano de control (diferido a una versión futura, D2b).
