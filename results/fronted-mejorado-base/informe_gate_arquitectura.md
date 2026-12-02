# Informe del gate de arquitectura (fronted-mejorado-base)

Spike de `design.md` D2, ejecutado en `andresFree` el 2026-12-01 con la App `securitymanager-spike-api`. Evidencia: `spike_arquitectura.json` (principal), `spike_arquitectura_variante_compilacion.json`, `spike_arquitectura_redespliegue.json` y `spike-free.xml` (14 pruebas en verde).

## Puntos del gate

| Punto | Resultado | Evidencia |
|---|---|---|
| 1. Encabezado on-behalf-of en una petición `fetch` del navegador | **GO**: llega `x-forwarded-access-token` | Sonda `encabezado_obo` |
| 1. Identidad del llamante resuelta con ese token | **GO**: coincide con el usuario del CLI | Sonda `identidad_llamante` y prueba `TestIdentidadResueltaEsLaDelUsuario` |
| 2. Salud y estado operativo | **GO**: App `RUNNING`, cómputo `ACTIVE`, despliegue `SUCCEEDED` | Sonda `salud` y `apps get` |
| 3. Estáticos desde `dist/` sincronizado por el bundle | **GO**: `sync.include` sube `dist/` aunque git lo ignore | Sonda `estaticos` y prueba del bundle |
| 4. Logo con la identidad de la App por Volumes | **Viable** | Sonda `logo_volumen` (13 448 bytes) |
| 4. Logo por `abfss` (SQL `read_files`) | **No probado en Free** (sin almacenamiento de Azure); se verifica en Azure, tarea 11.2 | Sonda `logo_abfss` |
| 5. Scope `access-management` (informativo) | **Rechazado**: «The specified scope access-management is not a valid scope» | Tarea 2.6 |

Los puntos 1 y 2, que deciden el gate, están en GO.

## Estrategia de build: dos vías verificadas

| Vía | Resultado del spike | Pros | Contras |
|---|---|---|---|
| **A. Compilar en la Mac y subir `dist/`** (preferente en D10) | Funciona | Despliegue determinista, igual a lo probado localmente; el contenedor no instala Node ni descarga paquetes de npm; arranque más rápido | Hay que compilar antes de cada despliegue (el script lo hace) |
| **B. Compilación por la plataforma** (`package.json` sin `dist/`) | Funciona | No hace falta subir `dist/` | Cada despliegue descarga dependencias de npm desde el contenedor; el resultado depende de lo que resuelva en ese momento y no de lo probado; despliegue más lento |

**Recomendación: vía A.** Garantiza que lo desplegado es exactamente lo que pasó la suite (incluidas las pruebas de navegador) y no depende del acceso del contenedor al registro de npm. La vía B queda documentada como alternativa.

## Hallazgos para la implementación

1. **Tipo de contenido del logo:** la Files API devuelve `application/octet-stream` aunque el archivo sea una imagen. El servidor debe determinar el tipo por la extensión y por la firma del archivo antes de servirlo; ya lo exige la validación de tipos de D8, se implementa en el grupo 4.
2. **Lectura de permisos con el token del llamante:** con solo el scope `sql`, el token del llamante leyó la lista de permisos del SQL warehouse. Solo lectura y solo para warehouses; no cambia el modo broker de estos tres changes. Se anota como hallazgo para un change futuro, sin tareas en este.
3. **Arranque:** `command: ["python", "app.py"]` con uvicorn en el puerto de `DATABRICKS_APP_PORT` y un solo proceso de trabajo funciona; es el patrón que usará la App en la tarea 9.2.

## Decisión del humano (tarea 2.8)

- GO/NO-GO: **GO** (aprobado por el humano el 2026-12-01).
- Estrategia de build: **vía A**, compilar en la Mac y subir `dist/` con `sync.include` (aprobada por el humano el 2026-12-01). La vía B queda documentada como alternativa.
