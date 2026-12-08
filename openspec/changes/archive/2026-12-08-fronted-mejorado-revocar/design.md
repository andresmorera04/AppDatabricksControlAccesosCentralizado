# Design

## Context

Motivación y alcance: ver `proposal.md`. Este change parte de `fronted-mejorado-base` (API, navegación, almacén de confirmaciones en memoria, caché) y de `fronted-mejorado-seleccion` (`SelectorInteligente`, resolución de nombres, etiqueta de service principals). Estado observado en el código que este change extiende:

- **La revocación existe solo en los canales.** `Canal.Revocar` (`canales/contratos.py`) envuelve `EjecutarRevocacion` y **devuelve `ResultadoItem.Otorgado`** cuando no hay error; `CanalSqlDatos` construye `REVOKE`; `CanalControlComputo` recompone la lista de permisos quitando la entrada (`_ComponerEntradas(..., revocar=True)`); `Ejecutor.Revocar` enruta por plano. Hay pruebas unitarias de revocación en canales (`test_canal_control_revocacion.py`, `test_canal_apps_tokens_revocacion.py`).
- **No hay flujo de revocación:** `PipelineGrants` solo procesa otorgamientos; no existe pre-flight, verificación ni bitácora para revocar. `EstadoItem` declara `OTORGADO`, `FALLIDO` y `PRIVILEGIOS_INSUFICIENTES`.
- **No hay consulta inversa:** los canales listan los privilegios de **un objeto** (`ListarGrantsVigentes`, `ListarGrantsParaAutoridad`); nada responde qué privilegios tiene un principal.
- **Bitácora de eventos sin campos por ítem:** `bitacora_eventos` tiene `id_evento`, `marca_tiempo`, `usuario`, `accion`, `detalle` (texto) y `resultado`. Los dos caminos de `PipelineGrants` (1 a 1 y lote) registran ya un evento por ítem y uno consolidado (`_RegistrarEventosPorItem`; el del camino 1 a 1 lo añadió `fronted-mejorado-base`, requisito «Detalle por ítem en las solicitudes 1 a 1» de `audit-logging`), pero el principal, el privilegio, el objeto y la identidad de ejecución van dentro del texto del detalle (`principal - privilegio - objeto - estado` más un sufijo), no en columnas consultables.
- **Autoridad:** en el plano de control la decide `caller-privilege-resolution` (nivel de administración directo o heredado, o pertenencia al grupo de administradores) y la ejecución va con la identidad de la App en modo broker; en el plano de datos se ejecuta con OBO y decide Unity Catalog.
- **API (`control_accesos/api/`):** las rutas se declaran en el atributo `api` de `config/app_properties.json` y el frontend las lee de ahí (`frontend/src/configuracion/rutasApi.ts`). La confirmación de un solo uso la da `AlmacenPrevisualizaciones` (`Guardar` y `Confirmar` por llamante, identificador y huella; vigencia `minutos_vigencia_previsualizacion`; tope `maximo_previsualizaciones_por_llamante`), con la huella de `EstadoSesionGrantsUi.Huella`, que describe un producto principals × objetos × privilegios. Las escrituras llevan la dependencia `ProtegerEscritura`. Cada operación tiene su contraparte en el modo de canales simulados (`simulados.py`, `servidor_local.py`), contra el que corren las pruebas de navegador.
- **Resolución de nombres (`control_accesos/seleccion/`):** `ResolutorObjetos.Resolver(nombres, grupo)` exige siempre un `GrupoTipoObjeto`; no hay resolución de un nombre de objeto sin tipo.
- **Frontend (`frontend/src/`):** `SelectorInteligente` admite `modo` «uno» o «varios», opciones y resolutor inyectados; el menú principal y el de hamburguesa se generan del registro `FUNCIONES` (`navegacion/funciones.ts`), hoy con la única entrada `otorgar`, y de `TEXTOS.funciones` (`textos/es.ts`). `@tanstack/react-table` está instalada y aún sin uso.

Decisión del humano que fija el enfoque (2026-11-30): el estado vigente se lee siempre del sistema real; la bitácora es índice y origen; toda revocación se registra, indicando si el privilegio era externo.

## Goals / Non-Goals

**Goals:**

- Revocar con las mismas garantías que otorgar: autoridad del llamante, verificación posterior, resultado por ítem y bitácora.
- Un inventario de privilegios directos fiel al estado real, sin heredados, con su origen, que muestre a cada llamante solo lo que su alcance permite.
- Un único mecanismo de revocación, válido para uno o para varios privilegios, donde revocar por accidente sea difícil y revocar a propósito sea rápido.
- Que la bitácora diga siempre quién otorgó o revocó (el usuario llamante) y con qué identidad se ejecutó, y permita determinar el origen de un privilegio con exactitud.

**Non-Goals:**

- Selección masiva por encabezado («desmarcar todo lo filtrado»): descartada por el humano; cada fila se desmarca individualmente.
- Revocar privilegios heredados, retirar a un miembro de un grupo o cambiar la propiedad de un objeto.
- Volver a otorgar desde el grid (se hace en Otorgar accesos).
- Ejecutar el plano de control con la credencial del llamante: sigue en modo broker (decisión del humano del 2026-11-30; ver D5).
- Usar el rol de administrador de la cuenta como condición de visibilidad o de autoridad (ver D4).
- Informes o exportación del inventario.

## Decisions

### D1. Flujo de revocación como pipeline propio que reutiliza las piezas existentes

`PipelineRevocacion` (nuevo, en `control_accesos/pipeline/`) con las mismas fases que el de otorgamiento. Estas son las fases de **cada ítem**; un lote de uno o varios ítems las aplica a cada uno de forma independiente (D6):

```
 item (principal, privilegio, objeto)
        |
        v
 [pre-flight]  vigencia directa? --no--> "ya no estaba vigente" (no ejecuta, no registra revocacion)
        |      autoridad del llamante? --no--> privilegios_insuficientes (registra intento)
        v
 [ejecucion]   canal del plano del objeto (OBO en datos; identidad de la App en control)
        v
 [verificacion] privilegio directo ausente? --no--> fallido (discrepancia)
        v
 [reporte + bitacora]  revocado, con origen del privilegio
```

- **Vigencia vista con la credencial del llamante** (hallazgo de la integral 9.2, aprobado el 2026-12-04): en el plano de datos el pre-flight lee `SHOW GRANTS` con la credencial OBO, y Unity Catalog solo devuelve todas las filas a quien es propietario, tiene `MANAGE` o administra el metastore; a los demás, solo las suyas. Por eso la ausencia de un privilegio de **otro** principal solo se informa como «ya no estaba vigente» cuando la lectura es completa: muestra filas de principals que no son el llamante ni sus grupos, o sus privilegios confirman `MANAGE`. Si no, el ítem queda «sin autoridad», con un motivo que explica qué autoridad exige revocar privilegios ajenos y **sin afirmar ni negar** que el privilegio exista. Se descartó confirmar la existencia con la identidad de la App: revelaría al llamante privilegios fuera de su alcance (D4), y la App tampoco tiene garantizada una lectura completa. Un privilegio del propio llamante siempre es visible para él.
- El motivo de privilegios insuficientes nombra la operación: `MensajePrivilegiosInsuficientes` lleva `operacion` (`otorgar` por defecto, `revocar` en este pipeline).
- Reutiliza `Enrutador`, `Ejecutor.Revocar`, las políticas de autoridad de `control_accesos/resolucion/` (`AutorizadorBroker`, políticas por plano) y los registradores de bitácora. La regla de autoridad es **la misma que para otorgar** sobre ese objeto: no se introduce una regla nueva.
- **Por qué un pipeline propio y no un parámetro en `PipelineGrants`:** el pre-flight de revocación comprueba vigencia directa (no la matriz), la verificación es la inversa y el evento es distinto; mezclarlo con el de otorgamiento llenaría de condicionales un flujo ya probado. Las piezas compartidas se inyectan.

### D2. Estado `revocado` y corrección del contrato del canal

- `EstadoItem` gana `REVOCADO = "revocado"`; `ResultadoItem` gana el constructor `Revocado`.
- `Canal.Revocar` deja de devolver `Otorgado` y devuelve `Revocado`. Es una corrección de un defecto latente (hoy una revocación exitosa se reportaría como `otorgado`); las pruebas unitarias de revocación de canales que afirmen `otorgado` cambian su expectativa primero en rojo.
- Los agregados que cuentan por estado (`reporte_lote`, presentador) pasan a conocer el estado nuevo sin cambiar el comportamiento de los otorgamientos.

### D3. Privilegios directos distinguibles de los heredados

- **Plano de datos:** las tablas de privilegios de `system.information_schema` exponen una columna que indica de dónde se hereda cada privilegio; los directos son los que no heredan. `SHOW GRANTS` del canal SQL devuelve también los heredados con el tipo y la clave del objeto donde están otorgados: `CanalSqlDatos._GrantDesdeFila` ya recibe ese objeto por fila, de modo que un grant es directo cuando el objeto de la fila es el consultado.
- **Plano de control:** la respuesta de la Permissions API marca cada nivel como heredado o no; `ListarGrantsVigentes` de `CanalControlComputo` ya omite los heredados y `ListarGrantsParaAutoridad` los incluye.
- Se añade al contrato del canal una operación `ListarGrantsDirectos(objeto)` con ese significado explícito, usada por la verificación de la revocación y por el inventario. `ListarGrantsVigentes` conserva su comportamiento actual para no alterar la verificación de otorgamientos.

### D4. Inventario: alcance por llamante, lectores por plano y orden de fuentes

`ServicioInventarioPrivilegios` compone cuatro piezas:

```
                    +----------------------------------------------+
 principal /        |  ServicioInventarioPrivilegios               |
 objetos  --------> |                                              |
                    |  0. AlcanceLlamante (admin metastore?,       |
                    |       identidad y grupos del llamante)       |
                    |  1. IndiceBitacora  -> objetos candidatos    |
                    |                         y origen             |
                    |  2. LectorPrivilegiosUc (system, OBO)        |
                    |       + filtro de alcance fila a fila        |
                    |       respaldo: consulta por objeto          |
                    |  3. LectorPermisosControl (REST, App)        |
                    |       filtrado por autoridad del llamante    |
                    +----------------------------------------------+
                              |
                              v
        entradas: principal, objeto, tipo, privilegio, origen
        + avisos: fuentes fallidas, rol no determinado, posible incompleto
```

**Regla de alcance (qué se permite mostrar).** Decisiones del humano del 2026-11-30:

| Plano | Llamante | Ve |
|---|---|---|
| Datos | Administrador del metastore | Todos los privilegios directos |
| Datos | Cualquier otro (incluidos el administrador del workspace y el de la cuenta) | Todos los privilegios directos de los objetos donde se cumple al menos una condición: es propietario del objeto; es propietario del catálogo o del esquema que lo contiene; tiene `MANAGE` sobre el objeto (directo o heredado del contenedor) |
| Control | Con autoridad de administración sobre el objeto, directa o heredada, o administrador del workspace | Todos los permisos directos de ese objeto, sin filtrar por otorgante |
| Control | Sin esa autoridad | Nada de ese objeto |

- Propietario, `MANAGE` y administrador del metastore cuentan también por pertenencia a grupo (directa o anidada).
- **Sin condición de otorgante** (decisión del humano del 2026-12-03, tras el spike 1.5): quien solo otorgó un privilegio, sin ser propietario ni tener `MANAGE`, no recibe esas filas ni de las vistas de `system` ni de `SHOW GRANTS` (que le responde `PERMISSION_DENIED`), y Unity Catalog tampoco le permitiría revocarlas. La regla queda alineada con la autoridad de revocación de Unity Catalog: se ve exactamente lo que se podría revocar.
- **El administrador de la cuenta no es condición.** La documentación oficial lista quién puede otorgar y revocar sobre un objeto de Unity Catalog (propietario del objeto, propietario del catálogo o esquema contenedor, quien tiene `MANAGE`, administrador del metastore) y no incluye al administrador de la cuenta; mostrarle todo sería ofrecerle revocaciones que Unity Catalog rechazaría. Si además es administrador del metastore, se le reconoce por ese rol.
- **La visibilidad no autoriza.** Es un filtro de lo que se muestra; al revocar decide la validación de autoridad de D1.
- **La App aplica el filtro ella misma**, fila a fila, sobre lo que devuelvan las fuentes: nunca confía en que la plataforma ya haya filtrado, y nunca muestra más de lo que permite la regla.

**Administrador del metastore (`DetectorAdminMetastore`).** Lee el propietario del metastore con la credencial OBO por SQL (vista de metastores de `system.information_schema`, consultable también por un service principal sin privilegios; spike 1.4) y lo compara con el identificador del llamante y, con `is_account_group_member` evaluada con su credencial, con sus grupos, incluida la anidación. Respaldo si la vista no es consultable: resumen del metastore por SDK con la identidad de la App. Se evalúa en cada consulta del inventario y no se reutiliza entre llamantes. Si ninguna vía responde, el llamante se trata como **no** administrador (mínimo privilegio) y el resultado lo advierte.

**Plano de datos (`LectorPrivilegiosUc`), con la credencial OBO del llamante:**

- Fuente principal: las vistas de privilegios de `system.information_schema` (catálogos, esquemas, tablas y vistas, volúmenes, external locations, connections), filtradas por beneficiario y por `inherited_from = 'NONE'` (la columna nunca es nula: vale `NONE` en los directos y `CATALOG` o `SCHEMA` en los heredados; spike 1.2). Los modelos de ML no tienen vista y se consultan objeto por objeto. Una consulta por vista, con valores parametrizados; los resultados se traducen a objetos del dominio con su tipo real (para tablas y vistas, cruzando con el tipo de tabla).
- El identificador del beneficiario usa los formatos que ya contempla `caller-privilege-resolution` («Compatibilidad de formatos de identificación entre planos»): correo para usuarios, nombre para grupos, `application_id` para service principals.
- Propietarios: de las columnas de propietario de las vistas de catálogos, esquemas, tablas y volúmenes. `MANAGE` del llamante: de sus propias filas de privilegios (suyas y de sus grupos), directas o heredadas.
- Fuente y completitud por condición de alcance, medidas en el spike (`results/fronted-mejorado-revocar/informe_fuentes.md`):

| Condición | Fuente | Completitud |
|---|---|---|
| Administrador del metastore | Vistas de `system` | Completa. En `andresFree` el propietario del metastore es `System user`: nadie lo es |
| Propietario (objeto o contenedor) | Vistas de `system` | Completa: devuelven todas las filas directas del objeto |
| `MANAGE` | Vistas de `system` | Completa en el spike, pese a la advertencia de la documentación; se conserva la rama de `SHOW GRANTS` por objeto, con tope `maximo_objetos_consulta_por_objeto` y aviso, si la vista no devuelve las filas de un objeto sobre el que el llamante tiene `MANAGE` |

- La pertenencia del llamante a los grupos propietarios o titulares de `MANAGE` se resuelve con la función SQL `is_account_group_member` evaluada con su credencial (resuelve la anidación en la plataforma); `caller-identity` aporta los grupos directos como respaldo.
- `SHOW GRANTS` devuelve también las filas heredadas, con el tipo y la clave del contenedor donde están otorgadas; una fila es directa cuando su clave es la del objeto consultado. Su `ActionType` escribe algunos privilegios con espacio (`APPLY TAG`) donde las vistas usan guion bajo (`APPLY_TAG`): ambas fuentes se normalizan con `NormalizarPrivilegio`.
- Consulta por objetos sin principal: por cada objeto se calcula la condición del llamante; con propietario, `MANAGE` o administrador del metastore se devuelven todos sus privilegios directos, y en otro caso ninguno.
- Respaldo general (requisito «Respaldo entre fuentes»): si una vista no existe para un tipo (a verificar en el spike para modelos de ML) o `system` no es consultable, se consulta por objeto sobre los objetos candidatos (índice de bitácora y filtro de objetos) y se advierte de posible incompleto. Implementado tras los hallazgos de la aceptación aprobados el 2026-12-04: la consulta por principal recurre a los candidatos tanto si la vista no existe como si rechaza al llamante o falla (la fuente fallida se sigue informando); en la consulta por objetos, los objetos con vista que el llamante ve solo por `MANAGE` (sin ser propietario ni administrador del metastore) se completan con `SHOW GRANTS` por objeto, con el mismo tope; el aviso de tope nombra el catálogo o los catálogos afectados; y un fallo del índice de bitácora queda en la bitácora de errores.

**Plano de control (`LectorPermisosControl`), con la identidad de la App:**

- No existe índice inverso: se enumeran los objetos de cada tipo con los descubridores existentes y se lee la lista de permisos de cada uno. Una sola lectura por objeto sirve para las entradas directas y para la autoridad del llamante sobre ese objeto.
- La Permissions API no guarda quién otorgó un permiso ni cuándo, por lo que aquí **no** puede filtrarse por otorgante: la condición es administrar el objeto.
- Como la lectura va con la identidad de la App, solo se devuelven entradas de objetos donde el llamante tiene autoridad de administración (o es administrador del workspace); sin ese filtro la pantalla revelaría permisos que el llamante no podría ver por sí mismo.
- Orden y costo: primero los objetos que el índice de bitácora asocia al principal; lecturas en paralelo con concurrencia máxima configurable; caché en memoria por objeto con vigencia configurable, invalidada para el objeto afectado tras una revocación o un otorgamiento.
- El API admite pedir **por plano** y la interfaz pide ambos en paralelo, pero el grid se muestra **cuando ambos terminaron** (decisión del humano del 2026-12-05 en la prueba de uso real: la carga incremental, con el plano de control a los ~5 s y el de datos a los ~38 s, daba la falsa impresión de que el principal no tenía privilegios en el plano de datos). Un plano que falla se indica sin ocultar el otro (D8).

**Índice y origen (`IndiceBitacora`), con la identidad de la App:**

- Lee `bitacora_eventos` por SQL filtrando por los campos estructurados (D5). Para cada terna principal-objeto-privilegio toma el último evento completado: si es un otorgamiento, el origen es «App»; si es una revocación o no hay evento, «Externo».
- No existe lógica para eventos anteriores a los campos estructurados: la tabla se vacía una sola vez por entorno al introducirlos (D5), de modo que todo evento de otorgamiento o revocación que el índice lee es estructurado.
- **Objetos candidatos sin principal:** como la bitácora se lee con la identidad de la App, los objetos que aporta se filtran antes de ofrecerse: los de Unity Catalog se resuelven con la credencial OBO del llamante (`name-resolution`; lo no visible se descarta sin revelarlo) y los del plano de control se conservan solo si el llamante los administra.
- Si la bitácora no es consultable, el inventario se entrega con origen «no determinado».

**Alternativas descartadas:** usar la bitácora como fuente de lo vigente (mostraría como activos privilegios ya retirados por fuera y ocultaría los otorgados por fuera); filtrar el plano de control por lo que el llamante otorgó a través de la App (ocultaría justo los permisos externos que se quieren centralizar); dar al service principal de la App acceso de nivel cuenta para leer roles (amplía sus privilegios sin aportar nada a la regla).

### D5. Bitácora: otorgante, identidad de ejecución, campos estructurados y limpieza única

**Quién ejecuta y quién queda registrado** (decisión del humano del 2026-11-30; no cambia el comportamiento de ejecución vigente):

| Plano | Ejecuta | Otorgante en Databricks | Campo `usuario` de la bitácora | `identidad_ejecucion` |
|---|---|---|---|---|
| Datos (Unity Catalog) | Credencial del llamante | El llamante | El llamante | `llamante` |
| Control: Databricks Apps | Credencial del llamante | No se guarda | El llamante | `llamante` |
| Control: cómputo, SQL warehouses, uso de tokens | Service principal de la App (modo broker), tras validar la autoridad del llamante | No se guarda | El llamante | `app` |

- El campo `usuario` es el otorgante (o quien revoca) en **todos** los casos; el service principal de la App nunca se registra ahí. En el plano de control la bitácora es el único lugar donde consta quién otorgó o revocó, porque el permiso de Databricks no lo guarda.
- El token on-behalf-of de una Databricks App no puede modificar permisos de cómputo, warehouses ni tokens: el API de permisos exige el scope `access-management`, que no figura entre los scopes soportados por Databricks Apps (rechazado en C9). `fronted-mejorado-base` reintenta ese scope como sonda informativa; su resultado no altera este change.

Columnas anulables nuevas en `bitacora_eventos`:

| Columna | Contenido |
|---|---|
| `operacion` | `otorgar` o `revocar` |
| `principal`, `tipo_principal` | Beneficiario: identificador y tipo del principal |
| `objeto`, `tipo_objeto` | Nombre completo y tipo real del objeto |
| `privilegio` | Privilegio del ítem |
| `identidad_ejecucion` | `llamante` o `app` |
| `origen_privilegio` | Solo en revocaciones: `app` o `externo` |

- El campo `usuario` existente no se renombra (lo usan todos los eventos); la spec y el `README.md` declaran que, en eventos de otorgamiento y revocación, es el otorgante o quien revoca.
- **Evolución idempotente (`app-persistence`):** el inicializador compara las columnas declaradas con las existentes y ejecuta `ALTER TABLE ... ADD COLUMNS` solo para las que faltan. Las propiedades delta y el liquid clustering no cambian.
- **Escritores:** `EscritorBitacoraSqlRemoto` (runtime de la App) y el escritor PySpark (suite local y ruta CLI) incluyen los campos nuevos; los modelos y constructores de `control_accesos/bitacora/` los incorporan como opcionales para no romper a los llamadores existentes. El sufijo de texto de identidad de ejecución que hoy añade `PipelineGrants` al detalle se conserva y pasa a tener su campo propio.
- **Marca de tiempo en UTC (decisión del humano del 2026-12-07):** las dos bitácoras sellan la marca por defecto con `AhoraUtc()` (hora UTC sin zona; el warehouse interpreta el literal en UTC), también en las ejecuciones locales. Antes, la App desplegada sellaba en UTC y las ejecuciones locales en hora local (UTC−6). En el índice de origen, que ordena por `marca_tiempo`, eso hacía que un otorgamiento en UTC quedara «después» de revocaciones locales posteriores. Las filas locales ya escritas no se corrigen.
- **Otorgamientos:** los eventos por ítem que `PipelineGrants` ya registra en ambos caminos (`_RegistrarEventosPorItem`) pasan a llevar los campos estructurados, con `identidad_ejecucion` derivada por ítem con el mismo criterio que hoy alimenta el sufijo de texto. No se añaden eventos nuevos y el texto del detalle y el evento consolidado se conservan, de modo que el requisito vigente «Detalle por ítem en las solicitudes 1 a 1» no cambia.
- **Revocaciones:** un evento estructurado por ítem y un evento consolidado por confirmación, con la acción canónica `procesar_lote_revocacion`, también cuando el lote es de un solo ítem.
- **Lectura por la App:** el service principal de la App necesita `SELECT` sobre `bitacora_eventos`, además de los permisos de escritura ya documentados; es acción humana y se documenta en `README.md`.

**Limpieza única de `bitacora_eventos`** (aprobada por el humano el 2026-11-30: los datos existentes son de pruebas):

- Alcance: solo `<catalogo>.control_acceso_app.bitacora_eventos`, en `andresFree` (catálogo `control`) y en `andresAzureDev` (catálogo `control_dev`). `bitacora_errores` no se toca.
- Momento: una vez por entorno, después de añadir las columnas y antes de desplegar la versión que escribe eventos estructurados.
- Ejecución: la IA, con el perfil del entorno, registrando antes el número de filas y el intervalo de fechas y después el recuento en cero; en Azure, dentro de la ventana de pruebas. Es recuperable con el historial de Delta mientras dure su retención; no se ejecuta `VACUUM`.
- Es una operación de datos única, no un comportamiento de la aplicación: el requisito de `audit-logging` de no alterar los eventos al añadir campos sigue vigente para la evolución de columnas.
- Consecuencia: los privilegios de prueba que sigan vigentes en el workspace aparecen con origen «Externo»; desde ese momento, todo privilegio que la App otorgue se reconoce como «App».

### D6. Lote de revocación y confirmación de un solo uso

Decisión del humano (opción A, 2026-11-30): un único mecanismo para uno o varios privilegios.

- `PipelineRevocacion.ProcesarLote(items, identidad)` aplica a cada ítem, de forma independiente y en el orden recibido, las fases de D1; el fallo de uno no detiene los demás (resultados parciales, como en los lotes de otorgamiento). Devuelve un reporte con el resultado por ítem y los totales por estado.
- **Clasificación previa** (`ClasificarLote`, solo lectura): por ítem, ejecutable o bloqueado con su motivo (sin autoridad, ya no vigente, heredado, no revocable) y la marca de privilegio propio. Con al menos un ítem ejecutable entrega un identificador de confirmación. La clasificación no ejecuta ni registra nada en la bitácora: un ítem bloqueado aquí no llegó a intentarse. Solo los ítems confirmados generan eventos; el que pierde la autoridad entre la clasificación y la confirmación termina `privilegios_insuficientes` y sí se registra como intento.
- **Confirmación:** reutiliza la misma instancia de `AlmacenPrevisualizaciones` de `fronted-mejorado-base` (aislado por llamante, con caducidad y uso único), que guarda cualquier clasificación junto a su huella. La huella de revocación es una función nueva, porque la de otorgamiento (`EstadoSesionGrantsUi.Huella`) describe un producto y un lote de revocación es un conjunto arbitrario de ternas: es el conjunto canónico de los ítems ejecutables (tipo e identificador del principal, tipo e identificador del objeto, privilegio normalizado), independiente del orden, con el prefijo de la operación `revocar`. Además, la confirmación de revocación comprueba que la clasificación guardada es de revocación. Así una confirmación de otorgamiento nunca sirve para revocar ni al revés, y un conjunto distinto del confirmado no se ejecuta.
- **Tope compartido:** las clasificaciones de revocación cuentan en el mismo `maximo_previsualizaciones_por_llamante` que las previsualizaciones de otorgamiento; al superarlo se descarta la más antigua del llamante, como hoy.
- Al confirmar se **reclasifica ítem a ítem**: lo que dejó de estar vigente se informa como tal sin ejecutar ni registrar; lo que perdió autoridad queda `privilegios_insuficientes`.
- **Límite:** el mismo `limite_items_por_lote` de los otorgamientos; un lote vacío o por encima del máximo se rechaza antes de clasificar.
- Las operaciones del API que confirman llevan la protección de escrituras de `app-web-api`.

### D7. Contrato del API (ampliación)

| Operación | Método | Notas |
|---|---|---|
| Inventario por principal y/o objetos | POST | Solo lectura; devuelve entradas, el alcance aplicado al llamante, fuentes que fallaron y avisos (rol no determinado, posible incompleto); admite pedir por plano (la interfaz pide ambos en paralelo y los muestra juntos) |
| Objetos candidatos del filtro | GET | Con principal: los de sus entradas visibles; sin principal: los registrados por la App que el llamante ve o administra |
| Resolver nombres de objetos sin tipo | POST | Reutiliza `ResolutorObjetos`: agrupa los nombres por cantidad de partes y los resuelve contra cada `GrupoTipoObjeto` de ese formato (tres partes: Tablas / Vistas, volumen y modelo de ML; dos: esquema; una: catálogo, external location, connection y los tipos del plano de control); varios tipos coincidentes producen una ficha ambigua. Mismo máximo de nombres por operación; el costo es una pasada por grupo compatible, no por nombre |
| Clasificar un lote de revocación | POST | Solo lectura sobre permisos; devuelve ejecutables, bloqueados con motivo, marcas de privilegio propio e identificador de confirmación |
| Confirmar un lote de revocación | POST | **Modifica permisos**; uso único; devuelve el reporte por ítem y los totales |
| Reglas de revocación | GET | Umbral de confirmación reforzada y máximo de ítems, desde la configuración |

- **Rutas por configuración:** cada operación añade su `ruta_*` al atributo `api` de `config/app_properties.json` y su entrada a `frontend/src/configuracion/rutasApi.ts`; ninguna ruta se escribe en el código.
- **Modo simulado:** cada operación tiene contraparte en `control_accesos/api/simulados.py` (inventario con entradas de ambos planos y de ambos orígenes, una fuente con fallo parcial, un ítem bloqueado y un resultado mixto), porque la ejecución local sin workspace y las pruebas de navegador corren contra `CrearAplicacionLocalSimulada`.
- Las entradas se validan con los `limites_entrada` existentes.

### D8. Pantalla Revocar accesos

- **Filtros:** dos instancias de `SelectorInteligente`: principal con `modo` «uno» (que ya rechaza un pegado de varios nombres); objetos con `modo` «varios», con sus `opciones` dependientes del principal y, como `resolver`, la resolución sin tipo de D7. A diferencia de Otorgar accesos, el filtro de objetos no pide antes un tipo: sus opciones mezclan tipos y cada una muestra el suyo.
- **Grid:** tabla con `@tanstack/react-table` (primer uso en el proyecto) virtualizada con `@tanstack/react-virtual`, con las cinco columnas en el orden especificado, ordenación, filtro de texto, recuento y carga conjunta: un único indicador «Buscando privilegios…» mientras algún plano sigue cargando; el grid aparece cuando ambos terminaron. Con un principal elegido, la lista de objetos sugeridos se deriva del inventario de ese principal en lugar de pedirla al servidor (que la calculaba repitiendo todo el inventario). Sobre el grid: la franja de alcance («Ves todos los privilegios directos» o «Ves los de los objetos que posees o administras») y los avisos de fuentes fallidas, rol no determinado y posible incompleto. No hay casilla de encabezado.
- **Estados de fila:**

```
 activa (casilla marcada)
    |  desmarcar                     ^  volver a marcar
    v                                |
 pendiente de retirar  --------------+
    |  "Retirar N privilegios" -> clasificar -> mensaje
    |        "No" / escape / clic fuera -> todas vuelven a activa
    v  "Si"
 en curso
    |-- revocado ----------------> revocada (desmarcada, no reactivable)
    |-- fallido / sin autoridad -> activa, con motivo
    +-- ya no vigente -----------> deja de mostrarse como activa
```

- **Desmarcar** es un cambio local: no llama al servidor ni abre ningún mensaje. El conjunto de pendientes vive en el estado de la pantalla.
- **Acción «Retirar N privilegios»:** N es el número de pendientes; deshabilitada con cero. Si N supera `limite_items_por_lote`, lo indica y no clasifica. En otro caso solicita la clasificación (D6) y abre un único mensaje.
- **Mensaje de confirmación:** con una fila ejecutable usa la frase exacta de la spec con sus datos; con varias, la frase de N privilegios y la lista de filas (virtualizada si es larga). Las bloqueadas van aparte con su motivo; las de privilegio propio, señaladas con su advertencia. Foco inicial en «No»; escape o pulsar fuera equivalen a «No». A partir de `umbral_confirmacion_reforzada_revocacion` filas ejecutables (valor inicial propuesto: 10) hay que escribir la cantidad para habilitar «Sí». Si no hay ejecutables, solo ofrece cerrar.
- **«No»** restaura a activa todas las pendientes. **«Sí»** confirma el lote; al terminar, cada fila refleja su resultado y la pantalla muestra los totales.
- **Pendientes y búsqueda:** cambiar los filtros de búsqueda, actualizar o salir con pendientes pide confirmación porque las descarta; ordenar o filtrar por texto el grid no las descarta, y el mensaje lista siempre todas, estén o no desplazadas fuera de la vista.
- **Mensaje de confirmación:** se construye con `@radix-ui/react-dialog`, ya usado en la navegación, que aporta la retención y el retorno del foco.
- **Navegación:** se añade la entrada `revocar` a `FUNCIONES` (`frontend/src/navegacion/funciones.ts`) y su nombre y descripción a `TEXTOS.funciones`; los dos menús se generan de ahí sin más cambios. El aviso de descarte reutiliza el de `ui-navigation`. Todos los textos van al catálogo `textos/es.ts` y los estilos al tema, como exigen las pruebas `sinTextosLiterales` y `sinLiterales`.
- Configuración nueva en `config/app_properties.json`: `umbral_confirmacion_reforzada_revocacion`, `maximo_objetos_consulta_por_objeto`, concurrencia máxima y vigencia de la caché del plano de control.

- **Ajustes de la prueba de uso real (aprobados el 2026-12-06):**
  - **Geometría del grid (H2).** Tabla con `table-layout: fixed` y anchos proporcionales por columna, iguales en encabezado y cuerpo, para que todo quede alineado y simétrico. Los nombres se parten solo por sus separadores (`<wbr>` tras `.` en objetos, tras `@` y `.` en correos, tras `_` en privilegios); no se usa elipsis ni se oculta texto, y como último recurso un segmento que no cabe se parte dentro de su celda (`overflow-wrap: break-word`) antes que desbordarla o superponerse. Por debajo de 48rem el espaciado y el tamaño de texto bajan a los del tema para pantallas pequeñas. Desde 30rem (480 px) las cinco columnas quedan visibles sin desplazamiento horizontal de la página. Por debajo de 30rem (decisión del humano del 2026-12-06, tras comprobar que a 360 px las columnas solo cabían partiendo palabras por dentro) cada privilegio se presenta como una fila tipo tarjeta: la casilla y su estado arriba y debajo una rejilla de dos columnas con las etiquetas (Principal, Objeto, Privilegio, Origen) y sus valores, alineados en todas las tarjetas; la tabla conserva su semántica para los lectores de pantalla. La celda de la casilla no usa `display: flex` (rompía la geometría de la tabla): su contenido va en un contenedor interno.
  - **Nombre de los objetos del plano de control (H3).** El descubridor ya informa el nombre legible (`nombre`); el lector del plano de control lo conserva y el inventario y los objetos candidatos lo devuelven en `objeto.nombre` (nulo en el plano de datos o si no se conoce). La pantalla muestra el nombre y, debajo y en texto secundario, el identificador; el filtro por texto busca en ambos, la ordenación usa el nombre, y la lista de objetos y el mensaje de confirmación también lo muestran.
  - **Estilo (H4).** La caja de filtro usa el mismo estilo que el buscador del selector (borde, radio, fondo y tipografía del tema). Una prueba estática rechaza variables CSS que no define `base.css` ni el tema, como el `--borde-fino` que dejaba la tabla sin bordes.
  - **Ficha del elemento elegido.** En `SelectorInteligente` (compartido por Revocar y Otorgar) la ficha pasa a una rejilla de dos columnas: el texto, partido por sus separadores, a la izquierda, y el botón × fijo a la derecha y centrado verticalmente; con varias líneas usa esquinas redondeadas en lugar de forma de píldora.
  - **Texto de inicio (H5).** `marca_visual.descripcion_aplicacion` menciona el otorgamiento y la revocación.

### D9. Privilegios no revocables y casos límite

- Propiedad en el plano de control (`IS_OWNER`): se muestra con la casilla deshabilitada y su motivo. La propiedad en Unity Catalog no es un privilegio otorgado y no figura en el inventario.
- `ALL PRIVILEGES` en Unity Catalog se muestra como una única entrada con ese nombre, tal como está otorgado; revocarla retira ese otorgamiento, no los privilegios individuales que pudieran estar otorgados aparte.
- En el plano de control cada principal tiene un único nivel directo por objeto: revocar retira su entrada.
- Un principal que ya no existe en el workspace pero conserva privilegios: el filtro por principal no lo resolverá por nombre; aparece al buscar por objeto y su revocación se intenta igualmente (el resultado lo decide el sistema externo).

### D10. Pruebas

| Capa | Qué cubre | Resultado en `results/fronted-mejorado-revocar/` |
|---|---|---|
| Unitarias (pytest) | Estado `revocado`, contrato de canales, `ListarGrantsDirectos`, pipeline y lote de revocación, clasificación previa, alcance por llamante, detector de administrador del metastore, lectores, índice y origen, evolución de columnas, escritores | `unitarias-funcionales.xml` |
| Funcionales (pytest, API con canales simulados y Spark local para la persistencia) | Flujo clasificar → confirmar, uso único, resultados parciales, aislamiento entre llamantes, alcance por rol y por condición, fuentes con fallo parcial, registro en bitácora con usuario llamante e identidad de ejecución | `unitarias-funcionales.xml` |
| Unitarias (Vitest) | Filtros dependientes, grid, filas pendientes, acción con contador, mensaje (textos exactos de una y de varias filas, foco, No/escape, bloqueadas, confirmación reforzada), estados de fila, advertencias, descarte de pendientes | `frontend-unitarias.xml` |
| Navegador (Playwright) | Revocación de una fila y de un lote, cancelación, resultado mixto, solo teclado, carga conjunta de ambos planos | `frontend-navegador.xml` |
| Integrales (`free`, y sus gemelas `azure_approval`) | Inventario real (directos frente a heredados; alcance de propietario, propietario del contenedor, `MANAGE` y administrador del metastore con un segundo llamante, y otorgante sin condición que no ve), revocación real de un ítem y de un lote en ambos planos con verificación, privilegio externo, evento en la bitácora real, sin estado residual | `integrales-free.xml`, `integrales-azure.xml` |
| Aceptación | 1:1 con los escenarios de las specs de este change | `aceptacion.xml` |
| Regresión | Suite completa | `regresion.xml` |

Los informes del frontend salen en `results/<CHANGE_ACTIVO>/`: el valor por defecto de `CHANGE_ACTIVO` en `frontend/vitest.config.ts` y `frontend/playwright.config.ts` (hoy `fronted-mejorado-seleccion`) pasa a ser este change. Las pruebas de navegador corren contra el servidor local en modo simulado, y las unitarias del frontend contra `servidorSimulado.ts`. La aceptación de los escenarios de presentación (`revocation-ui`, `ui-navigation`) usa el mecanismo de `tests/aceptacion/_soporte_frontend.py`: ejecuta las suites del frontend y comprueba, escenario por escenario, que la prueba que lo cubre existe y pasó.

Las integrales crean sus propios objetos, principals de prueba cuando el entorno lo permite y otorgamientos, y los destruyen al terminar; nunca revocan privilegios preexistentes del workspace. El segundo llamante es el service principal restringido de pruebas en Free y el de aislamiento en Azure; sus secretos los aporta el humano y no se versionan. Azure es obligatorio y se ejecuta después de los gates de Free, con las mismas pruebas más las propias de Azure.

## Risks / Trade-offs

- **[Revocación accidental]** → desmarcar no revoca; un único mensaje lista exactamente lo que se retirará; foco inicial en «No»; confirmación reforzada a partir del umbral; sin selección masiva por encabezado; confirmación de un solo uso y reclasificación al confirmar.
- **[Lote que revoca más de lo que el usuario cree]** → el contador de la acción y el mensaje muestran todas las filas pendientes, también las que el filtro de texto o el desplazamiento ocultan; cambiar la búsqueda descarta las pendientes con aviso; tope `limite_items_por_lote`.
- **[El llamante se deja sin acceso a sí mismo]** → filas de privilegio propio señaladas en el mensaje; la decisión sigue siendo suya.
- **[El inventario revela privilegios que el llamante no debería ver]** → la App aplica el filtro de alcance fila a fila en el plano de datos y el de administración en el de control; ante la duda sobre el rol, mínimo privilegio; pruebas con dos llamantes de alcance distinto.
- **[Las vistas de privilegios de `system` no devuelven al llamante las filas que su alcance permite]** → el spike confirmó filas completas para propietario, propietario del contenedor y `MANAGE`; se conserva el respaldo por `SHOW GRANTS` por objeto con tope y aviso de posible incompleto ante la limitación documentada para `MANAGE`.
- **[No puede determinarse si el llamante es administrador del metastore]** → se le trata como no administrador y la pantalla lo advierte; nunca se amplía el alcance por defecto.
- **[Un administrador del workspace espera ver todo el plano de datos y no lo ve]** → es la regla aprobada, coherente con Unity Catalog; la franja de alcance de la pantalla lo explica.
- **[Lentitud por consultas objeto por objeto, en datos y en control]** → lecturas en paralelo de ambos planos y de las vistas de `system` (concurrencia acotada), sin consultas duplicadas, prioridad a los objetos del índice, concurrencia acotada, caché por objeto y topes configurables; medición en la integral.
- **[El log de auditoría de Databricks muestra al service principal en el plano de control]** → consecuencia del modo broker, aceptada por el humano; la bitácora de la App registra al usuario llamante y la identidad de ejecución.
- **[Borrado de la bitácora de eventos]** → aprobado por el humano por tratarse de datos de pruebas; alcance acotado a una tabla, recuento previo registrado y recuperable con el historial de Delta dentro de su retención.
- **[La evolución de columnas falla por falta de privilegios del service principal]** → error explícito y controlado; la inicialización de persistencia la ejecuta el humano o un proceso con privilegios, como hoy; documentado.
- **[Cambio de `Canal.Revocar` rompe a quien dependa de `otorgado`]** → hoy no hay flujo que lo consuma fuera de las pruebas de canales, que se actualizan en rojo primero.
- **[Carrera entre dos administradores que revocan lo mismo]** → la clasificación y la confirmación revalidan la vigencia; el segundo recibe «ya no estaba vigente» sin registrar una revocación.
- **[Caché que muestra un privilegio ya revocado]** → invalidación del objeto afectado tras cada revocación y acción «Actualizar».

## Migration Plan

1. Spike de fuentes, alcance y roles en `andresFree` (solo lectura).
2. Dominio y canales (`revocado`, `ListarGrantsDirectos`), sin efecto visible.
3. Evolución de `bitacora_eventos`, limpieza única de la tabla y eventos estructurados al otorgar. **Acción humana:** otorgar `SELECT` sobre la bitácora al service principal de la App.
4. Pipeline y lote de revocación, alcance, inventario y API.
5. Pantalla y entrada de navegación; despliegue en `andresFree`; gates `free`.
6. Azure (`azure_approval`), obligatorio y después de los gates de Free: evolución de columnas y limpieza única en `control_dev`, las mismas pruebas de Free y las propias de Azure.

**Rollback:** revertir el despliegue al commit anterior retira la función. Las columnas añadidas a `bitacora_eventos` son anulables y no afectan a la versión anterior, que no las escribe ni las lee; no se eliminan. La limpieza de la bitácora no se revierte con el despliegue (puede restaurarse con el historial de Delta si hiciera falta). Las revocaciones ya ejecutadas no se deshacen con el rollback: son cambios reales en el workspace y quedan registradas en la bitácora para poder volver a otorgar.

## Open Questions

- Resuelta por el spike del grupo 1 (`informe_fuentes.md`): cobertura por tipo (los modelos de ML no tienen vista), criterio de «directo», propietario del metastore y completitud por condición. Su único cambio de regla, la retirada de la condición de otorgante, lo decidió el humano el 2026-12-03.
- Valores de concurrencia, vigencia de la caché, `maximo_objetos_consulta_por_objeto` y umbral de confirmación reforzada: configuración ajustable con la medición de la integral y la prueba de uso real.
