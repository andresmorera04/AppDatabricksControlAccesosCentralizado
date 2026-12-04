# Prueba de uso real en `andresFree` — change `fronted-mejorado-seleccion` (tarea 8.3)

- **Fecha:** 2026-12-02
- **Ejecutada por:** el humano (Andrés Morera), conectado como «Andrés Morea» en la App.
- **Redactada por:** Claude, a partir de las 17 capturas de evidencia que entregó el humano.
- **App:** `securitymanager`, desplegada desde la rama `feature/fronted-mejorado-seleccion` con `bash scripts/desplegar_app.sh`.
- **URL:** https://securitymanager-3156984717998572.aws.databricksapps.com
- **Navegador:** Chrome (según las capturas).
- **Datos de prueba:** catálogo `prueba_seleccion`, con los esquemas `ventas` y `finanzas` y estos objetos:

  | Objeto | Variante |
  |---|---|
  | `ventas.clientes` | tabla delta |
  | `ventas.pedidos` | tabla delta |
  | `finanzas.facturas` | tabla delta |
  | `ventas.clientes_activos` | vista SQL |
  | `ventas.resumen` | vista materializada |
  | `ventas.eventos` | streaming table |

- **Hora de las pruebas:** no indicada.

## Resumen

| Prueba | Resultado |
|---|---|
| P1 – Principals pegados (atajo de teclado) | OK |
| P1b – Pegado por menú contextual | OK (segunda ronda) |
| P2 – Corrección y limpieza de fichas | OK |
| P3 – Lista, búsqueda, «Marcar visibles» y «Limpiar» | OK |
| P4 – Objetos «Tablas / Vistas» por nombres (pegado y cambio de modo) | OK |
| P4b – Modo «Explorar por catálogo» (cascada, varios esquemas, vuelta al modo) | OK (segunda ronda) |
| P4c – Nombre incompleto y objeto inexistente | OK (segunda ronda) |
| P5 – Bloqueo de previsualizar con fichas con error | OK (segunda ronda) |
| P5b – Aviso «esperando validación» | OK (tercera ronda, sin captura) |
| P6 – Otorgamiento N a M hasta el reporte | OK |
| P7 – Uso solo con teclado | OK (segunda y tercera ronda) |
| P8 a P12 – Área de fichas con desplazamiento propio (incremento D13) | OK (cuarta ronda) |

No se observó ningún fallo funcional. La primera ronda (2026-12-02, imágenes 1 a 17) cubrió P1 a P6; la segunda ronda (2026-12-03, imágenes S1 a S19) cubrió lo que quedó sin evidencia. Los hallazgos están al final.

## Detalle

### P1 – Principals pegados desde una lista

- **Resultado:** OK.
- **Observado:** se pegaron cuatro nombres:
  - `Desarrollador`
  - `andresmg.una@gmail.com`
  - `1738687d-4838-49ef-83fd-521f935a9ec2`
  - `nadie@empresa.com`

  Tres quedaron «Válido», cada uno con su tipo, y uno «Con error»:
  - `Desarrollador` como Grupo;
  - `andresmg.una@gmail.com` como Usuario;
  - el Client Id como Service principal, mostrado como `1738687d-4838-49ef-83fd-521f935a9ec2 (PruebasGenerales)`.

  El recuento muestra «3 válidos · 1 con error» junto al botón «Quitar inválidos». El disparador indica «3 elegidos».
- **Evidencia:** imagen 1. Texto de la ficha con error: «Con error nadie@empresa.com No existe un usuario, grupo o service principal con el nombre 'nadie@empresa.com'.». Cada estado se distingue por icono y texto (✓ / ⊗), no solo por el color.

### P2 – Corrección y limpieza de fichas

- **Resultado:** OK.
- **Observado:**
  - La ficha con error se corrigió en línea con el lápiz y el nombre nuevo, `G-ServicesPrincipalsCollect`, quedó «Válido» como Grupo (imagen 2). El recuento pasó a «4 válidos · 0 con error» y «Quitar inválidos» desapareció.
  - Otro pegado inválido, `test@email.com`, quedó «Con error» (imagen 3) y se quitó con la ✕ de la ficha (imagen 4).
- **Evidencia:** imágenes 2, 3 y 4. Texto de la ficha con error: «No existe un usuario, grupo o service principal con el nombre 'test@email.com'.».

### P3 – Lista, búsqueda, «Marcar visibles» y «Limpiar»

- **Resultado:** OK.
- **Observado:**
  - La lista ofrece usuarios y grupos juntos, cada uno con su tipo. Los principals validados por nombre aparecen ya marcados en la lista (imagen 5).
  - La búsqueda filtra mientras se escribe: «adm» muestra `admins` y `Administrador` (imagen 6).
  - Los service principals se encuentran por su nombre para mostrar: «sp-» muestra `d052a7a6-… (sp-workflows-databricks)` y `a7c3ddcf-… (sp-lakebase-role)`, con la etiqueta `Client Id (Display Name)` (imagen 7).
  - «Marcar visibles» marca las opciones filtradas (imagen 8).
  - «Limpiar» deja la selección en «Ninguno elegido» (imagen 9).
- **Evidencia:** imágenes 5 a 9.

### P4 – Objetos «Tablas / Vistas» por nombres

- **Resultado:** OK.
- **Observado:**
  - Con el tipo «Tablas / Vistas» se pegaron nombres completos y la pantalla mostró el aviso de cambio de modo. Queda activo «Escribir o pegar nombres» y se ocultan catálogo y esquema.
  - Las seis fichas quedaron «Válido», cada una con su variante real: tres «Tabla delta», «Vista SQL», «Vista materializada» y «Streaming table».
  - El valor `prueba_seleccion/ventas/clientes_activos` se resolvió como `prueba_seleccion.ventas.clientes_activos`: la barra inclinada entre partes se convierte en punto.
  - Se ve la ayuda de formato «Escribe o pega el nombre completo de cada objeto (catalogo.esquema.objeto).».
- **Evidencia:** imagen 10. Texto del aviso: «Cambiamos a «Escribir o pegar nombres» porque escribiste nombres completos: catálogo y esquema se ocultan y tus fichas se conservan.». Recuento: «6 válidos · 0 con error».

### P6 – Otorgamiento N a M hasta el reporte

- **Resultado:** OK.
- **Observado:**
  - **Selección:** 4 principals de tres tipos (los grupos `Desarrollador` y `G-ServicesPrincipalsCollect`, el usuario `andresmg.una@gmail.com` y el service principal `PruebasGenerales`), 6 objetos de las cuatro variantes y 2 privilegios (`SELECT`, `APPLY TAG`).
  - **Previsualización:** «48 ítems se pueden ejecutar · 0 bloqueados», que son 4 × 6 × 2, todos «Ejecutable» con el detalle «no determinada; decide Unity Catalog». Cada objeto aparece con su variante y el service principal con su etiqueta `Client Id (PruebasGenerales)` (imágenes 11 a 14).
  - **Reporte:** «Total de ítems: 48 · Otorgado: 48 · Fallido: 0 · Privilegios insuficientes: 0». Mantiene la variante de cada objeto y la etiqueta del service principal, y termina con «Nueva solicitud» (imágenes 15 a 18).
- **Evidencia:** imágenes 11 a 18. No se entregó la salida de `SHOW GRANTS`. El reporte de la App indica «Otorgado» en los 48 ítems.

## Segunda ronda (2026-12-03)

Las imágenes de esta ronda se numeran S1 a S19 en el orden en que se adjuntaron. S7 es la misma captura que S5, adjuntada de nuevo como evidencia del regreso a «Explorar por catálogo».

### P1b – Pegado por menú contextual

- **Resultado:** OK.
- **Observado:** se copiaron `Desarrollador` y `andresmg.una@gmail.com` desde un bloc de notas con clic derecho → Copiar y se pegaron con clic derecho → Pegar en el campo de «Principals». Aparecieron 2 fichas «Válido» con su tipo (Grupo y Usuario), «2 válidos · 0 con error» y «2 elegidos», igual que con Cmd+V.
  - El estado «Validando» no llegó a verse: durante alrededor de un segundo no apareció nada y luego las dos fichas aparecieron directamente como «Válido». La validación terminó en ese segundo. No es un defecto; el estado «Validando» sí se ve en S15, con un lote más lento.
- **Evidencia:** S1.

### P4b – Modo «Explorar por catálogo»

- **Resultado:** OK.
- **Observado:**
  - Con «Tablas / Vistas», catálogo `prueba_seleccion` y esquema `ventas`, la lista muestra los 5 objetos con su variante: `clientes` y `pedidos` (Tabla delta), `clientes_activos` (Vista SQL), `eventos` (Streaming table) y `resumen` (Vista materializada) (S2).
  - Al marcar `clientes` y `clientes_activos` se crean 2 fichas y el disparador indica «2 elegidos» (S3).
  - Al cambiar a `finanzas` la lista muestra solo `facturas` (Tabla delta); al marcarla se suma y quedan «3 elegidos» (S4), con las 2 fichas de `ventas` intactas: «3 válidos · 0 con error» (S5).
  - Al pulsar «Escribir o pegar nombres» se ocultan catálogo y esquema, aparece la ayuda «Escribe o pega el nombre completo de cada objeto (catalogo.esquema.objeto).» y se conservan las 3 fichas (S6). Al volver a «Explorar por catálogo» reaparecen catálogo y esquema con las mismas 3 fichas (S7).
  - Al cambiar el catálogo a `control_preprod`, el esquema vuelve a «Elige una opción», la lista indica «No hay objetos de este tipo en el contenedor elegido.» y las 3 fichas de `prueba_seleccion` se mantienen (S8).
- **Evidencia:** S2 a S8.

### P4c – Nombre incompleto y objeto inexistente

- **Resultado:** OK.
- **Observado:** en «Escribir o pegar nombres»:
  - `clientes` queda «Con error» al instante, sin consulta: «El nombre 'clientes' tiene 1 parte(s); se espera catalogo.esquema.objeto.».
  - `prueba_seleccion.ventas.no_existe` pasa un momento por «Validando» y luego queda «Con error»: «No existe una tabla o vista con el nombre 'prueba_seleccion.ventas.no_existe' que usted pueda ver.».
  - El recuento indica «0 válidos · 2 con error» con el botón «Quitar inválidos»; cada ficha tiene lápiz para corregir y ✕ para quitar.
  - La diferencia de tiempos confirma el diseño: el error de formato se decide en el navegador y la existencia se consulta a Databricks.
- **Evidencia:** S9.

### P5 – Bloqueo de «Previsualizar» con fichas por corregir

- **Resultado:** OK, con una diferencia de recorrido respecto al paso a paso.
- **Observado:**
  - Con solo las 2 fichas con error y `SELECT` elegido, «Previsualizar» aparece desactivado (S10). Es correcto: sin ningún objeto válido la selección está incompleta, y el botón solo se habilita con al menos un principal, un objeto y un privilegio válidos. El paso a paso suponía el botón activo; ese supuesto era incorrecto.
  - Tras añadir un objeto válido, `oro.lab1.comportamiento_atm_cliente` (Vista materializada), el recuento pasa a «1 válido · 2 con error» y el botón se habilita (S11).
  - Al pulsar «Previsualizar» no se genera la previsualización y aparece el aviso «Hay 2 nombres que corregir o quitar antes de previsualizar.» con el botón «Quitar los nombres por corregir» (S12, S13).
  - Al pulsar ese botón desaparecen las 2 fichas con error y la previsualización se lanza sola, sin volver a pulsar «Previsualizar»: «2 ítems se pueden ejecutar · 0 bloqueados», `G-ServicesPrincipalsCollect` y `Desarrollador` × `SELECT` × la vista materializada, ambos «Ejecutable» (S14). No se pulsó «Confirmar y otorgar».
- **Evidencia:** S10 a S14.

### P5b – Aviso «esperando validación»

- **Resultado:** NO CONCLUYENTE; no es un defecto.
- **Observado:** tras «Limpiar» se pegaron 4 objetos y se vieron las 4 fichas en «Validando» con el icono de reloj y «0 válidos · 0 con error» (S15). «Previsualizar» estaba desactivado, así que no se pudo pulsar mientras validaban.
  - El botón estaba desactivado porque la selección estaba incompleta: no había ningún objeto válido todavía y «Privilegios» estaba en «Ninguno elegido». El aviso solo puede aparecer cuando la selección ya es completa (al menos un principal, un objeto válido y un privilegio) y se añaden nombres nuevos que aún se validan.
  - El escenario sigue cubierto por la prueba de Vitest de la pantalla «espera a que termine la validación antes de previsualizar» (`PantallaOtorgar.seleccion.test.tsx`).
- **Evidencia:** S15.

### P7 – Uso solo con teclado

- **Resultado:** PARCIAL. Todo el recorrido se pudo hacer sin ratón, pero las flechas no se comportan como indicaba el paso a paso.
- **Observado:**
  - Con Tab se llega al campo de escritura de «Principals»; al escribir `Desarrollador` y pulsar Intro se crea la ficha «Válido · Grupo» (S16).
  - La lista **no se abre con ↑/↓**: se abre con Intro sobre el disparador (S17). Dentro de la lista, ↑/↓ desplazan la página en lugar de moverse entre opciones; el recorrido entre opciones se hace con Tab.
  - Con Espacio se marcaron 2 usuarios, `andresmg.una@gmail.com` y `andresmorera04@gmail.com`; el foco se ve en la casilla activa y las fichas se suman: «3 elegidos · 3 válidos» (S18).
  - Esc cierra la lista, conserva lo marcado y devuelve el foco al disparador (S19).
  - El foco siempre fue visible.
  - No hay captura de quitar una ficha con Supr o Retroceso.
- **Evidencia:** S16 a S19.

## Tercera ronda (2026-12-03)

Imágenes T1 a T4 en el orden en que se adjuntaron.

### P7 – Quitar una ficha con el teclado (completa P7)

- **Resultado:** OK.
- **Observado:** con Tab el foco llega a la ficha «Válido Desarrollador Grupo», que se resalta con un contorno visible (T3). Al pulsar Supr la ficha desaparece y quedan «2 elegidos · 2 válidos» (T4). Con esto P7 queda OK: el recorrido se hace con Tab, Intro, Espacio, Esc y Supr, que es el comportamiento que el humano decide conservar (ver hallazgo 1).
- **Evidencia:** T3 y T4.

### P5b – Aviso «esperando validación», bien montado

- **Resultado:** OK. Lo informa el humano sin captura, porque el aviso dura muy poco.
- **Observado:** con un principal, un objeto válido y `SELECT` ya elegidos, se pegaron 3 o 4 nombres nuevos y se pulsó «Previsualizar» al instante. En la sección de la previsualización apareció «Esperando a que termine la validación de los nombres…» durante unos pocos segundos y, al terminar la validación, la previsualización se completó sola.
- **Evidencia:** testimonio del humano; la prueba de Vitest «espera a que termine la validación antes de previsualizar» lo cubre de forma automática.

### Áreas de fichas con muchos elementos

- **Observado:** T1 muestra el área de fichas de objetos con 6 fichas y T2 el área de principals con 3. Son las zonas donde el humano pide que aparezca una barra de desplazamiento propia a partir de la undécima ficha (ver hallazgo 3).
- **Evidencia:** T1 y T2.

## Cuarta ronda (2026-12-03): área de fichas con desplazamiento propio (tarea 8.6)

Comprobación del incremento D13 tras redesplegar en `andresFree`. Imágenes C1 a C9 en el orden en que se adjuntaron.

### P8 – Área de principals

- **Resultado:** OK.
- **Observado:**
  - Con 10 fichas («3 válidos · 7 con error») el área muestra todas sin barra propia (C1, C9).
  - Con 12 («3 válidos · 9 con error») el área limita su altura y muestra su propia barra de desplazamiento a la derecha; la página no se alarga (C2, C6).
  - Las fichas con error, más anchas o en dos líneas, también cuentan para el máximo.
- **Evidencia:** C1, C2, C6 y C9.

### P9 – Área de objetos

- **Resultado:** OK.
- **Observado:** con «Tablas / Vistas» en «Explorar por catálogo» (catálogo `oro`, esquema `information_schema`):
  - Con 10 objetos («10 válidos · 0 con error») no hay barra (C3).
  - Con 11 aparece la barra propia y el área mantiene la altura de las 10 primeras fichas (C4).
  - Con 13 la barra se mantiene (C5).
- **Evidencia:** C3, C4 y C5.

### P10 – Recuento siempre visible

- **Resultado:** OK.
- **Observado:** con el área desplazada, el recuento («3 válidos · 9 con error», «13 válidos · 0 con error») y «Quitar inválidos» siguen visibles encima del área, fuera de la zona que se desplaza (C2, C5, C6).
- **Evidencia:** C2, C5 y C6.

### P11 – Foco con teclado sobre una ficha oculta

- **Resultado:** OK.
- **Observado:** antes de recorrer, el área de objetos muestra las primeras fichas y la barra está arriba (C7). Al recorrer con Tab hasta la última ficha, `oro.information_schema.parameters` (Vista SQL), que estaba oculta, el área se desplaza sola y la ficha enfocada queda visible con su contorno de foco (C8).
- **Evidencia:** C7 y C8.

### P12 – Volver al máximo

- **Resultado:** OK.
- **Observado:** al quitar fichas de principals hasta quedar en 10, la barra propia desaparece y el área recupera su altura natural (C9).
- **Evidencia:** C9.

## Cobertura frente a las specs

| Prueba | Requisito o escenario |
|---|---|
| P1 y P1b | smart-selector, pegado con atajo de teclado y con menú contextual |
| P2 y P4c | smart-selector, estados de ficha, corrección y motivo del error |
| P3 | smart-selector, lista mixta, búsqueda y búsqueda remota de service principals |
| P4 y P4b | grant-management-ui, modos de selección de objetos y cambio automático de modo |
| P5 | grant-management-ui, bloqueo de previsualizar con fichas por corregir |
| P6 | batch-grant-operations, N a M de un mismo tipo hasta el reporte |
| P7 | smart-selector, «Uso con teclado y tecnologías de apoyo» |
| P8 a P12 | smart-selector, «Área de fichas con desplazamiento propio» (sus seis escenarios; el del máximo configurable se cubre con pruebas automáticas) |

## Hallazgos

1. **Decidido sin cambios: navegación por teclado (P7).** Las flechas no recorren la lista; se recorre con Tab. El humano decide conservarlo (2026-12-03): Tab para navegar y flechas para desplazar.
2. **Decidido sin cambios: «Previsualizar» desactivado sin explicación (P5).** El humano decide mantenerlo (2026-12-03), porque obliga a tener al menos un elemento válido de cada parte.
3. **Convertido en incremento: muchas fichas alargan la pantalla (P6).** Con N a M las áreas de fichas de principals y de objetos crecen sin límite y obligan a desplazar toda la página. El humano decide (2026-12-03) mostrar como máximo 10 fichas por área y, a partir de la undécima, una barra de desplazamiento dentro del área. Se incorpora a este change con tareas nuevas.
4. **Sin incidencias funcionales.** Validación, resolución, etiquetas, variantes, cambio de modo, cascada de exploración, bloqueo, espera de validación, previsualización automática, teclado, totales y otorgamiento se comportaron según las specs.

## Limpieza pendiente

La prueba otorgó `SELECT` y `APPLY TAG` sobre `prueba_seleccion` a cuatro principals, entre ellos el service principal `PruebasGenerales`. Se retiran con:

```sql
DROP CATALOG prueba_seleccion CASCADE;
```
