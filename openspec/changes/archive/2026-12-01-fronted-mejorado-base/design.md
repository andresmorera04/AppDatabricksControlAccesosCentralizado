# Design

## Context

Motivación y alcance: ver `proposal.md`. Estado observado en el código (rama al día con `develop`, commit `c546ec8`):

- **Entrada actual:** `app.py` (≈250 líneas) con Streamlit 1.67. Se reejecuta completo en cada interacción y recompone la vertical (`CrearVerticalUi`) cada vez, sin caché de listados: cada clic vuelve a consultar SCIM y SQL.
- **Acoplamiento real a Streamlit:** solo `app.py` y la función `AccederEncabezadosStreamlit` de `control_accesos/ui/proveedor_identidad_app.py`. El resto de `control_accesos/ui` (≈3.270 líneas: controlador, servicios de descubrimiento, solicitud, previsualización, ejecución, presentador, redacción, fábricas de contexto) no importa Streamlit.
- **Estado de confirmación:** `EstadoSesionGrantsUi` (huella canónica, identidad, clasificación, consumo único) es independiente de Streamlit; hoy la instancia se guarda en `st.session_state`.
- **Controlador con estado de selección:** `ControladorGrantsUi` acumula la selección con `SeleccionarTipo`, `SeleccionarCatalogo`, `SeleccionarObjetos`, etc., porque Streamlit lo reconstruye y realimenta en cada rerun.
- **Runtime:** `requirements.txt` declara solo `streamlit` y `databricks-sdk`; no hay PySpark en el contenedor (hallazgo H4 de C9) y el SQL va por la Statement Execution API. `uvicorn` y `starlette` ya están en `~/.venv` como dependencias transitivas de Streamlit.
- **Despliegue:** `app.yaml` arranca `streamlit run app.py` con verificación de salud en `/_stcore/health`; `databricks.yml` sincroniza el árbol excluyendo pruebas, artefactos y documentación, y respeta `.gitignore`.
- **Pruebas:** 156 archivos; unos 11 dependen de Streamlit o de `AppTest` (funcionales `*_streamlit.py`, `test_ui_entrada_smoke.py`, `_soporte_vertical_app.py`, `test_aceptacion_ui_uso_real.py`, `test_ui_dependencias.py`, `test_ui_configuracion_despliegue.py` y soportes de integrales).
- **Entorno local:** Node v26.13.1 y npm 11.20.0 instalados. Regla del proyecto: la IA no instala nada sin aprobación expresa; las instalaciones de este change fueron aprobadas el 2026-11-30 (ver `tasks.md`, tabla de aprobaciones).

Restricciones que condicionan el diseño: toda autorización se evalúa con la identidad del llamante; no se comparten credenciales entre llamantes; nada hardcodeado; persistencia solo en tablas delta (el estado efímero no es persistencia); TDD con resultados JUnit XML por capa.

## Goals / Non-Goals

**Goals:**

- Arquitectura de frontend que permita control total del diseño y componentes de alta interacción, reutilizando el backend existente sin cambiar su comportamiento.
- Paridad funcional verificable de Otorgar accesos frente a la spec vigente `grant-management-ui`.
- Marca visual íntegramente configurable y navegación clara.
- Respuesta ágil: sin reconsultas innecesarias y sin recargas completas.
- Pruebas automáticas también para el código de navegador.

**Non-Goals:**

- Selector inteligente con pegado, tipo unificado «Tablas / Vistas», principal mixto y cardinalidad N×M: change `fronted-mejorado-seleccion`.
- Revocación de accesos e inventario de privilegios: change `fronted-mejorado-revocar`.
- Cambios en dominio, pipeline, canales, resolución de autoridad, modo broker o esquema de las bitácoras.
- Cambio de tema en caliente sin reinicio, modo oscuro, internacionalización a otros idiomas.
- Varios procesos servidor o escalado horizontal de la App.

## Decisions

### D1. Arquitectura: FastAPI (Python) + SPA React/TypeScript compilada con Vite

El backend expone un API JSON y sirve los archivos estáticos del frontend compilado. Un único proceso Python en producción; Node se usa solo en desarrollo para compilar y probar.

```
 navegador                         contenedor de la App (un proceso Python)
 +---------------------+           +------------------------------------------+
 | SPA (React compilado)| --JSON--> | FastAPI                                  |
 | - pantallas          |           |  - capa API (control_accesos/api)        |
 | - tema (variables)   | <--JSON-- |  - controlador y servicios existentes    |
 +---------------------+           |  - almacen de previsualizaciones (RAM)   |
        ^  archivos estaticos       |  - estaticos del frontend compilado      |
        +---------------------------+------------------------------------------+
                                             |                |
                                     Statement Execution   SDK / REST
                                     (SQL warehouse)      (SCIM, Permissions)
```

- **Por qué:** decisión del humano (opción B, 2026-11-30) tras comparar con mantener Streamlit más un componente propio. Streamlit no ejecuta pruebas de su capa de navegador, obliga a un viaje al servidor por interacción y limita el diseño fino; los changes 2 y 3 dependen de componentes que en React son estándar.
- **Alternativas descartadas:** Streamlit + `components.v2` (techo estético y JS sin pruebas); FastAPI con HTML renderizado en servidor y htmx (sin build de Node, pero el selector inteligente y el grid del change 3 exigirían igualmente JavaScript a mano sin el ecosistema de componentes accesibles).

### D2. Spike de entrada como gate GO/NO-GO

Antes de migrar, un FastAPI mínimo con un frontend compilado trivial se despliega en `andresFree` (App de spike, no `securitymanager`) y verifica:

1. El encabezado on-behalf-of (`nombre_encabezado_token_obo` de la configuración) llega a una petición `fetch` del navegador igual que llegaba a Streamlit, y con él se resuelve la identidad SCIM del llamante.
2. La verificación de salud en la nueva ruta deja la App en estado operativo.
3. La estrategia de build (D10): que `frontend/dist` sincronizado por el bundle se sirve correctamente; y, como dato comparativo, si la plataforma compila por sí misma cuando encuentra `package.json`.
4. La lectura del logo local con la identidad de la App (D8) por Files API (Volumes) y por SQL (`abfss`).
5. **Informativo, fuera del gate:** si la plataforma acepta hoy el scope de autorización de usuario `access-management` (rechazado en C9 con «is not a valid scope», `results/web-ui-minimalista/spike_scopes_evidencia.json`) y, de aceptarlo, si el token del llamante puede leer la lista de permisos de un SQL warehouse. Solo lectura. Sea cual sea el resultado, el plano de control sigue en modo broker en estos tres changes (decisión del humano del 2026-11-30); un resultado viable se registra como hallazgo para un change futuro, porque cambiar la identidad de ejecución modifica la spec `app-broker-grants`.

La evidencia se versiona en `results/fronted-mejorado-base/spike_arquitectura.json` (sin secretos). Con NO-GO en 1 o 2 no se inicia la migración y se vuelve al diseño con el humano. Con NO-GO parcial en 3 o 4 se aplica la alternativa documentada en D8 o D10 y se registra.

- **Por qué:** el proyecto ya sufrió en C9 un gate en NO-GO (D4) por supuestos no verificados de la plataforma; el costo del spike es bajo frente al de una migración sobre un supuesto falso.

### D3. Capa API en `control_accesos/api/`, por petición y sin estado de selección

Cada petición construye su vertical con la credencial de esa petición (misma composición que hoy hace `CrearVerticalUi`) y recibe en su cuerpo la selección completa. El controlador deja de acumular selección entre llamadas: los métodos `Seleccionar*` se sustituyen por una selección explícita que llega en la petición, conservando las validaciones (`ServicioSolicitudGrantsUi`) y la huella (`EstadoSesionGrantsUi.Huella`).

Operaciones (rutas en español, prefijo configurable; nombres definitivos en la tarea de contrato):

| Operación | Método | Efecto |
|---|---|---|
| Salud | GET | Sin autenticación de usuario; solo estado operativo |
| Sesión (identidad visible) | GET | Lectura |
| Marca (tema resuelto) y logo | GET | Lectura; el logo local se sirve desde aquí |
| Tipos de objeto y privilegios por tipo | GET | Lectura (matriz) |
| Principals por tipo | GET | Lectura (SCIM con identidad de la App, como hoy) |
| Catálogos, esquemas, objetos | GET | Lectura (OBO o identidad de la App según el tipo, como hoy) |
| Crear previsualización | POST | Solo lectura sobre permisos; guarda el estado de confirmación (D5) |
| Confirmar previsualización | POST | **Modifica permisos**; consume el estado |

Esquemas de entrada y salida con Pydantic; campos en `snake_case` y en español (D11). La validación del servidor es autoritativa: la interfaz no es una frontera de confianza.

- **Alternativa descartada:** mantener el controlador con estado por sesión en el servidor (réplica del modelo de Streamlit): obligaría a sesiones pegajosas y a sincronizar dos estados (navegador y servidor) sin beneficio.

### D4. Identidad por petición y protección de escrituras

- **Encabezados:** `AccederEncabezadosStreamlit` se sustituye por un acceso inyectado a los encabezados de la petición HTTP; `ProveedorIdentidadApp` y las fábricas de contexto no cambian su contrato. El token nunca se guarda ni se devuelve.
- **Sin caché de identidad en este change:** la identidad se resuelve en cada petición que la necesita (como hoy en cada rerun). Si las pruebas de rendimiento lo exigen, una caché de identidad de corta vida indexada por el resumen criptográfico del token se evaluará en un change aparte: toca el aislamiento entre llamantes y no se introduce sin revisión.
- **Protección de escrituras (requisito de `app-web-api`):** la App se sirve detrás del proxy de la plataforma, que autentica por la sesión del navegador; una página ajena podría intentar invocar una escritura con esa sesión. Las operaciones que modifican permisos exigen método POST, `Content-Type: application/json`, un encabezado propio de la interfaz (nombre desde configuración) y comprobación de `Origin`/`Sec-Fetch-Site` de mismo origen. No se habilita CORS.
- **Errores:** un manejador global traduce toda excepción a la estructura uniforme (`codigo`, `mensaje`) usando `RedactorSecretos` y registra en la bitácora de errores; nunca se devuelve la traza.

### D5. Estado de confirmación en memoria del servidor

Decisión del humano (opción A, 2026-11-30). Un almacén en memoria guarda instancias de `EstadoSesionGrantsUi`, reutilizando la clase y sus pruebas:

- **Clave:** `(identificador del llamante, id_previsualizacion)`. El identificador de previsualización es aleatorio, opaco y lo genera el servidor; el navegador lo reenvía al confirmar. Una previsualización solo es confirmable por el llamante que la obtuvo.
- **Vigencia:** minutos configurables (`minutos_vigencia_previsualizacion`); las entradas vencidas se purgan al escribir y periódicamente. Tope de previsualizaciones simultáneas por llamante configurable (`maximo_previsualizaciones_por_llamante`); al superarlo se descarta la más antigua.
- **Uso único y concurrencia:** el consumo se hace bajo un candado, de modo que dos confirmaciones simultáneas ejecuten una sola vez.
- **Un solo proceso:** el servidor arranca con un único proceso de trabajo (parámetro fijado en el comando de arranque y verificado por una prueba de configuración de despliegue). Con más de uno, una confirmación podría llegar a un proceso sin el estado.
- **Reinicio:** el estado se pierde; el usuario previsualiza de nuevo. Es inocuo porque la confirmación siempre reclasifica.
- **No es persistencia:** es estado efímero equivalente al que hoy vive en la sesión de Streamlit; la auditoría sigue en las bitácoras delta.

Alternativas descartadas: token firmado sin estado (el uso único exige igualmente memoria de tokens consumidos y añade manejo de clave); tabla delta (un viaje al SQL warehouse por previsualización y por confirmación, contra el objetivo de agilidad, y uso único atómico delicado).

### D6. Agilidad: caché de descubrimiento en dos niveles

- **Servidor:** caché en memoria con vigencia configurable (`segundos_vigencia_cache_descubrimiento`). Los listados obtenidos con la identidad de la App (SCIM, cómputo) se comparten entre llamantes; los obtenidos con OBO (Unity Catalog, warehouses, Apps) se indexan por el identificador del llamante y **nunca** se comparten. La caché guarda solo opciones; la autoridad se evalúa siempre en previsualización y confirmación.
- **Navegador:** la capa de datos del frontend conserva las respuestas durante la sesión y evita peticiones repetidas; una acción «Actualizar» invalida ambos niveles para ese listado (parámetro de petición que fuerza la reconsulta).
- **Listas largas:** virtualización de filas; el filtrado ocurre en el navegador sobre lo ya descargado.
- **Carga parcial:** cada control muestra su propio indicador; los privilegios del tipo elegido se piden en paralelo a los listados (conserva el requisito «Privilegios coherentes mientras se listan las opciones»).

### D7. Marca visual: resolución en servidor y variables de estilo en el navegador

Nuevos atributos en `config/app_properties.json` (lista con rol explícito, decisión del humano del 2026-11-30):

```json
"marca_visual": {
  "nombre_aplicacion": "SecurityManager",
  "paleta_colores": [
    {"rol": "primario", "color": "#1F5F8B"},
    {"rol": "secundario", "color": "#2A9D8F"},
    {"rol": "acento", "color": "#48CAE4"},
    {"rol": "fondo", "color": "#F4F8FB"},
    {"rol": "superficie", "color": "#FFFFFF"},
    {"rol": "texto", "color": "#10212E"}
  ],
  "tipografia": [
    {"rol": "cuerpo", "familia": "Inter", "origen": "empaquetada"},
    {"rol": "titulos", "familia": "Inter", "origen": "empaquetada"}
  ],
  "logo": {
    "referencia": "/Volumes/control/data/vl_apps_control/securitymanager/logo/logo.svg",
    "texto_alternativo": "Logo de ejemplo",
    "tamano_maximo_bytes": 1048576
  }
}
```

- **Base distribuida (decisión del humano del 2026-12-01):** una paleta fría de ejemplo (azul acero, verde azulado y cian sobre fondos claros), validada con `ResolutorMarcaVisual` sin ajustes de contraste, y un logo de ejemplo en un volumen de Unity Catalog que lee el service principal de la App. No se distribuye la marca de ninguna empresa.
- **Resolución (Python, `ResolutorMarcaVisual`):** valida la configuración, deriva los roles ausentes y los estados de interacción desde el primario y neutros, calcula el color de texto sobre cada color con la fórmula de luminancia relativa y contraste de WCAG 2.x (mínimos 4,5:1 y 3:1), y produce el tema resuelto. Es lógica pura, determinista y totalmente cubierta por pruebas unitarias.
- **Aplicación (navegador):** el frontend pide el tema resuelto al arrancar y lo aplica como variables de estilo (propiedades personalizadas de CSS) en el elemento raíz. Los componentes solo usan esas variables; ESLint y una prueba estática prohíben colores y familias literales en el código del frontend.
- **Reinicio, no recompilación:** como el tema se sirve por el API, cambiar el archivo de propiedades y reiniciar la App basta. La configuración sigue siendo de solo lectura en ejecución (spec `app-configuration`).
- **Alternativa descartada:** generar el tema en tiempo de compilación (obligaría a recompilar el frontend por cada cambio de marca y rompería la regla de adaptarse al archivo de propiedades).

### D8. Logo: remoto por URL, local por Volumes o `abfss`

- **URL `https`:** el navegador la carga directamente; si falla, el componente cae al nombre de la aplicación.
- **Ruta de Volumes (`/Volumes/...`):** el servidor la lee con la identidad de la App por la Files API del SDK, valida tipo y tamaño, la guarda en memoria y la sirve por la operación de logo con cabeceras de caché. Requiere que el humano otorgue `READ VOLUME` al service principal de la App.
- **Ubicación `abfss://`:** el contenedor no tiene Spark ni credenciales de almacenamiento. El servidor la lee por SQL en el warehouse configurado con la identidad de la App, usando lectura de archivo binario (`read_files` con formato binario) sobre la external location que la cubre. Requiere `READ FILES` sobre esa external location para el service principal de la App. Esta vía se verifica en el spike (D2, punto 4); si no es viable, la alternativa documentada es exponer la ubicación como volumen externo y referenciarla por su ruta de Volumes, y así se dejará indicado en el `README.md`.
- **Seguridad:** el SVG se sirve con `Content-Security-Policy` restrictiva y `X-Content-Type-Options: nosniff`, y se muestra como imagen (no incrustado en el documento), de modo que un SVG con scripts no se ejecute. Tipos admitidos: SVG, PNG, JPEG, WebP. La ruta de almacenamiento nunca se envía al navegador.

### D9. Navegación

- Rutas del frontend por fragmento de dirección (`#/inicio`, `#/otorgar`), sin biblioteca de enrutamiento: dos pantallas no la justifican y el fragmento evita configurar reescrituras en el servidor; recargar o abrir una dirección directa funciona sin soporte del servidor.
- Registro de funciones declarativo (lista de funciones con nombre, descripción, ruta e icono, tomados del catálogo de textos): el menú principal y el de hamburguesa se generan de ese registro. El change 3 añade «Revocar accesos» agregando una entrada.
- Menú de hamburguesa como panel lateral accesible (foco atrapado, cierre con escape, retorno de foco), construido sobre la biblioteca de componentes accesibles.
- Aviso antes de descartar una selección en curso o una previsualización vigente.
- Catálogo de textos único en español (`frontend/src/textos/`), y nombre y descripción de la aplicación desde la configuración.

### D10. Estructura del repositorio, build y despliegue

```
 app.py                      punto de entrada: crea la aplicacion FastAPI
 control_accesos/api/        capa API (rutas, esquemas, almacen, marca)
 frontend/
   package.json, package-lock.json, vite.config.ts, tsconfig.json, eslint.config.js
   src/                      codigo TypeScript/React y pruebas *.test.tsx
   e2e/                      pruebas de navegador (Playwright)
   dist/                     frontend compilado (generado; no versionado)
```

- **Build preferente:** compilar en la Mac (`npm run build`) y desplegar `frontend/dist` con el bundle. Es determinista y el contenedor no necesita Node. Como `dist/` no se versiona y el bundle respeta `.gitignore`, se añade a `sync.include` de `databricks.yml`; `frontend/src`, `frontend/e2e` y `node_modules` se excluyen.
- **Alternativa según el spike:** si la sincronización de `dist/` no resulta viable, compilar en el despliegue con el soporte de la plataforma para `package.json`.
- **Arranque:** `app.yaml` pasa a `uvicorn` con un solo proceso de trabajo y el puerto que inyecta la plataforma; `health_check.path` apunta a la nueva operación de salud. Se elimina la variable de telemetría de Streamlit.
- **Dependencias:** `requirements.txt` cambia `streamlit` por `fastapi`, `pydantic` y `uvicorn` con pines exactos acordados con el humano; `requirements-dev.txt` añade lo necesario para probar el API. Se conserva la regla de pines compartidos idénticos entre ambos archivos y la de no declarar PySpark ni Connect en runtime.
- **`package-lock.json` versionado** e instalación reproducible con `npm ci`.

### D11. Estándar de TypeScript: convención híbrida verificada

Decisión del humano (opción C, 2026-11-30):

- Identificadores idiomáticos: variables y funciones `camelCase`; componentes, tipos e interfaces `PascalCase`; hooks `useX`; constantes `MAYUSCULAS_CON_GUIONES`.
- Se conserva del estándar del proyecto: nombres, comentarios y textos en español; nada hardcodeado (colores, textos, límites y rutas del API salen del tema, del catálogo de textos o de la configuración); TDD.
- Campos de datos del API en `snake_case`, tal como los emite Python, sin capa de conversión; los tipos TypeScript del contrato reflejan esos nombres.
- Verificación automática: ESLint con reglas de nombres y la prohibición de literales de color y familia; el lint forma parte de la suite (falla la compilación de CI local si no pasa).
- Se documenta en `README.md` («Estándar de desarrollo») y en el contexto de `openspec/config.yaml`, para que los changes 2 y 3 lo hereden.

### D12. Bibliotecas

| Uso | Biblioteca | Estado de aprobación |
|---|---|---|
| API | `fastapi`, `pydantic` | Aprobada (2026-11-30) |
| Servidor | `uvicorn` | Ya presente en `~/.venv`; pasa a ser dependencia declarada |
| Interfaz | `react`, `react-dom`, `typescript` | Aprobada (2026-11-30) |
| Compilación | `vite`, `@vitejs/plugin-react` | Aprobada (2026-11-30) |
| Pruebas de componentes | `vitest`, `@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom`, `jsdom` | Aprobada (2026-11-30) |
| Componentes accesibles | Radix UI (primitivas sin estilo) | Aprobada como «biblioteca de componentes accesibles»; elección concreta a confirmar |
| Tabla y lista virtualizada | `@tanstack/react-table`, `@tanstack/react-virtual` | Aprobada (2026-11-30) |
| Pruebas de navegador | `@playwright/test` y sus navegadores | Aprobada (2026-11-30) |
| Caché de datos en el navegador | `@tanstack/react-query` | Aprobada (2026-11-30, ampliación) |
| Verificación del estándar | `eslint`, `typescript-eslint`, complemento de React | Aprobada (2026-11-30, ampliación) |
| Cliente de pruebas del API | `httpx` (lo exige el cliente de pruebas de FastAPI) | Aprobada (2026-11-30, ampliación) |
| Tipografía empaquetada | `@fontsource/inter` | Aprobada (2026-11-30, ampliación) |

**Versiones exactas fijadas con el humano (tarea 1.1, 2026-12-01).** Verificadas contra las dependencias de pares de cada biblioteca y contra Python 3.11 del contenedor de Databricks Apps:

| Entorno | Biblioteca y versión |
|---|---|
| Python runtime (`requirements.txt`) | `fastapi==0.165.0`, `pydantic==2.14.4`, `uvicorn==0.55.0`, `databricks-sdk==0.170.0` (sin cambio) |
| Python desarrollo (`requirements-dev.txt`) | Los pines compartidos anteriores, más `httpx==0.29.0` |
| Node: interfaz | `react` y `react-dom` 19.3.1, `@types/react` 19.3.3, `@types/react-dom` 19.3.0 |
| Node: lenguaje y compilación | `typescript` 6.0.3, `vite` 8.4.0, `@vitejs/plugin-react` 6.3.0 |
| Node: pruebas de componentes | `vitest` 5.1.2, `jsdom` 31.0.1, `@testing-library/react` 16.3.3, `@testing-library/dom` 10.x, `@testing-library/user-event` 14.6.13, `@testing-library/jest-dom` 8.0.0 |
| Node: componentes accesibles (Radix UI) | `@radix-ui/react-dialog` 1.3.1, `@radix-ui/react-checkbox` 1.4.1, `@radix-ui/react-popover` 1.3.1, `@radix-ui/react-tooltip` 1.4.1 |
| Node: datos, tabla y lista | `@tanstack/react-query` 5.108.4, `@tanstack/react-table` 9.3.1, `@tanstack/react-virtual` 3.14.31 |
| Node: navegador | `@playwright/test` 1.65.1 |
| Node: lint | `eslint` 10.16.0, `@eslint/js` 10.0.1, `typescript-eslint` 8.74.0, `eslint-plugin-react-hooks` 7.1.1, `eslint-plugin-react-refresh` 0.5.8, `globals` 17.14.0 |
| Node: tipografía | `@fontsource/inter` 5.3.0 |

- **TypeScript 6.0.3 y no 7.0.2:** `typescript-eslint` 8.74.0, que hace cumplir la convención de D11, admite TypeScript `>=4.8.4 <6.1.0`, y ni su versión preliminar admite la 7. La 6.0.3 es la más reciente compatible y la versión puente hacia la 7; la migración se evaluará cuando `typescript-eslint` la soporte. Decisión del humano (opción A).
- **`@testing-library/dom`:** no figuraba en la lista aprobada; se añade porque es dependencia de par obligatoria de `@testing-library/react` y de `@testing-library/jest-dom`, que sí lo están. Los estilos se escriben con CSS modular nativo de Vite y variables de estilo: no se añade un framework de CSS.

### D13. Estrategia de pruebas y migración de las existentes

| Capa | Herramienta | Qué cubre | Resultado en `results/fronted-mejorado-base/` |
|---|---|---|---|
| Unitarias (backend) | pytest | Resolución de marca, contraste, almacén de previsualizaciones, validación de configuración, esquemas | `unitarias-funcionales.xml` |
| Funcionales (API) | pytest + cliente de pruebas, canales simulados | Flujo completo por HTTP, aislamiento entre llamantes, protección de escrituras, errores | `unitarias-funcionales.xml` |
| Unitarias (frontend) | Vitest + Testing Library | Componentes, tema, navegación, catálogo de textos | `frontend-unitarias.xml` |
| Navegador | Playwright contra el servidor local con canales simulados | Flujo selección → previsualización → confirmación → reporte, menú, teclado, anchos de pantalla | `frontend-navegador.xml` |
| Integrales | pytest (`free`; `azure_approval`) | Despliegue, OBO real, flujo real, aislamiento | `integrales-free.xml`, `integrales-azure.xml` |
| Aceptación | pytest | 1:1 con los escenarios de las specs de este change y regresión de `grant-management-ui` | `aceptacion.xml` |
| Regresión | pytest | Suite completa del proyecto | `regresion.xml` |

- Las pruebas funcionales `*_streamlit.py` se **reescriben** conservando sus casos: los de comportamiento del flujo pasan a funcionales del API; los de pantalla, a pruebas de navegador. Una tabla de trazabilidad (prueba antigua → prueba nueva) se versiona en `results/fronted-mejorado-base/` para demostrar que no se pierde cobertura.
- El modo de ejecución local con canales simulados (sin workspace) se selecciona por configuración (`modo_canales_simulados`, `false` en el archivo distribuido) y solo existe para pruebas y desarrollo; el despliegue no lo activa (prueba de configuración de la tarea 9.1 que lo verifica). Lo compone la tarea 6.8, añadida el 2026-12-01: con el modo activo, la fábrica de la aplicación inyecta `ProveedorIdentidadSimulado`, un descubrimiento simulado y los canales de `control_accesos/canales/simulados/`, con datos de prueba fijos.
- **Servidores de las pruebas de navegador (tarea 3.3, aprobada el 2026-12-01):** Playwright arranca y detiene dos procesos locales: FastAPI con uvicorn y el servidor de desarrollo de Vite, que reenvía el prefijo del API a FastAPI. Así el frontend se prueba antes de que FastAPI sirva los estáticos compilados (tarea 9.2). Hasta la 6.8 la prueba de humo solo comprueba la salud; desde la 6.8, FastAPI arranca en modo de canales simulados y las pruebas de 7.6, 8.5 y 8.6 recorren la interfaz completa sin red.
- Convención de pruebas de TypeScript: descripciones en español; los nombres de archivo `*.test.tsx`.

## Risks / Trade-offs

- **[El encabezado OBO no llega a las peticiones del navegador o llega distinto]** → es el punto 1 del spike (D2); sin GO no se migra.
- **[Dos toolchains (Python y Node) elevan el costo de mantenimiento]** → Node queda confinado a `frontend/`, con `package-lock.json`, `npm ci`, lint y pruebas automatizadas; el contenedor sigue siendo solo Python.
- **[Pérdida de cobertura al reescribir las pruebas acopladas a Streamlit]** → tabla de trazabilidad prueba antigua → nueva y regresión completa como gate antes de retirar Streamlit; Streamlit se retira en el último grupo, no al principio.
- **[Estado de confirmación perdido por reinicio o por más de un proceso]** → reinicio inocuo (se previsualiza de nuevo); un solo proceso fijado y verificado por prueba.
- **[Fuga de visibilidad entre llamantes por la caché de descubrimiento]** → los listados OBO se indexan por llamante; prueba funcional específica de aislamiento; la autoridad nunca se toma de la caché.
- **[Invocación de escrituras desde otro origen]** → protección de D4, con pruebas funcionales de rechazo.
- **[SVG del logo con contenido activo]** → se sirve como imagen con política restrictiva; tipos y tamaño validados.
- **[Lectura del logo por `abfss` no viable]** → alternativa documentada por volumen externo; el logo nunca bloquea la carga (degradación al nombre).
- **[Marca inferida que no coincide con la real del sitio de referencia]** → declarada como inferida; todo es editable en el archivo de propiedades.
- **[La red corporativa bloquea fuentes o el logo remotos]** → tipografía empaquetada en la App y respaldo genérico; logo con degradación.
- **[Memoria creciente por cachés y almacén]** → vigencias y topes configurables, purga periódica y prueba unitaria de purga.

## Migration Plan

1. Spike y gate (D2). Streamlit sigue desplegado y operativo.
2. Construcción del API y del frontend en paralelo a `app.py` actual, con la suite nueva en verde.
3. Cambio del punto de entrada y del manifiesto; despliegue en `andresFree`; gates `free`.
4. Retiro de Streamlit (dependencia y pruebas antiguas ya reescritas) y regresión completa.
5. Azure (`azure_approval`): obligatorio y siempre después de los gates de Free; se repiten las mismas pruebas integrales de Free y se añaden las propias de Azure, con la App detenida fuera de la ventana de pruebas.

**Rollback:** hasta el paso 3 no hay nada que revertir en el despliegue. Después, revertir el commit del cambio de `app.py`, `app.yaml`, `databricks.yml` y `requirements.txt` restaura la App Streamlit; no hay migración de datos ni cambios en las tablas delta, por lo que el rollback es inmediato.

## Open Questions

- Versiones exactas de cada biblioteca: se fijan con el humano en la primera tarea; no cambian el enfoque ni el desglose.
- Valores definitivos de la marca (paleta completa y tipografía reales del sitio de referencia): el humano los evaluará sobre la base entregada; al ser configuración, no cambian el diseño.
