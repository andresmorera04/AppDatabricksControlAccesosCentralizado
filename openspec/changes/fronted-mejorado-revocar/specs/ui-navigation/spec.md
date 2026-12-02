# Spec Delta

## ADDED Requirements

### Requirement: Función Revocar accesos en la navegación

El menú principal y el menú de hamburguesa SHALL ofrecer la función **Revocar accesos** junto a **Otorgar accesos**, cada una con su nombre y una frase que explique para qué sirve. Elegir Revocar accesos SHALL llevar a la pantalla de revocación.

#### Scenario: Dos funciones en el menú principal

- **WHEN** un usuario autenticado abre la aplicación
- **THEN** el menú principal ofrece Otorgar accesos y Revocar accesos, cada una con su explicación

#### Scenario: Acceso a la pantalla de revocación

- **WHEN** el usuario elige Revocar accesos en el menú principal o en el menú de hamburguesa
- **THEN** la aplicación muestra la pantalla de revocación

#### Scenario: Pantalla actual destacada

- **WHEN** el usuario abre el menú de hamburguesa desde la pantalla de revocación
- **THEN** la entrada Revocar accesos aparece destacada
