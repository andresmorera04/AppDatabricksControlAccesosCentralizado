# Prueba de uso real en `andresAzureDev`, change `fronted-mejorado-seleccion` (tarea 9.3)

| Dato | Valor |
|---|---|
| Fecha | 2026-12-03 |
| Ejecución | El humano, conectado como «Administrador del Portal» |
| Redacción | Claude, a partir de las capturas que entregó el humano |
| App | `securitymanager`, despliegue `01f1ef5c917d19a98af2b717de75517a` con el código de este change (tarea 9.1) |
| URL | https://securitymanager-1024402679557429.9.azure.databricksapps.com |
| Navegador | Chrome (según las capturas) |

Las imágenes se numeran A1, A2, … en el orden en que se adjuntaron.

## Resumen

| Prueba | Resultado |
|---|---|
| P1 – Principals pegados, con corrección o eliminación | OK |
| P3 – Lista y búsqueda | OK |
| P4 – Objetos «Tablas / Vistas» (exploración, varios esquemas, cambio de modo) | OK |
| P4c y P5 – Errores de nombre y bloqueo de «Previsualizar» | OK |
| P6 – N a M real hasta el reporte | OK con hallazgo (ver H1) |
| P8 a P12 – Área de fichas con desplazamiento propio | OK |

## Detalle

### P1 – Principals pegados desde una lista

- **Resultado:** OK.
- **Observado:** se pegaron cuatro nombres.
  - Tres quedaron «Válido», cada uno con su tipo:
    - `desarrollo_regional` como Grupo;
    - `andres_morera04@hotmail.com` como Usuario;
    - el service principal como `e59aa9cf-ddf5-453a-9abf-98c3b72ab01c (adf-desarrollo-lab)`, es decir, `Client Id (Display Name)`.
  - El cuarto, `adie@empresa.com`, quedó «Con error» con el motivo «No existe un usuario, grupo o service principal con el nombre 'adie@empresa.com'.». El recuento indica «3 válidos · 1 con error» junto a «Quitar inválidos».
  - Al quitar la ficha con error con la ✕, el recuento pasa a «3 válidos · 0 con error» y «Quitar inválidos» desaparece (A2).
- **Evidencia:** A1 y A2.

### P3 – Lista y búsqueda

- **Resultado:** OK.
- **Observado:** al escribir «sp-» en el buscador de la lista de principals, aparecen solo los service principals cuyo nombre para mostrar empieza así, cada uno con la etiqueta `Client Id (Display Name)` y el tipo «Service principal»:
  - `1d021f39-… (SP-Databricks-Lakeflow)`;
  - `2044d2f2-… (SP-PruebasGenerales)`.
- **Evidencia:** A3.

### P4 – Objetos «Tablas / Vistas»

- **Resultado:** OK.
- **Observado:**
  - En «Explorar por catálogo», con `prueba_seleccion` y `ventas`, la lista muestra cada objeto con su variante: `clientes` y `pedidos` (Tabla delta), `clientes_activos` (Vista SQL) y `resumen` (Vista materializada) (A6).
  - Se marcaron `clientes` y `clientes_activos` («2 elegidos», A7). Al cambiar a `finanzas` y marcar `facturas`, quedan «3 elegidos», con fichas de dos esquemas (A8).
  - Al pegar `prueba_seleccion/ventas/pedidos`, el modo cambia a «Escribir o pegar nombres», se ocultan catálogo y esquema, y la ficha queda como `prueba_seleccion.ventas.pedidos` («4 válidos · 0 con error», A9). El aviso de cambio de modo se ve en A11.
  - Al volver a «Explorar por catálogo», reaparecen catálogo y esquema y se conservan las 4 fichas (A10).
- **Evidencia:** A6 a A10.

### P4c y P5 – Errores de nombre y bloqueo de «Previsualizar»

- **Resultado:** OK.
- **Observado:**
  - `clientes` queda «Con error» con «El nombre 'clientes' tiene 1 parte(s); se espera catalogo.esquema.objeto.». `prueba_seleccion.ventas.no_existe` queda «Con error» con «No existe una tabla o vista con el nombre '…' que usted pueda ver.». El recuento indica «0 válidos · 2 con error» junto a «Quitar inválidos» (A11).
  - Con un objeto válido (`oro_dev.lab1.clientes_por_canal`) y `SELECT`, «Previsualizar» no avanza y muestra «Hay 2 nombres que corregir o quitar antes de previsualizar.» con «Quitar los nombres por corregir» (A12).
  - Al pulsarlo, desaparecen las fichas con error y la previsualización sale sola: «1 ítem se puede ejecutar · 0 bloqueados» (A13).
- **Evidencia:** A11 a A13.

### P6 – N a M real hasta el reporte

- **Resultado:** OK, con el hallazgo H1.
- **Observado:**
  - Con 3 principals, 4 objetos y `SELECT`, la previsualización indica «12 ítems se pueden ejecutar · 0 bloqueados» (3 × 4 × 1), con la variante de cada objeto (A14, A15). Los principals son el grupo `desarrollo_regional`, el service principal `2044d2f2-… (SP-PruebasGenerales)` y el grupo `users-clone-2026-08-03-1604-UTC (created by Databricks)`.
  - Tras «Confirmar y otorgar», el reporte indica «Total de ítems: 12 · Otorgado: 8 · Fallido: 4 · Privilegios insuficientes: 0» (A16).
    - Los 8 ítems de `desarrollo_regional` y del service principal quedan «Otorgado».
    - Los 4 de `users-clone-…` quedan «Fallido» con «Causa: El principal '…' no existe en el workspace.» (A17, A18).
  - El fallo de un principal no impidió los demás ítems, y el reporte explica la causa de cada fallo.
- **Evidencia:** A14 a A18.

### P8 a P12 – Área de fichas con desplazamiento propio

- **Resultado:** OK.
- **Observado:**
  - **P8, 10 fichas:** con 10 principals («3 válidos · 7 con error»), todas las fichas se ven sin barra propia; el área crece con la página (A19).
  - **P9, más de 10:** al añadir 2 service principals válidos (`1d021f39-… (SP-Databricks-Lakeflow)` y `2044d2f2-… (SP-PruebasGenerales)`), el recuento pasa a «5 válidos · 7 con error». El área muestra 10 fichas y una barra de desplazamiento propia; el recuento y «Quitar inválidos» siguen visibles encima, fuera del área desplazable (A20).
  - **P10, Tab:** partiendo del área desplazada al inicio (A21), al recorrer las fichas con Tab hasta la última (`SP-PruebasGenerales`, con el foco resaltado), el área se desplaza sola hasta mostrarla (A22).
  - **P11, volver a 10:** desde 12 fichas (A22, que sirve también como estado previo), al quitar con la ✕ `adie@empresa.com` y `Desarrollador2` quedan 10 fichas («5 válidos · 5 con error») y la barra propia desaparece (A23).
  - **P12, recuento fuera del área:** en todas las capturas, el recuento y «Quitar inválidos» permanecen visibles sobre el área.
- **Evidencia:** A19 a A23. El humano adjuntó dos veces la misma imagen para «después del Tab» y «antes de quitar»; se cuenta una sola vez, como A22.
- **Nota:** las capturas solo cubren principals. En Free, las pruebas automáticas (6.12 a 6.14) y el humano (P8 a P12) ya verificaron el mismo comportamiento en «Objetos», que usa el mismo componente.

## Hallazgos

1. **H1 – Un grupo local del workspace se elige como válido, pero Unity Catalog no lo acepta.**
   - **Qué se observó:** `users-clone-2026-08-03-1604-UTC (created by Databricks)` no es un service principal: es un grupo **local del workspace** (en SCIM, `meta.resourceType = "WorkspaceGroup"`; `desarrollo_regional` es `"Group"`, de cuenta). Databricks crea grupos `users-clone-…` al migrar los grupos locales a la cuenta.
   - **Comportamiento actual:** el grupo existe en el workspace, así que el selector lo lista y lo valida como «Válido», y el pre-flight lo da por «Ejecutable». Unity Catalog solo acepta principals de cuenta, por eso el GRANT falla.
   - **Lo que ya funciona bien:** el reporte lo marca «Fallido» con una causa clara y el resto de ítems se otorga.
   - **Por qué no es de este change:** ninguna spec actual distingue los grupos locales de los de cuenta.
   - **Decisión del humano (2026-12-03):** P6 se da por OK y H1 queda fuera del alcance de este change. Más adelante se propondrá un change aparte que marque como «Con error» los grupos locales del workspace, o los excluya, antes de previsualizar.

## Observaciones

1. **Logo de la marca en Azure, corregido por el humano.**
   - **Situación inicial:** la cabecera mostraba solo «SecurityManager», sin logo. La integral `test_api_spike_arquitectura_andresazuredev.py::TestLogoPorLaViaElegida` fallaba con el logo «no disponible».
   - **Causa:** la ruta configurada, `/Volumes/control/data/vl_apps_control/securitymanager/logo/logo.svg`, no existe en `andresAzureDev`, donde no hay catálogo `control`.
   - **Corrección:** el humano creó el volumen `control_dev.control_acceso_app.vl_apps_control` y guardó en él `logo.svg`. Dio `READ VOLUME` al service principal de la App, que ya tenía `USE CATALOG` y `USE SCHEMA`. Cambió la ruta del logo en el `app_properties.json` del workspace de la App y la reinició, sin redesplegar. Tras el reinicio, el logo se ve en la cabecera y en el inicio (A4, A5).
   - **Pendiente de decisión del humano:** la ruta corregida vive solo en el workspace de Azure. Un despliegue con `scripts/desplegar_app.sh azure` la sobrescribiría con la del repositorio.
   - **Evidencia:** A4 y A5.
