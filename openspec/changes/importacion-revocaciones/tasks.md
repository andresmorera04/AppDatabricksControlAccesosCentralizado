# Tasks

> **Convenciones.** Las del proyecto: Python con constantes `NOMBRE_CONSTANTE`, variables `snake_case`, clases, funciones y métodos `PascalCase`; SQL en mayúsculas; TypeScript con la convención híbrida verificada por ESLint; todo en español; ningún valor embebido; errores con `try/except` y bitácora. Comandos `python`/`pytest` tras `source ~/.venv/bin/activate`.

> **TDD obligatorio.** Cada tarea de implementación sigue rojo → verde → refactor. La verificación indicada es la prueba en verde.

> **Prerrequisito.** `importacion-otorgamientos` archivado. Este change reutiliza `AlmacenLotes`, el protocolo de lote, `VentanaProgreso`, `useConductorTramos`, `lectorArchivos`, `escritorErrores`, `VentanaImportar` y las columnas `id_lote` y `numero_tramo`. La tarea 1.1 lo comprueba.

> **Seguridad de las pruebas.** Las integrales solo revocan privilegios que ellas mismas otorgaron sobre objetos que ellas mismas crearon. Nunca revocan privilegios preexistentes del workspace.

> **Resultados.** JUnit XML por capa en `results/importacion-revocaciones/`.

> **Instalaciones.** Ninguna: SheetJS ya quedó instalado en `importacion-otorgamientos`.

> **Azure (`azure_approval`).** Solo con autorización expresa del humano, después de los gates de `andresFree` (grupo 8).

## Aprobaciones y decisiones del humano

Las del 2026-12-13 y del 2026-12-14 están en `proposal.md`.

| Fecha | Decisión | Dónde se aplica |
|---|---|---|
| 2026-12-14 | Creación de todos los artefactos de este change con `openspec-propose`, con TDD. | Este archivo |

## 1. Preparación

- [ ] 1.1 Comprobar que `importacion-otorgamientos` está archivado y que sus piezas reutilizables existen con el contrato descrito en su `design.md`; revisar estos artefactos contra ese código y registrar cualquier ajuste en la tabla de aprobaciones. Verificar con `openspec list` y con la nota de revisión añadida a esta tarea.
- [ ] 1.2 Añadir a `config/app_properties.json` las rutas `ruta_lote_revocacion_apertura`, `ruta_lote_revocacion_clasificacion`, `ruta_lote_revocacion_confirmacion`, `ruta_lote_revocacion_cierre` y `ruta_validacion_importacion_revocacion`, con su validación. Verificar con las unitarias de configuración en verde.

## 2. Expansión y validación de filas (`grant-revocation`, `grant-file-import`)

- [ ] 2.1 Escribir en rojo las unitarias del servicio de validación de filas de revocación: privilegio directo vigente, no vigente, heredado de grupo, heredado de contenedor, propiedad del objeto, `ALL` con varios directos, `ALL` sin directos, `ALL` en minúsculas, `ALL` más un privilegio específico del mismo par, objeto del plano de control, inventario no consultable y una sola lectura de inventario por par distinto. Verificar con las pruebas en rojo.
- [ ] 2.2 Implementar el servicio sobre `control_accesos/inventario/servicio.py` y la resolución de nombres, devolviendo cada fila de salida con el índice de su fila de entrada. Verificar con 2.1 en verde.
- [ ] 2.3 Escribir en rojo y luego implementar el rechazo de `ALL` en la validación de filas de otorgamiento, con su motivo. Verificar con la unitaria y con las pruebas de `importacion-otorgamientos` sin cambios.
- [ ] 2.4 Escribir en rojo y luego implementar la comprobación del tope sobre los ítems expandidos al abrir el lote de revocación (620 sobre 500 rechazado con ambas cifras; 240 aceptado). Verificar con las unitarias en verde.

## 3. Lote de revocación por tramos (`grant-revocation`, `app-web-api`, `audit-logging`)

- [ ] 3.1 Escribir en rojo las pruebas funcionales del protocolo de lote de revocación con canales simulados: abrir, clasificar por tramos, ejecutar por tramos, cerrar, tramo repetido que no revoca de nuevo, tramo fuera de orden, clasificación incompleta, otro llamante, huella distinta, lote de otorgamiento usado para revocar y al revés, lote caducado, vigencia renovada, apertura sobre el máximo y lote de un ítem en un solo tramo. Verificar con las pruebas en rojo.
- [ ] 3.2 Implementar las cuatro operaciones en `control_accesos/api/rutas_revocacion.py` sobre `AlmacenLotes`, guardando la operación del lote, y `ruta_validacion_importacion_revocacion`. Retirar `ruta_clasificacion_revocacion` y `ruta_confirmacion_revocacion`. Verificar con 3.1 en verde y con las funcionales anteriores de revocación migradas.
- [ ] 3.3 Escribir en rojo y luego mover el evento consolidado de la revocación al cierre del lote, con origen (`grid` o `importacion`), estado final e `id_lote` y `numero_tramo` en los eventos por ítem. Verificar con las unitarias: tres tramos dejan un solo consolidado; lote detenido; lote caducado como incompleto; revocación de un ítem con su consolidado.
- [ ] 3.4 Eliminar `AlmacenPrevisualizaciones` y sus pruebas cuando ninguna ruta lo use. Verificar con una prueba de composición que falla si algún módulo lo importa y con la suite completa en verde.

## 4. Revocar por tramos desde el grid (`revocation-ui`, `operation-progress-ui`)

- [ ] 4.1 Escribir en rojo las pruebas de Vitest de la pantalla: clasificación de 120 pendientes por tramos con avance, diálogo abierto solo al terminar, tramo de clasificación fallido sin diálogo, `VentanaProgreso` al confirmar («50 de 120», «Tramo 2 de 3»), barra indeterminada para una fila, ausencia de la marca «en curso» en las filas, lote detenido con filas «sin ejecutar» de nuevo marcadas. Verificar con las pruebas en rojo.
- [ ] 4.2 Migrar `frontend/src/datos/revocacion.ts`, `revocar/estado.ts` y `PantallaRevocar.tsx` al protocolo de lote con `useConductorTramos` y `VentanaProgreso`. Verificar con 4.1 en verde y con las pruebas existentes del grid y del diálogo adaptadas.

## 5. Modo Importar en Revocar accesos (`revocation-ui`, `grant-file-import`)

- [ ] 5.1 Extraer la tabla común de revisión a `frontend/src/componentes/TablaRevision.tsx` sin cambiar el comportamiento de Otorgar. Verificar con las pruebas de `otorgar/Revision` en verde sin modificarlas.
- [ ] 5.2 Escribir en rojo las pruebas de Vitest del modo Importar de revocación: acción «Importar», explicación de `ALL` en la ventana, advertencia al importar con pendientes en el grid, resumen (filas leídas y privilegios a retirar), tabla con filas expandidas y sus tres estados, expansión sobre el máximo sin revisión, descartar y volver al modo por filtros. Verificar con las pruebas en rojo.
- [ ] 5.3 Implementar `frontend/src/revocar/RevisionImportada.tsx` y la integración con `VentanaImportar` y la validación por tandas. Verificar con 5.2 en verde.
- [ ] 5.4 Escribir en rojo y luego implementar la confirmación de la importación: «Retirar N privilegios», «No» enfocado, confirmación reforzada desde el umbral, deshabilitada sin ejecutables, y el resultado por fila con totales tras ejecutar. Verificar con las pruebas de Vitest en verde.
- [ ] 5.5 Escribir en rojo y luego ampliar `escritorErrores.ts` para las filas expandidas: fila con error tal cual (incluido `ALL`), privilegio bloqueado de un `ALL` con su nombre específico, disponible tras quitar las filas y tras ejecutar. Verificar con Vitest y con una prueba de Playwright que descarga, reimporta y obtiene las mismas filas.
- [ ] 5.6 Prueba de Playwright del flujo completo con el servidor simulado: importar un archivo con filas específicas y filas `ALL` que se expanden en más de 50 privilegios, revisar, confirmar escribiendo la cantidad, ver la barra por tramos y el resultado. Verificar con `npm run pruebas:navegador` en verde.

## 6. Aceptación y documentación

- [ ] 6.1 Escribir o ampliar las pruebas de aceptación 1:1 de `grant-file-import`, `grant-revocation`, `revocation-ui`, `operation-progress-ui`, `app-web-api` y `audit-logging` con los requisitos añadidos y modificados. Verificar con `python -m pytest tests/aceptacion -q --junitxml=results/importacion-revocaciones/aceptacion.xml` en verde.
- [ ] 6.2 Documentar en `README.md` la importación de revocaciones, el comodín `ALL` (qué expande, qué no y cómo cuenta para el tope) y la revocación por tramos. Verificar con la revisión del texto contra los escenarios de las specs, anotada en la tarea.

## 7. Gates de Free

- [ ] 7.1 Crear `tests/integrales/test_importacion_revocaciones_andresfree.py` (marker `free`) con fixtures autocontenidas: expansión real de `ALL` con privilegios directos y heredados sobre objetos propios, fila con privilegio no vigente, lote de más de un tramo con verificación de cada revocación, privilegio otorgado después de la revisión que no se toca, y eventos leídos de la bitácora real con un solo consolidado por lote. Verificar con `python -m pytest -m free tests/integrales/test_importacion_revocaciones_andresfree.py --junitxml=results/importacion-revocaciones/integrales-free.xml` en verde y sin estado residual.
- [ ] 7.2 Añadir el módulo a `MODULOS_FREE_DEL_CHANGE` de `tests/unitarias/test_paridad_integrales_azure.py`. Verificar con la prueba de paridad en rojo solo por el gemelo de Azure ausente.
- [ ] 7.3 **(Acción humana)** Desplegar en `andresFree` y hacer la prueba de uso real sobre objetos de prueba: importar un archivo con filas específicas y `ALL`, revisar, descargar errores, retirar un lote de más de 50 privilegios viendo la barra, detener un lote a mitad, y retirar desde el grid una fila y un lote. Verificar con el resultado en `results/importacion-revocaciones/prueba_uso_real.md` y cada hallazgo convertido en tarea de este change.
- [ ] 7.4 Ejecutar la regresión completa. Verificar con `python -m pytest -q -m "not azure_approval" --junitxml=results/importacion-revocaciones/unitarias.xml`, `npm run pruebas`, `npm run pruebas:navegador` y `npm run lint` en verde.

## 8. Azure (`azure_approval`)

- [ ] 8.1 **(Acción humana)** Autorizar las pruebas en `andresAzureDev`, desplegar la App y entregar por variable de entorno el secreto del service principal de aislamiento. Verificar con la autorización registrada en la tabla de aprobaciones.
- [ ] 8.2 Crear y ejecutar `tests/integrales/test_importacion_revocaciones_andresazuredev.py` (gemelo de 7.1, marker `azure_approval`). Verificar con `integrales-azure.xml` en verde, la prueba de paridad en verde y sin estado residual.
- [ ] 8.3 **(Acción humana)** Prueba de uso real en Azure con los pasos de 7.3 y detener la App al terminar. Verificar con `results/importacion-revocaciones/prueba_uso_real_azure.md` y `databricks apps get` mostrando la App detenida.

## Workflow follow-up

- Validar con `openspec validate importacion-revocaciones --strict` antes de archivar.
- Archivar este change antes de empezar `abac-politicas-consulta`.
