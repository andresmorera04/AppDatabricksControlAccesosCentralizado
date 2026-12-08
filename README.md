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
- **N a M**: N principals, uno o varios privilegios, M objetos de **un mismo
  tipo** (desde `fronted-mejorado-seleccion`). Genera un ítem por cada
  combinación principal-objeto-privilegio, con resultados parciales por ítem.

Un *principal* es un usuario, grupo o service principal; una misma solicitud
puede mezclar los tres tipos. Los objetos deben ser de un único tipo, salvo las
cuatro variantes de **«Tablas / Vistas»** (tabla delta, streaming table, vista
SQL y vista materializada), que cuentan como un mismo tipo: cada ítem se evalúa
y se ejecuta con el tipo real de su objeto. Una solicitud con objetos de tipos
distintos se rechaza con un mensaje explícito.

Una solicitud admite como máximo `limite_items_por_lote` ítems (200, en
`config/app_properties.json`); por encima del límite la interfaz lo avisa antes
de previsualizar y el servidor la rechaza.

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
| D1 | Stack UI | FastAPI (Python) + React y TypeScript compilado con Vite, desplegado como **Databricks App** (desde `fronted-mejorado-base`; hasta entonces, Streamlit) |
| D2 | Identidad | **On-behalf-of** (OAuth del usuario): la app actúa con los privilegios del llamante |
| D3 | Serverless | Gestionado vía *serverless compute objects* (Permissions API, `CAN_USE`/`CAN_MANAGE`). La activación del feature es **manual** y está fuera de la app |
| D4 | PAT | Token Permissions API (`authorization/tokens`, `CAN_USE`) |
| D5 | Workspaces de prueba | Primario: **`andresFree`** (Free Edition, perfil CLI). Backup: **`andresAzureDev`** (Azure + Unity Catalog + Enterprise, cómputo híbrido) — pruebas mínimas necesarias **pre-aprobadas** por el usuario (p. ej. cómputo clásico, que exige Enterprise); todo lo posible se prueba en Free Edition |
| D6 | Cardinalidades | 1 a 1, 1 a N, N a 1 y, desde `fronted-mejorado-seleccion`, N a M de un mismo tipo de objeto (las variantes de «Tablas / Vistas» cuentan como un tipo), con un límite configurable de ítems por solicitud |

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

### Convención de nombres del frontend (TypeScript)
Desde el change `fronted-mejorado-base` la interfaz es una SPA en React +
TypeScript (`frontend/`). Su convención es **híbrida** (decisión del humano del
2026-11-30, `design.md` D11): identificadores idiomáticos del ecosistema, más
las reglas del proyecto que no dependen del lenguaje.

- Variables y funciones: `camelCase` (p. ej. `ejecutarSonda`).
- Componentes de React, tipos e interfaces: `PascalCase` (p. ej. `MenuPrincipal`).
- Hooks de React: `useX` en `camelCase` (p. ej. `useMarcaVisual`); React exige
  ese prefijo para reconocerlos.
- Constantes: `MAYUSCULAS_CON_GUIONES` (p. ej. `CHANGE_POR_DEFECTO`).
- Campos de datos del API: en `snake_case`, tal como los emite Python, sin capa
  de conversión; los tipos TypeScript del contrato reflejan esos nombres.
- Se conservan del estándar del proyecto: nombres, comentarios y textos en
  español; nada hardcodeado (colores, familias tipográficas, textos, límites y
  rutas del API salen del tema, del catálogo de textos o de
  `config/app_properties.json`); TDD.
- **Verificación automática:** ESLint (`frontend/eslint.config.js`) hace cumplir
  los nombres y prohíbe colores y familias tipográficas literales. Se ejecuta
  con `npm run lint` dentro de `frontend/`, no admite advertencias y forma
  parte de `npm run compilar`: el frontend no compila si el lint falla.
- Pruebas: Vitest (`*.test.ts(x)` junto al código) y Playwright (`frontend/e2e/`),
  con descripciones en español y salida JUnit XML en `results/<change>/`.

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

1. Elija uno o varios **principals**. El selector ofrece usuarios, grupos y
   service principals a la vez, cada uno con su tipo; no hace falta elegir antes
   un tipo. Los service principals se muestran como `Client Id (Display Name)`
   (solo el Client Id si no tienen nombre para mostrar).
2. Elija el **tipo de objeto**. «Tablas / Vistas» reúne tablas delta, streaming
   tables, vistas SQL y vistas materializadas e indica la variante de cada
   objeto. Para los tipos contenidos en un catálogo o esquema hay dos modos:
   **«Explorar por catálogo»** (catálogo y esquema en listas encadenadas; los
   objetos marcados se conservan al cambiar de esquema o de catálogo) y
   **«Escribir o pegar nombres»** (solo el campo de objeto, con el nombre
   completo). Pegar nombres completos explorando cambia de modo y lo avisa. La
   interfaz admite 1 a 1, 1 a N, N a 1 y N a M.
3. Elija los privilegios (para «Tablas / Vistas», la unión de los de sus
   variantes; un privilegio que no aplique a una variante queda bloqueado por la
   matriz en sus ítems) y pulse **Previsualizar**.
4. Revise el resultado y pulse **Confirmar y otorgar**. Cualquier cambio en la
   selección invalida la previsualización; la autoridad se vuelve a comprobar al
   ejecutar.

**Uso del selector.** Cada selector combina tres formas de elegir:

- **Casillas** en una lista desplegable, con «Marcar visibles» y «Limpiar».
  La lista se puede abrir, recorrer, marcar y cerrar solo con el teclado.
- **Búsqueda.** Filtra las opciones mientras se escribe. Si el listado viene
  recortado (más de `limite_opciones_descubrimiento` opciones, 500), la interfaz
  lo indica y busca en el workspace tras una breve espera (`busqueda_remota`).
- **Nombres escritos o pegados** (ver abajo). Cada nombre se convierte en una
  **ficha** con su estado, distinguible por icono y texto además del color:
  *Validando*, *Válido*, *Con error* (inexistente o con formato incorrecto, con
  su motivo), *Ambiguo: elige uno* (por ejemplo, un nombre que comparten un
  grupo y un service principal) o *No se pudo validar* (error del workspace,
  con reintento). Los nombres de un pegado se validan en una sola consulta, sin
  bloquear la pantalla, y el resultado se anuncia a las tecnologías de apoyo.

Las fichas con error se corrigen en línea; el recuento muestra cuántas son
válidas y cuántas tienen error, y «Quitar inválidos» las retira de una vez. Una
ficha enfocada se quita con la tecla de borrado. El área de fichas muestra completas hasta 10 fichas (`presentacion_selector.fichas_visibles_sin_desplazamiento` en `config/app_properties.json`); con más, el área conserva esa altura y muestra su propia barra de desplazamiento, sin alargar la pantalla, mientras el recuento y «Quitar inválidos» siguen visibles encima. Al recorrer las fichas con Tab, la ficha enfocada se desplaza a la vista. No se puede previsualizar
mientras haya fichas con error, ambiguas, sin validar o en validación: la
pantalla indica cuántas hay que corregir y ofrece quitarlas, o espera a que
termine la validación. La existencia se comprueba contra el workspace con la
visibilidad del llamante, no contra los listados, de modo que un objeto o un
principal fuera del límite de listado también se encuentra por su nombre.

Si un objeto previsualizado deja de existir antes de confirmar, la interfaz lo
nombra y no ejecuta nada.

Cada ítem no otorgado muestra un motivo que distingue un **rechazo por
autoridad** de un **fallo técnico**.

En la bitácora de eventos, `usuario` es siempre quien pidió el cambio y el
detalle declara con qué identidad se escribió: **credencial del llamante** en
Unity Catalog y Databricks Apps, **identidad de la App** en el resto del plano de
control. Los ítems bloqueados o rechazados por autoridad no declaran identidad.

### Nombres escritos o pegados

Los selectores de principals y de objetos admiten nombres escritos o pegados
(por ejemplo, una columna copiada de una hoja de cálculo). Las reglas viven en
`seleccion_por_nombres` de `config/app_properties.json`; el servidor vuelve a
separar y validar el texto original y su resultado es el que vale.

**Separadores de elementos.** Coma, punto y coma, barra vertical, salto de línea
y tabulación separan un nombre del siguiente. El punto y el espacio **no**
separan: el punto forma parte del nombre calificado y de los correos, y los
nombres de grupo pueden llevar espacios.

| Texto pegado | Nombres resultantes |
|---|---|
| `ventas.core.clientes, ventas.core.pedidos; ventas.core.facturas \| ventas.core.pagos` | cuatro nombres |
| `ventas.core.clientes` | uno solo (el punto no separa) |
| `ana.mora@empresa.com` | uno solo |
| `Equipo de Datos, Equipo de Riesgo` | dos, con sus espacios |
| `,, ventas.core.clientes ;; ; ventas.core.pedidos ,\|` | dos (sin nombres vacíos) |
| `Ventas.Core.Clientes, ventas.core.clientes` | uno (los repetidos se unen sin distinguir mayúsculas) |

Se ignoran los espacios al inicio y al final de cada nombre. Un pegado admite
como máximo `maximo_nombres_por_pegado` nombres distintos (200).

**Formato del nombre por tipo de objeto.** En el modo «Escribir o pegar
nombres» el nombre debe estar completo:

| Tipo de objeto | Formato |
|---|---|
| Tablas / Vistas, volumen, modelo de ML | `catalogo.esquema.objeto` |
| Esquema | `catalogo.esquema` |
| Catálogo, external location, connection, cómputo, SQL warehouse, Databricks App, uso de token | nombre simple |

Un nombre con otra cantidad de partes o con una parte vacía (`ventas..clientes`)
queda marcado con error y el formato esperado. La barra inclinada se acepta
entre partes y se convierte en punto: `ventas/core/facturas` se comprueba como
`ventas.core.facturas`. En los tipos de nombre simple, la barra y el punto son
parte del nombre.

**Acentos graves.** Un nombre o una parte entre acentos graves protege su
contenido de la separación: `` `ventas`.`core`.`tabla,rara`; ventas.core.otra ``
da dos nombres, y el primero se comprueba como `ventas.core.tabla,rara`.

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

## Revocar accesos

La función **Revocar accesos** (change `fronted-mejorado-revocar`) muestra los
privilegios directos vigentes y retira los que ya no correspondan, con
confirmación previa y resultado por fila.

### Quién puede revocar

Revocar se rige por las **mismas reglas de autoridad que otorgar** sobre ese
objeto (ver «Quién puede otorgar»), y la autoridad se valida en la misma acción:

- **Plano de datos (Unity Catalog).** El `REVOKE` se ejecuta con la credencial
  del llamante y lo acepta o lo rechaza Unity Catalog.
- **Plano de control y serverless.** Se ejecuta con la misma identidad con que
  se otorga sobre ese objeto (credencial del llamante en Databricks Apps,
  service principal de la App en cómputo, SQL warehouses y uso de tokens), solo
  después de validar que el llamante tiene nivel de administración sobre el
  objeto, directo o heredado, o pertenece al grupo `admins` del workspace.

Sin autoridad no se revoca nada. Un privilegio puede revocarse aunque no lo
haya otorgado la App, con las mismas validaciones, verificación y registro.

### Qué ve cada llamante

El inventario es de solo lectura y **ver una fila no autoriza a revocarla**: la
autoridad se comprueba al revocar.

| Llamante | Plano de datos | Plano de control |
|---|---|---|
| Administrador del metastore | Todos los privilegios directos | Los objetos que administra |
| Otro llamante | Los de los objetos que posee, directamente o por ser propietario de su catálogo o esquema, o sobre los que tiene `MANAGE` | Los objetos que administra (nivel de administración directo o heredado, o grupo `admins`) |

- Haber otorgado un privilegio **no** basta para verlo, y ser administrador del
  workspace o de la cuenta no amplía el alcance del plano de datos.
- En el plano de control se muestran los permisos de **todos** los principals
  de cada objeto administrado, sin filtrar por quién los otorgó.
- Si no puede determinarse si el llamante es administrador del metastore, la
  pantalla lo advierte y aplica el alcance reducido.
- La pantalla explica sobre el grid con qué alcance se muestra cada plano, y
  avisa cuando una fuente no pudo consultarse o el resultado puede estar
  incompleto. Un fallo nunca se presenta como ausencia de privilegios.

### Solo privilegios directos

El grid muestra únicamente privilegios **otorgados directamente** al principal
sobre el objeto. No muestra ni revoca los heredados de un grupo ni de un
catálogo o esquema contenedor: se retiran donde se otorgaron. La propiedad de
un objeto del plano de control (`IS_OWNER`) aparece con la casilla
deshabilitada y su motivo; la propiedad en Unity Catalog no es un privilegio
otorgado y no figura en el inventario. `ALL PRIVILEGES` aparece como una única
entrada, tal como está otorgado.

### Columna Origen

- **Otorgado por la App**: la bitácora (`bitacora_eventos`) registra que la App
  otorgó ese privilegio a ese principal sobre ese objeto y no registra una
  revocación posterior.
- **Externo**: cualquier otro caso (otorgado fuera de la App o antes de su
  despliegue). La falta de registro no impide verlo ni revocarlo.
- **No determinado**: la bitácora no pudo consultarse; la pantalla lo advierte.

### Cómo retirar uno o varios privilegios

1. Busque por **principal** (uno solo, de la lista o escrito), por **objetos**
   (uno o varios, de cualquier tipo, sin elegir antes un tipo) o por ambos. Con
   un principal elegido, la lista de objetos ofrece solo aquellos sobre los que
   tiene privilegios directos; sin principal, los registrados por la App que
   usted ve o administra. Un nombre que corresponde a objetos de tipos
   distintos queda como ficha ambigua hasta elegir uno.
2. En el grid (ordenable y filtrable por texto), **desmarque la casilla
   «Privilegio Activo»** de cada privilegio a retirar. Desmarcar no revoca nada
   ni llama al servidor: la fila queda «Pendiente de retirar» y se puede volver
   a marcar. No hay casilla para desmarcar todas a la vez.
3. Pulse **«Retirar N privilegios»**. La App clasifica el lote (solo lectura) y
   abre **un único mensaje** con la lista; las filas bloqueadas aparecen aparte
   con su motivo y no se revocan, y las de un privilegio propio llevan una
   advertencia. El foco empieza en «No»; escape o pulsar fuera equivalen a «No».
   Desde `umbral_confirmacion_reforzada_revocacion` filas (10) hay que escribir
   la cantidad para habilitar «Sí». El máximo por lote es
   `limite_items_por_lote`.
4. Con **«Sí»** se revocan exactamente los privilegios listados, revalidando la
   autoridad. Cada fila refleja su resultado: revocada (no se reactiva desde
   aquí; se otorga desde Otorgar accesos), restaurada con su motivo si falló o
   faltó autoridad, o «Ya no estaba vigente». La pantalla muestra los totales.

Cambiar o actualizar la búsqueda, o salir de la pantalla, con filas pendientes
pide confirmación porque las descarta; ordenar o filtrar por texto no.

### Qué queda en la bitácora

- Un **evento por ítem** en `bitacora_eventos` con `operacion = revocar`,
  principal, objeto, privilegio, `identidad_ejecucion` y `origen_privilegio`
  (`app` o `externo`). `usuario` es siempre quien revoca, nunca el service
  principal de la App.
- Las revocaciones no completadas se registran con su resultado real
  (`fallido` o `privilegios_insuficientes`) y su motivo. Un privilegio que ya no
  estaba vigente no se registra como revocación.
- Un **evento consolidado** del lote con el usuario, la cantidad de ítems y los
  totales por resultado, también para un lote de un solo ítem.
- Un fallo de la bitácora no oculta al usuario el resultado de la revocación.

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

El `SELECT` sobre `bitacora_eventos` no es solo para escribir: desde el change
`fronted-mejorado-revocar` la App **lee** esa tabla para saber qué privilegios
otorgó ella misma (origen «otorgado por la App» del inventario de revocación).
Sin ese permiso el inventario no puede distinguir el origen.

### Columnas estructuradas de `bitacora_eventos`

Cada evento por ítem de un otorgamiento o de una revocación registra, además de
`id_evento`, `marca_tiempo`, `usuario`, `accion`, `detalle` y `resultado`, estas
columnas anulables (los demás eventos y los registros anteriores las dejan
vacías):

| Columna | Contenido |
|---|---|
| `operacion` | `otorgar` o `revocar` |
| `principal`, `tipo_principal` | Beneficiario del privilegio: identificador y tipo |
| `objeto`, `tipo_objeto` | Nombre completo y tipo real del objeto |
| `privilegio` | Privilegio del ítem |
| `identidad_ejecucion` | `llamante` o `app` (ver abajo) |
| `origen_privilegio` | Solo en revocaciones: `app` (lo otorgó la App) o `externo` |

- **`usuario` es el otorgante o quien revoca** en todos los eventos de
  otorgamiento y de revocación: siempre el usuario llamante, nunca el service
  principal de la App. En el plano de control es el único registro de quién hizo
  el cambio, porque el permiso de Databricks no lo guarda.
- **`identidad_ejecucion`** dice con qué identidad se escribió el cambio: `llamante`
  para Unity Catalog y Databricks Apps (credencial del usuario) y `app` para
  cómputo, SQL warehouses y uso de tokens en el modo broker (service principal de
  la App, tras validar la autoridad del llamante). El sufijo
  «ejecución: …» del `detalle` se conserva.
- **Evolución de la tabla.** Al inicializar la persistencia se añaden con
  `ALTER TABLE … ADD COLUMNS` solo las columnas que falten; si ya están, la tabla
  no se modifica. Las propiedades delta y el liquid clustering no cambian. La
  inicialización la ejecuta una identidad con permiso para alterar la tabla (su
  propietario); el service principal de la App solo necesita los permisos de
  arriba.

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

### Arquitectura (desde `fronted-mejorado-base`)

La App es un único proceso Python: **FastAPI** expone el API (`/api/...`) y sirve
el frontend compilado (React + TypeScript con Vite, `frontend/dist`). Node solo
se usa en la Mac para compilar y probar el frontend; el contenedor no lo necesita.
`app.py` arranca uvicorn con **un solo proceso de trabajo** (el almacén de
previsualizaciones vive en memoria) en el puerto que inyecta la plataforma.

### Dependencias

- **Runtime** (`requirements.txt`): `fastapi`, `pydantic`, `uvicorn` y
  `databricks-sdk`. **No** incluye
  `databricks-connect` ni `pyspark` (el SQL remoto usa la Statement Execution API).
- **Desarrollo de Python** (`requirements-dev.txt`): `pytest`, `pyspark`,
  `delta-spark`, `httpx` (cliente de pruebas del API) y los pines compartidos.
- **Frontend** (`frontend/package.json`, versiones exactas con
  `package-lock.json`): React, TypeScript, Vite, TanStack Query/Table/Virtual,
  Radix UI, Vitest, Testing Library, Playwright y ESLint. Se instalan con
  `npm ci` dentro de `frontend/`.

### Ejecución local (sin workspace)

El servidor local usa **servicios simulados** (identidad, descubrimiento con
datos de demostración y canales simulados) sobre una copia temporal del archivo
de propiedades; el archivo distribuido no se modifica.

```bash
# Terminal 1: API en modo de canales simulados
source ~/.venv/bin/activate
python -m uvicorn --factory control_accesos.api.servidor_local:CrearAplicacionLocalSimulada --port 8001 --workers 1

# Terminal 2: frontend con recarga en caliente (añade el encabezado OBO simulado)
cd frontend
npm ci
SERVIDOR_API_LOCAL=http://127.0.0.1:8001 TOKEN_OBO_LOCAL=token-local npx vite
```

Abre la dirección que imprime Vite (por defecto `http://localhost:5173`).

### Compilación y pruebas

```bash
cd frontend
npm run compilar            # lint + comprobación de tipos + build en frontend/dist
npm run pruebas             # Vitest -> results/<change>/frontend-unitarias.xml
npm run pruebas:navegador   # Playwright -> results/<change>/frontend-navegador.xml
cd ..
source ~/.venv/bin/activate
python -m pytest -q         # suite de Python (unitarias, funcionales, aceptación)
```

`npm run compilar` falla si el lint no pasa: la convención de nombres y la
prohibición de colores y familias literales se verifican antes de compilar.

### Despliegue

La App `securitymanager` ya existe en cada workspace (se creó en C9 con
`databricks apps create`). Para desplegar una versión nueva basta con:

```bash
bash scripts/desplegar_app.sh          # andresFree
bash scripts/desplegar_app.sh azure    # andresAzureDev (solo con aprobación expresa)
```

El script obtiene el usuario, la ruta del código y la URL por sí mismo; compila
el frontend, sube el bundle (`frontend/dist` incluido, fuentes excluidas) y
despliega. Para crear la App desde cero en un workspace nuevo:

```bash
PERFIL=andresFree
databricks apps create --profile "$PERFIL" --forward-user-access-token \
  --json '{"name":"securitymanager","user_api_scopes":["sql","apps","catalog.catalogs","catalog.schemas","catalog.tables","catalog.connections","workspace.workspace"]}'
```

> `apps create` no admite nombre posicional junto a `--json` (el nombre va en el JSON).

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

1. Volver a la interfaz anterior: revertir los commits de `fronted-mejorado-base`
   (la interfaz Streamlit queda en el historial de git, en `main` antes de este
   change) y desplegar de nuevo con
   `bash scripts/desplegar_app.sh`. No hay migración de datos: las tablas de
   bitácora no cambian.
2. Retirar la App por completo: retirar el `Workspace admin` y los entitlements
   del service principal y eliminar la App
   (`databricks apps delete securitymanager --profile <perfil>`). Las tablas de
   bitácora permanecen.

## Marca visual (`marca_visual`)

Desde el change `fronted-mejorado-base`, la paleta de colores, la tipografía y
el logo de la interfaz se declaran en el atributo `marca_visual` de
`config/app_properties.json`. La interfaz se adapta a esos valores **al
reiniciar la App**, sin cambiar código ni recompilar el frontend. Ante
cualquier dato inválido la App no arranca y reporta un error explícito con el
atributo y el motivo: nunca aplica una marca a medias.

| Atributo | Obligatorio | Contenido |
|---|---|---|
| `nombre_aplicacion` | Sí | Nombre visible. También es el respaldo cuando el logo no está disponible. |
| `descripcion_aplicacion` | No | Frase del menú principal que explica para qué sirve la aplicación. |
| `paleta_colores` | Sí | Lista de uno o varios `{ "rol", "color" }`. Color hexadecimal `#RGB` o `#RRGGBB`. El orden no importa. |
| `tipografia` | Sí | Lista de uno o varios `{ "rol", "familia", "origen" }`. `origen` es opcional: `empaquetada` (incluida en el frontend) o `sistema`. |
| `logo` | No | Objeto único `{ "referencia", "texto_alternativo", "tamano_maximo_bytes" }`. Nunca una lista. |

**Roles de color:** `primario` (obligatorio), `secundario`, `acento`, `fondo`,
`superficie`, `texto`, `exito`, `advertencia` y `error`. Cada rol no declarado
se deriva del primario y de los neutros blanco y negro de forma determinista.
El texto sobre cada color se calcula para alcanzar al menos 4,5:1 de contraste
(WCAG 2.x), y los anillos de foco 3:1 sobre el fondo. Si el `texto` declarado
no alcanza 4,5:1 sobre el fondo o la superficie, se ajusta y el ajuste queda en
la bitácora de errores.

**Roles tipográficos:** `cuerpo` (obligatorio), `titulos` y `monoespaciada`.
Un rol no declarado hereda la familia de `cuerpo`. Toda familia se aplica con
familias genéricas de respaldo, de modo que el texto sigue siendo legible si la
familia no puede cargarse. Los nombres no pueden contener comillas, punto y
coma, llaves ni barras.

**Logo:** la `referencia` admite tres formas:

| Forma | Ejemplo | Cómo se obtiene |
|---|---|---|
| URL `https` | `https://ejemplo.com/logo.svg` | La carga el navegador del usuario; si la red la bloquea, se muestra el nombre. |
| Ruta de Volumes | `/Volumes/<catalogo>/<esquema>/<volumen>/logo.svg` | La lee el service principal de la App por la Files API y la sirve la propia App. |
| Ubicación `abfss` | `abfss://<contenedor>@<cuenta>.dfs.core.windows.net/logo.svg` | La lee el service principal de la App por SQL en el warehouse (`read_files` binario) y la sirve la propia App. |

Se admiten SVG, PNG, JPEG y WebP, identificados por su contenido, hasta
`tamano_maximo_bytes`. Un logo local se lee una vez por proceso y nunca expone
su ruta al navegador. Si no puede obtenerse, la interfaz muestra el nombre de
la aplicación y el motivo queda en la bitácora de errores, sin credenciales.

**Permisos del service principal de la App para un logo local** (acción
humana):

- Ruta de Volumes: `USE CATALOG` sobre el catálogo, `USE SCHEMA` sobre el
  esquema y `READ VOLUME` sobre el volumen.
- Ubicación `abfss`: `READ FILES` sobre la external location que la cubre y
  `CAN_USE` sobre el SQL warehouse configurado. Si esta vía no es viable en el
  workspace, exponga la ubicación como volumen externo y use su ruta de
  Volumes.

**Base visual distribuida.** El archivo distribuido trae una marca de ejemplo
de colores fríos; no incluye la marca de ninguna empresa:

| Rol | Color | Tono |
|---|---|---|
| `primario` | `#1F5F8B` | azul acero |
| `secundario` | `#2A9D8F` | verde azulado |
| `acento` | `#48CAE4` | cian |
| `fondo` | `#F4F8FB` | blanco azulado |
| `superficie` | `#FFFFFF` | blanco |
| `texto` | `#10212E` | azul marino casi negro |

La paleta pasa la validación de contraste sin ajustes (texto sobre el primario
6,4:1; texto sobre el fondo 15,4:1). El logo es un SVG de ejemplo en
`/Volumes/control/data/vl_apps_control/securitymanager/logo/logo.svg` (la copia
versionada está en `results/fronted-mejorado-base/uso_real_free/logo_ejemplo.svg`);
el service principal de la App necesita `USE CATALOG`, `USE SCHEMA` y
`READ VOLUME` para leerlo. Si la ruta no existe en el workspace, o si la App
se ejecuta sin credenciales (por ejemplo, en local), arranca igualmente y
muestra el nombre de la aplicación en lugar del logo. Familia `Inter`
empaquetada en el frontend. Todo es editable en `config/app_properties.json`.

## Licencia

Ver [LICENSE](LICENSE).
