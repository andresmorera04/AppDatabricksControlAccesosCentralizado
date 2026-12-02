## ADDED Requirements

### Requirement: Detalle por ítem en las solicitudes 1 a 1

Cada ítem de una solicitud 1 a 1 (un principal, uno o varios privilegios, un objeto) SHALL registrarse en la bitácora de eventos con el usuario que lo provoca, el principal, el privilegio, el objeto, su estado final y la identidad con la que se ejecutó, además del evento consolidado de la solicitud, con el mismo criterio que los lotes. El evento consolidado SHALL conservar el desglose por estado.

#### Scenario: Solicitud 1 a 1 con varios privilegios

- **WHEN** un usuario otorga tres privilegios a un principal sobre un objeto
- **THEN** la bitácora de eventos registra un evento por cada privilegio con el principal, el privilegio, el objeto, el estado final y la identidad de ejecución, y un evento consolidado con el desglose por estado

#### Scenario: Ítem bloqueado o fallido en una solicitud 1 a 1

- **WHEN** uno de los ítems de una solicitud 1 a 1 queda bloqueado en la previsualización o falla al ejecutarse
- **THEN** su evento por ítem registra ese estado final y su detalle, y los demás ítems registran el suyo

#### Scenario: Solicitud 1 a 1 sin identidad de usuario

- **WHEN** se procesa una solicitud 1 a 1 sin identidad on-behalf-of disponible
- **THEN** los eventos por ítem y el consolidado se registran igualmente, con el usuario explícitamente sin valor
