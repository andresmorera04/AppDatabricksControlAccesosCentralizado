# Proposal

> **Nota: propuesta preliminar, editable y modificable.** Este `proposal.md` se escribió antes de ejecutar el change `spikes-extension-capacidades`. Su alcance, sus capabilities y su impacto pueden cambiar según los veredictos de ese change (S3, políticas ABAC por SQL; S4, políticas ABAC por SDK). Si S3 resulta `NO-GO`, este change se replantea con el humano. Los demás artefactos (specs, design, tasks) no se crean hasta que ese change termine.

## Why

La App centraliza otorgar y revocar privilegios, pero las políticas ABAC de Unity Catalog (filtros de fila y máscaras de columna por atributos) se gestionan fuera de ella. El primer paso para gestionarlas desde la App es poder verlas: qué políticas existen sobre un objeto, de qué tipo son, a quién aplican y qué función usan.

## What Changes

- **Nuevo módulo «Políticas ABAC»** en el menú principal, con el estilo y el formato de la App.
- **Consulta de políticas por objeto.** El usuario elige un catálogo, un esquema o una tabla (tabla delta, streaming table o vista materializada) y ve sus políticas: nombre, tipo (filtro de fila o máscara de columna), objeto sobre el que está definida, principals a los que aplica y exceptuados, condiciones, función usada y comentario.
- **Políticas efectivas.** Para un objeto se distinguen las políticas definidas sobre él de las heredadas de su catálogo o esquema.
- **Lectura de lo necesario para armar una política** (lo usará `abac-politicas-gestion`): governed tags visibles para el usuario y funciones sobre las que tiene `EXECUTE`, distinguiendo las válidas para filtro de las válidas para máscara.
- **Canal de políticas.** Databricks SQL como vía principal y el SDK como respaldo, ambos con la credencial del usuario. Es plano de datos: decide Unity Catalog y el service principal de la App no interviene.
- **Solo lectura.** Este change no crea, modifica ni elimina políticas.
- Un fallo de consulta se captura, se registra en la bitácora de errores con el usuario llamante y se muestra como «no pudo consultarse», nunca como «no hay políticas».

Fuera del alcance: crear, modificar o eliminar funciones de filtro o de máscara; asignar governed tags a objetos; políticas a nivel de metastore; políticas de tipo GRANT o DENY; vistas SQL (salvo decisión distinta del humano).

## Capabilities

### New Capabilities

- `abac-policy-inventory`: consulta de las políticas ABAC definidas y efectivas sobre un catálogo, esquema o tabla, y de los governed tags y funciones disponibles para el usuario.
- `abac-policy-ui`: pantalla del módulo Políticas ABAC; en este change, la selección del objeto y la vista de sus políticas.

### Modified Capabilities

- `ui-navigation`: nueva opción «Políticas ABAC» en el menú principal.
- `channel-adapters`: canal de políticas ABAC del plano de datos (SQL y respaldo por SDK).
- `app-web-api`: entradas de consulta de políticas, governed tags y funciones.
- `app-configuration`: rutas y límites del módulo.

## Impact

- **Frontend:** carpeta nueva para el módulo, navegación y textos en español; reutiliza el selector inteligente y los componentes de tabla.
- **Servidor:** canal nuevo en `control_accesos/canales/`, lector de políticas y rutas nuevas; reutiliza la sesión SQL remota, la resolución de nombres y la bitácora de errores.
- **Scopes OBO:** los que indique el veredicto de S4 si el respaldo por SDK exige alguno adicional.
- **Depende de:** `spikes-extension-capacidades` (S3 y S4).
- **Lo usa:** `abac-politicas-gestion`.

## Decisiones aprobadas por el humano (2026-12-13)

| Decisión | Efecto en este change |
|---|---|
| Databricks SQL como vía principal; el SDK como respaldo. | Canal de políticas |
| Plano de datos con la credencial del usuario, sin respaldo al service principal de la App. | Identidad de toda consulta |
| La App lee los governed tags; asignarlos a objetos queda fuera del alcance. | Lectura de governed tags |
| Queda fuera del alcance crear, modificar o eliminar funciones de filtro o de máscara. | Solo se listan las existentes |
