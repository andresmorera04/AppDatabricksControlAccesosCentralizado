# Revisión del camino de autorización de la revocación (tarea 9.4)

## Aprobación

- Palabras del humano (2026-12-04): «Autorizo y Apruebo que se use Azure después de que terminen las pruebas de 9.3».
- Condición: que 9.3 terminara sin obligar a cambiar el camino de autorización.
- Cumplimiento: 9.3 se cerró el 2026-12-07 (ver `prueba_uso_real_free.md`). Sus hallazgos (H1 a H6) fueron de rendimiento, presentación y texto, y ninguno cambió el camino de autorización. La aprobación queda efectiva el 2026-12-07, junto con la autorización del perfil `andresAzureDev` para el grupo 10. La limpieza de 10.2 sigue requiriendo mostrar el conteo y una confirmación explícita.

## Camino revisado (detalle en `openspec/changes/fronted-mejorado-revocar/design.md`)

| Elemento | Decisión | Evidencia |
|---|---|---|
| Clasificación previa (D1) | Antes de ejecutar, cada ítem se clasifica con la credencial del llamante. Se bloquean: lo heredado de un contenedor o de un grupo, la propiedad del objeto (IS_OWNER) y lo que el llamante no puede ver ni administrar («sin autoridad»). Un privilegio ajeno no visible no se declara «no vigente»: eso solo ocurre cuando la lectura es completa (filas ajenas visibles o MANAGE). Los mensajes de privilegios insuficientes nombran la revocación. | Pruebas unitarias del pre-flight; `test_revocar_ejecucion_andresfree.py`; puntos 10, 11 y 12 de 9.3 |
| Modo broker en el plano de control (D5) | En cómputo, SQL warehouses y uso de tokens, el service principal de la App ejecuta tras validar la autoridad del llamante. En Databricks Apps se usa la credencial del llamante. El campo `usuario` de la bitácora es siempre el llamante. | Bitácora de 9.3: CAN_USE del warehouse con `identidad_ejecucion = app`, y las tablas con `llamante` |
| Alcance de visibilidad del inventario (D4) | Cada llamante ve lo que posee, lo que hay en los contenedores que posee y lo que administra con MANAGE. Si una vista de `system.information_schema` falta o falla, se consulta objeto por objeto con `SHOW GRANTS`. | `test_revocar_inventario_andresfree.py` (alcance del segundo llamante) |
| Administrador del metastore (D4) | Se detecta en ejecución. En `andresFree` el propietario es `System user`, así que el usuario del perfil no es administrador y no se le concede visibilidad total. | Nota de 9.1 en `tasks.md` |
