# Proposal

## Why

La App `securitymanager` es funcional pero su interfaz (una sola pantalla Streamlit, sin identidad visual, sin navegación y con esperas en cada clic) no es aceptable para uso empresarial: no es intuitiva ni atractiva para el usuario final. Streamlit, además, no permite el control fino de diseño ni los componentes de alta interacción que exigen los dos changes siguientes (`fronted-mejorado-seleccion` y `fronted-mejorado-revocar`). Este change sienta la base: migra el frontend a una arquitectura que sí los permite, con paridad funcional, e introduce la marca visual configurable, la navegación y la agilidad de respuesta.

Es el **primero de tres changes complementarios y evolutivos**; los otros dos construyen sobre lo que este entrega y no pueden iniciarse antes de archivarlo.

## What Changes

- **BREAKING (interno, sin cambio de comportamiento de negocio):** el frontend deja de ser Streamlit. Pasa a ser una aplicación web (React + TypeScript, compilada con Vite) servida por un backend HTTP en Python (FastAPI) que expone por JSON las operaciones que hoy consume `app.py`. En producción corre un único proceso Python; Node solo se usa para compilar. Se retira `streamlit` de las dependencias.
- **Spike de entrada (gate GO/NO-GO)** en `andresFree`: un FastAPI mínimo con frontend compilado verifica que el encabezado on-behalf-of llega igual que con Streamlit y decide la estrategia de build (compilar antes de sincronizar o compilar en el despliegue). Sin GO no se inicia la migración.
- **Paridad funcional de Otorgar accesos:** selección, previsualización, confirmación y reporte se comportan como especifica hoy `grant-management-ui`. La selección sigue siendo la actual (tipo de principal, cascada de contenedores, selección múltiple nativa); el selector inteligente llega en el change 2.
- **Estado de confirmación en memoria del servidor:** la previsualización vigente (huella, identidad y clasificación) vive en el servidor, aislada por llamante y por previsualización, con caducidad configurable y uso único. No se persiste en tablas delta ni viaja al navegador.
- **Marca visual configurable desde `config/app_properties.json`:** paleta de colores (lista de uno o varios elementos con rol explícito), tipografía (lista de uno o varios elementos con rol explícito) y logo (único; por URL o por ruta local de Volumes/`abfss`). La interfaz se adapta a esos valores sin tocar código. Solo el color `primario` y la tipografía `cuerpo` son obligatorios; el resto se deriva con contraste garantizado.
- **Base visual distribuida:** una paleta fría de ejemplo y un logo de ejemplo en un volumen de Unity Catalog (decisión del humano del 2026-12-01); no se distribuye la marca de ninguna empresa.
- **Navegación:** menú principal con una breve descripción de la aplicación y sus funciones, menú de hamburguesa, e identidad del llamante siempre visible. En este change la única función es **Otorgar accesos**; **Revocar accesos** se incorpora en el change 3.
- **Agilidad:** los listados de descubrimiento se reutilizan durante la sesión con actualización manual, las listas largas se virtualizan y las interacciones que no requieren datos nuevos no esperan al servidor.
- **Estándar de desarrollo ampliado a TypeScript** (convención híbrida, verificada con ESLint): identificadores idiomáticos (`camelCase`, `PascalCase` para componentes y tipos, hooks `useX`), nombres y comentarios en español, constantes en mayúsculas, nada hardcodeado, campos del API en `snake_case`. Se documenta en `README.md` y en el contexto de `openspec/config.yaml`.
- **TDD y suite completa** en cuatro capas, todas con salida JUnit XML en `results/fronted-mejorado-base/`: unitarias y funcionales (pytest para backend/API, Vitest para componentes), de navegador (Playwright), integrales (`andresFree`; `andresAzureDev` solo con aprobación expresa, marker `azure_approval`) y de aceptación.
- **Sin cambios en el backend de grants:** dominio, pipeline, canales, resolución de autoridad, modo broker y bitácoras se conservan. El runtime de la App sigue sin PySpark (mejora del hallazgo H4 de C9, que se mantiene).

## Capabilities

### New Capabilities

- `ui-branding`: marca visual de la interfaz (paleta, tipografía y logo) resuelta desde el archivo de propiedades, con roles explícitos, derivación de los roles ausentes, contraste garantizado y degradación controlada ante valores o recursos inválidos.
- `ui-navigation`: estructura de navegación de la aplicación: menú principal con descripción y funciones disponibles, menú de hamburguesa, identidad del llamante visible y comportamiento adaptable al ancho de pantalla.
- `app-web-api`: contrato de servicio entre la interfaz y el backend: autenticación on-behalf-of por petición, protección de las operaciones que modifican permisos, respuestas de error controladas y sin secretos, y verificación de salud.

### Modified Capabilities

- `grant-management-ui`: la previsualización vigente pasa a conservarse en el servidor con caducidad, aislamiento por llamante y uso único (requisito «Confirmación explícita y revalidación al ejecutar»); se añade el requisito de respuesta ágil de la interfaz (reutilización de listados y actualización manual).

## Impact

- **Código nuevo:** capa API (`control_accesos/api/`), almacén de previsualizaciones en memoria, resolución de marca, proyecto de frontend (`frontend/`), nuevo punto de entrada de la App.
- **Código modificado:** `app.py` (se reemplaza), `control_accesos/ui/proveedor_identidad_app.py` (acceso a encabezados independiente del framework), `control_accesos/ui/controlador.py` y `composicion.py` (uso por petición), `control_accesos/configuracion` (atributos de marca y de sesión), `app.yaml`, `databricks.yml`, `requirements.txt`, `requirements-dev.txt`, `config/app_properties.json`, `README.md`, `openspec/config.yaml` (contexto: convención de TypeScript), `.gitignore`.
- **Pruebas:** las funcionales y de aceptación acopladas a Streamlit (`*_streamlit.py`, `test_ui_entrada_smoke.py`, `test_ui_dependencias.py`, `test_ui_configuracion_despliegue.py` y el soporte asociado) se reescriben contra el API y el navegador; el resto de la suite no cambia y debe seguir en verde.
- **Dependencias (aprobadas por el humano el 2026-11-30):** FastAPI y Pydantic en runtime; React, TypeScript, Vite, Vitest, Testing Library, biblioteca de componentes accesibles, tabla y lista virtualizada, y Playwright en desarrollo. Las bibliotecas complementarias no nombradas en esa aprobación (ver `design.md` D12) requieren confirmación antes de instalarse.
- **Despliegue:** cambia el comando de arranque y se añade el frontend compilado al paquete desplegado; la App conserva nombre, service principal, scopes y permisos.
- **Changes siguientes:** `fronted-mejorado-seleccion` y `fronted-mejorado-revocar` dependen de la arquitectura, la marca, la navegación y el estándar que este change establece.
