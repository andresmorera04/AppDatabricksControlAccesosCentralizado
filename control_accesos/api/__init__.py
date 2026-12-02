"""Capa API web de la aplicación (change `fronted-mejorado-base`).

Expone el controlador y los servicios existentes como operaciones JSON
servidas por FastAPI, junto con el frontend compilado (design.md D1 y D3).

Reglas transversales del paquete:

- cada petición se resuelve con el contexto on-behalf-of de esa misma
  petición; no se conservan tokens entre peticiones (spec `app-web-api`);
- nada hardcodeado: rutas, prefijos y límites salen de
  `config/app_properties.json` vía `ConfiguracionApp`;
- ningún token, encabezado de autorización, secreto ni traza interna se
  devuelve ni se registra.
"""

from control_accesos.api.aplicacion import CrearAplicacion

__all__ = ["CrearAplicacion"]
