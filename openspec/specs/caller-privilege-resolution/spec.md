# caller-privilege-resolution Specification

## Purpose

Resuelve los privilegios efectivos que el llamante tiene sobre cada objeto securable objetivo, leyendo los otorgamientos vigentes por el canal que corresponde al plano del objeto, y divide (split) una solicitud de grant en ítems ejecutables e ítems bloqueados con el mensaje explícito de privilegios insuficientes, sin abortar la operación completa.

## Requirements

### Requirement: Consulta de otorgamientos vigentes por el canal del plano del objeto

El sistema SHALL resolver los privilegios de un objeto objetivo consultando sus otorgamientos vigentes a través del contrato de canales existente, enrutando la consulta según el plano del objeto: canal SQL (`SHOW GRANT`) para el plano de datos y canal SDK/REST (lectura de ACL de la Permissions API) para el plano de control. El sistema SHALL NO implementar un mecanismo de consulta propio por plano ni duplicar el enrutamiento ya declarado por `channel-adapters` y `grant-pipeline`.

#### Scenario: Objeto del plano de datos

- **WHEN** se consultan los otorgamientos vigentes de un objeto del plano de datos
- **THEN** el sistema usa el canal del plano de datos y obtiene los otorgamientos que ese canal reporta para el objeto

#### Scenario: Objeto del plano de control

- **WHEN** se consultan los otorgamientos vigentes de un objeto del plano de control
- **THEN** el sistema usa el canal del plano de control y obtiene los permisos vigentes que ese canal reporta para el objeto

#### Scenario: Plano sin canal configurado

- **WHEN** el objeto objetivo pertenece a un plano sin canal configurado
- **THEN** el sistema reporta el fallo de forma controlada y no clasifica el ítem como ejecutable

### Requirement: Emparejamiento de otorgamientos contra las referencias del llamante

El sistema SHALL considerar privilegio efectivo del llamante todo otorgamiento vigente cuyo otorgatario coincida con alguna de las referencias de identidad de la identidad resuelta del llamante.

#### Scenario: Otorgamiento directo al usuario

- **WHEN** un otorgamiento vigente identifica al propio usuario llamante con el privilegio consultado
- **THEN** el sistema incluye ese privilegio entre los efectivos del llamante

#### Scenario: Otorgamiento a un grupo del llamante

- **WHEN** un otorgamiento vigente identifica a un grupo del que el llamante es miembro
- **THEN** el sistema incluye ese privilegio entre los efectivos del llamante

#### Scenario: Otorgamiento a un service principal distinto del llamante

- **WHEN** un otorgamiento vigente identifica a un service principal que no es el llamante y el llamante es un usuario
- **THEN** el sistema NO incluye ese privilegio entre los efectivos del llamante

#### Scenario: Otorgamiento al App Id del llamante service principal

- **WHEN** el llamante es un service principal y un otorgamiento vigente lo identifica por su App Id
- **THEN** el sistema incluye ese privilegio entre los efectivos del llamante

### Requirement: Compatibilidad de formatos de identificación entre planos

La coincidencia del emparejamiento SHALL resolverse entre los formatos de identificación que reporta cada plano (identificadores opacos en el plano de datos, nombres en el plano de control) y SHALL respetar la normalización de identificadores declarada por plano en el modelo de dominio.

#### Scenario: Otorgamiento identificado por referencias del llamante en ambos planos

- **WHEN** el llamante es un usuario miembro de grupos y un otorgamiento vigente lo referencia por nombre de grupo en el plano de control o por identificador en el plano de datos
- **THEN** el sistema empareja ambos casos mediante las referencias de identidad del llamante, sin exigir que los dos planos usen el mismo formato

### Requirement: Herencia de otorgamientos reportada por el sistema

El sistema SHALL considerar como efectivos los otorgamientos que el propio mecanismo de consulta reporte como heredados de un securable padre, sin reimplementar la jerarquía de heredamientos. La vista de privilegios efectivos SHALL permitir distinguir el origen de cada privilegio (directo o heredado) cuando el canal lo reporte. En el plano de control, la lectura que evalúa la autoridad SHALL incluir las entradas heredadas de la ACL.

#### Scenario: Privilegio heredado del padre

- **WHEN** la consulta del canal reporta un otorgamiento del llamante heredado de un securable padre
- **THEN** el sistema lo incluye entre los privilegios efectivos y deja constancia de su origen heredado

#### Scenario: Canal que no reporta el origen

- **WHEN** el canal consultado no informa si un otorgamiento es heredado
- **THEN** el sistema lo incluye entre los privilegios efectivos con el origen explícitamente no determinado, sin suponer que es directo

#### Scenario: Entrada heredada de la ACL del plano de control

- **WHEN** la ACL de un objeto del plano de control reporta un nivel heredado para un grupo del llamante
- **THEN** el sistema lo incluye entre los privilegios efectivos del llamante con origen heredado

#### Scenario: Entradas heredadas fuera de la escritura

- **WHEN** el sistema compone la ACL que va a escribir sobre un objeto del plano de control
- **THEN** las entradas heredadas no forman parte del conjunto escrito

### Requirement: Resolución previa a la ejecución

El sistema SHALL resolver los privilegios efectivos del llamante sobre todos los objetos objetivo de una solicitud antes de que el pipeline intente cualquier otorgamiento, de modo que la clasificación no dependa de ejecuciones parciales.

#### Scenario: Solicitud con varios ítems

- **WHEN** una solicitud produce varios ítems sobre uno o varios objetos
- **THEN** el sistema resuelve los privilegios efectivos de todos los objetos involucrados antes de clasificar o ejecutar cualquier ítem

### Requirement: Vista unificada de privilegios efectivos por objeto

El sistema SHALL devolver, para cada objeto objetivo, una vista unificada con el objeto, su plano, el canal por el que se consultó y el conjunto de privilegios efectivos del llamante sobre él, ocultando las diferencias de formato entre canales.

#### Scenario: Objeto con privilegios efectivos

- **WHEN** la consulta devuelve otorgamientos del llamante sobre el objeto
- **THEN** la vista unificada expone el objeto, su plano, el canal usado y la lista de privilegios efectivos

#### Scenario: Objeto sin privilegios efectivos

- **WHEN** la consulta no devuelve ningún otorgamiento del llamante sobre el objeto
- **THEN** la vista unificada expone una lista de privilegios efectivos explícitamente vacía, distinguible de un fallo de consulta

### Requirement: División de la solicitud según los privilegios del llamante

El sistema SHALL añadir a la fase de pre-flight un segundo eje de clasificación, además del eje de la matriz de compatibilidad: cada ítem para el que el llamante carezca de la autoridad para otorgar, según la política de autoridad vigente para su plano, SHALL quedar bloqueado con el estado `privilegios_insuficientes`. Los ítems bloqueados SHALL pasar directamente al reporte y el resto SHALL continuar su procesamiento; ningún bloqueo aborta la operación completa.

#### Scenario: Ítem con privilegio efectivo

- **WHEN** el privilegio de un ítem está declarado en la matriz y el llamante tiene la autoridad para otorgarlo según la política vigente para el plano del objeto
- **THEN** el sistema clasifica el ítem como ejecutable y lo entrega a la fase de ejecución

#### Scenario: Ítem sin privilegio efectivo

- **WHEN** el privilegio de un ítem es válido para el tipo de objeto, pero el llamante carece de la autoridad para otorgarlo según la política vigente y esa política no delega la decisión
- **THEN** el sistema clasifica el ítem como bloqueado con estado `privilegios_insuficientes`, con su mensaje estructurado, y no lo envía a ejecución

#### Scenario: Solicitud mixta

- **WHEN** una solicitud contiene ítems sobre objetos en los que el llamante sí y no tiene la autoridad requerida
- **THEN** el sistema entrega ítems ejecutables e ítems bloqueados por separado, y la ejecución de los ejecutables no se interrumpe por los bloqueos

#### Scenario: Llamante sin identidad resuelta

- **WHEN** la identidad del llamante no pudo resolverse
- **THEN** el sistema no clasifica ningún ítem como ejecutable por este eje y reporta el motivo de forma controlada

### Requirement: Mensaje estructurado de privilegios insuficientes

El sistema SHALL representar el bloqueo por falta de privilegios como un dato con los campos `objeto`, `plano`, `privilegio_requerido` y `privilegio_faltante`, consultables de forma independiente por el reporte y por la interfaz, y SHALL además renderizar un texto legible que identifique esos cuatro elementos. El campo `privilegio_faltante` SHALL nombrar la autoridad realmente evaluada por la política vigente y SHALL NO afirmar que falta una autoridad que no se comprobó.

#### Scenario: Campos consultables por nombre

- **WHEN** un ítem queda bloqueado por privilegios insuficientes
- **THEN** el dato del bloqueo expone el objeto, su plano, el privilegio requerido y el privilegio faltante como campos independientes

#### Scenario: Texto legible del bloqueo

- **WHEN** el reporte presenta un ítem bloqueado por privilegios insuficientes
- **THEN** el texto identifica el objeto, el plano, el privilegio requerido y el privilegio faltante

#### Scenario: Bloqueo por autoridad de administración en el plano de control

- **WHEN** un ítem del plano de control queda bloqueado bajo la política de autoridad de administración
- **THEN** el mensaje indica que el llamante no tiene nivel de administración sobre el objeto, ni directo ni heredado, y que no es miembro del grupo de administradores del workspace

#### Scenario: Rechazo de Unity Catalog en el plano de datos

- **WHEN** un ítem del plano de datos termina en `privilegios_insuficientes` por el rechazo de Unity Catalog
- **THEN** el mensaje presenta el motivo reportado por Unity Catalog y no afirma una comprobación propia del sistema

### Requirement: Errores del resolutor controlados y trazables

Cuando la consulta de otorgamientos vigentes falle por una causa distinta de la falta de privilegios del llamante (objeto inexistente, error de transporte, respuesta inválida del servicio), el sistema SHALL capturar el error, registrarlo en la bitácora de errores con su detalle estructurado y clasificar los afectados como `fallido` sin afectar a los demás, salvo con decisión delegada.

#### Scenario: Objeto inexistente

- **WHEN** la consulta del canal responde que el objeto objetivo no existe, en un plano sin decisión delegada
- **THEN** el sistema registra el error controlado y clasifica los ítems de ese objeto como `fallido`, nunca como `privilegios_insuficientes`

#### Scenario: Fallo de transporte o respuesta inválida

- **WHEN** el canal no puede consultar los otorgamientos por un fallo de transporte o una respuesta malformada, en un plano sin decisión delegada
- **THEN** el sistema registra el error controlado y clasifica los ítems afectados como `fallido`, continuando con los demás ítems

#### Scenario: Fallo de consulta con decisión delegada

- **WHEN** la consulta de otorgamientos de un objeto del plano de datos falla bajo la decisión delegada
- **THEN** el sistema registra el error controlado, mantiene el ítem ejecutable y su estado final es el que resulte de la ejecución, sin clasificarlo como `privilegios_insuficientes` por la consulta

### Requirement: La resolución de este change es de solo lectura

En el alcance de este change, la autenticación y la resolución de privilegios SHALL limitarse a consultar identidad y otorgamientos vigentes; SHALL NO otorgar, revocar ni modificar permisos, y SHALL NO requerir implementaciones reales de canales ni credenciales adicionales.

#### Scenario: Solicitud completa procesada con canales simulados

- **WHEN** una solicitud se procesa con la identidad y los canales simulados de las pruebas
- **THEN** ningún otorgamiento, revocación ni escritura de permisos llega a un workspace real

### Requirement: Política de autoridad declarada por la composición

El sistema SHALL decidir si el llamante puede otorgar un privilegio según una política de autoridad declarada por la composición que procesa la solicitud y leída de la configuración. La Databricks App SHALL usar la autoridad de administración en el plano de control y la decisión delegada en Unity Catalog en el plano de datos. La ruta CLI/lote SHALL conservar la coincidencia exacta del privilegio solicitado en ambos planos.

#### Scenario: Solicitud procesada por la Databricks App

- **WHEN** una solicitud se procesa desde la Databricks App
- **THEN** los ítems del plano de control se clasifican por la autoridad de administración del llamante y los del plano de datos por la decisión delegada en Unity Catalog

#### Scenario: Solicitud procesada por la ruta CLI o lote

- **WHEN** una solicitud se procesa por la ruta CLI/lote
- **THEN** la clasificación exige que el privilegio solicitado figure entre los efectivos del llamante, exactamente como antes de este change

#### Scenario: Política ausente o no reconocida en la configuración

- **WHEN** la configuración no declara la política de autoridad o declara un valor no reconocido
- **THEN** el sistema reporta el error de configuración de forma controlada y no clasifica ningún ítem como ejecutable

### Requirement: Autoridad de administración en el plano de control

Con la política de autoridad de administración, el llamante SHALL poder otorgar cualquier privilegio válido sobre un objeto del plano de control cuando posea sobre él un nivel de administración de permisos, directo o heredado, por sí mismo o por alguno de sus grupos, o cuando sea miembro del grupo de administradores del workspace. Los niveles de administración y el nombre de ese grupo SHALL leerse de la configuración.

#### Scenario: Nivel de administración heredado por el grupo de administradores

- **WHEN** la ACL del objeto reporta el nivel de administración como heredado para el grupo de administradores del workspace y el llamante es miembro de ese grupo
- **THEN** el sistema clasifica como ejecutables los ítems del llamante sobre ese objeto, aunque el privilegio solicitado no figure entre sus otorgamientos

#### Scenario: Nivel de administración directo

- **WHEN** la ACL del objeto otorga directamente al llamante o a uno de sus grupos un nivel de administración
- **THEN** el sistema clasifica como ejecutables los ítems del llamante sobre ese objeto

#### Scenario: Propietario del objeto

- **WHEN** la ACL del objeto identifica al llamante con el nivel de propietario
- **THEN** el sistema lo trata como nivel de administración y clasifica sus ítems como ejecutables

#### Scenario: Miembro del grupo de administradores sin entrada en la ACL

- **WHEN** el llamante es miembro del grupo de administradores del workspace y la ACL del objeto no contiene ninguna entrada que lo referencie
- **THEN** el sistema clasifica sus ítems como ejecutables y deja constancia de que la autoridad proviene de esa pertenencia

#### Scenario: Administrador de cuenta o de metastore que también administra el workspace

- **WHEN** el llamante es administrador de la cuenta o del metastore y además es miembro del grupo de administradores del workspace
- **THEN** el sistema clasifica como ejecutables sus ítems sobre cómputo clásico, cómputo serverless, SQL warehouses, Databricks Apps y uso de tokens, por su pertenencia a ese grupo

#### Scenario: Administrador de cuenta o de metastore que no administra el workspace

- **WHEN** el llamante es administrador de la cuenta o del metastore, no es miembro del grupo de administradores del workspace y no tiene nivel de administración sobre el objeto del plano de control
- **THEN** el sistema bloquea el ítem con estado `privilegios_insuficientes`, la operación no se ejecuta con la identidad de la App y el mensaje indica que la autoridad sobre ese objeto exige administrar el workspace o el propio objeto

#### Scenario: Llamante con el privilegio solicitado pero sin nivel de administración

- **WHEN** el llamante solo posee sobre el objeto el mismo privilegio que pretende otorgar, sin nivel de administración ni pertenencia al grupo de administradores
- **THEN** el sistema bloquea el ítem con estado `privilegios_insuficientes`

### Requirement: Decisión de autoridad delegada en Unity Catalog para el plano de datos

Con la política de decisión delegada, el sistema SHALL NO bloquear un ítem del plano de datos por la ausencia del privilegio solicitado entre los otorgamientos consultados. El ítem SHALL ejecutarse con la credencial del propio llamante y la aceptación o el rechazo de Unity Catalog SHALL determinar su resultado, de modo que la propiedad del objeto, el rol de administrador del metastore y la herencia cuenten sin reimplementarse.

#### Scenario: Propietario del objeto sin otorgamiento explícito

- **WHEN** el llamante es propietario de una tabla y la consulta de otorgamientos no lo muestra con el privilegio solicitado
- **THEN** el ítem no queda bloqueado en la clasificación previa y se ejecuta con la credencial del llamante

#### Scenario: Administrador del metastore

- **WHEN** el llamante es administrador del metastore y no figura en los otorgamientos del objeto
- **THEN** el ítem no queda bloqueado en la clasificación previa y se ejecuta con la credencial del llamante

#### Scenario: Administrador del metastore sobre cualquier objeto de Unity Catalog

- **WHEN** un administrador del metastore otorga un privilegio sobre un catálogo, esquema, tabla, vista, volumen, modelo, external location o conexión que no le pertenece
- **THEN** el ítem se ejecuta con su credencial y Unity Catalog lo acepta, sin que el sistema compruebe el rol por su cuenta

#### Scenario: Administrador de la cuenta sobre un objeto de Unity Catalog

- **WHEN** un administrador de la cuenta otorga un privilegio sobre un objeto de Unity Catalog
- **THEN** el ítem se ejecuta con su credencial y el resultado es el que decida Unity Catalog, sin que el sistema le atribuya autoridad por ese rol

#### Scenario: Administrador del workspace sobre un objeto de Unity Catalog ajeno

- **WHEN** un administrador del workspace que no es propietario ni administrador del metastore otorga un privilegio sobre un objeto de Unity Catalog que no le pertenece
- **THEN** el ítem se ejecuta con su credencial, Unity Catalog lo rechaza y el ítem termina con estado `privilegios_insuficientes`

#### Scenario: Unity Catalog rechaza el otorgamiento

- **WHEN** Unity Catalog rechaza el otorgamiento por falta de autoridad del llamante
- **THEN** el ítem termina con estado `privilegios_insuficientes`, con el motivo reportado por Unity Catalog, y los demás ítems continúan su procesamiento

#### Scenario: Ejecución nunca elevada en el plano de datos

- **WHEN** un ítem del plano de datos se ejecuta bajo la decisión delegada
- **THEN** la sentencia usa exclusivamente la credencial del llamante y nunca la identidad de la App

### Requirement: Indicación orientativa de la autoridad en el plano de datos

Con la política de decisión delegada, el sistema SHALL exponer para cada objeto del plano de datos una indicación orientativa de la autoridad del llamante, con los valores «confirmada por los otorgamientos consultados» o «no determinada; decide Unity Catalog». Esa indicación SHALL NO bloquear ni habilitar por sí misma ningún ítem.

#### Scenario: Otorgamientos que confirman la autoridad

- **WHEN** los otorgamientos consultados muestran al llamante con la autoridad para otorgar sobre el objeto
- **THEN** la indicación es «confirmada por los otorgamientos consultados»

#### Scenario: Otorgamientos que no muestran la autoridad

- **WHEN** los otorgamientos consultados no muestran al llamante con esa autoridad
- **THEN** la indicación es «no determinada; decide Unity Catalog» y el ítem sigue siendo ejecutable

#### Scenario: Consulta de otorgamientos fallida

- **WHEN** la consulta de otorgamientos del objeto falla o es denegada
- **THEN** la indicación es «no determinada; decide Unity Catalog», el fallo queda registrado y el ítem sigue siendo ejecutable
