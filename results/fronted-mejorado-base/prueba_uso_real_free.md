# Prueba de uso real en `andresFree` (tarea 10.3)

Change `fronted-mejorado-base`. App `securitymanager`, despliegue `01f1edbbbee2151587bd465834375302` (2026-12-01).

## Recorridos realizados por el humano

| Fecha | Recorrido | Resultado | Evidencia |
|---|---|---|---|
| 2026-12-01 13:32 (UTC-6) | Lote 1 a N desde el navegador de un teléfono: usuario `andresmg.una@gmail.com`, privilegios `SELECT` y `MODIFY`, tablas `bronce.lab1.cmstfl` y `bronce.lab1.trxpfl` (4 ítems) | 4 otorgados, 0 fallidos, 0 con privilegios insuficientes. Verificado con `SHOW GRANTS` (ambas tablas con `SELECT` y `MODIFY` para el usuario) y en `bitacora_eventos` (4 eventos `otorgado`, ejecución con la credencial del llamante) | Capturas aportadas por el humano; no se versionan porque muestran una marca de terceros |
| 2026-12-01 14:55 (UTC-6) | Tras redesplegar (despliegue `01f1edc8b436114b9bd4d4a412f4c114`), 1 a 1 desde una tableta: grupo `Desarrollador`, vista materializada `oro.lab1.resumen_integral_cliente`, privilegios `READ METADATA`, `SELECT` y `REFRESH` | 3 otorgados. Encabezado opaco al desplazar y previsualización y resultado en tarjetas, confirmados. Verificado con `SHOW GRANTS`; la bitácora registra un único evento consolidado (ver hallazgo 3) | Capturas aportadas por el humano; no se versionan porque muestran una marca de terceros |
| 2026-12-01 16:00 (UTC-6) | Cambio de marca desde el archivo de propiedades y redespliegue (`01f1edd1f11310c6939a0d9cbf35cf52`): paleta fría y logo de ejemplo en `/Volumes/control/data/vl_apps_control/securitymanager/logo/logo.svg`, tras conceder el humano `USE SCHEMA` y `READ VOLUME` al service principal | Paleta y logo aplicados en el encabezado y el menú principal sin cambios de código. El API entrega primario `#1F5F8B` y el logo con origen `aplicacion` (200, `image/svg+xml`, 698 bytes), sin revelar la ruta. La integral 1 a 1 comprueba en la bitácora real el evento por ítem (tarea 10.9) | Capturas aportadas por el humano; no se versionan porque muestran una marca de terceros |
| 2026-12-01 16:21 (UTC-6) | Marca de referencia anterior restaurada en `config/app_properties.json` y redespliegue (`01f1edd568f21679999b71cc70462caf`) | El API vuelve a entregar la marca anterior; salud 200. Después, por decisión del humano, el repositorio adopta la paleta fría y el logo de ejemplo del volumen | Verificación por el API |

## Resultado

Recorrido de la tarea completo: menú principal y acceso a Otorgar accesos, lote 1 a N, 1 a 1, encabezado opaco y tarjetas en teléfono y tableta, cambio de paleta y logo desde el archivo de propiedades con redespliegue, y vuelta a la marca anterior. Cada hallazgo quedó convertido en tarea del change (10.7, 10.8 y 10.9) o corregido en el soporte de pruebas (hallazgo 5).

Decisiones del humano al cierre: se conservan el logo de ejemplo en el volumen (para futuras pruebas) y los permisos `USE SCHEMA` sobre `control.data` y `READ VOLUME` sobre `control.data.vl_apps_control` del service principal de la App.

## Preparación del cambio de marca (autorizado por el humano el 2026-12-01)

- Logo de ejemplo (`uso_real_free/logo_ejemplo.svg`, SVG de 698 bytes validado con `DetectarTipoImagen`) subido como `/Volumes/control/data/vl_apps_control/securitymanager/logo/logo.svg`, junto al logo de referencia anterior (sin modificarlo).
- El service principal de la App tiene `USE CATALOG` sobre `control`, pero no `USE SCHEMA` sobre `control.data` ni `READ VOLUME` sobre `control.data.vl_apps_control`: los concede el humano antes de probar el logo en el volumen.
- Paleta fría propuesta, validada con `ResolutorMarcaVisual` sin ajustes de contraste: primario `#1F5F8B`, secundario `#2A9D8F`, acento `#48CAE4`, fondo `#F4F8FB`, superficie `#FFFFFF`, texto `#10212E`.

## Hallazgos

| # | Hallazgo | Estado |
|---|---|---|
| 1 | El encabezado es translúcido (fondo al 92 % con desenfoque): al desplazar, los elementos de color que pasan por debajo (el botón principal) se ven como un halo rojo junto a la identidad. | Decisión del humano: encabezado opaco. Resuelto en la tarea 10.7 y comprobado en la App redesplegada |
| 2 | En el ancho de un teléfono, la tabla del resultado se desplaza horizontalmente dentro de su tarjeta y sus columnas no caben a la vez. La spec `ui-navigation` cubre escritorio, portátil y tableta; el teléfono no estaba dentro del alcance. | Decisión del humano: tarjetas en el teléfono y teléfono añadido a la spec. Resuelto en la tarea 10.8 y comprobado en la App redesplegada |
| 3 | Un otorgamiento 1 a 1 con varios privilegios deja en `bitacora_eventos` un único evento consolidado («3 ítem(s) procesado(s): otorgado=3 \| ejecución: credencial del llamante») sin principal, objeto ni privilegios; los lotes sí registran un evento por ítem. Comportamiento anterior a este change (`control_accesos/pipeline/pipeline_grants.py`). | Decisión del humano: corregir en este change. Resuelto en la tarea 10.9 y verificado con la integral 1 a 1 contra la App redesplegada |
| 4 | En la vista de tarjetas, la última celda de la última tarjeta dibujaba un borde inferior adicional (especificidad CSS de la tarea 10.8). | Corregido con prueba de Playwright y desplegado |
| 5 | Las integrales creaban un volumen en cada catálogo efímero; Unity Catalog cuenta los volúmenes borrados en la cuota del metastore hasta purgarlos y `andresFree` llegó al límite (51 de 50). El volumen pasa a crearse solo para el módulo que lo lista (`ObjetosUcTemporales(con_volumen=True)`). `TestSeListanLosVolumenesDelEsquema` fallará hasta que se libere la cuota. | Corregido en el soporte; cuota pendiente de liberarse |
