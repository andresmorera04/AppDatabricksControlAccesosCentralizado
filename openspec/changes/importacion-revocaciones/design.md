# Design

## Context

Motivación y alcance: ver `proposal.md`. Este change se implementa después de `importacion-otorgamientos` y reutiliza lo que aquel entrega: `AlmacenLotes` y el protocolo de lote por tramos (su `design.md` D1 y D2), `VentanaProgreso` y `useConductorTramos` (D6), el lector de archivos y el escritor de errores (D5), `VentanaImportar`, la validación de filas (D4) y las columnas `id_lote` y `numero_tramo` de la bitácora (D8).

Estado actual de la revocación, revisado el 2026-12-14:

- `control_accesos/api/rutas_revocacion.py`: clasificar el lote (una petición, devuelve `id_confirmacion`) y confirmar (una petición, revoca todo el lote). Usa `AlmacenPrevisualizaciones`, de un solo uso.
- `control_accesos/pipeline/pipeline_revocacion.py`: `ClasificarLote` y `ProcesarLote`, ítem a ítem, con ítems de principals, objetos, tipos y planos distintos.
- `control_accesos/inventario/servicio.py`: inventario de privilegios directos, con origen y con la visibilidad del llamante; ya distingue directos de heredados.
- `frontend/src/revocar/`: filtros, grid con filas «pendientes de retirar», `DialogoConfirmacion` único y confirmación reforzada desde `umbral_confirmacion_reforzada_revocacion` (10). Durante el lote, las filas se marcan «en curso».

Medición de S1: revocar y verificar tarda 1,09 s por ítem (p95 1,55 s).

## Goals / Non-Goals

**Goals:**

- Revocar por el mismo protocolo de lote por tramos que otorgar, tanto desde el grid como desde un archivo.
- Expandir `ALL` una sola vez, antes de la revisión, de modo que se revoque exactamente lo revisado.
- No duplicar componentes: la ventana de importación, el lector, el escritor de errores, el conductor y la ventana de progreso son los de `importacion-otorgamientos`.

**Non-Goals:**

- Cambiar los filtros, el grid o su diálogo de confirmación más allá del avance y los tramos.
- Revocar privilegios heredados o la propiedad de un objeto.
- Un comodín para principals u objetos (solo `ALL` en `privilegio`).

## Decisions

### D1. La revocación pasa a `AlmacenLotes`

Las rutas `ruta_clasificacion_revocacion` y `ruta_confirmacion_revocacion` se sustituyen por las cuatro del protocolo de lote, con prefijo propio de revocación (`ruta_lote_revocacion_apertura`, `ruta_lote_revocacion_clasificacion`, `ruta_lote_revocacion_confirmacion`, `ruta_lote_revocacion_cierre`). `AlmacenLotes` ya es independiente de la operación: se le pasan `ClasificarLote` y `ProcesarLote` del pipeline de revocación aplicados a los ítems del tramo.

Cada lote guarda su operación (`otorgar` o `revocar`); una ruta de revocación rechaza un lote de otorgamiento y al revés (requisito vigente de `grant-revocation`). Con esto `AlmacenPrevisualizaciones` deja de tener usuarios y se elimina junto con sus pruebas.

*Alternativa:* dejar el grid con el camino actual y usar lotes solo para la importación. Descartada: el grid admite hasta el tope de ítems (500 tras `importacion-otorgamientos`) y sufriría el mismo corte de 300 s; además el humano pidió la barra también en la revocación manual.

### D2. `ALL` se expande en la validación de filas, no en el pipeline

`ruta_validacion_importacion_revocacion` recibe las filas en tandas y, por cada una:

1. resuelve principal y objeto como en otorgar (design de `importacion-otorgamientos`, D4);
2. lee del inventario los privilegios directos vigentes de ese principal sobre ese objeto (una lectura por par distinto, compartida por todas las filas de la tanda);
3. si el privilegio es `ALL`, devuelve una fila por cada privilegio directo; si es específico, comprueba que esté en esa lista;
4. devuelve cada fila de salida con el índice de su fila de entrada, para armar el archivo de errores.

El pipeline de revocación no conoce `ALL`: recibe ítems con privilegios reales. Por eso «se revoca exactamente lo previsualizado» queda garantizado por la huella del lote, sin lógica nueva en el pipeline.

*Alternativa:* aceptar `ALL` en el pipeline y expandir al ejecutar. Descartada por la decisión del humano del 2026-12-13 (opción A): expandir al ejecutar revocaría privilegios que el usuario nunca vio.

### D3. Tope sobre los ítems expandidos

El navegador suma las filas expandidas que devuelve cada tanda. Si el total supera `limite_items_por_lote`, detiene la validación, no muestra la revisión e informa el tope y la cantidad alcanzada. La apertura del lote repite la comprobación en el servidor, que es la que vale.

Para poder informar «cuántos ítems resultarían», el navegador termina de validar todas las tandas antes de avisar, salvo que el total ya supere el doble del tope, caso en que corta e informa «más de N».

### D4. Revisión en tabla para la importación; diálogo para el grid

- **Importación:** componente nuevo `frontend/src/revocar/RevisionImportada.tsx`, con la misma estructura de tabla que `otorgar/Revision.tsx` (se extrae la tabla común a `frontend/src/componentes/TablaRevision.tsx` y ambas pantallas la usan). La confirmación es un diálogo corto, sin lista (la lista es la tabla), con «No» enfocado y la confirmación reforzada.
- **Grid:** conserva `DialogoConfirmacion`. La clasificación previa de las pendientes pasa por el conductor de tramos; el diálogo se abre al terminar.
- En ambos casos, al confirmar se muestra `VentanaProgreso` y desaparece la marca «en curso» de las filas.

### D5. Archivo de errores con filas expandidas

El escritor de errores recibe, para cada fila de salida, la fila de entrada y el privilegio real. Regla: una fila de entrada con error de validación se escribe tal cual (incluido `ALL`); una fila bloqueada o no ejecutada que viene de una expansión se escribe con el privilegio específico.

### D6. Bitácora

Los eventos por ítem de revocación llevan `id_lote` y `numero_tramo`. El evento consolidado, que hoy se escribe al final de `ProcesarLote`, se mueve al cierre del lote (o a su caducidad), con origen (`grid` o `importacion`) y estado final, igual que el de otorgamiento. Así un lote de tres tramos deja un consolidado y no tres.

### D7. Configuración

Atributos nuevos en `api`: las cuatro rutas de lote de revocación y `ruta_validacion_importacion_revocacion`. Se retiran `ruta_clasificacion_revocacion` y `ruta_confirmacion_revocacion`. `ruta_reglas_revocacion` sigue entregando el umbral de confirmación reforzada; el tope y el tamaño de tramo salen de `ruta_reglas_lote`. No hay atributos nuevos fuera de `api`.

### D8. Pruebas y resultados (TDD)

Rojo → verde → refactor en cada tarea. Resultados en `results/importacion-revocaciones/` con los mismos nombres de archivo que `importacion-otorgamientos` (D10 de su design). Las integrales otorgan sus propios privilegios de prueba sobre objetos propios y luego los revocan; nunca revocan privilegios preexistentes.

## Risks / Trade-offs

- **[Una fila `ALL` sobre un catálogo con muchos privilegios dispara el tope]** → el rechazo ocurre antes de clasificar y dice cuántos ítems resultarían; el usuario parte el archivo.
- **[El inventario tarda en la validación]** (una lectura por par principal-objeto) → tandas de 50 con barra de progreso; lecturas agrupadas por objeto y con la concurrencia ya acotada por `maximo_lecturas_concurrentes_inventario`.
- **[Privilegios que cambian entre la expansión y la confirmación]** → comportamiento especificado: los nuevos no se tocan y los retirados salen como «ya no vigente».
- **[Revocación masiva por error]** → la confirmación reforzada exige escribir la cantidad; el botón «Detener después de este tramo» limita el daño; la bitácora permite reotorgar.
- **[Cambio incompatible del contrato de revocación]** → interfaz y servicio en el mismo despliegue; pruebas funcionales migradas en la misma tarea.
- **[Eliminar `AlmacenPrevisualizaciones`]** → solo cuando ninguna ruta lo use; lo comprueba una prueba de composición.

## Migration Plan

1. Requiere `importacion-otorgamientos` archivado y desplegado (las columnas de bitácora ya existen).
2. Desplegar la App. No hay cambios de persistencia.
3. Vuelta atrás: redesplegar la versión anterior.

## Supuestos registrados

- `ALL` se reconoce sin distinguir mayúsculas y solo en la columna `privilegio`.
- Una fila `ALL` y una fila específica del mismo par se unen sin duplicar.
- Importar descarta las filas pendientes del grid, previa advertencia.
- La confirmación de una importación no lista los privilegios en un diálogo: la lista es la tabla de revisión.
