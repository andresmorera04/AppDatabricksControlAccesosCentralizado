# Design

## Context

Ver `proposal.md` - Why. Causas verificadas el 2026-11-28:

| Prueba en rojo | Causa |
|---|---|
| `TestEscenarioTipoDeObjetoNoSoportado` (compute-grants) | Usa `DATABRICK_APP`, soportado desde C8: el ítem termina `otorgado`. |
| `TestEscenarioActivacionDelFeatureFueraDeLaApp` (compute-grants) | Espera `not enabled`; el canal responde un texto fijo en español sobre la «Token Permissions API», también para cómputo serverless. |
| `TestEscenarioEjecucionDeGrantRealFueraDeAlcance` (channel-adapters) | Pasa sola y falla en la regresión completa: `test_broker_sesion_sql_remota.py::TestFabricaConstruyeClienteConAuthTypePat` carga `databricks`, `requests` y `urllib3` en el mismo proceso. |

Restricciones: `app-token-grants` exige un mensaje que identifique la feature no habilitada; `compute-grants` exige reportar el fallo con su detalle; hay pruebas unitarias vigentes que buscan «Token Permissions API» en el caso de uso de tokens.

## Goals / Non-Goals

**Goals:**

- Mensaje correcto para cualquier tipo del plano de control, sin perder la identificación de la feature.
- Las tres pruebas en verde dentro de la regresión completa, sin debilitar lo que comprueban.

**Non-Goals:**

- Cambiar la clasificación de errores o los patrones de «feature no habilitada».
- Modificar specs principales. Los escenarios «Tipo de objeto no soportado por el canal» de `compute-grants` y `app-token-grants` describen cada uno solo sus tipos, aunque el canal es el mismo; reconciliarlos queda fuera de este change.

## Decisions

### D1. Texto fijo neutral más el motivo reportado por el workspace

El mensaje nombra la operación y el tipo de objeto sin fijar ninguna API, conserva «(feature no habilitada)» y añade «Motivo reportado por el workspace: …» con el texto del transporte. Es el mismo criterio que `ui-uso-real` D5 aplica a los rechazos de Unity Catalog.

Alternativas descartadas:

- **Un nombre de feature por tipo de objeto**: obliga a mantener una tabla y a afirmar nombres no verificados.
- **Texto neutral sin motivo**: para el uso de tokens dejaría de identificar la feature y rompería pruebas vigentes.

### D2. Comprobación de aislamiento en un subproceso

La prueba ejecuta el flujo con `sys.executable` en un intérprete nuevo y comprueba allí los módulos de conexión cargados. Un fallo del subproceso falla la prueba con su salida de error.

Alternativas descartadas:

- **Comparar los módulos antes y después**: si ya estaban cargados, una conexión real pasaría inadvertida.
- **Borrar entradas de `sys.modules`**: altera el estado compartido por las demás pruebas.

### D3. «Tipo no soportado» con un tipo del plano de datos

La prueba usa una tabla, que el canal rechaza con «no pertenece al plano de control», y comprueba además que no se envió ninguna operación al transporte.

## Risks / Trade-offs

- [El motivo del workspace puede venir en inglés] → La parte fija, en español, ya explica el caso; el motivo es evidencia.
- [El subproceso hace la prueba más lenta] → Es una sola ejecución de un flujo en memoria.
