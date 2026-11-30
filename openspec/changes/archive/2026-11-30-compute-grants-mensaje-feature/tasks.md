# Tasks

## Aprobaciones

- **2026-11-28 (humano):** resolver en este change las tres pruebas en rojo que bloquean la tarea 6.4 de `ui-uso-real`, añadiendo la de `channel-adapters`.
- **2026-11-30 (humano):** aprobado y autorizado el archivado de este change, sin `git push` hasta terminar.
- **2026-11-28 (humano):** aplicar el plan (`proposal.md`, `design.md` D1–D3 y estas tareas) con `/openspec-apply-change`. La reconciliación de los escenarios «Tipo de objeto no soportado por el canal» queda fuera de alcance, como propone `design.md`.

## 1. Mensaje de feature no habilitada

- [x] 1.1 Escribir en `tests/unitarias/test_canal_mensaje_feature.py` las pruebas rojas (ítem y lectura de ACL; el mensaje nombra el tipo de objeto, conserva «(feature no habilitada)», incluye el motivo del workspace y no menciona la «Token Permissions API» si el workspace no la nombra) e implementar D1 en `CanalControlComputo._MensajeFeatureNoHabilitada`. Verificar con `python -m pytest tests/unitarias/test_canal_mensaje_feature.py tests/unitarias/test_canal_apps_tokens_aceptacion.py tests/unitarias/test_canal_apps_tokens_errores.py tests/funcionales/test_canal_apps_tokens_flujo_funcional.py -q` en verde.

## 2. Suite de aceptación

- [x] 2.1 En `tests/aceptacion/test_aceptacion_compute_grants.py`, aplicar D3 a «Tipo de objeto no soportado» y comprobar en «Activación del feature fuera de la app» el mensaje de D1 sin escrituras. Verificar con `python -m pytest tests/aceptacion/test_aceptacion_compute_grants.py -q` en verde.
- [x] 2.2 Aplicar D2 a «Ejecución de grant real fuera de alcance» en `tests/aceptacion/test_aceptacion_channel_adapters.py`, comprobando que la prueba falla si el flujo del subproceso carga una biblioteca de conexión. Verificar con `python -m pytest tests/unitarias/test_broker_sesion_sql_remota.py tests/aceptacion/test_aceptacion_channel_adapters.py -q` en verde.

## 3. Verificación

- [x] 3.1 Ejecutar la regresión completa y validar el change: `python -m pytest tests/unitarias tests/funcionales tests/aceptacion --junitxml=results/compute-grants-mensaje-feature/regresion.xml -q` en verde y `openspec validate compute-grants-mensaje-feature --strict` sin errores. Habilita la tarea 6.4 de `ui-uso-real`.

## Workflow follow-up

- Cerrar después la tarea 6.4 de `ui-uso-real`.
- Archivar el change cuando el humano lo apruebe. **Aprobado el 2026-11-30 junto con el cierre de `web-ui-minimalista` y `ui-uso-real`.**
