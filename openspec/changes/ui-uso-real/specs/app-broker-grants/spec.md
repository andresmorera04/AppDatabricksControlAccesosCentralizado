# Spec Delta

## ADDED Requirements

### Requirement: Trazabilidad de la base de autoridad en modo broker

Cada cambio ejecutado en modo broker SHALL dejar constancia, en el detalle del evento de bitácora, de la base de la autoridad que lo autorizó: nivel de administración directo, nivel de administración heredado o pertenencia al grupo de administradores del workspace.

#### Scenario: Autoridad heredada registrada

- **WHEN** una escritura en modo broker se autoriza por un nivel de administración heredado
- **THEN** el evento registra el usuario OBO del llamante y que la autoridad fue heredada, con el otorgatario que la aporta

#### Scenario: Autoridad por pertenencia al grupo de administradores

- **WHEN** una escritura en modo broker se autoriza solo por la pertenencia del llamante al grupo de administradores del workspace
- **THEN** el evento registra esa pertenencia como base de la autoridad

## MODIFIED Requirements

### Requirement: Autorización por llamante previa a toda ejecución elevada

En modo broker, toda operación ejecutada con la identidad de la App SHALL estar precedida, en la misma acción, de una validación de que el llamante posee la autoridad de administración sobre el objeto definida en `caller-privilege-resolution`; sin esa validación la operación SHALL NO ejecutarse, aunque el service principal sea capaz de realizarla. El broker y el pre-flight SHALL aplicar la misma regla.

#### Scenario: Escritura autorizada por el llamante

- **WHEN** el llamante tiene la autoridad de administración sobre el objeto y confirma la operación
- **THEN** la operación se ejecuta con la identidad de la App y su resultado se verifica

#### Scenario: Escritura sin autoridad del llamante

- **WHEN** el llamante carece de la autoridad de administración sobre el objeto
- **THEN** la operación queda bloqueada con su motivo, no se ejecuta con la identidad de la App y queda registrada como bloqueada en el reporte

#### Scenario: Revalidación al confirmar

- **WHEN** los privilegios del llamante cambian entre la previsualización y la confirmación
- **THEN** la ejecución repite la validación y bloquea los ítems que ya no estén autorizados

#### Scenario: Administrador del workspace con autoridad heredada

- **WHEN** el llamante es miembro del grupo de administradores del workspace y la ACL del objeto solo le atribuye el nivel de administración como heredado
- **THEN** la validación lo reconoce como autorizado y la operación se ejecuta con la identidad de la App

#### Scenario: Pérdida de la pertenencia al grupo de administradores

- **WHEN** el llamante deja de pertenecer al grupo de administradores entre la previsualización y la confirmación y no conserva otro nivel de administración sobre el objeto
- **THEN** la revalidación bloquea la operación y esta no se ejecuta con la identidad de la App

#### Scenario: Misma regla en previsualización y en ejecución

- **WHEN** un ítem del plano de control se previsualiza como ejecutable y la autoridad del llamante no ha cambiado
- **THEN** la validación previa del broker al ejecutar llega a la misma decisión que la previsualización
