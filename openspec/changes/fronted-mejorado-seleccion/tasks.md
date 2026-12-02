# Tasks

> **Convenciones.** Las de `fronted-mejorado-base`: Python con constantes `NOMBRE_CONSTANTE`, variables `snake_case`, clases, funciones y métodos `PascalCase`; TypeScript con la convención híbrida verificada por ESLint; todo en español; ningún valor embebido; errores con `try/except` y bitácora; TDD rojo → verde → refactor en cada tarea de implementación. Comandos `python`/`pytest` tras `source ~/.venv/bin/activate`; comandos `npm`/`npx` dentro de `frontend/`.

> **Prerrequisito.** Este change no se inicia hasta que `fronted-mejorado-base` esté archivado: depende de su API, su frontend, su caché de descubrimiento y su estándar.

> **Resultados.** Cada capa deja su JUnit XML en `results/fronted-mejorado-seleccion/` con los nombres de `design.md` D12. Sin secretos en resultados ni en el repositorio.

> **Instalaciones.** No se prevé ninguna biblioteca nueva. Si surgiera la necesidad, la IA la solicita y justifica antes; solo el humano la aprueba.

> **Azure (`azure_approval`).** Decisión del humano (2026-11-30): las pruebas en `andresAzureDev` son **obligatorias** en este change y se ejecutan **siempre después** de los gates de `andresFree` en verde, nunca antes ni en paralelo. Se repiten en Azure las mismas pruebas integrales de Free (cada módulo `*_andresfree.py` de este change tiene su gemelo `*_andresazuredev.py` con marker `azure_approval`) y se añaden las propias de Azure (segundo llamante real). La ventana de pruebas la abre el humano (despliegue, App arrancada y secretos de los service principals de prueba, que nunca se versionan); fuera de ella la App en Azure permanece detenida. El grupo 9 no se inicia hasta completar el grupo 8, y el change no se archiva sin el grupo 9 completo.

## Aprobaciones y decisiones del humano

Se registra aquí cada aprobación o decisión que cambie el alcance, el diseño o el plan.

| Fecha | Decisión | Dónde se aplica |
|---|---|---|
| 2026-11-30 | Combobox con casillas de selección múltiple, buscador textual y pegado de uno o varios nombres con validación posterior; válidos resaltados e inválidos como borrador con marca de error. | `specs/smart-selector`, `design.md` D7 |
| 2026-11-30 | Separadores aprobados tras el ejemplo: coma, punto y coma, barra vertical, salto de línea y tabulación separan elementos; la barra inclinada se normaliza a punto dentro del nombre; ni el punto ni el espacio separan elementos. | `design.md` D2, grupo 2 |
| 2026-11-30 | Conmutador visible de dos modos («Explorar por catálogo» / «Escribir o pegar nombres») con cambio automático al pegar nombres completos, en lugar de campos que desaparecen sin aviso. | `design.md` D8, grupo 6 |
| 2026-11-30 | Formato estricto del nombre completo: `catalogo.esquema.objeto` para tablas/vistas, volúmenes y modelos de ML; `catalogo.esquema` para esquemas; nombre simple para los demás tipos. | `design.md` D3, tarea 2.3 |
| 2026-11-30 | Tipo de objeto unificado «Tablas / Vistas» que engloba tablas delta, streaming tables, vistas SQL y vistas materializadas. | `design.md` D3 y D10, grupos 1 y 6 |
| 2026-11-30 | Principal mixto: desaparece la elección del tipo de principal; el service principal se muestra como `Client Id (Display Name)`. | `design.md` D5, grupos 4 y 6 |
| 2026-11-30 | Se elimina el rechazo de N a M: N principals × M objetos con los mismos privilegios, siempre que los objetos sean del mismo tipo de objeto; aprobadas sus consecuencias (bloqueo por ítem de privilegios que no aplican a una variante y aviso por límite de ítems). | `design.md` D9, grupo 1 |
| 2026-11-30 | Aprobada la división en tres changes complementarios y evolutivos; este es el segundo. | Orden de desarrollo |
| 2026-11-30 | Aprobado, tras el ejemplo, que cambiar de catálogo o de esquema no descarte los objetos ya elegidos: una misma acción puede reunir objetos de varios esquemas (por ejemplo `ventas.core.clientes` y `ventas.stg.pedidos`). Solo cambiar el tipo de objeto descarta la selección. | `specs/grant-management-ui` (escenario «Cambio del contenedor padre»), `design.md` D8 |
| 2026-11-30 | El propietario de un objeto puede otorgar y revocar sobre él. Al otorgar no requiere cambios: en el plano de datos la interfaz no bloquea por regla propia y decide Unity Catalog con la credencial del llamante. | `specs/grant-management-ui` vigente; sin tareas nuevas |
| 2026-11-30 | Azure obligatorio: primero las pruebas en `andresFree`; después, las mismas pruebas y las propias de Azure en `andresAzureDev`. | Grupo 9, tarea 8.5 |

## 1. Dominio: grupos de tipo, N×M y límite de ítems

- [ ] 1.1 Escribir en rojo `tests/unitarias/test_dominio_grupo_tipo_objeto.py`: el grupo «Tablas / Vistas» contiene los cuatro tipos tabulares, cada otro tipo forma su propio grupo, y la pertenencia no cambia el tipo real ni el plano. Verificar con las pruebas en rojo.
- [ ] 1.2 Implementar `GrupoTipoObjeto` y su correspondencia declarativa con `TipoObjeto` en el dominio. Verificar con `test_dominio_grupo_tipo_objeto.py` en verde.
- [ ] 1.3 Cambiar en rojo la expectativa de las pruebas existentes que afirman el rechazo de N a M (dominio, `pipeline/planificador`, `ui/servicio_solicitud`) y añadir las de N a M de un mismo grupo aceptado, de tipos distintos rechazado con los tipos nombrados, orden de normalización principal → objeto → privilegio y entradas repetidas sin duplicar ítems. Verificar con esas pruebas en rojo.
- [ ] 1.4 Modificar `SolicitudLoteGrant` y `NormalizarAItems`, `planificador.py` y `servicio_solicitud.py` para aceptar N a M de un mismo grupo y conservar los lotes 1 a N y N a 1. Verificar con las pruebas de 1.3 en verde y `python -m pytest tests/unitarias -q -k "lote or planificador or solicitud"` en verde.
- [ ] 1.5 Escribir en rojo `tests/unitarias/test_lote_limite_items.py` (lote dentro del límite aceptado; por encima rechazado con el límite y la cantidad calculada, sin generar ítems) e implementar la aplicación de `limite_items_por_lote` en la entrada del lote. Verificar con las pruebas en verde.
- [ ] 1.6 Escribir en rojo `tests/unitarias/test_matriz_privilegios_por_grupo.py` (unión sin repeticiones para «Tablas / Vistas», sin privilegios ajenos, validación por tipo real intacta, grupo de un solo tipo) e implementar la consulta por grupo en la matriz. Verificar con las pruebas en verde.
- [ ] 1.7 Escribir la prueba funcional `tests/funcionales/test_lote_n_a_m_funcional.py` con canales simulados: lote N a M con resultados parciales, ítem bloqueado por la matriz en una variante, reporte consolidado y eventos por ítem en la bitácora. Verificar con la prueba en verde.

## 2. Separación, normalización y formato de nombres

- [ ] 2.1 Escribir en rojo `tests/unitarias/test_nombres_separacion.py` con los casos de la spec `smart-selector` (separadores mezclados, saltos de línea y tabulaciones, punto que no separa, correo con puntos, nombre con espacios, separadores consecutivos, repetidos con distinta escritura, nombre delimitado con acentos graves que contiene un separador, máximo de nombres por pegado). Verificar con las pruebas en rojo.
- [ ] 2.2 Añadir `seleccion_por_nombres` a `config/app_properties.json` e implementar `SeparadorNombres` y `NormalizadorNombres` (barra inclinada a punto, recorte, acentos graves, forma canónica). Verificar con `test_nombres_separacion.py` en verde.
- [ ] 2.3 Escribir en rojo `tests/unitarias/test_nombres_formato.py` (tres partes para tablas/vistas, volúmenes y modelos; dos para esquemas; una para los demás; parte vacía; mensaje con el formato esperado) e implementar la tabla declarativa de formato por grupo y `ValidadorFormato`. Verificar con las pruebas en verde.
- [ ] 2.4 Documentar en `README.md` los separadores, el formato por tipo y el uso de acentos graves. Verificar con la sección presente y sus ejemplos coincidiendo con los casos de `test_nombres_separacion.py`.

## 3. Resolución de objetos por nombre (`name-resolution`)

- [ ] 3.1 Escribir en rojo `tests/unitarias/test_resolucion_objetos_uc.py` con clientes simulados: resolución en lote por catálogo de tablas/vistas con su tipo real, esquemas, volúmenes y catálogos; catálogo inexistente sin error; objeto de otro tipo como inexistente; consulta parametrizada frente a nombres maliciosos; identificadores entrecomillados. Verificar con las pruebas en rojo.
- [ ] 3.2 Implementar la resolución de objetos de Unity Catalog con la credencial OBO, por lotes de `tamano_lote_resolucion`. Verificar con `test_resolucion_objetos_uc.py` en verde.
- [ ] 3.3 Escribir en rojo `tests/unitarias/test_resolucion_objetos_otros.py` (modelos de ML, external locations, connections y tipos del plano de control contra el listado completo; consulta puntual cuando el listado está truncado) e implementarlo. Verificar con las pruebas en verde.
- [ ] 3.4 Implementar el resultado por nombre (válido, inexistente, formato inválido, ambiguo, no verificable) conservando el orden, con el fallo de un lote aislado y registrado en la bitácora de errores, escribiendo antes en rojo `tests/unitarias/test_resolucion_resultados.py`. Verificar con las pruebas en verde.

## 4. Resolución de principals y etiqueta de service principals

- [ ] 4.1 Escribir en rojo `tests/unitarias/test_resolucion_principales.py` con clientes SCIM simulados: usuario por correo, grupo por nombre, service principal por Client Id y por nombre para mostrar, lista con los tres tipos, principal fuera del tope de listado, nombre ambiguo entre tipos y entre dos service principals, uso de la caché completa sin llamadas adicionales. Verificar con las pruebas en rojo.
- [ ] 4.2 Implementar la resolución de principals sin tipo con la identidad de la App. Verificar con `test_resolucion_principales.py` en verde.
- [ ] 4.3 Escribir en rojo `tests/unitarias/test_etiqueta_service_principal.py` (`Client Id (Display Name)`, sin nombre para mostrar solo el Client Id, búsqueda por ambos) e implementar el presentador único de la etiqueta, usándolo en listados, previsualización y reporte. Verificar con las pruebas en verde y `tests/unitarias/test_ui_presentador.py` actualizado en verde.
- [ ] 4.4 Modificar el descubrimiento de principals para listar los tres tipos a la vez con fallo parcial por tipo y con indicación de truncado, escribiendo antes en rojo los casos en `tests/unitarias/test_ui_descubrimiento_principales.py`. Verificar con las pruebas en verde.

## 5. API de selección

- [ ] 5.1 Definir los esquemas y exponer las operaciones de grupos de tipo con su formato, privilegios por grupo y reglas de selección, escribiendo antes en rojo `tests/funcionales/test_api_grupos_y_reglas.py`. Verificar con las pruebas en verde.
- [ ] 5.2 Exponer las operaciones de resolución de nombres de principals y de objetos, escribiendo antes en rojo `tests/funcionales/test_api_resolucion_nombres.py` (resultados mixtos en orden, máximo por operación, dos llamantes con visibilidad distinta, solo lectura sobre permisos, no verificable distinto de inexistente). Verificar con las pruebas en verde.
- [ ] 5.3 Exponer la búsqueda remota de principals y de objetos para listados truncados, con consulta parametrizada, escribiendo antes en rojo `tests/funcionales/test_api_busqueda_opciones.py`. Verificar con las pruebas en verde.
- [ ] 5.4 Adaptar crear previsualización y confirmar para recibir principals de tipos mixtos y objetos con su tipo real dentro de un grupo, con rechazo de tipos mezclados y del exceso de ítems, escribiendo antes en rojo los casos en `tests/funcionales/test_api_previsualizacion_confirmacion.py`. Verificar con las pruebas en verde.
- [ ] 5.5 Escribir la prueba de contrato de separación: un conjunto común de casos versionado se evalúa con `SeparadorNombres` (pytest) y con el separador del frontend (Vitest) y ambos producen las mismas fichas. Verificar con ambas pruebas en verde sobre el mismo archivo de casos.

## 6. Selector inteligente y pantalla Otorgar accesos

- [ ] 6.1 Implementar el separador del frontend que consume las reglas servidas por el API, con pruebas de Vitest escritas antes sobre el archivo de casos común. Verificar con `npm run pruebas` en verde.
- [ ] 6.2 Implementar `SelectorInteligente`: lista con casillas, marcar visibles, limpiar, búsqueda local y búsqueda remota cuando el listado está truncado, con pruebas escritas antes. Verificar con las pruebas en verde.
- [ ] 6.3 Implementar la entrada por texto y pegado, las fichas con sus estados (validando, válida, con error, ambigua, no verificable) con icono, texto y color del tema, y la validación posterior en lote, con pruebas escritas antes. Verificar con las pruebas en verde y `npm run lint` sin literales de color.
- [ ] 6.4 Implementar la edición en línea de fichas con error, el recuento, «Quitar inválidos», la elección de candidato en fichas ambiguas y el reintento de las no verificables, con pruebas escritas antes. Verificar con las pruebas en verde.
- [ ] 6.5 Implementar el modo de un solo elemento, el uso completo con teclado, los anuncios a tecnologías de apoyo y la virtualización de opciones y fichas, con pruebas escritas antes. Verificar con las pruebas en verde.
- [ ] 6.6 Sustituir en la pantalla Otorgar accesos el control de tipo de principal y la lista de principals por el selector mixto con la etiqueta de service principals, con pruebas escritas antes. Verificar con las pruebas en verde y sin control de tipo de principal en la pantalla.
- [ ] 6.7 Sustituir la lista de tipos de objeto por los grupos (con «Tablas / Vistas»), implementar el conmutador de modos, el cambio automático con aviso, la selección de objetos entre contenedores y la indicación de la variante de cada objeto, con pruebas escritas antes. Verificar con las pruebas en verde.
- [ ] 6.8 Implementar el bloqueo de previsualizar con fichas con error, ambiguas o en validación, y el aviso por exceso de ítems calculado en el navegador, con pruebas escritas antes. Verificar con las pruebas en verde.
- [ ] 6.9 Escribir las pruebas de navegador: pegado real desde el portapapeles por atajo y por menú contextual, cambio automático de modo, corrección de una ficha, flujo N a M completo hasta el reporte y recorrido solo con teclado. Verificar con `npm run pruebas:navegador` en verde y `results/fronted-mejorado-seleccion/frontend-navegador.xml` generado.

## 7. Aceptación y documentación

- [ ] 7.1 Escribir las pruebas de aceptación 1:1 de `smart-selector` y `name-resolution` (`tests/aceptacion/test_aceptacion_smart_selector.py`, `test_aceptacion_name_resolution.py`) y actualizar las de `grant-management-ui`, `batch-grant-operations`, `grant-domain-model` y `privilege-matrix` con los escenarios modificados, añadidos y retirados. Verificar con `python -m pytest tests/aceptacion -q --junitxml=results/fronted-mejorado-seleccion/aceptacion.xml` en verde.
- [ ] 7.2 Actualizar `README.md`: cardinalidades soportadas (N a M de un mismo tipo), tipo unificado «Tablas / Vistas», principal mixto y uso del selector. Verificar con la sección «Cardinalidades soportadas» sin la afirmación de que N a M está fuera de alcance.

## 8. Gates Free

- [ ] 8.1 Crear `tests/integrales/test_ui_resolucion_nombres_andresfree.py` (marker `free`) con fixtures autocontenidas: resolución de una tabla, una vista y una vista materializada reales con su tipo, de un esquema, de un nombre inexistente, de un objeto fuera del tope de listado, y de principals reales de los tres tipos. Verificar con el módulo en verde y sin objetos residuales.
- [ ] 8.2 Crear `tests/integrales/test_ui_lote_n_a_m_andresfree.py` (marker `free`): lote N a M real sobre tablas y vistas de prueba con principals reales, verificación de cada grant, revocación de todo lo otorgado y destrucción de lo creado. Verificar con `python -m pytest tests/integrales -m free -q -k "resolucion_nombres or n_a_m" --junitxml=results/fronted-mejorado-seleccion/integrales-free.xml` en verde y sin grants residuales.
- [ ] 8.3 **(Acción humana)** Desplegar en `andresFree` y hacer la prueba de uso real: pegar listas de tablas y de principals copiadas de una hoja de cálculo, corregir fichas con error, otorgar N a M. Verificar con el resultado en `results/fronted-mejorado-seleccion/prueba_uso_real_free.md` y cada hallazgo convertido en tarea de este change.
- [ ] 8.4 Ejecutar la regresión completa. Verificar con `python -m pytest -q --junitxml=results/fronted-mejorado-seleccion/regresion.xml`, `npm run pruebas`, `npm run pruebas:navegador` y `npm run lint` en verde.
- [ ] 8.5 Añadir los módulos integrales `free` de este change a la lista de `tests/unitarias/test_paridad_integrales_azure.py`. Verificar con la prueba en rojo por los gemelos de Azure aún ausentes y en verde al completar 9.2.

## 9. Azure (`azure_approval`)

- [ ] 9.1 **(Acción humana)** Con el grupo 8 completo, abrir la ventana de pruebas de Azure: desplegar la App en `andresAzureDev`, arrancarla y entregar por variable de entorno el secreto del service principal de aislamiento. Verificar con la apertura registrada en la tabla de aprobaciones y `databricks apps get` operativo durante la ventana.
- [ ] 9.2 Crear y ejecutar `tests/integrales/test_ui_resolucion_nombres_andresazuredev.py` y `test_ui_lote_n_a_m_andresazuredev.py` (marker `azure_approval`) con los mismos casos que sus gemelos de Free, más la resolución con un segundo llamante real de visibilidad distinta. Verificar con `python -m pytest tests/integrales -m azure_approval -q -k "resolucion_nombres or n_a_m" --junitxml=results/fronted-mejorado-seleccion/integrales-azure.xml` en verde, sin estado residual y `test_paridad_integrales_azure.py` en verde.
- [ ] 9.3 **(Acción humana)** Prueba de uso real en Azure con los mismos pasos de 8.3. Verificar con el resultado en `results/fronted-mejorado-seleccion/prueba_uso_real_azure.md` y cada hallazgo convertido en tarea de este change.
- [ ] 9.4 **(Acción humana)** Detener la App en Azure al terminar. Verificar con `databricks apps get` mostrando la App detenida.

## Workflow follow-up

- Archivar este change cuando las pruebas y la revisión del humano estén completas; debe archivarse después de `fronted-mejorado-base` y antes de `fronted-mejorado-revocar`, porque sus deltas modifican requisitos de specs que el primero también toca y el tercero reutiliza el selector.
- Verificar con `openspec validate --strict` antes de archivar.
