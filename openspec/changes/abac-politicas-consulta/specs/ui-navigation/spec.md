# Spec Delta

## ADDED Requirements

### Requirement: Función Políticas ABAC en la navegación

El menú principal y el menú de hamburguesa SHALL ofrecer la función **Políticas ABAC** junto a Otorgar accesos y Revocar accesos, con su nombre y una frase que explique para qué sirve. Elegirla SHALL llevar a la pantalla del módulo.

#### Scenario: Tres funciones en el menú principal

- **WHEN** un usuario autenticado abre la aplicación
- **THEN** el menú principal ofrece Otorgar accesos, Revocar accesos y Políticas ABAC, cada una con su explicación

#### Scenario: Acceso al módulo

- **WHEN** el usuario elige Políticas ABAC en el menú principal o en el menú de hamburguesa
- **THEN** la aplicación muestra la pantalla de Políticas ABAC

#### Scenario: Pantalla actual destacada

- **WHEN** el usuario abre el menú de hamburguesa desde la pantalla de Políticas ABAC
- **THEN** la entrada Políticas ABAC aparece destacada
