# Tasks

> **Convenciones.** Las del proyecto: Python con constantes `NOMBRE_CONSTANTE`, variables `snake_case`, clases, funciones y métodos `PascalCase`; SQL en mayúsculas; TypeScript con la convención híbrida verificada por ESLint; todo en español; ningún valor embebido (todo sale de `config/app_properties.json`); errores con `try/except` y bitácora. Comandos `python`/`pytest` tras `source ~/.venv/bin/activate`.

> **TDD obligatorio.** Cada tarea de implementación sigue rojo → verde → refactor: primero la prueba que falla, después el código mínimo que la pasa, después la limpieza. La verificación indicada en cada tarea es la prueba en verde.

> **Orden entre changes.** Este es el primero de cuatro: `importacion-otorgamientos` → `importacion-revocaciones` → `abac-politicas-consulta` → `abac-politicas-gestion`. Los otros tres reutilizan `VentanaProgreso`, el conductor de tramos, el lector de archivos y `AlmacenLotes`.

> **Seguridad de las pruebas.** Las integrales solo otorgan sobre objetos y principals que ellas mismas crean, y los destruyen al terminar. El secreto del service principal restringido llega por variable de entorno; nunca al repositorio ni a los resultados.

> **Resultados.** Cada capa deja su JUnit XML en `results/importacion-otorgamientos/` con los nombres de `design.md` D10.

> **Instalaciones.** Una sola biblioteca nueva: SheetJS CE 0.20.3 en `frontend/`, que el humano aprueba en la tarea 1.1. La IA no instala nada sin esa aprobación.

> **Azure (`azure_approval`).** `andresAzureDev` solo con autorización expresa del humano, después de los gates de `andresFree` en verde (grupo 12).

## Aprobaciones y decisiones del humano

Se registra aquí cada aprobación o decisión que cambie el alcance, el diseño o el plan. Las del 2026-12-13 y del 2026-12-14 están en `proposal.md`.

| Fecha | Decisión | Dónde se aplica |
|---|---|---|
| 2026-12-14 | Creación de todos los artefactos de este change con `openspec-propose`, con TDD. | Este archivo |

## 1. Dependencia y lectura en un navegador real

- [ ] 1.1 **(Acción humana)** Aprobar la instalación de SheetJS CE 0.20.3 en `frontend/` desde `https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz` (nunca el paquete `xlsx` de npm). Verificar con la aprobación registrada en la tabla de arriba y, tras instalar, con `frontend/package.json` y `package-lock.json` apuntando a esa URL y `npm audit` sin vulnerabilidades altas de esa dependencia.
- [ ] 1.2 Escribir en rojo la prueba de Playwright `frontend/e2e/lectura-archivos.spec.ts`, que carga en Chromium, a través del empaquetado de Vite, los 9 archivos de `spikes/extension_capacidades/excel/archivos_prueba/` y compara las filas leídas con las esperadas (incluidos los tres `.xlsx` guardados por Excel, la fila con `ñ`, comillas y separadores, y las 500 filas). Verificar con la prueba en rojo por la ausencia del lector.
- [ ] 1.3 Implementar `frontend/src/importacion/lectorArchivos.ts` (import dinámico de SheetJS, `TextDecoder('utf-8')` para CSV, detección de separador, BOM y salto, primera hoja con el encabezado exacto, valor mostrado de cada celda, filas vacías omitidas). Verificar con la prueba de 1.2 en verde y con las unitarias de Vitest de cada regla de `grant-file-import` (encabezado exacto, columna `motivo` admitida, orden distinto, hoja inexistente, archivo sin filas, tipo no admitido).
- [ ] 1.4 Anotar en `results/importacion-otorgamientos/lectura_navegador.md` el resultado de 1.2 por archivo y el tamaño del trozo de SheetJS en el empaquetado. Verificar que el trozo solo se descarga al abrir «Importar» (prueba de Playwright que cuenta las peticiones).

## 2. Configuración

- [ ] 2.1 Escribir en rojo y luego implementar la validación de `tamano_tramo_confirmacion` (entero ≥ 1, no mayor que `limite_items_por_lote`) y de las rutas nuevas del bloque `api`. Verificar con `tests/unitarias/test_configuracion_lotes.py` en verde (valor ausente, cero, negativo, no entero, mayor que el tope).
- [ ] 2.2 Actualizar `config/app_properties.json`: `limite_items_por_lote` a 500, `tamano_tramo_confirmacion` 50, rutas `ruta_lote_apertura`, `ruta_lote_previsualizacion`, `ruta_lote_confirmacion`, `ruta_lote_cierre`, `ruta_validacion_importacion` y `ruta_reglas_lote`. Verificar con la suite de configuración en verde y con la prueba de aceptación de `app-configuration` del escenario «Valores entregados con el change».
- [ ] 2.3 Implementar la operación `ruta_reglas_lote` (tope, tamaño de tramo y máximo de filas por validación). Verificar con la prueba funcional del API y con que ningún valor numérico de lote aparece en `frontend/src` (`grep` en la prueba de aceptación).

## 3. Dominio: lote por lista de ítems y tramos (`batch-grant-operations`)

- [ ] 3.1 Escribir en rojo las unitarias del planificador para un lote por lista de ítems: orden conservado, ítems repetidos unidos, tipos y planos distintos, lista vacía, lista sobre el límite. Verificar con las pruebas en rojo.
- [ ] 3.2 Implementar la entrada por lista de ítems en `control_accesos/pipeline/planificador.py` sin tocar la del producto cruzado. Verificar con 3.1 en verde y con las pruebas existentes de `batch-grant-operations` sin cambios.
- [ ] 3.3 Escribir en rojo y luego implementar la partición en tramos (120 → 50, 50, 20; 50 → un tramo; orden de planificación) y el reporte consolidado de un lote por tramos (completo, detenido, con un tramo fallido). Verificar con `tests/unitarias/test_lote_tramos.py` en verde.
- [ ] 3.4 Limitar la regla «N a M de un solo tipo» al producto cruzado. Verificar con la prueba del escenario «Lote por lista de ítems con tipos distintos» y con la de «Lote N a M con tipos distintos» aún en verde.

## 4. Almacén de lotes (`AlmacenLotes`)

- [ ] 4.1 Escribir en rojo las unitarias de `control_accesos/api/almacen_lotes.py` con reloj inyectado: abrir, previsualizar tramos, lote no confirmable con tramos sin clasificar, ejecutar en orden, tramo fuera de orden, tramo repetido que devuelve el resultado guardado, dos ejecuciones simultáneas del mismo tramo (hilos), huella distinta, otro llamante, vigencia deslizante, lote caducado, tope por llamante, cierre y rechazo posterior. Verificar con las pruebas en rojo.
- [ ] 4.2 Implementar `AlmacenLotes` según `design.md` D2, sin guardar credenciales. Verificar con 4.1 en verde y con una prueba que inspecciona que ninguna entrada contiene el token del llamante.
- [ ] 4.3 Implementar el aviso de lote caducado con tramos pendientes (retrollamada al purgar). Verificar con la unitaria que comprueba que la retrollamada recibe el lote con sus procesados.

## 5. API (`app-web-api`)

- [ ] 5.1 Escribir en rojo las pruebas funcionales de `ruta_validacion_importacion` con los canales simulados: resultados en orden, principal inexistente, nombre ambiguo, privilegio no válido para el tipo, celda vacía, tipo vacío identificable, tipo vacío ambiguo, tipo indicado que no corresponde, tipo no reconocido, objeto no visible para el llamante, no verificable, petición sobre el máximo y ausencia de efectos. Verificar con las pruebas en rojo.
- [ ] 5.2 Implementar `control_accesos/api/rutas_importacion.py` y el servicio de validación de filas reutilizando `control_accesos/seleccion/` y la matriz, resolviendo una vez cada nombre distinto y registrando los fallos de servicio en `bitacora_errores`. Verificar con 5.1 en verde.
- [ ] 5.3 Escribir en rojo las pruebas funcionales del protocolo de lote (abrir por producto cruzado y por lista, previsualizar tramo, ejecutar tramo, cerrar) con todos los rechazos de la spec: límite, previsualización incompleta, otro llamante, huella distinta, sin la marca de la interfaz, lote caducado, reinicio. Verificar con las pruebas en rojo.
- [ ] 5.4 Implementar las cuatro operaciones en `control_accesos/api/rutas_otorgamiento.py` sobre `AlmacenLotes`, con revalidación por tramo, comprobación de objetos no disponibles por tramo e invalidación del inventario. Retirar `ruta_previsualizacion` y `ruta_confirmacion`. Verificar con 5.3 en verde y con las pruebas funcionales anteriores de otorgamiento migradas al protocolo nuevo.
- [ ] 5.5 Prueba funcional de duración: un lote de 500 ítems con canales simulados nunca procesa más de `tamano_tramo_confirmacion` ítems por petición. Verificar con la prueba en verde.

## 6. Bitácora (`audit-logging`)

- [ ] 6.1 Escribir en rojo y luego añadir `id_lote` y `numero_tramo` a `COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS` y al escritor de eventos por ítem. Verificar con las unitarias de DDL (`ALTER TABLE ... ADD COLUMNS` idempotente) y con que los eventos anteriores se leen con esos campos sin valor.
- [ ] 6.2 Escribir en rojo y luego implementar el evento consolidado del lote de otorgamiento (origen, planificados, procesados, totales y estado `completo`, `detenido` o `incompleto`), escrito al cerrar y al caducar. Verificar con las unitarias de los tres estados.
- [ ] 6.3 Prueba de que la validación de filas no escribe eventos por fila y de que un fallo de servicio va a `bitacora_errores` con el usuario llamante. Verificar con la prueba en verde.

## 7. Marca: aspecto de la barra (`ui-branding`)

- [ ] 7.1 Escribir en rojo las unitarias de `marca_visual.barra_progreso`: bloque ausente, atributos parciales, color por rol, color hexadecimal, color inválido, forma y animación no admitidas, alto fuera de rango, atributo desconocido. Verificar con las pruebas en rojo.
- [ ] 7.2 Implementar la validación y la resolución en `control_accesos/marca/` y su entrega por la operación de marca. Verificar con 7.1 en verde y con `tests/unitarias/test_api_composicion_marca.py` ampliada.
- [ ] 7.3 Publicar las variables `--barra-progreso-*` en `frontend/src/tema/aplicarTema.ts` y sus tipos. Verificar con las pruebas de Vitest del tema y con `npm run lint` sin colores literales.

## 8. Ventana de progreso y conductor de tramos (`operation-progress-ui`)

- [ ] 8.1 Escribir en rojo las pruebas de Vitest de `VentanaProgreso`: etiqueta, modo determinado con conteo, tramo y porcentaje, modo indeterminado, no se cierra con Escape ni pulsando fuera, foco retenido, «Detener después de este tramo» solo con más de un tramo, estado de fallo con «Reintentar» y «Detener», `role="progressbar"` con sus valores, anuncio `aria-live`, movimiento reducido y datos ocultos según la marca. Verificar con las pruebas en rojo.
- [ ] 8.2 Implementar `frontend/src/componentes/VentanaProgreso.tsx` sobre `@radix-ui/react-dialog`, con textos en `frontend/src/textos/es.ts` y estilos solo por variables del tema. Verificar con 8.1 en verde y `npm run lint` limpio.
- [ ] 8.3 Escribir en rojo y luego implementar `frontend/src/datos/conductorTramos.ts`: tramos en serie, acumulación de resultados, detener después del tramo en curso, fallo de un tramo, reintento, detener tras fallo, aviso `beforeunload` solo con un lote en curso. Verificar con las pruebas de Vitest en verde.

## 9. Otorgar por tramos en el modo manual (`grant-management-ui`)

- [ ] 9.1 Escribir en rojo las pruebas de Vitest de la pantalla: previsualización de 120 ítems que muestra las 120 filas en una sola tabla, tabla ausente hasta el último tramo, tramo de previsualización fallido sin revisión parcial, «Preparando la revisión», una sola confirmación para tres tramos, lote de 50 en una petición con barra indeterminada, lote detenido con ítems «sin ejecutar» y aviso de lote incompleto. Verificar con las pruebas en rojo.
- [ ] 9.2 Migrar `frontend/src/datos/otorgamiento.ts` y `PantallaOtorgar.tsx` al protocolo de lote con el conductor de tramos y `VentanaProgreso`; retirar el texto «Otorgando…». Verificar con 9.1 en verde y con las pruebas existentes de la pantalla adaptadas.
- [ ] 9.3 Añadir a `Revision.tsx` el estado «sin ejecutar» y el aviso de lote incompleto. Verificar con las pruebas de Vitest del reporte.

## 10. Modo Importar (`grant-management-ui`, `grant-file-import`)

- [ ] 10.1 Escribir en rojo las pruebas de Vitest de `VentanaImportar`: apertura, encabezado exigido visible, archivo rechazado con su motivo y ventana abierta, archivo sobre el tope, cancelación que conserva la selección manual, progreso «Validando el archivo». Verificar con las pruebas en rojo.
- [ ] 10.2 Implementar `frontend/src/importacion/VentanaImportar.tsx` y la validación por tandas con el conductor. Verificar con 10.1 en verde.
- [ ] 10.3 Escribir en rojo y luego implementar la revisión alimentada por la importación: resumen (archivo, leídas, válidas, con error, repetidas), selectores sustituidos, descartar, estado «error de validación», confirmación deshabilitada sin ejecutables, quitar filas con errores y aviso al navegar con una importación sin confirmar. Verificar con las pruebas de Vitest en verde.
- [ ] 10.4 Escribir en rojo y luego implementar `frontend/src/importacion/escritorErrores.ts` y la acción «Descargar errores»: mismo formato que el original, columna `motivo`, separador, BOM y salto conservados en CSV, disponible tras quitar las filas y tras ejecutar, no ofrecida sin errores. Verificar con Vitest y con una prueba de Playwright que descarga el archivo, lo vuelve a importar y obtiene las mismas filas.
- [ ] 10.5 Prueba de Playwright del flujo completo con el servidor simulado: importar un archivo de 120 filas con objetos de tres tipos, revisar, confirmar, ver la barra avanzar por tres tramos y el reporte único. Verificar con `npm run pruebas:navegador` en verde.

## 11. Aceptación, documentación y gates de Free

- [ ] 11.1 Escribir las pruebas de aceptación 1:1 de `grant-file-import` y `operation-progress-ui`, y ampliar las de `grant-management-ui`, `batch-grant-operations`, `app-web-api`, `app-configuration`, `ui-branding` y `audit-logging` con los requisitos añadidos y modificados. Verificar con `python -m pytest tests/aceptacion -q --junitxml=results/importacion-otorgamientos/aceptacion.xml` en verde y un escenario por prueba.
- [ ] 11.2 Documentar en `README.md` el modo Importar (formato del archivo, reglas de CSV y Excel, archivo de errores), los tramos, la ventana de progreso y su configuración en `marca_visual.barra_progreso`. Verificar que el ejemplo de configuración del README pasa la validación de marca (prueba unitaria que lo carga).
- [ ] 11.3 Crear `tests/integrales/test_importacion_otorgamientos_andresfree.py` (marker `free`) con fixtures autocontenidas: validación real de filas (principal y objeto existentes, inexistentes y no visibles para el service principal restringido), lote por lista con una tabla y un SQL warehouse, lote de más de un tramo con verificación de cada ítem y eventos leídos de la bitácora real con `id_lote`, `numero_tramo` y el evento consolidado. Verificar con `python -m pytest -m free tests/integrales/test_importacion_otorgamientos_andresfree.py --junitxml=results/importacion-otorgamientos/integrales-free.xml` en verde y sin estado residual.
- [ ] 11.4 Añadir el módulo a `MODULOS_FREE_DEL_CHANGE` de `tests/unitarias/test_paridad_integrales_azure.py`. Verificar con la prueba de paridad en rojo solo por el gemelo de Azure ausente.
- [ ] 11.5 **(Acción humana)** Ejecutar la inicialización de persistencia en `andresFree` (columnas `id_lote` y `numero_tramo`) y desplegar la App. Verificar con `DESCRIBE` de `bitacora_eventos` mostrando las dos columnas y la App en ejecución.
- [ ] 11.6 **(Acción humana)** Prueba de uso real en `andresFree`: importar los archivos de prueba desde la App desplegada (deuda de S2), importar un lote de más de 50 filas sobre objetos de prueba, ver la barra por tramos, detener un lote después de un tramo, descargar errores y reimportarlos, y cambiar un color de la barra en el archivo de propiedades reiniciando la App. Verificar con el resultado en `results/importacion-otorgamientos/prueba_uso_real.md` y cada hallazgo convertido en tarea de este change.
- [ ] 11.7 Ejecutar la regresión completa. Verificar con `python -m pytest -q -m "not azure_approval" --junitxml=results/importacion-otorgamientos/unitarias.xml`, `npm run pruebas`, `npm run pruebas:navegador` y `npm run lint` en verde.

## 12. Azure (`azure_approval`)

- [ ] 12.1 **(Acción humana)** Autorizar las pruebas en `andresAzureDev`, ejecutar la inicialización de persistencia en `control_dev`, desplegar la App y entregar por variable de entorno el secreto del service principal de aislamiento. Verificar con la autorización registrada en la tabla de aprobaciones.
- [ ] 12.2 Crear y ejecutar `tests/integrales/test_importacion_otorgamientos_andresazuredev.py` (gemelo de 11.3, marker `azure_approval`). Verificar con `integrales-azure.xml` en verde, la prueba de paridad en verde y sin estado residual.
- [ ] 12.3 **(Acción humana)** Prueba de uso real en Azure con los pasos de 11.6 y detener la App al terminar. Verificar con `results/importacion-otorgamientos/prueba_uso_real_azure.md` y `databricks apps get` mostrando la App detenida.

## Workflow follow-up

- Validar con `openspec validate importacion-otorgamientos --strict` antes de archivar.
- Archivar este change antes de empezar `importacion-revocaciones`.
