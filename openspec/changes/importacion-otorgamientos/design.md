# Design

## Context

Motivación y alcance: ver `proposal.md`. Evidencia de los spikes: `results/spikes-extension-capacidades/informe_veredictos.md` (S1 y S2).

Estado actual del código, revisado el 2026-12-14:

- **Otorgamiento.** `control_accesos/api/rutas_otorgamiento.py` expone dos operaciones: previsualizar (clasifica toda la selección en una petición) y confirmar (ejecuta toda la selección en una petición). La selección es siempre un producto cruzado (`SeleccionGrant`: principals × objetos × privilegios).
- **Previsualización vigente.** `AlmacenPrevisualizaciones` la guarda en memoria, por llamante, con huella, caducidad fija de `minutos_vigencia_previsualizacion` (15) y un solo uso. La App se sirve con un único proceso de trabajo (`servidor.procesos_de_trabajo` = 1).
- **Límites.** `limite_items_por_lote` = 200; `limites_entrada.maximo_elementos_por_lista` = 500; `seleccion_por_nombres.tamano_lote_resolucion` = 50.
- **Resolución de nombres.** `control_accesos/seleccion/` ya resuelve principals de tipos mixtos y objetos con tipo y sin tipo, con la visibilidad del llamante.
- **Frontend.** `frontend/src/otorgar/` (pantalla y `Revision.tsx`). Al confirmar, el botón cambia a «Otorgando…». `@radix-ui/react-dialog` ya es dependencia. No hay ninguna biblioteca para leer Excel.
- **Marca.** `control_accesos/marca/` valida `marca_visual` (paleta, tipografía, logo) y la entrega por la operación de marca; `frontend/src/tema/aplicarTema.ts` la aplica como variables de estilo.
- **Bitácora.** `bitacora_eventos` tiene columnas estructuradas; el inicializador de persistencia añade las que falten con `ALTER TABLE ... ADD COLUMNS`, todas anulables.

Restricciones medidas (S1): una petición a la App se corta con 504 a los 300 s en los dos workspaces; otorgar y verificar tarda 1,1 s por ítem (p95 1,8 s) y clasificar 0,56 s por objeto distinto.

## Goals / Non-Goals

**Goals:**

- Un único camino de previsualización y confirmación, por tramos, para el modo manual y el modo importar.
- Ninguna petición procesa más de un tramo (50 ítems: unos 85 s de clasificación más ejecución, p95 unos 120 s, frente a un corte de 300 s).
- Un componente de progreso que reutilicen sin cambios `importacion-revocaciones` y `abac-politicas-gestion`.
- Lectura y escritura de archivos enteramente en el navegador.

**Non-Goals:**

- Trabajo en segundo plano en el servidor (descartado: obligaría a guardar el token del usuario).
- Ejecución en paralelo dentro de un tramo (queda para una medición posterior).
- Persistir lotes entre reinicios de la App.
- Cambiar la pantalla o el pipeline de revocación (lo hace `importacion-revocaciones`).

## Decisions

### D1. Protocolo de lote por tramos: abrir, previsualizar tramo, ejecutar tramo, cerrar

El servidor es quien fija el orden y la partición del lote; el navegador solo pide tramos por número.

1. **Abrir** (`ruta_lote_apertura`): recibe una selección de producto cruzado o una lista de ítems. Valida esquema, límites y reglas (producto cruzado de un solo tipo; lista de ítems sin esa regla), normaliza, une repetidos, calcula la huella y guarda el lote. Devuelve `id_lote`, `total_items`, `total_tramos` y `huella`. No clasifica nada.
2. **Previsualizar tramo** (`ruta_lote_previsualizacion`): recibe `id_lote` y `numero_tramo`. Clasifica los ítems de ese tramo y devuelve sus filas. Solo lectura. Se puede repetir.
3. **Ejecutar tramo** (`ruta_lote_confirmacion`, con la protección de escritura): recibe `id_lote`, `numero_tramo` y `huella`. Exige el lote vigente, del llamante, con todos los tramos previsualizados y el tramo anterior terminado. Reclasifica el tramo, ejecuta sus ejecutables, guarda el resultado y lo devuelve.
4. **Cerrar** (`ruta_lote_cierre`): marca el lote como completo o detenido, escribe el evento consolidado y devuelve los totales.

Las rutas actuales `ruta_previsualizacion` y `ruta_confirmacion` se retiran en el mismo despliegue (la spec `app-web-api` exige interfaz y servicio del mismo despliegue). Un lote de 50 ítems o menos usa el mismo protocolo con un solo tramo.

*Alternativas.* (a) Que el navegador parta el lote y use las rutas actuales por cada trozo: descartada, porque cada trozo sería una previsualización independiente (`maximo_previsualizaciones_por_llamante` = 5 no alcanza para 10), no habría un lote único en la bitácora ni forma de impedir trozos repetidos. (b) Conservar las rutas actuales para lotes pequeños y añadir las nuevas para los grandes: descartada por duplicar el camino y sus pruebas.

### D2. `AlmacenLotes` sustituye a `AlmacenPrevisualizaciones` para otorgar

Estructura en memoria por `(llamante, id_lote)`: ítems normalizados, huella, origen (`manual` o `importacion`), clasificación por tramo, resultado por tramo, estado (`abierto`, `revisado`, `en_ejecucion`, `completo`, `detenido`, `incompleto`) y marca de última actividad.

- **Vigencia deslizante:** cada tramo previsualizado o ejecutado actualiza la última actividad; el lote caduca a `minutos_vigencia_previsualizacion` sin actividad.
- **Un tramo, una ejecución:** el consumo del tramo ocurre bajo candado. Una petición repetida de un tramo ya ejecutado devuelve el resultado guardado (así un reintento tras perder la respuesta no reaplica nada). Mientras un tramo está en ejecución, una petición simultánea del mismo tramo espera el resultado y no ejecuta.
- **Orden:** el tramo `n` exige el `n-1` terminado.
- **Tope por llamante:** `maximo_previsualizaciones_por_llamante` cuenta lotes; al superarlo se descarta el más antiguo que no esté en ejecución.
- **Lote caducado con tramos pendientes:** al purgarlo se escribe su evento consolidado como `incompleto`.

La revocación sigue usando `AlmacenPrevisualizaciones` hasta `importacion-revocaciones`; por eso la clase no se elimina, y `AlmacenLotes` se escribe sin dependencia del tipo de operación (recibe funciones de clasificar y ejecutar).

*Alternativa:* persistir el lote en una tabla delta para sobrevivir a reinicios. Descartada: añade latencia a cada tramo y un reinicio a mitad de lote es raro; el reporte parcial y la bitácora ya dejan constancia de lo aplicado.

### D3. Lote por lista de ítems en el dominio

`batch-grant-operations` hoy normaliza un producto cruzado. Se añade una segunda entrada al planificador que recibe la lista de ítems ya formada, conserva su orden y une repetidos. A partir de ahí usa las mismas fases del pipeline. El contrato de entrada es `SolicitudLote` con exactamente una de dos formas: `seleccion` (producto cruzado, modo manual) o `items` (lista, modo importar). La regla «N a M de un solo tipo» se aplica solo a `seleccion`.

### D4. Validación de filas: operación propia, por tandas

`ruta_validacion_importacion` recibe filas `{principal, tipo_objeto, objeto, privilegio}` y devuelve un resultado por fila. Reutiliza `resolucion_principales` (tipos mixtos), `resolucion_objetos` (cuando la fila trae tipo) y `resolucion_sin_tipo` (cuando no), más la matriz de privilegios. Los nombres se agrupan y se resuelven una vez por nombre distinto.

El navegador envía las filas en tandas de `tamano_lote_resolucion` (50) y muestra la ventana de progreso «Validando el archivo». El máximo por petición es ese mismo atributo.

Vocabulario de `tipo_objeto`: el identificador del tipo (`tabla_delta`, `sql_warehouse`…) o su nombre visible en español, sin distinguir mayúsculas ni tildes. Se obtiene de la operación de tipos de objeto que la interfaz ya consume; no se embebe.

*Alternativa:* validar dentro de la apertura del lote. Descartada: la validación de nombres es lenta y debe poder mostrarse y corregirse antes de abrir el lote; además el archivo de errores se arma con su resultado.

### D5. Lectura y escritura de archivos en el navegador

Módulo nuevo `frontend/src/importacion/`:

- `lectorArchivos.ts`: carga SheetJS con `import()` dinámico solo al abrir «Importar». Para CSV decodifica siempre con `TextDecoder('utf-8')` y detecta separador, BOM y salto en el encabezado. Para `.xlsx` busca la primera hoja con el encabezado exacto y lee el valor mostrado (`w`/`v`), no la fórmula. Devuelve filas más los metadatos del formato original.
- `escritorErrores.ts`: genera el archivo de errores con esos metadatos (mismo tipo; en CSV, mismo separador, BOM y salto) y la columna `motivo`.
- `VentanaImportar.tsx`: ventana emergente sobre `@radix-ui/react-dialog`.

El encabezado admite una quinta columna `motivo`, que se ignora (permite reimportar el archivo de errores corregido).

SheetJS CE 0.20.3 se declara en `frontend/package.json` con la URL del tarball oficial (`https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz`), nunca el paquete `xlsx` de npm (CVE-2023-30533 y CVE-2024-22363). **Su instalación en `frontend/` requiere una aprobación propia del humano** (tarea 1.1).

### D6. `VentanaProgreso` y el conductor de tramos

- `frontend/src/componentes/VentanaProgreso.tsx`: componente de presentación. Propiedades: etiqueta, modo (`determinado` o `indeterminado`), procesados, total, tramo, total de tramos, estado (`en_curso`, `fallo`), y las acciones `alDetener`, `alReintentar`. No conoce otorgar ni revocar: por eso lo reutilizan los otros changes.
- `frontend/src/datos/conductorTramos.ts` (`useConductorTramos`): máquina de estados que recibe una función «procesar tramo `n`» y el total de tramos; envía los tramos en serie, acumula resultados, atiende «detener después de este tramo», «reintentar» y «detener», y registra el aviso `beforeunload` mientras hay un lote en curso. Se usa tres veces: validar filas, previsualizar y ejecutar.
- El aspecto llega por variables de estilo desde el tema (D7). Sin colores ni medidas literales (regla de ESLint del proyecto).

La tabla de la revisión solo se monta cuando el conductor de previsualización termina todos los tramos.

### D7. Aspecto de la barra en `marca_visual.barra_progreso`

```json
"barra_progreso": {
  "color_relleno": "primario",
  "color_pista": "fondo",
  "forma": "redondeada",
  "alto_px": 10,
  "animacion": "rayas",
  "mostrar": { "porcentaje": true, "conteo": true, "tramo": true }
}
```

Bloque opcional; cada atributo ausente toma su valor por defecto. Un color es un rol declarado en la paleta o un hexadecimal. `control_accesos/marca/configuracion_marca.py` lo valida con las mismas reglas estrictas (atributo desconocido, valor no admitido o `alto_px` fuera de rango → error con el atributo) y la operación de marca lo entrega ya resuelto a colores. `aplicarTema.ts` lo publica como variables `--barra-progreso-*`.

### D8. Bitácora

Dos columnas nuevas y anulables en `bitacora_eventos`: `id_lote` (STRING) y `numero_tramo` (INT), añadidas a `COLUMNAS_ESTRUCTURADAS_BITACORA_EVENTOS`; el inicializador las crea de forma idempotente. El evento consolidado del lote reutiliza el patrón del de revocación, con origen y estado final. La validación de filas no escribe eventos; sus fallos de servicio van a `bitacora_errores`.

En cada workspace hay que ejecutar la inicialización de persistencia antes de desplegar (acción humana, como en `fronted-mejorado-revocar`).

### D9. Configuración nueva (`config/app_properties.json`)

| Atributo | Valor | Uso |
|---|---|---|
| `limite_items_por_lote` | 500 (antes 200) | Tope del lote y de filas del archivo |
| `tamano_tramo_confirmacion` | 50 | Tamaño de tramo de previsualización y ejecución |
| `api.ruta_lote_apertura`, `ruta_lote_previsualizacion`, `ruta_lote_confirmacion`, `ruta_lote_cierre`, `ruta_validacion_importacion`, `ruta_reglas_lote` | rutas | Operaciones nuevas |
| `marca_visual.barra_progreso` | D7 | Aspecto de la barra |

Se retiran `api.ruta_previsualizacion` y `api.ruta_confirmacion`. La configuración valida al arrancar que `tamano_tramo_confirmacion` sea un entero ≥ 1 y no mayor que el tope. `ruta_reglas_lote` entrega a la interfaz el tope, el tamaño de tramo y el máximo de filas por validación.

### D10. Pruebas y resultados (TDD)

Cada tarea de implementación sigue rojo → verde → refactor. Resultados en `results/importacion-otorgamientos/`:

| Capa | Herramienta | Archivo |
|---|---|---|
| Unitarias y funcionales | pytest | `unitarias.xml` |
| Aceptación 1:1 con las specs | pytest (`tests/aceptacion/`) | `aceptacion.xml` |
| Frontend | Vitest | `vitest.xml` |
| Navegador | Playwright (Chromium) | `playwright.xml` |
| Integrales Free | pytest `-m free` | `integrales-free.xml` |
| Integrales Azure | pytest `-m azure_approval` | `integrales-azure.xml` |

La primera tarea técnica es la deuda de S2: leer en un navegador real, a través del empaquetado de Vite, los 9 archivos de `spikes/extension_capacidades/excel/archivos_prueba/`.

Las integrales crean sus propios objetos y principals de prueba y los destruyen; nunca otorgan sobre objetos preexistentes.

## Risks / Trade-offs

- **[Un tramo lento supera los 300 s]** (objetos muy lentos de clasificar o un warehouse frío) → 50 ítems dan un margen de 2,5× sobre el p95; el tamaño es configurable; el fallo de un tramo se puede reintentar sin reaplicar (D2).
- **[La respuesta de un tramo se pierde pero el servidor lo ejecutó]** → el reintento devuelve el resultado guardado.
- **[La App se reinicia a mitad de lote]** → los tramos pendientes se rechazan; el reporte parcial muestra lo aplicado y la bitácora lo conserva. El usuario reimporta: los ya otorgados salen como idempotentes.
- **[El usuario cierra la pestaña]** → aviso `beforeunload`; el lote caduca y se registra como incompleto.
- **[Memoria]** → 5 lotes × 500 ítems por llamante es poco; los lotes caducan.
- **[Cambio incompatible del contrato de otorgamiento]** → interfaz y servicio salen en el mismo despliegue; las pruebas funcionales del API (`tests/funcionales/`) se actualizan en la misma tarea.
- **[SheetJS fuera de npm]** → versión fijada por URL y con suma de integridad en `package-lock.json`; sin actualizaciones automáticas, se revisa a mano.
- **[Excel reescribe los archivos de forma distinta a la del spike]** → la tarea 1.2 usa los tres `.xlsx` ya guardados por Excel para Mac.

## Migration Plan

1. Ejecutar la inicialización de persistencia en el workspace (añade `id_lote` y `numero_tramo`).
2. Desplegar la App (interfaz y servicio juntos). `config/app_properties.json` ya trae los atributos nuevos.
3. Vuelta atrás: redesplegar la versión anterior. Las columnas nuevas son anulables y no molestan a la versión anterior.

## Supuestos registrados

Detalles menores resueltos por la IA al escribir las specs; se pueden cambiar sin alterar el diseño:

- `tipo_objeto` admite el identificador o el nombre visible del tipo.
- Las filas repetidas se unen en un ítem y se informa cuántas.
- Un archivo con más filas que el tope se rechaza completo (no se trunca).
- La columna `motivo` se admite e ignora al reimportar.
- Un lote abandonado se registra como `incompleto` al caducar.
