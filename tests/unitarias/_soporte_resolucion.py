"""Dobles compartidos por las pruebas de resolución de nombres (change `fronted-mejorado-seleccion`).

Simulan, sin conexión externa, lo que la resolución consulta con la
credencial OBO del llamante:

- `ClienteUcFalso`: servicios `catalogs`, `registered_models` y `connections`
  del `WorkspaceClient`, con el `list()` que usa el SDK;
- `SesionSqlFalsa`: la sesión SQL del llamante con `EjecutarParametrizado`,
  que evalúa las consultas a `information_schema` sobre datos en memoria y
  registra cada sentencia y sus parámetros para comprobar que los nombres
  pegados nunca se concatenan en el SQL.
"""

import re
from types import SimpleNamespace

from control_accesos.seleccion.reglas import ReglasSeleccion

SELECCION_PRUEBA = {
    "separadores_de_elementos": [",", ";", "|", "\n", "\t"],
    "separadores_de_partes": [".", "/"],
    "maximo_nombres_por_pegado": 20,
    "tamano_lote_resolucion": 3,
}


class ConfiguracionFalsa:
    """Doble de `ConfiguracionApp` con las reglas de selección de prueba."""

    def __init__(self, **cambios):
        self._seleccion = {**SELECCION_PRUEBA, **cambios}

    def ObtenerAtributo(self, nombre):
        assert nombre == "seleccion_por_nombres"
        return self._seleccion


def Reglas(**cambios):
    """Reglas de selección de prueba (lote de 3 para ejercitar los lotes)."""
    return ReglasSeleccion.DesdeConfiguracion(ConfiguracionFalsa(**cambios))


class _ServicioLista:
    """Servicio del SDK con `list(**filtros)` sobre registros en memoria."""

    def __init__(self, registros, filtro=None, error=None):
        self._registros = registros
        self._filtro = filtro
        self._error = error
        self.llamadas = []

    def list(self, **filtros):
        self.llamadas.append(filtros)
        if self._error is not None:
            raise self._error
        if self._filtro is None:
            return iter(self._registros)
        return iter([registro for registro in self._registros if self._filtro(registro, filtros)])


class ClienteUcFalso:
    """Doble del `WorkspaceClient` OBO con los servicios de Unity Catalog usados."""

    def __init__(self, catalogos=(), modelos=(), conexiones=(), error_catalogos=None, error_modelos=None):
        self.catalogs = _ServicioLista(
            [SimpleNamespace(name=nombre) for nombre in catalogos], error=error_catalogos
        )
        self.registered_models = _ServicioLista(
            [
                SimpleNamespace(catalog_name=catalogo, schema_name=esquema, name=nombre)
                for catalogo, esquema, nombre in modelos
            ],
            filtro=lambda registro, filtros: (
                registro.catalog_name == filtros.get("catalog_name")
                and registro.schema_name == filtros.get("schema_name")
            ),
            error=error_modelos,
        )
        self.connections = _ServicioLista([SimpleNamespace(name=nombre) for nombre in conexiones])
        # Servicios que el descubridor UC exige aunque la resolución no los use.
        self.schemas = _ServicioLista([])
        self.tables = _ServicioLista([])


# Extrae el catálogo de `FROM `catalogo`.information_schema.<vista>`.
_PATRON_FROM = re.compile(r"FROM\s+`((?:[^`]|``)+)`\.information_schema\.(\w+)", re.IGNORECASE)


class SesionSqlFalsa:
    """Doble de la sesión SQL OBO con `EjecutarParametrizado` y `sql`.

    Attributes:
        tablas (dict): (catalogo, esquema, tabla) -> table_type.
        esquemas (set): (catalogo, esquema).
        volumenes (set): (catalogo, esquema, volumen).
        external_locations (list[str]): nombres para `SHOW EXTERNAL LOCATIONS`.
        consultas (list[tuple[str, dict]]): sentencias y parámetros recibidos.
        catalogos_con_error (set[str]): catálogos cuya consulta falla.
    """

    def __init__(self, tablas=None, esquemas=(), volumenes=(), external_locations=(), catalogos_con_error=()):
        self.tablas = dict(tablas or {})
        self.esquemas = set(esquemas)
        self.volumenes = set(volumenes)
        self.external_locations = list(external_locations)
        self.catalogos_con_error = set(catalogos_con_error)
        self.consultas = []

    def sql(self, sentencia):
        self.consultas.append((sentencia, {}))
        if sentencia.strip().upper().startswith("SHOW EXTERNAL LOCATIONS"):
            return [[nombre, "abfss://x"] for nombre in self.external_locations]
        raise AssertionError(f"Sentencia no simulada: {sentencia}")

    def EjecutarParametrizado(self, sentencia, parametros):
        self.consultas.append((sentencia, dict(parametros)))
        coincidencia = _PATRON_FROM.search(sentencia)
        if coincidencia is None:
            raise AssertionError(f"Consulta no simulada: {sentencia}")
        catalogo = coincidencia.group(1).replace("``", "`")
        vista = coincidencia.group(2).lower()
        if catalogo in self.catalogos_con_error:
            raise RuntimeError("TEMPORARILY_UNAVAILABLE: el warehouse no respondió")
        valores = parametros.values()
        if vista == "tables":
            pares = _Pares(parametros)
            return [
                [esquema, tabla, tipo]
                for (cat, esquema, tabla), tipo in self.tablas.items()
                if cat == catalogo and (esquema.lower(), tabla.lower()) in pares
            ]
        if vista == "schemata":
            return [[esquema] for cat, esquema in self.esquemas if cat == catalogo and esquema.lower() in valores]
        if vista == "volumes":
            pares = _Pares(parametros)
            return [
                [esquema, volumen]
                for cat, esquema, volumen in self.volumenes
                if cat == catalogo and (esquema.lower(), volumen.lower()) in pares
            ]
        raise AssertionError(f"Vista no simulada: {vista}")


def _Pares(parametros):
    """Reconstruye los pares (esquema, nombre) de los parámetros `esquema_i` / `nombre_i`."""
    return {
        (parametros[f"esquema_{indice}"], parametros[f"nombre_{indice}"])
        for indice in range(len(parametros) // 2)
    }


class RegistradorErroresFalso:
    """Doble de la bitácora de errores."""

    def __init__(self):
        self.errores = []

    def Registrar(self, excepcion, modulo, usuario=None, contexto=""):
        self.errores.append({"excepcion": excepcion, "modulo": modulo, "usuario": usuario, "contexto": contexto})


# --------------------------------------------------------------------------- #
# SCIM (principals) con la identidad de la App.
# --------------------------------------------------------------------------- #

# Cláusula SCIM `atributo eq "valor"` con escapes de comillas y barras.
_PATRON_CLAUSULA_SCIM = re.compile(r'(\w+)\s+eq\s+"((?:[^"\\]|\\.)*)"')


def _ClausulasScim(filtro):
    """Devuelve [(atributo, valor)] de un filtro SCIM de igualdades unidas por `or`."""
    return [
        (atributo, re.sub(r"\\(.)", r"\1", valor))
        for atributo, valor in _PATRON_CLAUSULA_SCIM.findall(filtro or "")
    ]


# Atributo SCIM -> atributo del registro del SDK.
_ATRIBUTO_SDK = {"userName": "user_name", "displayName": "display_name", "applicationId": "application_id"}


class _ServicioScim:
    """Servicio SCIM con `list(filter=..., attributes=...)` sobre registros en memoria."""

    def __init__(self, registros, error=None):
        self._registros = registros
        self._error = error
        self.filtros = []

    def list(self, filter=None, attributes=None, **extra):
        self.filtros.append(filter)
        if self._error is not None:
            raise self._error
        if filter is None:
            return iter(self._registros)
        clausulas = _ClausulasScim(filter)
        return iter(
            [
                registro
                for registro in self._registros
                if any(
                    str(getattr(registro, _ATRIBUTO_SDK[atributo], "") or "").casefold() == valor.casefold()
                    for atributo, valor in clausulas
                )
            ]
        )


class ClienteScimFalso:
    """Doble del `WorkspaceClient` del SP con `users`, `groups` y `service_principals`."""

    def __init__(self, usuarios=(), grupos=(), service_principals=(), error_grupos=None):
        self.users = _ServicioScim(
            [SimpleNamespace(user_name=correo, display_name=nombre) for correo, nombre in usuarios]
        )
        self.groups = _ServicioScim([SimpleNamespace(display_name=nombre) for nombre in grupos], error=error_grupos)
        self.service_principals = _ServicioScim(
            [SimpleNamespace(application_id=app_id, display_name=nombre) for app_id, nombre in service_principals]
        )

    def TotalDeLlamadas(self):
        return len(self.users.filtros) + len(self.groups.filtros) + len(self.service_principals.filtros)
