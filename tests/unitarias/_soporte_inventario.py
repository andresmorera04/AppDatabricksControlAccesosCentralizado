"""Dobles compartidos por las pruebas del inventario (change `fronted-mejorado-revocar`).

`SesionInventarioFalsa` imita la sesión SQL OBO del llamante sobre las vistas
de `system.information_schema`: guarda filas en memoria por vista, evalúa los
filtros que el lector envía como parámetros con nombre y registra cada
sentencia con sus parámetros, para comprobar que ningún valor se concatena en
el SQL.
"""

import re

from control_accesos.inventario.lector_uc import FUENTES_VISTA_UC, PROPIETARIOS_UC

_PATRON_VISTA = re.compile(r"FROM\s+system\.information_schema\.(\w+)", re.IGNORECASE)
_PATRON_MIEMBRO = re.compile(r"is_account_group_member\(:(\w+)\)")


class SesionInventarioFalsa:
    """Sesión SQL falsa con vistas de privilegios, propietarios y pertenencia.

    Attributes:
        privilegios (dict[str, list[dict]]): vista -> filas con las columnas de
            la vista (`grantee`, `privilege_type`, `inherited_from`, claves y,
            en tablas, `table_type`).
        propietarios (dict[str, list[dict]]): vista de objetos -> filas con las
            claves y la columna de propietario.
        grupos_del_llamante (set[str]): grupos (también anidados) del llamante,
            para `is_account_group_member`.
        vistas_inexistentes (set[str]): vistas que responden «no existe».
        vistas_con_error (set[str]): vistas que fallan por otra causa.
        consultas (list[tuple[str, dict]]): sentencias y parámetros recibidos.
    """

    def __init__(self, privilegios=None, propietarios=None, grupos_del_llamante=(), vistas_inexistentes=(), vistas_con_error=(), fallar_pertenencia=False):
        self.privilegios = {vista: list(filas) for vista, filas in (privilegios or {}).items()}
        self.propietarios = {vista: list(filas) for vista, filas in (propietarios or {}).items()}
        self.grupos_del_llamante = {g.casefold() for g in grupos_del_llamante}
        self.vistas_inexistentes = set(vistas_inexistentes)
        self.vistas_con_error = set(vistas_con_error)
        self.fallar_pertenencia = fallar_pertenencia
        self.consultas = []

    def sql(self, sentencia):
        raise AssertionError(f"El inventario debe usar consultas parametrizadas: {sentencia}")

    def EjecutarParametrizado(self, sentencia, parametros):
        self.consultas.append((sentencia, dict(parametros)))
        miembros = _PATRON_MIEMBRO.findall(sentencia)
        if miembros:
            if self.fallar_pertenencia:
                raise RuntimeError("is_account_group_member no disponible")
            return [["true" if parametros[m].casefold() in self.grupos_del_llamante else "false" for m in miembros]]
        vista = _PATRON_VISTA.search(sentencia).group(1).lower()
        if vista in self.vistas_inexistentes:
            raise RuntimeError(f"[TABLE_OR_VIEW_NOT_FOUND] The table or view `system`.`information_schema`.`{vista}` cannot be found.")
        if vista in self.vistas_con_error:
            raise RuntimeError("TEMPORARILY_UNAVAILABLE: el warehouse no respondió")
        fuente = next((f for f in FUENTES_VISTA_UC if f.vista == vista), None)
        if fuente is not None:
            return self._Privilegios(fuente, sentencia, parametros)
        propietario = next((p for p in PROPIETARIOS_UC.values() if p.vista == vista), None)
        if propietario is not None:
            return self._Propietarios(propietario, parametros)
        raise AssertionError(f"Vista no simulada: {vista}")

    def _Privilegios(self, fuente, sentencia, parametros):
        filas = self.privilegios.get(fuente.vista, [])
        if "inherited_from = 'NONE'" in sentencia:
            filas = [f for f in filas if f["inherited_from"] == "NONE"]
        if "beneficiario" in parametros:
            filas = [f for f in filas if f["grantee"] == parametros["beneficiario"]]
        if "privilegio" in parametros:
            filas = [f for f in filas if f["privilege_type"] == parametros["privilegio"]]
        claves = _ClavesPedidas(parametros, len(fuente.columnas_clave))
        if claves is not None:
            filas = [f for f in filas if tuple(f[c] for c in fuente.columnas_clave) in claves]
        columnas = fuente.ColumnasSeleccionadas()
        return [[f.get(c) for c in columnas] for f in filas]

    def _Propietarios(self, propietario, parametros):
        filas = self.propietarios.get(propietario.vista, [])
        claves = _ClavesPedidas(parametros, len(propietario.columnas_clave))
        if claves is not None:
            filas = [f for f in filas if tuple(f[c] for c in propietario.columnas_clave) in claves]
        return [[*(f[c] for c in propietario.columnas_clave), f[propietario.columna_propietario]] for f in filas]


def _ClavesPedidas(parametros, cantidad):
    """Tuplas de clave pedidas con los parámetros `o<i>_<j>`; None si no hay."""
    por_objeto = {}
    for nombre, valor in parametros.items():
        coincidencia = re.fullmatch(r"o(\d+)_(\d+)", nombre)
        if coincidencia:
            por_objeto.setdefault(int(coincidencia.group(1)), {})[int(coincidencia.group(2))] = valor
    if not por_objeto:
        return None
    return {tuple(valores[j] for j in range(cantidad)) for valores in por_objeto.values()}


def FilaTabla(grantee, privilegio, tabla, heredado="NONE", tipo="MANAGED"):
    catalogo, esquema, nombre = tabla.split(".")
    return {
        "grantee": grantee,
        "privilege_type": privilegio,
        "inherited_from": heredado,
        "table_catalog": catalogo,
        "table_schema": esquema,
        "table_name": nombre,
        "table_type": tipo,
    }


def FilaCatalogo(grantee, privilegio, catalogo, heredado="NONE"):
    return {"grantee": grantee, "privilege_type": privilegio, "inherited_from": heredado, "catalog_name": catalogo}


def FilaEsquema(grantee, privilegio, esquema, heredado="NONE"):
    catalogo, nombre = esquema.split(".")
    return {
        "grantee": grantee,
        "privilege_type": privilegio,
        "inherited_from": heredado,
        "catalog_name": catalogo,
        "schema_name": nombre,
    }


class MedidorConcurrencia:
    """Cuenta las lecturas en curso a la vez y guarda el máximo observado.

    Attributes:
        segundos (float): latencia simulada de cada lectura.
        maximo (int): mayor número de lecturas simultáneas observado.
    """

    def __init__(self, segundos=0.05):
        import threading

        self.segundos = segundos
        self.maximo = 0
        self._en_curso = 0
        self._cerrojo = threading.Lock()

    def Medir(self, funcion, *argumentos):
        """Ejecuta la función contando la lectura como en curso durante la latencia."""
        import time

        with self._cerrojo:
            self._en_curso += 1
            self.maximo = max(self.maximo, self._en_curso)
        try:
            time.sleep(self.segundos)
            return funcion(*argumentos)
        finally:
            with self._cerrojo:
                self._en_curso -= 1


class SesionInventarioLenta(SesionInventarioFalsa):
    """Sesión falsa con latencia por sentencia y medición de la concurrencia."""

    def __init__(self, medidor, **opciones):
        super().__init__(**opciones)
        self.medidor = medidor

    def EjecutarParametrizado(self, sentencia, parametros):
        return self.medidor.Medir(super().EjecutarParametrizado, sentencia, parametros)


class CanalDatosLento:
    """Canal de datos con latencia por objeto (`ListarGrantsDirectos`) y medición."""

    def __init__(self, medidor, directos=None, fallar=()):
        self.medidor = medidor
        self.directos = directos or {}
        self.fallar = set(fallar)
        self.consultados = []

    def ListarGrantsDirectos(self, objeto):
        return self.medidor.Medir(self._Leer, objeto)

    def _Leer(self, objeto):
        self.consultados.append(objeto)
        if objeto in self.fallar:
            raise RuntimeError("PERMISSION_DENIED")
        return list(self.directos.get(objeto, ()))
