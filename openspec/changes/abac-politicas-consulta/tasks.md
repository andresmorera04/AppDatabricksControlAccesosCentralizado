# Tasks

> **Convenciones.** Las del proyecto: Python con constantes `NOMBRE_CONSTANTE`, variables `snake_case`, clases, funciones y métodos `PascalCase`; SQL en mayúsculas; TypeScript con la convención híbrida verificada por ESLint; todo en español; ningún valor embebido; errores con `try/except` y bitácora. Comandos `python`/`pytest` tras `source ~/.venv/bin/activate`.

> **TDD obligatorio.** Cada tarea de implementación sigue rojo → verde → refactor. La verificación indicada es la prueba en verde.

> **Orden entre changes.** Tercero de cuatro; va después de `importacion-revocaciones` y antes de `abac-politicas-gestion`, que reutiliza su canal, sus modelos y sus lectores.

> **Seguridad de las pruebas.** Las integrales crean su propio esquema, tabla, funciones, etiquetas y políticas, y los destruyen al terminar. Los objetos preexistentes se usan solo en lectura. Este change no escribe políticas desde la App: las de prueba las crea la fixture por SQL.

> **Resultados.** JUnit XML por capa en `results/abac-politicas-consulta/`.

> **Instalaciones y scopes.** Ninguna biblioteca nueva y ningún scope OBO nuevo: basta `sql`.

> **Azure (`azure_approval`).** Solo con autorización expresa del humano, después de los gates de `andresFree` (grupo 8).

## Aprobaciones y decisiones del humano

Las del 2026-12-13 y del 2026-12-14 están en `proposal.md`.

| Fecha | Decisión | Dónde se aplica |
|---|---|---|
| 2026-12-14 | Creación de todos los artefactos de este change con `openspec-propose`, con TDD. | Este archivo |

## 1. Configuración

- [ ] 1.1 Escribir en rojo y luego implementar la validación del bloque `politicas_abac` (`tipos_objeto_admitidos`, `maximo_detalles_por_peticion`, `tabla_governed_tags`, `maximo_politicas_por_objeto`, `maximo_valores_etiqueta`) y de las seis rutas nuevas del bloque `api`. Verificar con `tests/unitarias/test_configuracion_politicas.py` en verde (ausente, no entero, cero, tipo no reconocido).
- [ ] 1.2 Añadir el bloque y las rutas a `config/app_properties.json`. Verificar con la suite de configuración en verde y la App arrancando en local con canales simulados.

## 2. Modelos y canal de políticas (`channel-adapters`)

- [ ] 2.1 Escribir en rojo y luego implementar `control_accesos/politicas/modelos.py` (`PoliticaAbac`, `DetallePolitica`, procedencia, estados de consulta). Verificar con las unitarias de construcción y de igualdad.
- [ ] 2.2 Escribir en rojo las unitarias del delimitado de nombres: nombre simple, con guion, con espacio, con acento grave, con salto de línea rechazado, con delimitador de cierre y texto adicional rechazado, parte vacía rechazada. Implementarlo. Verificar con las pruebas en verde.
- [ ] 2.3 Escribir en rojo las unitarias del canal real con una sesión SQL falsa: sentencia exacta de `SHOW POLICIES` para catálogo, esquema y tabla, de `SHOW EFFECTIVE POLICIES ON TABLE` y de `DESCRIBE POLICY`; lectura de las ocho columnas del listado; clasificación de errores (`POLICY_NOT_FOUND`, objeto inexistente, `PERMISSION_DENIED`, fallo del workspace) sin propagar excepciones. Verificar con las pruebas en rojo.
- [ ] 2.4 Añadir el contrato `CanalPoliticas` a `control_accesos/canales/contratos.py` e implementar `canales/reales/canal_sql_politicas.py` sobre `SesionSqlRemota`. Verificar con 2.3 en verde.
- [ ] 2.5 Implementar el canal simulado con el mismo contrato, incluidos sus fallos configurables. Verificar con una prueba de contrato común que ejecuta los mismos casos contra el real (con sesión falsa) y el simulado.

## 3. Lectores (`abac-policy-inventory`)

- [ ] 3.1 Escribir en rojo las unitarias del lector de `DESCRIBE POLICY` usando las filas reales de `results/spikes-extension-capacidades/s4_abac_solo_sql.json`: filtro con `EXCEPT`, `WHEN` y `MATCH COLUMNS`; máscara con `On Column`; nombres con dos espacios iniciales; orden alterado; propiedad desconocida conservada; propiedad obligatoria ausente → detalle no disponible; partes opcionales vacías. Verificar con las pruebas en rojo.
- [ ] 3.2 Implementar `control_accesos/politicas/lector_politicas.py` (listado según `design.md` D2 y detalle según D3), con procedencia propia o heredada y resultado parcial cuando fallan las heredadas. Verificar con 3.1 en verde y con las unitarias de tabla, esquema y catálogo.
- [ ] 3.3 Escribir en rojo y luego implementar `lector_etiquetas.py`: fuente principal con eliminadas filtradas; respaldo ante `TABLE_OR_VIEW_NOT_FOUND`, falta de permiso y otros fallos, marcado como respaldo y sin registro de error; fallo de ambas fuentes registrado; ausencia recordada por llamante; valores de una etiqueta con su número de columnas; etiqueta sin asignaciones. Verificar con las unitarias en verde.
- [ ] 3.4 Escribir en rojo y luego implementar `lector_funciones.py`: funciones con parámetros y tipos, booleana válida para filtro, no booleana solo para máscara, esquema sin funciones. Verificar con las unitarias en verde.
- [ ] 3.5 Escribir en rojo y luego implementar `servicio.py`: tipos de objeto admitidos, máximo de detalles, detalle a petición (listar no lee detalles), truncado con aviso y registro de fallos en `bitacora_errores` con el usuario llamante. Verificar con las unitarias en verde.

## 4. API (`app-web-api`)

- [ ] 4.1 Escribir en rojo las pruebas funcionales de las seis operaciones con el canal simulado: políticas con procedencia, heredadas fallidas con su estado, objeto sin políticas, tipo no admitido, detalle, detalle no disponible, política que ya no existe, más detalles que el máximo, etiquetas desde la fuente principal y desde el respaldo, valores, funciones, petición sin identidad y ausencia de efectos. Verificar con las pruebas en rojo.
- [ ] 4.2 Implementar `control_accesos/api/rutas_politicas.py`, sus esquemas de entrada y su registro en la composición, con la credencial del usuario y sin respaldo al service principal. Verificar con 4.1 en verde y con una prueba que comprueba que ninguna consulta usa la identidad de la App.

## 5. Navegación y pantalla (`ui-navigation`, `abac-policy-ui`)

- [ ] 5.1 Escribir en rojo y luego añadir la función Políticas ABAC al menú principal y al de hamburguesa, con su explicación y su ruta. Verificar con las pruebas de Vitest de navegación (tres funciones, acceso, entrada destacada).
- [ ] 5.2 Escribir en rojo las pruebas de Vitest de la pantalla: selección en cascada, consulta a nivel de esquema, nombre inexistente, lista con propias y heredadas, dos filtros visibles, orden y filtro por texto, apertura del detalle con carga, detalle no disponible con reintento, los cuatro estados (consultando, sin políticas, no pudo consultarse, sin permiso), heredadas no consultables y ausencia de acciones de escritura. Verificar con las pruebas en rojo.
- [ ] 5.3 Implementar `frontend/src/politicas/` (`PantallaPoliticas`, `SelectorObjetoPolitica`, `TablaPoliticas`, `DetallePolitica`), `datos/politicas.ts` y `datos/tiposPoliticas.ts`, con textos en `textos/es.ts`. Verificar con 5.2 en verde y `npm run lint` limpio.
- [ ] 5.4 Pruebas de accesibilidad y de ancho estrecho (teclado, estados anunciados, nombre, tipo y procedencia visibles en teléfono). Verificar con Vitest y con una prueba de Playwright a ancho de teléfono.
- [ ] 5.5 Prueba de Playwright del flujo completo con el servidor simulado: abrir el módulo desde el menú, elegir una tabla, ver propias y heredadas y abrir un detalle. Verificar con `npm run pruebas:navegador` en verde.

## 6. Aceptación y documentación

- [ ] 6.1 Escribir las pruebas de aceptación 1:1 de `abac-policy-inventory` y `abac-policy-ui`, y ampliar las de `ui-navigation`, `channel-adapters`, `app-web-api` y `app-configuration`. Verificar con `python -m pytest tests/aceptacion -q --junitxml=results/abac-politicas-consulta/aceptacion.xml` en verde.
- [ ] 6.2 Documentar en `README.md` el módulo Políticas ABAC: qué muestra, qué queda fuera, de dónde salen las governed tags (fuente principal y respaldo) y el bloque `politicas_abac`. Verificar que el ejemplo de configuración del README pasa la validación (prueba unitaria que lo carga).

## 7. Gates de Free

- [ ] 7.1 Crear `tests/integrales/test_abac_consulta_andresfree.py` (marker `free`) con fixtures autocontenidas: tabla delta, streaming table y vista materializada con política propia y heredada del esquema, detalle completo de filtro y de máscara comparado con la sentencia de creación, objeto sin políticas, governed tags por la fuente principal, valores asignados, funciones de filtro y de máscara, y el service principal restringido como segundo llamante que no ve lo que no debe. Verificar con `python -m pytest -m free tests/integrales/test_abac_consulta_andresfree.py --junitxml=results/abac-politicas-consulta/integrales-free.xml` en verde y sin estado residual.
- [ ] 7.2 Añadir el módulo a `MODULOS_FREE_DEL_CHANGE` de `tests/unitarias/test_paridad_integrales_azure.py`. Verificar con la prueba de paridad en rojo solo por el gemelo de Azure ausente.
- [ ] 7.3 **(Acción humana)** Desplegar en `andresFree` y hacer la prueba de uso real: abrir el módulo, consultar un catálogo, un esquema y una tabla de prueba con políticas, abrir detalles y consultar un objeto sin políticas. Verificar con el resultado en `results/abac-politicas-consulta/prueba_uso_real.md` y cada hallazgo convertido en tarea de este change.
- [ ] 7.4 Ejecutar la regresión completa. Verificar con `python -m pytest -q -m "not azure_approval" --junitxml=results/abac-politicas-consulta/unitarias.xml`, `npm run pruebas`, `npm run pruebas:navegador` y `npm run lint` en verde.

## 8. Azure (`azure_approval`)

- [ ] 8.1 **(Acción humana)** Autorizar las pruebas en `andresAzureDev`, desplegar la App y entregar por variable de entorno el secreto del service principal de aislamiento. Verificar con la autorización registrada en la tabla de aprobaciones.
- [ ] 8.2 Crear y ejecutar `tests/integrales/test_abac_consulta_andresazuredev.py` (gemelo de 7.1, marker `azure_approval`), que además comprueba el respaldo de governed tags al no existir `system.tags.governed_tags`. Verificar con `integrales-azure.xml` en verde, la prueba de paridad en verde y sin estado residual.
- [ ] 8.3 **(Acción humana)** Prueba de uso real en Azure con los pasos de 7.3 y detener la App al terminar. Verificar con `results/abac-politicas-consulta/prueba_uso_real_azure.md` y `databricks apps get` mostrando la App detenida.

## Workflow follow-up

- Validar con `openspec validate abac-politicas-consulta --strict` antes de archivar.
- Archivar este change antes de empezar `abac-politicas-gestion`.
