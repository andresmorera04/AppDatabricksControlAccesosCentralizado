# Design

## Context

Motivación y observaciones (H5) en `proposal.md`; contrato observable en los delta-specs de `grant-management-ui`, `caller-privilege-resolution` y `app-broker-grants`. C9 (`web-ui-minimalista`) está en hold y aporta el código que aquí se corrige.

Estado verificado en el código:

- **Autoridad por coincidencia exacta.** `PreFlight._AplicarEjeDePrivilegios` y `ServicioDisponibilidadOpciones` exigen `vista.TieneElPrivilegio(item.privilegio)`: el llamante debe tener el mismo privilegio que pretende otorgar. El mensaje, en cambio, afirma que falta `MANAGE`/`CAN_MANAGE` (`PRIVILEGIO_AUTORIZADOR_POR_PLANO`), una autoridad que no se comprobó.
- **Broker con otra regla y sin conectar.** `AutorizadorBroker.ValidarAutoridad` exigía `CAN_MANAGE`, y la composición de la App no lo invoca: las escrituras van directas a `CanalControlComputo` y la única validación en ejecución es la del pre-flight (corrección del 2026-11-27 sobre la versión inicial de este diseño).
- **La confirmación nunca ejecuta.** `app.py` recompone la vertical, con un `EstadoSesionGrantsUi` vacío, en cada rerun de Streamlit; al pulsar «Confirmar y ejecutar» no queda previsualización vigente y el pipeline no se invoca. Reproducido con `AppTest` (observación 7; evidencia en `results/ui-uso-real/spike_uso_real.json`).
- **ACL heredadas descartadas.** `ClientePermisosSdk.LeerAcl` omite los permisos con `inherited=true`. Es correcto para la lectura-modificación-escritura por PUT y erróneo para evaluar autoridad: la ACL real trae `admins → CAN_MANAGE (inherited)`. El spec principal ya exigía contar lo heredado.
- **Plano de datos.** `CanalSqlDatos` consulta `SHOW GRANT`, que no refleja la propiedad ni al administrador del metastore; el canal ya traduce `PERMISSION_DENIED` a `ErrorPrivilegiosInsuficientes` y el GRANT se ejecuta con el token OBO.
- **Selección.** `app.py` pide catálogo y esquema con `st.text_input`, lista todos los principals sin filtrar y resuelve el principal con una rama inalcanzable (`tipo_principal == "principal"`), de modo que usa el primero del tipo. El principal es un `selectbox` único, así que la cardinalidad N a 1 exigida por el spec de C9 no es alcanzable desde la pantalla.
- **Descubrimiento.** `DescubridorUc` usa `volumes.list` y `external_locations.list` con el cliente OBO; los `user_api_scopes` de la App son `sql`, `apps`, `catalog.catalogs`, `catalog.schemas`, `catalog.tables`, `catalog.connections` y `workspace.workspace`, sin cobertura para volúmenes ni external locations. `DescubridorControl.ListarServerless` usa `serverless_compute_service.list()` con el SP y solo devuelve «Default Interactive Compute».
- **Errores opacos.** La pantalla muestra `type(excepcion).__name__` ante una selección inválida.

Restricciones: valores desde `config/app_properties.json`; TDD; POO con dependencias inyectadas; el cerrojo del broker (ninguna escritura del SP sin autoridad del llamante, revalidación y aislamiento) no se relaja; la ruta CLI/lote no cambia.

## Goals / Non-Goals

**Goals:**

- Una única regla de autoridad por plano, compartida por disponibilidad, previsualización, pre-flight y broker.
- Reconocer la autoridad real de administradores y propietarios sin reimplementar la jerarquía de Unity Catalog.
- Selección guiada sin texto libre y con el principal realmente elegido.
- Descubrimiento completo de volúmenes, external locations y serverless compute.
- Evidencia en Free y, en una única pasada, en Azure (`azure_approval`).

**Non-Goals:**

- Cambiar la semántica de la ruta CLI/lote ni de los changes C3–C8 fuera de la composición de la App.
- Reducir los privilegios del service principal de la App (exige otro change, spec `app-broker-grants`).
- Revocación desde la interfaz, cardinalidad N a M y nuevos tipos de objeto.
- Reimplementar reglas de propiedad, herencia o roles de Unity Catalog.
- Autorizar en el plano de control y serverless a administradores de cuenta o de metastore por su rol (decisión del humano del 2026-11-27: diferido a una versión futura, D2b).

## Decisions

### D1 — Política de autoridad por plano, declarada en configuración e inyectada

Se introduce una política de autoridad (objeto de estrategia) que el pre-flight, el servicio de disponibilidad y el broker reciben por inyección. Tres implementaciones: coincidencia exacta (comportamiento actual), autoridad de administración (control) y decisión delegada (datos). La composición de la App lee de `config/app_properties.json` qué política aplica a cada plano; la composición CLI/lote sigue construyendo la de coincidencia exacta y no lee esas claves.

- *Por qué:* elimina la divergencia entre previsualización y broker y deja la ruta CLI intacta sin condicionales dispersos.
- *Alternativa: cambiar la regla globalmente.* Descartada: altera el comportamiento aprobado de C3–C8 y su suite sin que el hallazgo lo pida.
- *Alternativa: regla propia en la UI.* Descartada: es la «regla paralela» que C9 ya prohibió; la previsualización y la ejecución volverían a divergir.

### D2 — Plano de control: autoridad de administración con heredados y grupo de administradores

El llamante está autorizado sobre un objeto del plano de control si se cumple alguna condición:

1. la ACL le atribuye, a él o a uno de sus grupos, un nivel de administración (`CAN_MANAGE` o `IS_OWNER`), directo o heredado;
2. es miembro del grupo de administradores del workspace (`admins`).

Los niveles y el nombre del grupo son propiedades nuevas de `config/app_properties.json`. La pertenencia se toma de los grupos de la identidad OBO ya resuelta por acción. La condición 2 cubre objetos cuya ACL no enumere a `admins`; el resultado conserva la base de la autoridad (directa, heredada, pertenencia) para el mensaje y la bitácora.

- *Por qué `IS_OWNER`:* el propietario de un warehouse o de un serverless compute object administra sus permisos; se verifica en el spike 1.3 antes de implementarlo.
- *Alternativa: solo incluir heredados.* Descartada como única medida: depende de que cada recurso enumere a `admins` en su ACL.
- *Alternativa: tratar a `admins` como autorizado sin leer la ACL.* Descartada: perdería la autoridad de quienes administran el objeto sin ser administradores del workspace.

### D2b — Roles administrativos y su alcance por plano

Fuente: «Admin privileges in Unity Catalog» de Azure Databricks (revisión de octubre de 2026), que describe los tres roles. La página no menciona cómputo, SQL warehouses, serverless, Databricks Apps ni tokens para ningún rol; para el administrador del workspace solo dice que puede ver y gestionar los objetos del workspace.

| Rol | Plano de datos (catálogos, esquemas, tablas, vistas, volúmenes, modelos, external locations, conexiones) | Plano de control (cómputo clásico, Databricks Apps, uso de tokens) | Plano serverless («Default Interactive Compute», «Default Automated Compute», SQL warehouses) |
|---|---|---|---|
| Administrador del metastore | Sí: gestiona privilegios y propiedad de cualquier objeto del metastore. Lo resuelve Unity Catalog (D5). | Solo si además es miembro de `admins` o tiene nivel de administración sobre el objeto. | Igual que el plano de control. |
| Administrador de la cuenta | Lo que decida Unity Catalog (D5). La documentación solo le atribuye privilegios sobre el metastore y la asignación de roles; al crear un metastore es su administrador inicial. | Solo si además es miembro de `admins` o tiene nivel de administración sobre el objeto. Según la documentación puede conceder el rol de administrador del workspace a cualquier usuario; que pueda concedérselo a sí mismo es una inferencia, no figura textualmente. | Igual que el plano de control. |
| Administrador del workspace (grupo `admins`) | Solo sobre lo que posee (por ejemplo el catálogo del workspace); no puede otorgar sobre objetos ajenos. Lo resuelve Unity Catalog (D5). | Sí, por pertenencia a `admins` (D2). | Sí, por pertenencia a `admins` (D2). |

Consecuencias:

- **Plano de datos.** No se detecta ningún rol: la decisión delegada de D5 ya da el resultado correcto para los tres, incluido el rechazo a un administrador del workspace sobre objetos ajenos.
- **Plano de control y serverless.** La única pertenencia que autoriza por sí sola es `admins`. Ser administrador de la cuenta o del metastore no autoriza: la escritura la ejecuta el service principal de la App con el rol Workspace admin, y autorizar por un rol que la plataforma no reconoce sobre esos objetos convertiría la App en una vía de elevación, que `app-broker-grants` prohíbe.
- **«Plano serverless»** es una agrupación de presentación. En el dominio esos objetos siguen en el plano de control (Permissions API) y comparten la regla de D2; no se añade un tercer plano al modelo.
- El spike 1.3 registra, cuando haya un principal disponible, si la plataforma acepta que un administrador de cuenta o de metastore que no pertenece a `admins` modifique la ACL de un warehouse. Esa evidencia es solo informativa para este change: no cambia la regla.

**Decisión del humano (2026-11-27).** Este change se queda con la regla anterior: en control y serverless autoriza `admins` o el nivel de administración sobre el objeto, y los administradores de cuenta y de metastore no se diferencian por su rol.

**Evolución futura (fuera de alcance).** Una versión posterior podrá diferenciar esos roles en control y serverless. Requiere un change de OpenSpec propio con:

1. respaldo documental o la evidencia del spike 1.3 de que la plataforma reconoce esa autoridad sobre los objetos del workspace;
2. un mecanismo para detectar los roles: el de administrador del metastore puede derivarse del propietario del metastore; el de administrador de la cuenta exige APIs de cuenta que la App hoy no tiene;
3. la revisión del riesgo de elevación del modo broker y de `app-broker-grants`;
4. nuevos delta-specs de `caller-privilege-resolution` y `app-broker-grants`.

El diseño lo deja preparado: la política de autoridad es una estrategia inyectada y configurada (D1), de modo que añadir una base de autoridad nueva no obliga a tocar el pre-flight, el broker ni la interfaz.

- *Alternativa: autorizar en control y serverless a administradores de cuenta y de metastore por su rol.* Diferida a una versión futura por decisión del humano: no figura en la documentación citada, detectar el rol de cuenta exige APIs de cuenta que la App no tiene y el riesgo es de elevación de privilegios.

### D3 — Dos lecturas de ACL: para escribir y para evaluar autoridad

`LeerAcl` no cambia (solo entradas directas; alimenta la composición del PUT y la verificación posterior). Se añade una lectura para autoridad que devuelve todas las entradas con su marca de herencia y el objeto del que heredan. El canal de control expone los otorgamientos para autoridad y la política de D2 los consume a través del resolutor, que ya modela el origen (`heredado_de`).

- *Por qué:* escribir lo heredado en el PUT lo convertiría en otorgamiento directo; mezclar ambas lecturas es el origen del defecto.
- *Alternativa: un parámetro booleano en `LeerAcl`.* Descartada: un valor por defecto equivocado en un llamador reintroduce el defecto o corrompe la escritura.

### D4 — El broker aplica la misma política y revalida

`AutorizadorBroker` delega en la política de D2, con lectura nueva en cada escritura (sin caché) y sin estado entre llamantes. La composición de la App envuelve el canal de ejecución del plano de control con el autorizador, de modo que cada escritura, tanto con el service principal como con OBO en Apps, pasa por él además del pre-flight (aprobado por el humano el 2026-11-27). El detalle del evento de bitácora añade la base de la autoridad. La lectura de ACL y de pertenencia sigue haciéndose con el canal del SP; la identidad evaluada es siempre la del llamante.

### D5 — Plano de datos: decisión delegada en Unity Catalog

Con la política delegada, el eje de privilegios del pre-flight no bloquea ítems del plano de datos; el eje de la matriz se conserva. La ejecución usa el GRANT con el token OBO, como hoy, y el rechazo de Unity Catalog llega como `ErrorPrivilegiosInsuficientes` y se reporta por ítem con el motivo de UC. La previsualización calcula con `SHOW GRANT` una indicación orientativa (confirmada / no determinada) que nunca bloquea; un fallo de esa consulta se registra y deja la indicación en «no determinada».

- *Por qué:* UC es la única fuente que conoce propiedad, administrador del metastore y herencia; al ejecutar con la credencial del llamante no hay elevación posible.
- *Alternativa: ampliar la regla propia (propietario vía `DESCRIBE`, roles vía API de cuenta).* Descartada: reimplementa UC, exige scopes que la App no tiene y seguiría sin cubrir todos los casos.
- *Alternativa: probar el GRANT en seco.* No existe modo de simulación en UC.

### D6 — Mensajes que nombran la autoridad evaluada

El mensaje estructurado conserva sus cuatro campos. `privilegio_faltante` lo aporta la política: en control, el nivel de administración junto con la mención de heredados y del grupo de administradores; en datos no hay bloqueo previo y el rechazo muestra el motivo de UC. La pantalla deja de mostrar nombres de excepción: el controlador traduce los errores de validación y de ejecución a textos en español con objeto, operación y causa. El caso sin explicar de `CAN_USE` sobre un SQL warehouse (observación 7) se reproduce en el spike 1.5 y su causa se cubre con una prueba de regresión.

### D7 — Selección en cascada y principal elegido

El controlador expone los catálogos y los esquemas de un catálogo como opciones; `app.py` usa `st.selectbox` para los contenedores y `st.multiselect` para los objetos finales. Cambiar un contenedor limpia el estado dependiente e invalida la huella de la previsualización. Los principals se listan filtrados por tipo y se eligen con `st.multiselect`; la solicitud se construye con los objetos `Principal` elegidos. La regla existente de cardinalidad sigue rechazando N a M. Las listas vacías muestran un aviso en lugar de una opción ficticia.

- *Por qué multiselección de principals:* el spec de C9 exige N a 1 y la tarea heredada H.1 lo prueba; con selección única no es alcanzable.
- *Alternativa: selección única de principal.* Descartada por incumplir esa cardinalidad.

### D8 — Descubrimiento de volúmenes y external locations

El spike 1.1 intenta añadir a la App el scope de Unity Catalog que cubre volúmenes y external locations (acción humana: `databricks apps update` y reconsentimiento). Si la plataforma lo acepta, el descubrimiento por SDK no cambia. Si lo rechaza, el descubrimiento de esos dos tipos pasa a SQL con OBO (`SHOW VOLUMES IN <catálogo>.<esquema>`, `SHOW EXTERNAL LOCATIONS`) sobre `SesionSqlRemota`, que ya usa el scope `sql`. En ambos casos la credencial es la del llamante.

- *Alternativa: listar con el SP.* Descartada: mostraría objetos que el llamante no puede ver.
- *Avance del spike 1.1 (2026-11-27):* la plataforma rechazó `unity-catalog` («The specified scope unity-catalog is not a valid scope») y la lista de scopes admitidos para Apps de la documentación no incluye ninguno para volúmenes ni external locations. **Decisión (aprobada por el humano):** descubrimiento por SQL con OBO.

### D9 — Serverless compute automatizado

El spike 1.2 determina si existe un listado que devuelva «Default Automated Compute». Si lo hay, `ListarServerless` lo incorpora. Si no, los identificadores adicionales se declaran en una propiedad de `config/app_properties.json` y se agregan al listado, validando su existencia con una lectura de ACL antes de ofrecerlos.

*Resultado del spike 1.2:* hay listado. «Default Automated Compute» es una política de cómputo (`list_compute_policies`) cuyo `compute_policy_id` usa el mismo recurso de ACL `serverless-compute`. No se necesita la alternativa por configuración.

### D10 — Pruebas y entornos

- Unitarias y funcionales con dobles por cada decisión; UI con `streamlit.testing` (`AppTest`), una prueba por observación de H5.
- Aceptación 1:1 con cada `Scenario` de los tres deltas.
- Integrales Free en módulos `tests/integrales/test_ui_*_andresfree.py` (marker `free`).
- Integrales Azure en módulos `tests/integrales/test_ui_*_andresazuredev.py` con `pytestmark = pytest.mark.azure_approval`, escritas junto a las de Free y ejecutadas solo en las tareas heredadas H.3–H.5.
- Las pruebas de C9 que fijaban la semántica defectuosa se corrigen en el mismo grupo que cambia el comportamiento.
- JUnit en `results/ui-uso-real/`.

### D11 — Revisión humana del camino de autorización

Antes de las tareas de Azure, el humano revisa las políticas de D2 y D5, la lectura de ACL de D3 y el broker de D4, y repite la prueba de uso real en Free. Sin esa revisión no se despliega en Azure.

### D12 — El estado de confirmación persiste en la sesión de Streamlit

El estado de la previsualización vigente (huella, identificador del llamante, clasificación y marca de consumo) se guarda en `st.session_state` y se inyecta en el controlador que se recompone en cada rerun. No contiene tokens, clientes ni sesiones; la composición OBO sigue siendo por acción (D3/D11 de C9). La confirmación sigue siendo de un solo uso, cualquier cambio de selección o de llamante la invalida y la ejecución revalida la autoridad.

- *Por qué:* es el mínimo que sobrevive entre la previsualización y la confirmación sin retener credenciales.
- *Alternativa: cachear la vertical completa en la sesión.* Descartada: retendría clientes con el token del llamante.

### D13 — Los privilegios del tipo elegido no esperan a los listados

Streamlit mantiene en pantalla, atenuados pero utilizables, los elementos que la reejecución aún no ha vuelto a pintar. La pantalla reserva una zona para los objetos y otra para los privilegios, pinta los privilegios antes de listar y muestra un indicador de carga en la zona de objetos. El orden visual no cambia.

- *Por qué:* reproducido en un navegador el 2026-11-29: al pasar de catálogo a volumen se ofrecían los privilegios de catálogo mientras se listaban los catálogos.
- *Alternativa: subir los privilegios por encima de los objetos.* Descartada: cambia el orden del formulario.
- *Alternativa: cachear los listados.* Descartada aquí: reduce la espera, pero no elimina la ventana y requiere decidir cuándo caducan.

### D14 — La matriz ofrece privilegios disponibles de forma general

`INSERT`, `UPDATE` y `DELETE` son privilegios de Unity Catalog en Beta (exigen Databricks Runtime 18.1 o superior y no funcionan en cómputo de acceso dedicado) y salen de la matriz hasta que sean GA; `MODIFY` cubre las tres operaciones. Es el criterio que la matriz ya aplica a `CAN_VIEW`. `EXTERNAL USE SCHEMA` se añade a catálogo porque la referencia oficial lo declara otorgable ahí.

- *Alternativa: ofrecerlos marcados como Beta.* Descartada por el humano el 2026-11-29.
- *Consecuencia:* la ruta CLI/lote también los rechaza, porque comparte la matriz.
- *Fuentes (consultadas el 2026-11-29):* <https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference> y <https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/fine-grained-dml-privileges>.

### D15 — La bitácora declara la identidad que realmente escribe

La marca «identidad de la App» se añadía a todo evento del modo broker. En la App solo escribe el service principal en el plano de control distinto de Databricks Apps; Unity Catalog y Databricks Apps se escriben con la credencial del llamante. El pipeline decide por ítem: «identidad de la App» o «credencial del llamante», según el mismo enrutamiento del transporte de permisos que inyecta la composición. Un evento que resume varios ítems declara las identidades distintas. No declaran identidad ni base de autoridad los ítems bloqueados en pre-flight ni los que terminan en `privilegios_insuficientes` (por la revalidación del broker o el rechazo de la plataforma no se aplica ningún cambio). La ruta CLI/lote no cambia.

- *Alternativa: quitar la marca.* Descartada: la auditoría perdería la distinción exigida para el modo broker.
- *Alternativa: que cada canal informe la identidad en su resultado.* Descartada: cambia el contrato de canales y el modelo de dominio por un dato que la composición ya conoce.
- *Límite:* en un ítem `fallido` se declara la identidad con la que se intentó, aunque la escritura no llegara a enviarse.
- *Eventos anteriores:* no se reescriben; los registrados antes del redespliegue conservan la marca antigua.

### D16 — Aviso cuando un objeto previsualizado deja de estar disponible

Cada reejecución vuelve a descubrir las opciones; si un objeto elegido ya no figura, Streamlit lo retira de la selección y la previsualización queda invalidada. El controlador compara los objetos previsualizados con cada listado (también los de catálogos y esquemas, por si desaparece el contenedor) y la pantalla avisa nombrándolos. No cambia qué se ejecuta: nada.

- *Alternativa: conservar el objeto en la selección y dejar que la ejecución falle.* Descartada: ofrecería como opción algo que no existe.
- *Límite:* cubre objetos y sus contenedores, no principals eliminados. Un fallo de listado se informa como tal, no como desaparición.

### D17 — Catálogo propio por entorno según el host del workspace

El workspace de Azure usa `control_dev` y Free `control`. La configuración asocia sufijos de host con catálogos (`catalogo_por_sufijo_host`) y `ConfiguracionApp` resuelve el catálogo una vez, con el host que la plataforma inyecta en la variable que ya declara `variable_entorno_host_workspace`. El mismo código y el mismo archivo se despliegan en ambos entornos.

- *Alternativa: editar el valor antes de cada despliegue.* Descartada: un olvido escribiría la auditoría en otro catálogo o la perdería.
- *Alternativa: variable de entorno en `app.yaml`.* Descartada: el manifiesto también es único para ambos entornos.
- *Alternativa: asociar por host completo.* Descartada: versionaría el identificador del workspace.
- *Límite:* todo workspace de Azure usaría `control_dev`; un segundo workspace de Azure con otro catálogo requeriría declarar un sufijo más específico.
- *CLI local:* sin la variable del host se usa `control`.

## Risks / Trade-offs

- [La política de control autoriza de más por tratar `IS_OWNER` como administración] → verificación en el spike 1.3; si no se confirma, el nivel se retira de la configuración sin tocar código.
- [Un administrador de cuenta o de metastore espera operar el plano de control sin ser administrador del workspace] → mensaje que nombra la autoridad evaluada (D6) y remedio documentado en el README: asignarse el rol de administrador del workspace (D2b).
- [La pertenencia a `admins` está desactualizada en la identidad] → la identidad se resuelve por acción y el broker revalida en cada escritura.
- [El usuario ve como ejecutable un ítem de datos que UC rechazará] → indicación orientativa visible y rechazo reportado por ítem con el motivo de UC; no hay cambio aplicado.
- [Leer heredados contamina la escritura por PUT] → lecturas separadas (D3) y prueba que fija que el PUT no contiene entradas heredadas.
- [El scope de Unity Catalog no es otorgable] → alternativa SQL con OBO ya decidida (D8).
- [No existe listado para el serverless automatizado] → identificador configurable validado (D9).
- [El secreto del SP Azure vence antes de llegar a H.3] → el humano aporta uno nuevo; ningún secreto se versiona.
- [Regresión en la ruta CLI/lote] → la composición CLI no lee las claves nuevas y la regresión C1–C9 se ejecuta en cada grupo.

## Migration Plan

1. Spikes en Free (grupo 1) y registro de sus resultados.
2. Implementación por grupos con TDD; la configuración nueva se añade con valores para la App y la composición CLI no cambia.
3. Si el spike 1.1 es favorable, el humano actualiza los scopes de la App y reconsiente; se actualizan `app.yaml` y el README.
4. Redespliegue en Free, gates `free` y revisión humana (D11).
5. Tareas heredadas H.1–H.5: Free y después Azure en una única pasada, con la App detenida fuera de las pruebas.
6. Rollback: revertir el commit y redesplegar la versión previa; las claves de política permiten volver a la coincidencia exacta sin tocar código. No hay migración de datos.
7. Archivado: primero C9 (`web-ui-minimalista`) y después este change.
