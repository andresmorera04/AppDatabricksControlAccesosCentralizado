# Proposal

## Why

La extensión de capacidades v3 de la App (importar otorgamientos, importar revocaciones y gestionar políticas ABAC) depende de cuatro incógnitas que no se resuelven leyendo el código ni la documentación, y cada una cambia el diseño de un change posterior. Resolverlas antes, en un change que solo produce evidencia, evita que un resultado negativo deje a medias un change con specs ya escritas. El humano autorizó este change previo el 2026-12-13.

## What Changes

Este change **no entrega funcionalidad ni modifica la App**. Entrega evidencia medida en `andresFree` (y en `andresAzureDev` cuando aplique la regla de abajo) y un veredicto por incógnita (`GO`, `GO con condiciones` o `NO-GO`):

- **S1. Tiempo por ítem y corte de petición.** Cuánto tarda otorgar y revocar un ítem por el canal real de cada plano, y cuánto tiempo admite una petición de la App desplegada antes de cortarse. Decide si un lote de 500 ítems se confirma en una sola petición o por tramos con avance visible.
- **S2. Lectura y escritura de Excel y CSV en el navegador.** Qué biblioteca lee `.xlsx` y `.csv` y genera el archivo de errores en el mismo formato, con qué licencia, peso y mantenimiento. Decide la dependencia que el humano aprueba e instala.
- **S3. Políticas ABAC por Databricks SQL con la credencial del usuario.** Si `andresFree` admite políticas ABAC y governed tags, y cómo se comportan crear, reemplazar, eliminar, listar y describir políticas sobre catálogo, esquema, tabla delta, streaming table y vista materializada. Decide si el módulo ABAC es construible y probable en ese workspace.
- **S4. Políticas ABAC por SDK como respaldo.** Si el SDK fijado (`databricks-sdk` 0.170.0, que ya trae las operaciones de políticas) las ejecuta con la credencial del usuario, también dentro de la App desplegada con los scopes actuales. Decide si el respaldo existe o exige otro scope o versión.
- **Informe de veredictos** en `results/spikes-extension-capacidades/`, y ajuste de los `proposal.md` de los cuatro changes posteriores según el resultado.

**Regla de workspace.** Las sondas se ejecutan primero en `andresFree`. Las que no puedan realizarse allí por limitaciones de Databricks Free Edition, o que muestren limitaciones mayores por esa edición, se realizan en `andresAzureDev` (Azure Databricks), siempre pidiendo antes la autorización del humano. Ejemplo: si las políticas ABAC no están disponibles en Free Edition, sus sondas se hacen en `andresAzureDev`.

Fuera del alcance: código de producción en `control_accesos/` o `frontend/`, specs de la App, la validación por fila de los archivos, el comodín `ALL` y la ventana emergente (se apoyan en piezas que ya existen y no necesitan spike).

## Capabilities

### New Capabilities

Ninguna. El change declara `skip_specs: true`: no cambia ningún comportamiento especificado de la App.

### Modified Capabilities

Ninguna.

## Impact

- **Código nuevo, desechable:** sondas en `spikes/extension_capacidades/` y pruebas integrales de spike en `tests/integrales/` (marker `free`). Nada en `control_accesos/` ni en `frontend/`.
- **Workspace `andresFree`:** las sondas crean y eliminan sus propios objetos (esquema, tablas, funciones, políticas). No tocan privilegios ni políticas preexistentes.
- **Workspace `andresAzureDev`:** solo para las sondas que Free Edition no permite o limita, con autorización previa del humano en cada ocasión y con las mismas reglas de seguridad.
- **App de spike:** la sonda del corte de petición y las de la credencial OBO se despliegan en la App de spike existente (`spikes/arquitectura`), no en la App real.
- **Dependencias:** las bibliotecas candidatas de S2 se instalan solo dentro de la carpeta del spike y solo con aprobación del humano; `frontend/package.json` y `requirements.txt` no cambian.
- **Acciones humanas previstas:** autorizar el uso de `andresAzureDev` cuando una sonda lo requiera, habilitar ABAC o crear un governed tag de prueba si `andresFree` no los tiene (los tags son de nivel cuenta), regenerar el secreto del service principal restringido (venció el 2026-12-09), aprobar la instalación de las bibliotecas candidatas y consentir el redespliegue de la App de spike.
- **Changes que dependen de este:** `importacion-otorgamientos`, `importacion-revocaciones`, `abac-politicas-consulta` y `abac-politicas-gestion`.
