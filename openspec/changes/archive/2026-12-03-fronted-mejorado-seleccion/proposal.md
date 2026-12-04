# Proposal

## Why

Elegir principals y objetos hoy obliga a un recorrido largo y rígido: primero el tipo de principal, luego catálogo, luego esquema, luego marcar uno a uno. Quien ya tiene la lista de tablas o de usuarios (en un correo, una hoja de cálculo o un ticket) no puede simplemente pegarla. Además, la interfaz separa en cuatro tipos lo que el usuario percibe como uno solo («tablas y vistas»), obliga a elegir un tipo de principal aunque quiera mezclar usuarios, grupos y service principals, y rechaza otorgar a varios principals sobre varios objetos en una sola acción.

Este es el **segundo de tres changes complementarios y evolutivos**. Requiere `fronted-mejorado-base` archivado (arquitectura, marca, navegación y estándar) y entrega el selector que `fronted-mejorado-revocar` reutiliza.

## What Changes

- **Selector inteligente reutilizable** para principals y objetos: lista desplegable con casillas de selección múltiple, buscador textual, y pegado de uno o varios nombres desde el portapapeles. Cada nombre escrito o pegado se convierte en una ficha que se valida contra el workspace: las válidas se resaltan; las inexistentes o mal formadas quedan como borrador con una marca de error y su motivo, y pueden corregirse en línea o quitarse.
- **Separadores al pegar o escribir varios nombres:** coma, punto y coma, barra vertical, salto de línea y tabulación separan elementos. La barra inclinada se acepta como separador de partes del nombre y se normaliza a punto (`catalogo/esquema/tabla` → `catalogo.esquema.tabla`). El punto y el espacio **no** separan elementos (decisión del humano tras el ejemplo del 2026-11-30: el punto forma parte del nombre calificado y de los correos, y los nombres de grupo pueden llevar espacios).
- **Dos modos para elegir objetos**, con un conmutador visible: «Explorar por catálogo» (la cascada actual: catálogo, esquema, objetos) y «Escribir o pegar nombres» (solo el campo de objeto, con nombre completo estricto). Al pegar nombres completos estando en el primero, la interfaz cambia sola al segundo y lo avisa.
- **Formato estricto en el modo de nombres:** `catalogo.esquema.objeto` para Tablas / Vistas, volúmenes y modelos de ML; `catalogo.esquema` para esquemas; nombre simple para los demás tipos. Un nombre que no cumple el formato de su tipo se marca como error.
- **Tipo de objeto unificado «Tablas / Vistas»:** sustituye en la interfaz a las cuatro opciones tabla delta, streaming table, vista SQL y vista materializada. El dominio conserva los cuatro tipos; cada objeto se resuelve a su tipo real.
- **Principal mixto:** desaparece la elección del tipo de principal. El campo de principal lista y admite a la vez usuarios, grupos y service principals, por casillas o por pegado. Los service principals se muestran como `Client Id (Display Name)`.
- **BREAKING (regla de negocio):** se elimina el rechazo de la cardinalidad N a M. Se admite otorgar los mismos privilegios a N principals sobre M objetos en una sola acción, **siempre que todos los objetos sean del mismo tipo de objeto** (las cuatro variantes de Tablas / Vistas cuentan como un mismo tipo). Mezclar tipos de objeto distintos en una acción sigue sin permitirse.
- **Validación por nombre contra el workspace, en lote y sin el tope de la lista desplegable:** la existencia de un nombre pegado no depende de que figure entre las opciones listadas (hoy acotadas a 500).
- **Límite de ítems por solicitud:** la interfaz avisa antes de previsualizar cuando la combinación principals × objetos × privilegios supera el límite configurado.
- **Área de fichas con desplazamiento propio** (incremento del 2026-12-03, tras la prueba de uso real): las áreas de fichas de principals y de objetos muestran como máximo las 10 primeras fichas; a partir de la undécima, el área se limita a esa altura y muestra su propia barra de desplazamiento vertical, para que una selección N a M grande no alargue toda la pantalla. El recuento y «Quitar inválidos» quedan siempre visibles fuera del área. El máximo es configurable.
- **TDD y suite completa** (unitarias, funcionales, de navegador, integrales y de aceptación) con salida JUnit XML en `results/fronted-mejorado-seleccion/`.

## Capabilities

### New Capabilities

- `smart-selector`: comportamiento del selector de principals y objetos: selección por casillas, búsqueda, entrada por texto y pegado, separadores, fichas con estado (validando, válida, con error, ambigua), área de fichas con desplazamiento propio a partir de un máximo visible, corrección en línea, modos de selección de objetos y uso con teclado.
- `name-resolution`: resolución y validación en lote de nombres de principals y de objetos contra el workspace: formato exigido por tipo, normalización, existencia, tipo real del objeto, ambigüedad y visibilidad según el llamante.

### Modified Capabilities

- `grant-management-ui`: cardinalidades admitidas (N a M de un mismo tipo), selección de contenedores (dos modos), selección de privilegios (tipo unificado), validación antes de previsualizar (fichas con error y límite de ítems) y descubrimiento (principals sin filtro de tipo); se retira el requisito del filtro del principal por tipo y se añaden el tipo unificado «Tablas / Vistas», la selección de principals de tipos mixtos y la etiqueta de los service principals.
- `batch-grant-operations`: normalización de lotes N a M; se retira el rechazo explícito de N a M y se añaden la regla de un único tipo de objeto en lotes N a M y el límite de ítems por lote.
- `grant-domain-model`: la solicitud de grant admite la cardinalidad N a M de un mismo tipo de objeto; se añade el grupo de tipos de objeto («Tablas / Vistas») que define qué se considera un mismo tipo.
- `privilege-matrix`: privilegios seleccionables de un grupo de tipos de objeto (unión de los privilegios de las variantes de Tablas / Vistas).
- `compute-grants`, `app-token-grants` y `uc-external-object-grants`: sus requisitos de cardinalidad dejan de rechazar todo N a M; lo aceptan cuando los objetos son de un mismo tipo y lo rechazan, nombrando los tipos, cuando los mezclan (hallazgo del 2026-12-02 durante la implementación, aprobado por el humano).

## Impact

- **Backend nuevo:** servicio de resolución de nombres (principals y objetos), búsqueda de opciones en el servidor para listados truncados, grupo de tipos de objeto.
- **Backend modificado:** `control_accesos/dominio/modelos.py` (`SolicitudLoteGrant`, `SolicitudGrant.CrearDesdeConjuntos`), `control_accesos/pipeline/planificador.py`, `control_accesos/ui/servicio_solicitud.py` (cardinalidad y límite), `control_accesos/matriz` (privilegios por grupo), descubridores (`descubrimiento_principales.py`, `descubrimiento_uc.py`), `control_accesos/api/` (operaciones de resolución y de búsqueda), `config/app_properties.json` (separadores, límites, tamaños de lote de validación y máximo de fichas visibles sin desplazamiento, servido por la operación de reglas de selección).
- **Frontend:** componente de selector inteligente, conmutador de modos, pantalla Otorgar accesos adaptada; se retira el control de tipo de principal.
- **Pruebas:** las que afirman el rechazo de N a M y el filtro del principal por tipo cambian de expectativa; nuevas pruebas de resolución, de selector y de lotes N a M reales.
- **Compatibilidad:** la ruta CLI/lote conserva los lotes 1 a N y N a 1 tal como están, incluida la mezcla de tipos y planos en ellos; la regla de un único tipo aplica a los lotes N a M.
- **Dependencias:** ninguna biblioteca nueva prevista sobre las aprobadas en `fronted-mejorado-base`.
