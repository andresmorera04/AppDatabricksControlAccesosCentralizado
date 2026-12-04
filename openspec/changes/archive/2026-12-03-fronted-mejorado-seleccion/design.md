# Design

## Context

Motivación y alcance: ver `proposal.md`. Este change parte de lo que entrega `fronted-mejorado-base` (API en `control_accesos/api/`, frontend React en `frontend/`, marca, navegación, caché de descubrimiento, estado de confirmación en memoria y estándar de TypeScript). Estado observado en el código que este change modifica:

- **Tipos de objeto:** `TipoObjeto` declara por separado `TABLA_DELTA`, `STREAMING_TABLE`, `VISTA_MATERIALIZADA` y `VISTA_SQL`. El canal SQL usa la misma palabra clave (`TABLE`) para tabla delta y vista SQL; la matriz declara privilegios distintos por variante. `descubrimiento_uc.py` ya clasifica el `table_type` del workspace a la variante del dominio (`TABLE_TYPE_A_TIPO_OBJETO`, `_TipoTabla`).
- **Principals:** `DescubridorPrincipales` lista por SCIM con la identidad de la App y ya conserva `nombre_mostrable` y `app_id` de los service principals; la operación de listado exige un `TipoPrincipal` elegido.
- **Límite de descubrimiento:** `limite_opciones_descubrimiento` (500) trunca los listados; hoy un elemento fuera de ese tope no puede elegirse.
- **Cardinalidad:** el rechazo de N a M está en `SolicitudLoteGrant.__post_init__` y `SolicitudGrant.CrearDesdeConjuntos` (`dominio/modelos.py`) y en `ui/servicio_solicitud.py`; `pipeline/planificador.py` lo hereda del dominio (detalle en la revisión de más abajo).
- **Límite de lote:** `limite_items_por_lote` (200) existe en la configuración pero solo lo usa la agregación del reporte; ninguna entrada lo aplica como tope de la solicitud.
- **Selección de objetos:** la interfaz (el reductor de `frontend/src/otorgar/seleccion.ts`) descarta los objetos elegidos al cambiar de catálogo o esquema; no se pueden reunir objetos de varios esquemas en una selección.

Decisiones del humano que fijan el alcance (2026-11-30): separadores y conmutador de modos aprobados tras el ejemplo; regla N×M con un único tipo de objeto; opción de un solo selector reutilizable.

### Estado observado tras archivar `fronted-mejorado-base` (revisión del 2026-12-01)

Este diseño se escribió antes de implementar `fronted-mejorado-base`. Contrastado con el código ya fusionado (commit `e7458b2`), las decisiones D1 a D12 siguen vigentes; cambian o se precisan estos puntos de partida, que prevalecen sobre la lista anterior cuando difieran:

- **El estado de la selección vive en el navegador, no en el controlador.** `frontend/src/otorgar/seleccion.ts` guarda `tipoPrincipal`, `catalogo`, `esquema`, `objetos` y `privilegios`; su reductor `reducirSeleccion` es quien descarta los principals al cambiar el tipo de principal y los objetos al cambiar de catálogo o de esquema, y `seleccionParaApi` aplica un único tipo a todos los principals. El controlador de Python se compone por petición y solo despacha listados. Por tanto D8 (selección entre contenedores) y D5 (principal mixto) se implementan sobre todo en `seleccion.ts`, `PantallaOtorgar.tsx` y sus pruebas.
- **El cuerpo de previsualización ya admite un tipo por principal.** `control_accesos/api/esquemas.py` declara `tipo` en cada principal y en cada objeto; recibir principals de tipos mixtos y objetos con su tipo real no exige cambiar la forma del cuerpo, solo sus validaciones (un único grupo de tipo y el límite de ítems).
- **El listado de principals exige hoy el tipo.** La operación de principals recibe `tipo_principal` obligatorio y la clave de la caché compartida lo incluye (`rutas_descubrimiento.py`). El listado mixto de D11 cambia ese parámetro y esa clave; la operación de tipos de principal (`ruta_tipos_principal`) deja de usarla la interfaz y se retira junto con su ruta y su consulta del frontend.
- **Las rutas del API son configuración.** Cada operación toma su ruta de `api.ruta_*` en `config/app_properties.json` y el frontend las refleja en `frontend/src/configuracion/rutasApi.ts`. Las operaciones nuevas de D11 añaden su `ruta_*` en ambos lugares; ninguna ruta se escribe en el código.
- **Hoy no existe ningún indicador de truncado.** `DescubridorUc` y `DescubridorPrincipales` recortan en silencio al tope `limite_opciones_descubrimiento`. D6 exige que los descubridores informen del recorte y que los esquemas de respuesta de los listados (principals y objetos) lo transporten.
- **El rechazo de N a M está en cuatro lugares de Python, no en tres:** `SolicitudLoteGrant.__post_init__` y `SolicitudGrant.CrearDesdeConjuntos` (ambos en `dominio/modelos.py`), y `ui/servicio_solicitud.py`; `pipeline/planificador.py` y `pipeline/pipeline_grants.py` no lo comprueban por sí mismos, pero lo documentan y lo heredan del dominio. También lo afirman pruebas del frontend (`seleccion.test.ts`, `PantallaOtorgar.seleccion.test.tsx`, `PantallaOtorgar.revision.test.tsx`, `e2e/otorgar.spec.ts`) y textos de `frontend/src/textos/es.ts`.
- **Componentes de selección existentes.** `fronted-mejorado-base` entregó `SeleccionMultiple` y `SeleccionUnica` (`frontend/src/componentes/`) sobre Radix y `@tanstack/react-virtual`. `SelectorInteligente` (D7) los sustituye en la pantalla Otorgar accesos reutilizando esas mismas primitivas; no hace falta ninguna biblioteca nueva.
- **Modo simulado.** Las pruebas de navegador arrancan `control_accesos.api.servidor_local:CrearAplicacionLocalSimulada`, que usa `DescubrimientoSimulado` (`control_accesos/api/simulados.py`). Las operaciones nuevas (resolución, búsqueda, grupos, listado mixto con truncado) necesitan su contraparte simulada o las pruebas de navegador de este change no pueden ejecutarse.
- **Directorio de informes del frontend.** Vitest y Playwright escriben en `results/<change>/` según la variable de entorno `CHANGE_ACTIVO`, cuyo valor por defecto sigue siendo `fronted-mejorado-base`. Este change la fija a `fronted-mejorado-seleccion` al ejecutar y actualiza el valor por defecto.
- **Nombre de la clase de la matriz.** La clase real es `ConsultoraMatrizPrivilegios` (`control_accesos/matriz/consultora.py`); donde D10 dice `ConsultoraMatriz` se refiere a ella.
- **Paridad de Azure.** `tests/unitarias/test_paridad_integrales_azure.py` mantiene la lista `MODULOS_FREE_DEL_CHANGE`; es donde la tarea 8.5 añade los módulos de este change.
- **Deltas frente a las specs vigentes.** Comprobado que los requisitos que este change modifica conservan en las specs principales el mismo nombre y los mismos escenarios que tenían al redactar los deltas: archivar este change no pierde ningún escenario introducido por `fronted-mejorado-base`.

## Goals / Non-Goals

**Goals:**

- Un único componente de selección, reutilizable por principals y objetos y, en el change siguiente, por la pantalla de revocación.
- Que la lógica de separación, normalización, formato y validación viva en Python y esté cubierta por pruebas unitarias; el navegador solo presenta.
- Validación por nombre que no dependa del tope de los listados y que no revele objetos invisibles para el llamante.
- Admitir N×M sin debilitar ninguna comprobación por ítem (matriz, autoridad del llamante, verificación).

**Non-Goals:**

- Revocación e inventario de privilegios (change `fronted-mejorado-revocar`).
- Cambiar los cuatro tipos tabulares del dominio, sus privilegios o sus instrucciones SQL.
- Admitir objetos de tipos distintos en una misma acción de la interfaz.
- Importación de archivos (CSV, Excel) como entrada; solo texto escrito o pegado.
- Autocompletado de nombres parciales contra todo el metastore.

## Decisions

### D1. Reparto de responsabilidades: Python decide, el navegador presenta

```
 texto pegado                                   servidor (Python)
 +--------------------+   nombres + tipo    +--------------------------------+
 | selector (React)   | ------------------> | SeparadorNombres               |
 | - fichas inmediatas|                     | NormalizadorNombres            |
 | - estado visual    | <------------------ | ValidadorFormato (por tipo)    |
 +--------------------+  resultado por nombre| ResolutorNombres (workspace)   |
                                            +--------------------------------+
```

- El navegador separa el texto para pintar las fichas de inmediato, pero el servidor **vuelve a separar, normalizar y validar** el texto original: el resultado del servidor es el autoritativo. Las reglas de separación se sirven desde la configuración por el API para que ambas partes usen las mismas; una prueba de contrato verifica que el separador del navegador y el del servidor producen las mismas fichas sobre un conjunto común de casos.
- **Por qué:** la interfaz no es frontera de confianza y la lógica debe poder probarse con TDD en pytest. **Alternativa descartada:** separar solo en el navegador (duplica la regla sin garantía de coincidencia y deja sin validar las entradas construidas fuera de la interfaz).

### D2. Separadores y normalización

Atributos nuevos en `config/app_properties.json`:

```json
"seleccion_por_nombres": {
  "separadores_de_elementos": [",", ";", "|", "\n", "\t"],
  "separadores_de_partes": [".", "/"],
  "maximo_nombres_por_pegado": 200,
  "tamano_lote_resolucion": 50
}
```

- Separan elementos: coma, punto y coma, barra vertical, salto de línea (incluido `\r\n`) y tabulación. El espacio interior no separa.
- Dentro de un elemento, la barra inclinada es separador de partes equivalente al punto y se normaliza a punto. Solo se aplica a los tipos con nombre de varias partes; en un nombre de una sola parte no se interpreta.
- Normalización: recorte de espacios exteriores, eliminación de acentos graves delimitadores por parte, comparación sin distinguir mayúsculas y minúsculas (coherente con el requisito vigente de normalización de identificadores del dominio). Para principals no se aplica separación por partes: el correo o el nombre se toma completo.
- Deduplicación por nombre canónico.

### D3. Formato por tipo y grupo de tipos

Tabla declarativa (dato, no lógica dispersa) con la cantidad de partes exigida:

| Tipo o grupo | Partes | Forma |
|---|---|---|
| Tablas / Vistas, volumen, modelo de ML | 3 | `catalogo.esquema.objeto` |
| Esquema | 2 | `catalogo.esquema` |
| Catálogo, external location, connection | 1 | nombre |
| Cómputo clásico, cómputo serverless, SQL warehouse, Databricks App, uso de token | 1 | nombre |

**Grupo de tipos (`GrupoTipoObjeto`):** nueva enumeración del dominio que agrupa tipos para la selección y para la regla de un único tipo por solicitud. `TABLAS_VISTAS` contiene los cuatro tipos tabulares; cada uno de los demás tipos forma su propio grupo. `TipoObjeto` no cambia: canales, matriz por tipo, palabras clave SQL y bitácoras siguen operando con el tipo real. El API expone grupos a la interfaz; la interfaz nunca envía «Tablas / Vistas» como tipo de un objeto, sino el tipo real de cada objeto resuelto.

- **Alternativa descartada:** fusionar los cuatro tipos en un solo `TipoObjeto` (rompería la matriz por variante, las instrucciones del canal SQL y la compatibilidad de los datos ya registrados en bitácora).

### D4. Resolución de objetos por nombre

Servicio `ResolutorNombres` con una estrategia por familia de tipo, siempre por lotes de tamaño `tamano_lote_resolucion`:

- **Tablas / Vistas:** con la credencial OBO del llamante, una consulta por catálogo a `information_schema.tables` filtrando por los pares (esquema, tabla) pedidos; el `table_type` devuelto se clasifica con `TABLE_TYPE_A_TIPO_OBJETO`. Un catálogo inexistente o invisible hace inexistentes todos sus nombres, sin error.
- **Esquemas:** `information_schema.schemata` del catálogo. **Catálogos:** listado de catálogos visibles.
- **Volúmenes:** `information_schema.volumes`. **Modelos de ML, external locations y connections:** comparación contra el listado completo con OBO (modelos: un `registered_models.list` por esquema pedido; external locations: `SHOW EXTERNAL LOCATIONS`; connections: `connections.list`).
- **Plano de control (cómputo, warehouses, Apps, tokens):** comparación por nombre o por id contra el listado del descubridor de control, que la composición construye sin tope para esta comprobación.
- **Precisión de implementación (2026-12-02):** los listados de la resolución se piden siempre sin tope, de modo que nunca quedan truncados; sustituye a la «consulta puntual cuando el listado está truncado» de la versión anterior de este punto, con el mismo efecto exigido por la spec (la existencia no depende del límite de los listados de la interfaz).
- **Visibilidad:** como toda consulta de Unity Catalog va con OBO, lo que el llamante no ve resulta inexistente; no se distingue «no existe» de «no visible» (requisito de `name-resolution`).
- **Fallos:** un error del workspace marca como «no verificable» los nombres del lote afectado y se registra en la bitácora de errores; los demás lotes siguen.
- Los identificadores se entrecomillan con el mismo mecanismo del descubridor (`_Entrecomillar`) y los valores se pasan como parámetros de la consulta, nunca concatenados, para impedir inyección por un nombre pegado.

### D5. Resolución de principals sin tipo

- Con la identidad de la App (como el descubrimiento SCIM actual), por cada nombre: usuarios por `userName`, grupos por `displayName`, service principals por `applicationId` y por `displayName`, mediante filtros SCIM de igualdad. Cuando la caché de principals del servidor (de `fronted-mejorado-base`) contiene el listado completo y no truncado, se resuelve contra ella sin llamadas adicionales.
- Un nombre con más de un candidato (por ejemplo, un grupo y un service principal con el mismo nombre, o dos service principals homónimos) se devuelve como **ambiguo** con sus candidatos; la interfaz obliga a elegir.
- El identificador estable sigue siendo el actual: `userName`, nombre del grupo y `application_id`. La etiqueta `Client Id (Display Name)` la construye un único presentador en Python y la consumen lista, fichas, previsualización y reporte.

### D6. Búsqueda remota para listados truncados

Las operaciones de listado devuelven, junto a las opciones, si el listado quedó truncado. Cuando lo está, el selector consulta una operación de búsqueda con el texto escrito (con espera breve tras la última pulsación, configurable) que filtra en el workspace: SCIM con filtro de contenido para principals; `LIKE` parametrizado sobre `information_schema` para objetos de Unity Catalog. Cuando el listado no está truncado, el filtrado ocurre en el navegador sin peticiones.

**Precisión de implementación (2026-12-02, tarea 5.3):** la espera tras la última pulsación y la longitud mínima del texto se leen del bloque `busqueda_remota` de `config/app_properties.json` (`milisegundos_espera`, `longitud_minima_texto`); el servidor rechaza un texto más corto. En `LIKE` los comodines del texto se escapan con `!` (cláusula `ESCAPE '!'`) para evitar la ambigüedad de la barra invertida en los literales de Databricks SQL. La búsqueda de modelos de ML, external locations, connections, catálogos y objetos del plano de control filtra su listado completo. El listado de objetos acepta un `grupo` en lugar de `tipo_objeto`, de modo que «Tablas / Vistas» lista sus cuatro variantes con el tipo real de cada objeto. Un listado de principals con fallos parciales no se guarda en la caché. La operación de reglas de selección también sirve esos dos valores (`milisegundos_espera_busqueda`, `longitud_minima_busqueda`) para que el frontend los tome del API (tarea 6.2).

### D7. Componente de selector

- Un componente `SelectorInteligente` parametrizado por: fuente de opciones, operación de resolución, modo (uno o varios), etiqueta y agrupación de opciones. Se construye sobre las primitivas accesibles y la lista virtualizada aprobadas en `fronted-mejorado-base`.
- Estados de ficha: `validando`, `valida`, `con_error` (con motivo: inexistente o formato), `ambigua` (con candidatos), `no_verificable` (con reintento). Cada estado tiene icono, texto y color tomados del tema (roles `exito`, `error`, `advertencia`); nunca solo color.
- Edición en línea de la ficha con error (clic o tecla de edición), recuento «N válidos · M con error», acción «Quitar inválidos», región de anuncios para tecnologías de apoyo.
- Las fichas elegidas por casilla nacen válidas (provienen de un listado del workspace) y no se revalidan.
- Las pruebas del componente (Vitest) usan un servidor simulado; las de navegador (Playwright) cubren el pegado real desde el portapapeles, incluido el menú contextual.

### D8. Modos de selección de objetos y selección entre contenedores

- Conmutador visible de dos modos para los grupos con contenedor. El modo activo es estado de la pantalla; cambiar de modo no descarta la selección.
- La selección de objetos se guarda como lista de objetos resueltos con nombre completo y tipo real, independiente del catálogo y esquema que se estén explorando. Por eso cambiar de catálogo o esquema ya no descarta los objetos elegidos (cambio del escenario «Cambio del contenedor padre» en `grant-management-ui`) y se pueden reunir objetos de varios esquemas.
- Cambio automático: si en el modo de exploración el texto confirmado o pegado en el campo de objeto contiene al menos un nombre con la cantidad de partes de un nombre completo, la interfaz pasa al modo de nombres y muestra un aviso no bloqueante.
- Cambiar el **tipo** de objeto sí descarta objetos y privilegios (regla de un único tipo por acción) y pide confirmación si había selección.

### D9. Cardinalidad N×M y límite de ítems

- `SolicitudLoteGrant` deja de rechazar N a M y valida en su lugar que, cuando hay varios principals y varios objetos, todos los objetos pertenezcan a un mismo `GrupoTipoObjeto`; el mensaje nombra los tipos mezclados. `NormalizarAItems` produce el producto principal × objeto × privilegio en el orden especificado y sin duplicados.
- Los lotes 1 a N y N a 1 conservan su comportamiento, incluida la mezcla de tipos y planos que ya admiten (compatibilidad de la ruta CLI/lote). La interfaz, además, solo envía un grupo de tipo por acción en cualquier cardinalidad.
- El tope `limite_items_por_lote` pasa a aplicarse en la entrada del lote (dominio) y en el API antes de previsualizar; la interfaz calcula principals × objetos × privilegios en el navegador para avisar antes de enviar.
- Cada ítem sigue pasando por matriz, autoridad del llamante, ejecución por su canal y verificación: N×M solo cambia cuántos ítems se generan, no cómo se autoriza cada uno. En el plano de control, la autoridad se resuelve por objeto y se reutiliza para los ítems del mismo objeto dentro de la misma acción (ya es así en el pre-flight).
- La huella de confirmación (`EstadoSesionGrantsUi.Huella`) ya es independiente del orden y cubre N×M sin cambios.

### D10. Privilegios del grupo

`ConsultoraMatrizPrivilegios` gana una consulta por grupo que devuelve la unión ordenada de los privilegios de sus tipos. La validación por ítem no cambia: se hace contra el tipo real. La previsualización ya bloquea por matriz los ítems incompatibles con su motivo.

### D13. Área de fichas con desplazamiento propio (incremento del 2026-12-03)

Origen: hallazgo de la prueba de uso real (tarea 8.3). Con N a M, las áreas de fichas de principals y de objetos crecen sin límite y obligan a desplazar toda la página. El humano decide limitar a 10 las fichas visibles por área.

- **Configuración:** nueva clave `presentacion_selector.fichas_visibles_sin_desplazamiento` (10) en `config/app_properties.json`. La operación de reglas de selección la sirve como `fichas_visibles_sin_desplazamiento`, igual que ya sirve la espera de la búsqueda remota (D6). El valor se valida como entero positivo al cargar la configuración. El frontend no tiene valor propio.
- **Alcance:** la regla vive en `SelectorInteligente`, así que aplica a principals y objetos. El selector de privilegios usa `SeleccionMultiple`, no `SelectorInteligente`, y no cambia; su lista es corta.
- **Medición de la altura, por debajo del umbral de virtualización (menos de 60 fichas):** las fichas se distribuyen en varias filas (`flex-wrap`), así que «10 fichas» no equivale a una altura fija. Cuando hay más fichas que el máximo, el componente mide el borde inferior de la décima ficha respecto al contenedor y fija ese valor como `max-height` del área, con `overflow-y: auto`. Vuelve a medir con `ResizeObserver` cuando cambia el ancho o las fichas. Con el máximo o menos fichas no se fija altura.
- **Medición de la altura, desde el umbral de virtualización (60 fichas o más):** la lista virtual ya tiene un área desplazable (`.fichasVirtuales`, hoy `max-height: 20rem`). Se sustituye ese valor fijo por la altura de las primeras fichas hasta el máximo, igual que en el caso anterior, para que el área no cambie de tamaño al cruzar el umbral.
- **Fuera del área desplazable:** el recuento «N válidos · M con error» y «Quitar inválidos» se pintan antes del área, como ya ocurre; no entran en el contenedor que se desplaza.
- **Teclado y accesibilidad:** las fichas ya son enfocables; al recibir el foco se llama a `scrollIntoView({ block: "nearest" })` para garantizar que quedan visibles dentro del área. El área conserva su rol de lista y su etiqueta accesible. Cuando es desplazable recibe `tabIndex=0`, para poder desplazarla con el teclado, solo si contiene fichas no enfocables. No cambia la navegación decidida por el humano: Tab recorre y las flechas desplazan.
- **Fichas nuevas:** al pegar o marcar, el área no salta automáticamente a la última ficha. El recuento informa de las fichas con error aunque queden fuera de la parte visible. Es un supuesto de diseño de este incremento.
- **Estilos:** solo variables del tema. La barra usa el estilo nativo del navegador.

### D11. Contrato del API (ampliación)

| Operación | Método | Notas |
|---|---|---|
| Grupos de tipo de objeto y su formato de nombre | GET | Sustituye la lista de tipos para la interfaz |
| Privilegios por grupo | GET | Unión para «Tablas / Vistas» |
| Principals (todos los tipos) | GET | Indica truncado y fallos parciales por tipo |
| Búsqueda de principals / de objetos | GET | Solo cuando el listado está truncado |
| Resolver nombres de principals | POST | Solo lectura; resultado por nombre |
| Resolver nombres de objetos | POST | Recibe grupo de tipo y nombres; solo lectura |
| Reglas de selección (separadores, máximos, búsqueda remota, fichas visibles) | GET | Desde la configuración |
| Tipos de principal | — | Se retira: la interfaz deja de elegir tipo de principal |

Las operaciones de resolución usan POST por el tamaño del cuerpo, pero son de solo lectura y no llevan la protección de escritura de permisos.

### D12. Pruebas

| Capa | Qué cubre | Resultado en `results/fronted-mejorado-seleccion/` |
|---|---|---|
| Unitarias (pytest) | Separación, normalización, formato por tipo, grupos, unión de privilegios, N×M en el dominio, límite | `unitarias-funcionales.xml` |
| Funcionales (pytest, API con canales y descubridores simulados) | Resolución en lote, ambigüedad, visibilidad por llamante, no verificable, flujo N×M completo | `unitarias-funcionales.xml` |
| Unitarias (Vitest) | Selector: casillas, búsqueda, pegado, estados, edición, modos, teclado, área de fichas desplazable | `frontend-unitarias.xml` |
| Navegador (Playwright) | Pegado real, cambio automático de modo, flujo N×M, accesibilidad por teclado, altura y barra del área de fichas con más de 10 fichas | `frontend-navegador.xml` |
| Integrales (`free`; `azure_approval`) | Resolución contra objetos y principals reales (incluido uno fuera del tope de listado), lote N×M real con limpieza | `integrales-free.xml`, `integrales-azure.xml` |
| Aceptación | 1:1 con los escenarios de las specs de este change | `aceptacion.xml` |
| Regresión | Suite completa | `regresion.xml` |

Las pruebas existentes que afirman el rechazo de N a M (dominio, planificador, servicio de solicitud, aceptación de `batch-grant-operations` y de `grant-domain-model`) y el filtro del principal por tipo cambian de expectativa en rojo antes de modificar el código.

## Risks / Trade-offs

- **[Un nombre pegado inyecta SQL en la consulta de existencia]** → valores siempre parametrizados e identificadores entrecomillados con el mecanismo existente; prueba unitaria con nombres maliciosos.
- **[La resolución revela objetos invisibles para el llamante]** → consultas de Unity Catalog solo con OBO; prueba funcional e integral de dos llamantes con visibilidad distinta.
- **[Resolver muchos principals genera muchas llamadas SCIM]** → uso de la caché completa cuando existe, lotes acotados y máximo de nombres por pegado; medición en la integral.
- **[N×M genera lotes enormes por error]** → aviso en la interfaz antes de enviar y rechazo en dominio y API por `limite_items_por_lote`.
- **[Separadores: un nombre legítimo que contiene coma, punto y coma o barra]** → poco frecuente en Unity Catalog; se admite delimitarlo con acentos graves, que protegen el contenido de la separación. Documentado en la ayuda del campo.
- **[Ambigüedad entre principals homónimos]** → nunca se elige por el usuario; ficha ambigua con candidatos.
- **[El cambio automático de modo sorprende al usuario]** → conmutador siempre visible, aviso que explica el cambio y vuelta con un clic sin perder la selección.
- **[Cambio de expectativa de pruebas existentes de N a M]** → se hace primero en rojo y de forma explícita, con la decisión del humano registrada.
- **[Divergencia entre la separación del navegador y la del servidor]** → reglas servidas desde la configuración y prueba de contrato con casos comunes; el servidor es autoritativo.

## Migration Plan

1. Dominio y matriz (grupos, N×M, límite) con sus pruebas; sin efecto visible aún.
2. Resolución de nombres y operaciones del API.
3. Selector y pantalla Otorgar accesos; retiro del control de tipo de principal.
4. Despliegue en `andresFree`, gates `free`, prueba de uso real.
5. Azure (`azure_approval`): obligatorio y siempre después de los gates de Free; las mismas pruebas integrales de Free más las propias de Azure.

**Rollback:** revertir el despliegue al commit del change anterior restaura la selección previa; no hay cambios de esquema en las tablas delta ni datos que migrar.

## Open Questions

- Espera exacta de la búsqueda remota tras la última pulsación y tamaños de lote: valores de configuración que se ajustan con la medición de la integral; no cambian el diseño.
