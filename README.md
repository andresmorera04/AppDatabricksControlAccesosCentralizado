# AppDatabricksControlAccesosCentralizado

Aplicación (Databricks App) que **centraliza el otorgamiento de privilegios** sobre los objetos de Databricks, tanto del **plano de datos** (Unity Catalog) como del **plano de control** (workspace), resolviendo el problema de la administración de accesos descentralizada.

## Problema

Hoy, dar acceso en Databricks es un proceso fragmentado: cada tipo de objeto se autoriza por un mecanismo distinto (instrucciones SQL `GRANT`, Databricks SDK, Databricks REST API) y desde superficies distintas. Esto complica y hace lento otorgar accesos a catálogos, esquemas, tablas, cómputo, aplicaciones, tokens, etc.

## Solución

Una app **minimalista e intuitiva** que permite otorgar privilegios de forma centralizada sobre todos los objetos soportados, **actuando con los privilegios del usuario que la usa** (autenticación *on-behalf-of*): si el usuario no puede autorizar objetos del plano de datos pero sí del plano de control, la app ejecuta lo del plano de control y reporta "privilegios insuficientes" para lo demás — nunca aborta toda la operación.

### Objetos soportados y canales

| Plano de datos — Unity Catalog (canal SQL `GRANT`/`REVOKE`) | Plano de control (canal SDK/REST — Permissions API) |
|---|---|
| Catálogo | Cómputo clásico all-purpose (cluster) |
| Esquema | Cómputo serverless (interactivo y automated, vía *serverless compute objects*) |
| Tabla delta | SQL warehouse |
| Streaming table | Databricks App |
| Vista materializada | Uso de personal access token (Token Permissions API) |
| Vista SQL | |
| Volumen | |
| Modelo de ML (registered model) | |
| External location | |
| Connection de Unity Catalog | |

### Cardinalidades soportadas

- **1 a 1**: un principal, uno o varios privilegios, un objeto.
- **1 a N**: un principal, uno o varios privilegios, N objetos.
- **N a 1**: N principals, uno o varios privilegios, un objeto.
- **N a M**: **fuera de alcance** en esta versión (la app lo rechaza con mensaje explícito).

Un *principal* es un usuario, grupo o service principal.

### Arquitectura (pipeline)

```
Usuario (UI) -> PLAN -> PRE-FLIGHT -> EJECUTAR -> VERIFICAR -> REPORTE
                |         |             |            |           |
         construir    split por      por canal:    SHOW GRANTS  resultado
         solicitud    privilegios    SQL / SDK /   o lectura    por item:
                      del llamante   REST          de ACLs      otorgado /
                      (ejecutable                                fallido /
                       vs bloqueado)                             privilegios
                                                                 insuficientes
```

El corazón del dominio es la **matriz de compatibilidad privilegio x tipo de objeto** (declarativa): valida solicitudes, filtra la UI y genera mensajes de error precisos.

## Decisiones aprobadas

| # | Decisión | Valor |
|---|----------|-------|
| D1 | Stack UI | Python + Streamlit/Gradio, desplegado como **Databricks App** |
| D2 | Identidad | **On-behalf-of** (OAuth del usuario): la app actúa con los privilegios del llamante |
| D3 | Serverless | Gestionado vía *serverless compute objects* (Permissions API, `CAN_USE`/`CAN_MANAGE`). La activación del feature es **manual** y está fuera de la app |
| D4 | PAT | Token Permissions API (`authorization/tokens`, `CAN_USE`) |
| D5 | Workspaces de prueba | Primario: **`andresFree`** (Free Edition, perfil CLI). Backup: **`andresAzureDev`** (Azure + Unity Catalog + Enterprise, cómputo híbrido) — pruebas mínimas necesarias **pre-aprobadas** por el usuario (p. ej. cómputo clásico, que exige Enterprise); todo lo posible se prueba en Free Edition |
| D6 | Cardinalidades | 1 a 1, 1 a N, N a 1. **N a M fuera de alcance** |

## Plan de desarrollo: 10 changes OpenSpec

El desarrollo sigue el ciclo completo de OpenSpec (proposal → specs → design → tasks → implementación → archivo), **un change a la vez, en este orden**:

| Orden | Change | Contenido | Depende de |
|-------|--------|-----------|------------|
| C1 | `core-domain` | Modelo de dominio (`Principal`, `ObjetoSecurable`, `Privilegio`, `SolicitudGrant`, `ResultadoGrant`), **matriz privilegio x objeto**, contratos de canales (SQL/SDK/REST), pipeline plan→pre-flight→ejecutar→verificar→reporte. Aquí nace la infraestructura pytest (TDD, `python_functions = Test*`) | — |
| C2 | `persistencia-bitacora` | Archivo de propiedades `config/app_properties.json` (regla No HardCoded; atributo `catalogo`, default `control`), esquema delta dedicado `control_acceso_app` (idempotente), tablas `bitacora_eventos` (con `usuario`) y `bitacora_errores` (detalle `STRUCT<...>`) con liquid clustering + CDF + optimizeWrite + autoCompact, capa de persistencia POO con PySpark, integridad PK/FK en código | C1 |
| C3 | `auth-caller-obo` | Autenticación on-behalf-of, resolución de privilegios efectivos del llamante, clasificación por plano, **split ejecutable/bloqueado** con mensajes de privilegios insuficientes; alimenta el campo `usuario` de la bitácora | C1, C2 |
| C4 | `grants-uc-datos` | Grants 1 a 1 por canal SQL sobre catálogos, esquemas, tablas delta, streaming tables, vistas materializadas, vistas SQL, volúmenes y modelos ML. Primera *vertical slice* de punta a punta | C1–C3 |
| C5 | `grants-batch` | Cardinalidades 1 a N y N a 1 con resultados parciales por ítem y reporte consolidado; rechazo explícito de N a M | C1, C3, C4 |
| C6 | `grants-uc-externos` | Grants sobre external locations y connections de Unity Catalog (canal SQL) | C1–C5 |
| C7 | `grants-compute` | Grants sobre clusters clásicos, serverless compute objects y SQL warehouses (Permissions API). Tests de cómputo clásico solo en `andresAzureDev` con aprobación (`@pytest.mark.azure_approval`) | C1–C3, C5 |
| C8 | `grants-apps-tokens` | Grants sobre Databricks Apps y uso de personal access tokens (Permissions API + Token Permissions API) | C1–C3, C5, C7 |
| C9 | `web-ui-minimalista` | Interfaz Streamlit/Gradio como Databricks App: selección de principal/privilegios/objetos, previsualización del split, reporte por ítem | C1–C8 |
| C10 | `test-suite-e-informes` | Suite de aceptación formal trazable a los criterios de cada proposal + generador de **informes por change** (Markdown/HTML) e informe consolidado | C1–C9 |

Los `proposal.md` de los 10 changes ya están capturados en `openspec/changes/`. Los specs, design y tasks de cada change se desarrollan al llegar su turno en el ciclo.

## Estándar de desarrollo

### Convención de nombres
- Todo el desarrollo se hace en idioma **español**.
- Constantes: `NOMBRE_CONSTANTE` (mayúsculas, sin underscore inicial).
- Variables y objetos declarados: `snake_case` en minúscula.
- Clases: `PascalCase`.
- Funciones y métodos: `PascalCase` (pytest se configura con
  `python_functions = Test*` para descubrir las pruebas).
- Instrucciones SQL inyectadas en código Python: completamente en MAYÚSCULAS.

### Reglas
- **Configuración no hardcodeada (regla estricta)**: ningún valor fijo embebido
  en el código; todo valor se toma del archivo de propiedades de la aplicación
  `config/app_properties.json`. De momento contiene solo el atributo
  `"catalogo"` (valor por defecto: `control`); crecerá con el proyecto.
- **Persistencia**: toda tabla que necesite la app es una **tabla delta** en el
  esquema dedicado `control_acceso_app` (creado idempotentemente por la app en
  el catálogo configurado), y toda tabla es **idempotente**.
- Toda tabla delta lleva: **liquid clustering** (`CLUSTER BY`),
  **change data feed** (`delta.enableChangeDataFeed`),
  **optimizeWrite** (`delta.autoOptimize.optimizeWrite`) y
  **autoCompact** (`delta.autoOptimize.autoCompact`).
- **Bitácora de eventos generales**: tabla delta que registra todo lo que hace
  la app, incluido el `usuario` que provoca el evento (identidad OBO).
- **Bitácora de errores**: todo error se controla con try/except y se registra
  con el máximo detalle; el campo de detalle del error es de tipo `STRUCT<...>`.
- **Prohibido Lakebase** en esta versión.
- Comentarios detallados en cada bloque, método, función y clase.
- **POO** como vía principal de desarrollo.
- **PySpark al máximo**; bibliotecas tradicionales solo como fallback; cálculos
  masivos con funciones masivas de PySpark (p. ej. `withColumn`); ciclos solo
  en casos puntuales no optimizables.
- La integridad de llave primaria, llaves foráneas e integridad referencial se
  garantiza **desde el código de la aplicación** (Delta no las enforce).
- **Activación del entorno Python**: las bibliotecas de Python se activan con el
  comando `source ~/.venv/bin/activate`. Todo comando `python`, `pip` o
  `pytest` se ejecuta con ese entorno virtual activado (Python 3.14); sin la
  activación, los comandos caen en el Python del sistema, que no tiene las
  dependencias del proyecto.
- **Prohibición de instalación por la IA** (regla estricta): queda
  terminantemente prohibido que la IA instale cualquier biblioteca, bash,
  aplicación o binario en la Mac. Si la instalación de algo es necesaria, la IA
  debe solicitarla al humano y justificarla a detalle (qué se instala, para qué
  y su impacto). Solamente el humano puede aplicar la instalación, o bien dar
  su aprobación y autorización explícita a la IA para que la realice.
- **Secretos y datos de entorno de pruebas (regla estricta)**: ninguna
  credencial se versiona. Los datos sensibles que requiera una prueba (p. ej. el
  SQL Server de pruebas de la fixture de connection de C6) se leen de
  **variables de entorno** con prefijo `CONTROL_ACCESOS_`; la plantilla sin
  secretos está en `.env.example` (versionada) y el archivo local `.env` queda
  gitignoreado. Si faltan las variables, la fixture no se crea y la prueba se
  **salta con el motivo documentado**, nunca falla. Además, todo texto de error
  que se registre o se publique en informes debe **redactar** los valores
  sensibles antes de guardarse: el motor SQL devuelve los fallos de DDL con la
  sentencia completa, y esos textos acaban en el motivo del skip y en los JUnit
  XML de `results/`, que sí se versionan.

## Metodología: TDD y suite de testing

- **Test-Driven Development (TDD)**: primero la prueba que falla, luego la implementación mínima, luego refactor (red → green → refactor). La infraestructura pytest se crea en C1 y **cada `proposal.md` de C2–C10 declara TDD explícitamente** como método de implementación del change.
- **Suite por change** (obligatoria para completarlo):
  - **Unitarias**: lógica pura (matriz, validaciones, split, cardinalidades, reportes) con canales simulados.
  - **Funcionales**: flujo completo con canales *fake* que imitan respuestas y errores reales (`PERMISSION_DENIED`, objeto inexistente, etc.).
  - **Integrales**: contra workspace real, marcadas por perfil: `@pytest.mark.free` (`andresFree`) y `@pytest.mark.azure_approval` (`andresAzureDev`, omitidas por defecto).
  - **Aceptación**: trazables 1:1 a los criterios de aceptación del `proposal.md` del change.
- **Informes por change** (C10): durante C1–C9 cada change ejecuta y conserva los resultados de sus cuatro capas con `pytest --junitxml`. C10 agrega el generador y produce **retroactivamente** `reports/<change>/report.md|html` para C1–C9, con cada prueba, su capa y su resultado PASS/FAIL, más el informe consolidado del sistema. La generación formal de informes no bloquea la implementación ni la finalización de C1–C9; los changes futuros sí deberán generar su informe formal para ser archivados.

## Notas y limitaciones conocidas

- El control de acceso serverless aplica a notebooks, Databricks Connect, jobs y pipelines; **no** cubre DBSQL, Model Serving ni Databricks Apps (cada uno tiene su propio ACL, cubierto en C7/C8).
- Los serverless compute objects *default* no se renombran ni eliminan; la app solo gestiona sus permisos.
- Free Edition no dispone de cómputo clásico: esas pruebas de integración viven en `andresAzureDev` bajo aprobación.
- **Distribución de pruebas por entorno**: `andresFree` es el entorno primario y donde corre todo lo posible; las pruebas integrales en `andresAzureDev` se limitan al mínimo necesario que Free Edition no puede cubrir (por ejemplo, permisos sobre cómputo clásico) y están **pre-aprobadas** por el humano. El marker `azure_approval` las excluye de la suite por defecto (`pytest -m "not azure_approval"`); se ejecutan explícitamente con `pytest -m azure_approval`.
- **Fixtures integrales de objetos externos (C6)**: la external location se crea contra `andresAzureDev` descubriendo por API el storage credential y la cuenta del workspace (nada hardcodeado) sobre el contenedor de pruebas `test`; la connection se crea contra `andresFree` con los datos del SQL Server de pruebas tomados de variables de entorno (`CONTROL_ACCESOS_SQLSERVER_*`, ver `.env.example`). Sin esas variables exportadas, las integrales de connection se saltan con motivo documentado y el resto de la suite sigue en verde.

## Uso de la interfaz y autoridad del llamante

1. Elija el **tipo de principal** y uno o varios principals de ese tipo.
2. Elija el **tipo de objeto**. Para objetos de Unity Catalog, el catálogo y el
   esquema se eligen en listas desplegables encadenadas; los objetos finales
   admiten selección múltiple. La interfaz admite 1 a 1, 1 a N y N a 1.
3. Elija los privilegios y pulse **Previsualizar autorización**.
4. Revise el resultado y pulse **Confirmar y ejecutar**. Cualquier cambio en la
   selección invalida la previsualización; la autoridad se vuelve a comprobar al
   ejecutar.

Si un objeto previsualizado deja de existir antes de confirmar, la interfaz lo
nombra y no ejecuta nada.

Cada ítem no otorgado muestra un motivo que distingue un **rechazo por
autoridad** de un **fallo técnico**.

En la bitácora de eventos, `usuario` es siempre quien pidió el cambio y el
detalle declara con qué identidad se escribió: **credencial del llamante** en
Unity Catalog y Databricks Apps, **identidad de la App** en el resto del plano de
control. Los ítems bloqueados o rechazados por autoridad no declaran identidad.

### Quién puede otorgar

| Rol | Plano de datos (Unity Catalog) | Plano de control y serverless |
|---|---|---|
| Propietario del objeto | Sí; lo decide Unity Catalog | Si tiene `CAN_MANAGE` o `IS_OWNER` sobre el objeto |
| Administrador del metastore | Sí; lo decide Unity Catalog | Solo si además administra el workspace o el objeto |
| Administrador de la cuenta | Lo que decida Unity Catalog | Solo si además administra el workspace o el objeto |
| Administrador del workspace (grupo `admins`) | Solo sobre lo que posee | Sí |

- **Plano de datos.** La previsualización es orientativa: indica si los
  otorgamientos consultados confirman su autoridad, pero no bloquea. El grant se
  ejecuta con su credencial y Unity Catalog lo acepta o lo rechaza.
- **Plano de control y serverless** (cómputo clásico, cómputo serverless, SQL
  warehouses, Databricks Apps y uso de tokens). Autoriza el nivel de
  administración sobre el objeto, directo o heredado, o la pertenencia al grupo
  de administradores del workspace. Un administrador de cuenta o de metastore que
  necesite operar aquí debe tener además el rol de administrador del workspace o
  administrar el objeto.
- Diferenciar a los administradores de cuenta y de metastore en el plano de
  control por su rol queda para una **versión futura**.

Las políticas se declaran en `config/app_properties.json`
(`politica_autoridad_por_plano`, `niveles_administracion_control`,
`grupo_administradores_workspace` y
`privilegios_confirmacion_autoridad_datos`). La ruta CLI/lote no las usa y
mantiene la coincidencia exacta del privilegio.

## Privilegios del service principal del modo broker

El change `app-broker-identidad-ejecucion` introduce un **modelo broker**: la
autorización se evalúa siempre con la identidad del llamante (OBO), y la
ejecución de las superficies que el token del usuario no cubre (SCIM y ACLs del
plano de control) la realiza el service principal de la App.

Como **recurso de despliegue** (asignado por el humano, design.md D5), el
service principal de la Databricks App recibe:

| Concepto | Valor |
|---|---|
| Service principal | `app-62644q control-accesos-spike` (applicationId `8be05e5d-0808-4698-a26f-1a5f7a4b63a0`) |
| Rol de workspace | **Workspace admin** (pertenencia directa al grupo SCIM `admins`) |
| Entitlement | `databricks-sql-access` → **Databricks SQL Access** |
| Entitlement | `workspace-access` → **Workspace Access** |
| Entitlement | `workspace-consume` → **Consumer Access** |
| Rollback | Retirar el SP del grupo `admins` y quitar los tres entitlements |

### Permisos de Unity Catalog sobre las bitácoras

La App escribe las bitácoras con la identidad de su service principal. El rol
Workspace admin no le concede permisos de Unity Catalog, así que hay que
otorgarlos tras crear las tablas y en cada entorno; sin ellos no quedan
registrados ni los eventos ni los errores.

Sustituya `<catalogo>` por el catálogo del entorno y `<applicationId>` por el
Client Id del service principal de la App
(`databricks apps get securitymanager`). El catálogo es el atributo `catalogo`
de `config/app_properties.json` (`control`), salvo que el host del workspace
termine en un sufijo declarado en `catalogo_por_sufijo_host` (en Azure
Databricks, `control_dev`). Desde la terminal el host se toma de
`DATABRICKS_HOST`; sin esa variable se usa `catalogo`.

```sql
GRANT USE CATALOG ON CATALOG <catalogo> TO `<applicationId>`;
GRANT USE SCHEMA ON SCHEMA <catalogo>.control_acceso_app TO `<applicationId>`;
GRANT SELECT, MODIFY ON TABLE <catalogo>.control_acceso_app.bitacora_eventos TO `<applicationId>`;
GRANT SELECT, MODIFY ON TABLE <catalogo>.control_acceso_app.bitacora_errores TO `<applicationId>`;
```

Verifíquelo con `SHOW GRANTS` sobre cada tabla. Para revertirlo, ejecute las
mismas sentencias con `REVOKE … FROM`.

Estos privilegios habilitan la EJECUCIÓN; **no** sustituyen la autorización del
llamante: toda escritura broker exige validación previa de los privilegios
efectivos del llamante y su revalidación al confirmar (design.md D2 del change).
Cualquier propuesta de reducirlos se gestiona como un change de OpenSpec
separado con evidencia (spec `app-broker-grants`).

## Despliegue de `securitymanager` (Databricks App, título `SecurityManager`)

La interfaz se publica como Databricks App **`securitymanager`** (título de UI
`SecurityManager`). Es ejecutable
tanto en `andresFree` como en `andresAzureDev` (dominio real de producción); la
configuración es dinámica por entorno a través de `config/app_properties.json`.

### Dependencias

- **Runtime** (`requirements.txt`): `streamlit` y `databricks-sdk`. **No** incluye
  `databricks-connect` ni `pyspark` (corrección F2: el SQL remoto usa la
  Statement Execution API con la credencial OBO).
- **Desarrollo** (`requirements-dev.txt`): `pytest`, `pyspark`, `delta-spark` y
  los pins compartidos (para la regresión de C1–C8). No incluye `-r requirements.txt`.

### Ejecución local

```bash
source ~/.venv/bin/activate
streamlit run app.py
```

Sin contexto de Databricks App (sin header `x-forwarded-access-token`) la
composición falla con error controlado de identidad: la interfaz se muestra y
deshabilita previsualización/ejecución.

### Despliegue (bundle sync + apps create/deploy)

```bash
databricks bundle sync                              # sube el bundle desplegable a WSFS
databricks apps create --profile <PERFIL> --forward-user-access-token \
  --json '{"name":"securitymanager","user_api_scopes":["sql","apps","catalog.catalogs","catalog.schemas","catalog.tables","catalog.connections","workspace.workspace"]}'
databricks apps deploy securitymanager --source-code-path /Workspace/Users/<usuario>/spike-control-accesos --profile <PERFIL>
```

> `apps create` no admite nombre posicional junto a `--json` (el nombre va en el JSON); `apps deploy` sí lleva el nombre posicional.

> En Azure Databricks, la App **permanece detenida fuera de las ejecuciones de prueba** (regla de costos, D13): se arranca solo para correr pruebas y se detiene al terminar.

### Scopes, recursos y configuración por entorno

> **Volúmenes y external locations** se listan con `SHOW VOLUMES` y
> `SHOW EXTERNAL LOCATIONS` por la sesión SQL del usuario (scope `sql`):
> Databricks Apps no ofrece un scope de usuario para sus APIs REST.

- **Scopes OBO de la App** (consentidos por el humano): `sql`, `apps`,
  `catalog.catalogs`, `catalog.schemas`, `catalog.tables`,
  `catalog.connections`, `workspace.workspace`.
- **Recurso broker**: `Workspace admin` + entitlements (`databricks-sql-access`,
  `workspace-access`, `workspace-consume`) en el service principal de la App
  (ver sección *Privilegios del service principal del modo broker*).
- **`IdWarehouse`** (`id_warehouse` + `variable_entorno_id_warehouse`
  `CONTROL_ACCESOS_ID_WAREHOUSE`): id del SQL warehouse de ejecución del SQL
  OBO, dinámico por entorno; el llamante necesita `CAN USE` sobre ese warehouse.

### Rollback

Retirar el `Workspace admin` y los entitlements del service principal, detener
el despliegue (`databricks apps delete securitymanager`) y revertir el commit.
Las tablas de bitácora permanecen; los grants/ACLs de prueba se revocan/fixture
(capa integral).

## Licencia

Ver [LICENSE](LICENSE).
