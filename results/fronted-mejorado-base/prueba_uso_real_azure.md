# Prueba de uso real en `andresAzureDev` (tarea 11.5)

Change `fronted-mejorado-base`. App `securitymanager` creada y desplegada en Azure el 2026-12-01 (ventana 11.1), con la marca configurada en ese momento.

## Recorridos realizados por el humano

| Fecha | Recorrido | Resultado | Evidencia |
|---|---|---|---|
| 2026-12-01 17:23 (UTC-6) | Apertura de la App, menú principal y menú de hamburguesa | Identidad «Administrador del Portal» visible; el menú lista Inicio y Otorgar accesos y destaca la pantalla actual | Capturas aportadas por el humano; no se versionan porque muestran una marca de terceros |
| 2026-12-01 19:46 (UTC-6) | 1 a 1 desde una tableta: grupo `desarrollo_regional`, catálogo `oro_dev`, los 16 privilegios de catálogo | 16 otorgados. Verificado con `SHOW GRANTS ON CATALOG oro_dev` (los 16 privilegios para el grupo) y en `control_dev.control_acceso_app.bitacora_eventos`: 16 eventos por ítem con principal, privilegio, objeto y «ejecución: credencial del llamante», más el consolidado «16 ítem(s) procesado(s): otorgado=16» (tarea 10.9 comprobada en uso real) | Capturas aportadas por el humano; no se versionan porque muestran una marca de terceros |

Los lotes 1 a N y N a 1 en Azure los cubren las integrales de la tarea 11.4 contra la App desplegada en la misma ventana (`integrales-azure.xml`, en verde). El cambio de paleta y logo se comprobó en Free (tarea 10.3); en Azure la App se probó con la marca configurada en ese momento.

## Hallazgos

Ninguno que exija una tarea de este change.

| # | Observación | Estado |
|---|---|---|
| 1 | Los 16 ítems se ejecutaron uno tras otro, unos 2 segundos por ítem (38 segundos en total). Es el comportamiento previsto del pipeline (verificación por ítem), pero en lotes grandes la espera se nota. | Informativa; candidata a mejora en un change posterior |

## Cierre de la ventana (tarea 11.6)

App detenida por el humano; `databricks apps get` muestra el cómputo `STOPPED`.
