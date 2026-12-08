# Proposal

## Why

La aplicación solo otorga privilegios: para retirarlos hay que salir de ella y hacerlo a mano, sin la validación de autoridad, la verificación ni la bitácora que la App garantiza al otorgar. Tampoco existe forma de responder «¿a qué tiene acceso este principal?». Sin revocación, el control de accesos no está realmente centralizado: la mitad del ciclo de vida de un privilegio queda fuera.

Este es el **tercero de tres changes complementarios y evolutivos**. Parte de `fronted-mejorado-base` (arquitectura, navegación, estado de confirmación; archivado el 2026-12-01) y de `fronted-mejorado-seleccion` (selector inteligente y resolución de nombres; archivado el 2026-12-03), que reutiliza. Los artefactos se revisaron contra ese código el 2026-12-03.

## What Changes

- **Nueva función «Revocar accesos»** en el menú principal y en el menú de hamburguesa, junto a «Otorgar accesos».
- **Dos filtros de búsqueda y un grid:**
  - **Principal** (uno): usuario, grupo o service principal, elegido de la lista o escrito/pegado y validado.
  - **Objetos** (uno o varios): elegidos de la lista con casillas o escritos/pegados y validados contra todos los tipos de objeto que la App gestiona. Depende del primero: con un principal elegido ofrece solo los objetos sobre los que ese principal tiene privilegios; sin principal, ofrece los objetos con accesos registrados por la App que el llamante puede ver o administra.
  - **Grid** con las columnas Privilegio Activo (casilla marcada), Principal, Objeto (nombre completo), Privilegio y Origen. Muestra lo que cumple ambos filtros, o solo el segundo si el primero está vacío.
- **Solo privilegios directos:** no se muestran los heredados. Si se busca un usuario, se ven solo los privilegios otorgados a ese usuario, no los que obtiene por pertenecer a un grupo; si se busca un grupo, solo los del grupo. Tampoco se muestran los heredados de un objeto contenedor.
- **Cada usuario ve solo lo que su alcance permite.** En el plano de datos, el administrador del metastore ve todos los privilegios directos; cualquier otro usuario (también el administrador del workspace o de la cuenta) ve los de los objetos de los que es propietario, directamente o por su catálogo o esquema, o sobre los que tiene `MANAGE`; haber otorgado un privilegio no basta para verlo (decisión del humano del 2026-12-03, tras el spike). En el plano de control ve los permisos directos de los objetos que administra; el administrador del workspace ve todos. La visibilidad no autoriza: al revocar decide la validación de autoridad.
- **Revocación de uno o varios privilegios con un único mecanismo:** desmarcar una casilla deja la fila como «Pendiente de retirar» y no revoca nada. La acción «Retirar N privilegios» abre un solo mensaje emergente con las opciones «Sí» y «No»: con una fila dice «¿Confirmas que efectivamente deseas retirar el privilegio "<privilegio>" sobre el objeto "<objeto>" para el principal "<principal>"?»; con varias, lista cada fila. «No» no hace nada y todas las casillas quedan marcadas; «Sí» revoca fila por fila con resultados parciales. A partir de un umbral configurable hay que escribir la cantidad para confirmar. No hay casilla para desmarcar todo.
- **Estado vigente leído del sistema real** (ajuste aprobado por el humano el 2026-11-30): para Unity Catalog, de las tablas de privilegios de `system`; para cómputo, SQL warehouses, Databricks Apps y tokens, del REST API, porque esos objetos no figuran en las tablas `system`. La bitácora de la App **no** se usa como verdad de lo vigente, sino como **índice** (qué objetos mirar primero) y como **origen** (columna que indica si el privilegio lo otorgó la App o es externo).
- **Se pueden revocar privilegios que la App no otorgó** (anteriores a su despliegue o asignados por fuera). Toda revocación queda registrada en la bitácora indicando claramente la operación y, cuando el privilegio era externo, que lo era: así el trasiego se va centralizando en las tablas delta de la App.
- **Backend de revocación:** flujo completo con autorización del llamante (las mismas reglas que para otorgar, incluido el modo broker en el plano de control), ejecución por el canal del plano del objeto, verificación posterior de que el privilegio ya no está vigente y resultado por ítem con el nuevo estado `revocado`.
- **Bitácora de eventos con datos estructurados:** se añaden a `bitacora_eventos`, de forma idempotente, columnas con la operación, el principal, el objeto, el privilegio, la identidad con que se ejecutó y el origen. El campo de usuario contiene siempre al usuario llamante, que es el otorgante o quien revoca, nunca al service principal de la App, también cuando el plano de control se ejecuta en modo broker. Los otorgamientos ya registran un evento por ítem (1 a 1 y lote, desde `fronted-mejorado-base`), pero con los datos en el texto del detalle; desde este change los llevan también en esas columnas. La tabla se vacía una sola vez por entorno (sus datos son de pruebas), para que el origen sea exacto desde el primer evento.
- **TDD y suite completa** (unitarias, funcionales, de navegador, integrales y de aceptación) con salida JUnit XML en `results/fronted-mejorado-revocar/`.

## Capabilities

### New Capabilities

- `grant-revocation`: revocación de uno o varios privilegios directos con clasificación previa, autorización del llamante, confirmación de un solo uso, ejecución por canal, verificación posterior, resultados parciales por ítem y registro en bitácora.
- `direct-grants-inventory`: consulta de los privilegios directos vigentes de un principal y de un conjunto de objetos, leída del sistema real por plano, con el origen de cada privilegio, sin privilegios heredados y acotada al alcance de visibilidad de cada llamante.
- `revocation-ui`: pantalla Revocar accesos: filtros de principal y de objetos, grid de privilegios, filas pendientes, confirmación emergente única y reflejo del resultado por fila.

### Modified Capabilities

- `grant-domain-model`: el resultado por ítem admite el estado final `revocado` para las operaciones de revocación.
- `channel-adapters`: se añade el contrato de revocación por canal (resultado `revocado` o error, y no modificación de otros permisos).
- `audit-logging`: se añade el registro estructurado de otorgamientos y revocaciones, con el usuario llamante como otorgante, la identidad de ejecución, el origen del privilegio revocado y el evento consolidado del lote.
- `app-persistence`: se añade la evolución idempotente de columnas de las tablas existentes.
- `ui-navigation`: se añade la función «Revocar accesos» al menú principal y al menú de hamburguesa.
- `name-resolution`: se añade la resolución de nombres de objetos sin tipo indicado, que necesita el filtro de objetos de la pantalla de revocación (hoy toda resolución de objetos exige el grupo de tipo).

## Impact

- **Backend nuevo:** pipeline de revocación (`control_accesos/pipeline/`), servicio de inventario de privilegios directos (lectores por plano e índice de bitácora), operaciones del API de inventario y de revocación (`control_accesos/api/`, con sus rutas declaradas en el atributo `api` de la configuración) y su contraparte en el modo de canales simulados (`control_accesos/api/simulados.py`), que usan la ejecución local y las pruebas de navegador.
- **Backend modificado:** `control_accesos/dominio/enumeraciones.py` y `modelos.py` (estado `revocado`), `control_accesos/canales/contratos.py` y canales reales y simulados (`Revocar` deja de devolver `otorgado`), `control_accesos/persistencia/ddl.py` e inicializador (columnas nuevas), `control_accesos/bitacora/` (modelos, constructores y escritores), `control_accesos/pipeline/pipeline_grants.py` (campos estructurados en los eventos por ítem al otorgar), `control_accesos/resolucion/` (autoridad para revocar), `control_accesos/seleccion/` (resolución de objetos sin tipo), `config/app_properties.json`.
- **Frontend:** pantalla Revocar accesos, grid, diálogo de confirmación, entrada en el registro de funciones (`frontend/src/navegacion/funciones.ts`) y en el catálogo de textos, rutas nuevas en `frontend/src/configuracion/rutasApi.ts`.
- **Datos:** `bitacora_eventos` gana columnas anulables y se vacía una sola vez por entorno (`andresFree` y `andresAzureDev`), con aprobación del humano; `bitacora_errores` no se toca. No hay tablas nuevas.
- **Permisos del service principal de la App (acción humana):** lectura de `bitacora_eventos` para el índice y el origen; se documenta en `README.md`.
- **Seguridad:** la revocación es destructiva: nada se revoca al desmarcar, toda revocación exige un mensaje de confirmación que lista exactamente lo que se retirará, de un solo uso y con reclasificación al confirmar. El inventario aplica él mismo el alcance de cada llamante y no revela privilegios de objetos que no puede ver o administrar. El plano de control sigue ejecutándose con la identidad de la App en modo broker, con el usuario llamante registrado en la bitácora.
- **Dependencias:** ninguna biblioteca nueva: el grid usa `@tanstack/react-table` y `@tanstack/react-virtual`, y el mensaje de confirmación `@radix-ui/react-dialog`, ya instaladas por `fronted-mejorado-base`.
