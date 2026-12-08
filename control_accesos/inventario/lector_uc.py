"""Lector de privilegios directos de Unity Catalog (change `fronted-mejorado-revocar`, design.md D4).

Lee con la credencial OBO del llamante:

- **Privilegios directos** de las vistas de `system.information_schema`
  (catálogos, esquemas, tablas y vistas, volúmenes, external locations y
  connections), filtrados por `inherited_from = 'NONE'` y, si se indica, por
  beneficiario. Una consulta por vista; los valores viajan siempre como
  parámetros con nombre.
- **Respaldo objeto por objeto** (`SHOW GRANTS` del canal de datos) para los
  tipos sin vista (modelos de ML) o cuando la vista no está disponible, con
  un máximo de objetos y aviso de resultado posiblemente incompleto.
- **Propietarios** del objeto y de sus contenedores, y **titulares de
  `MANAGE`**, que el filtro de alcance necesita.
- **Pertenencia del llamante a grupos** con `is_account_group_member`, que
  resuelve la anidación en la plataforma.

Las lecturas independientes (una por vista, por fuente de propietarios o de
`MANAGE`, o por objeto) se hacen en paralelo con el `LimitadorLecturas`:
cada sentencia ocupa un lugar del cupo configurado y los resultados se
combinan en el mismo orden que en serie, de modo que el resultado, los
fallos por fuente y los avisos no dependen de la concurrencia.

El lector no decide qué se muestra: lo hace el filtro de alcance.
"""

import sys
from dataclasses import dataclass, field

from control_accesos.canales.reales.canal_sql_datos import InferirTipoPrincipal
from control_accesos.canales.reales.descubrimiento_uc import TABLE_TYPE_A_TIPO_OBJETO
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import ItemGrant, NormalizarPrivilegio, ObjetoSecurable, Principal
from control_accesos.inventario.concurrencia import LimitadorLecturas

# Módulo declarado en la bitácora de errores.
MODULO_BITACORA_ERRORES = "inventario.lector_uc"

# Catálogo y esquema de las vistas de la plataforma.
ESQUEMA_SISTEMA = "system.information_schema"

# Privilegio que concede la gestión de un objeto de Unity Catalog.
PRIVILEGIO_MANAGE = "MANAGE"

# Marcas de una vista que no existe (tipo no cubierto, no un fallo).
MARCAS_VISTA_INEXISTENTE = ("TABLE_OR_VIEW_NOT_FOUND", "CANNOT BE FOUND", "DOES NOT EXIST")

TIPOS_TABULARES = (
    TipoObjeto.TABLA_DELTA,
    TipoObjeto.STREAMING_TABLE,
    TipoObjeto.VISTA_MATERIALIZADA,
    TipoObjeto.VISTA_SQL,
)

# Fuente de la consulta objeto por objeto en avisos y fallos.
FUENTE_CONSULTA_POR_OBJETO = "consulta objeto por objeto"


@dataclass(frozen=True)
class FuenteVistaUc:
    """Vista de privilegios de un grupo de tipos de Unity Catalog.

    Attributes:
        vista (str): nombre de la vista en `system.information_schema`.
        columnas_clave (tuple[str, ...]): columnas que forman el nombre
            completo del objeto, en orden.
        tipos (tuple[TipoObjeto, ...]): tipos del dominio que cubre.
        con_tipo_tabla (bool): si debe cruzarse con `tables` para obtener el
            tipo real (tablas y vistas).
    """

    vista: str
    columnas_clave: tuple
    tipos: tuple
    con_tipo_tabla: bool = False

    def ColumnasSeleccionadas(self):
        """Columnas del resultado, en orden."""
        return ("grantee", "privilege_type", *self.columnas_clave) + (("table_type",) if self.con_tipo_tabla else ())


FUENTES_VISTA_UC = (
    FuenteVistaUc("catalog_privileges", ("catalog_name",), (TipoObjeto.CATALOGO,)),
    FuenteVistaUc("schema_privileges", ("catalog_name", "schema_name"), (TipoObjeto.ESQUEMA,)),
    FuenteVistaUc("table_privileges", ("table_catalog", "table_schema", "table_name"), TIPOS_TABULARES, True),
    FuenteVistaUc("volume_privileges", ("volume_catalog", "volume_schema", "volume_name"), (TipoObjeto.VOLUMEN,)),
    FuenteVistaUc("external_location_privileges", ("external_location_name",), (TipoObjeto.EXTERNAL_LOCATION,)),
    FuenteVistaUc("connection_privileges", ("connection_name",), (TipoObjeto.CONNECTION,)),
)

# Tipos de Unity Catalog sin vista de privilegios (spike 1.1): se consultan
# objeto por objeto.
TIPOS_SIN_VISTA_UC = (TipoObjeto.MODELO_ML,)


@dataclass(frozen=True)
class FuentePropietarioUc:
    """Vista con la columna de propietario de un tipo de objeto."""

    vista: str
    columnas_clave: tuple
    columna_propietario: str


_PROPIETARIO_TABLAS = FuentePropietarioUc("tables", ("table_catalog", "table_schema", "table_name"), "table_owner")
PROPIETARIOS_UC = {
    TipoObjeto.CATALOGO: FuentePropietarioUc("catalogs", ("catalog_name",), "catalog_owner"),
    TipoObjeto.ESQUEMA: FuentePropietarioUc("schemata", ("catalog_name", "schema_name"), "schema_owner"),
    **{tipo: _PROPIETARIO_TABLAS for tipo in TIPOS_TABULARES},
    TipoObjeto.VOLUMEN: FuentePropietarioUc("volumes", ("volume_catalog", "volume_schema", "volume_name"), "volume_owner"),
    TipoObjeto.EXTERNAL_LOCATION: FuentePropietarioUc(
        "external_locations", ("external_location_name",), "external_location_owner"
    ),
    TipoObjeto.CONNECTION: FuentePropietarioUc("connections", ("connection_name",), "connection_owner"),
}

# Tipos cuyo nombre completo tiene catálogo y esquema contenedores.
TIPOS_EN_ESQUEMA = (*TIPOS_TABULARES, TipoObjeto.VOLUMEN, TipoObjeto.MODELO_ML)


@dataclass(frozen=True)
class FuenteFallida:
    """Fuente que no pudo consultarse.

    Attributes:
        fuente (str): vista o vía consultada.
        tipos (tuple[TipoObjeto, ...]): tipos que quedaron sin consultar.
        motivo (str): causa del fallo.
    """

    fuente: str
    tipos: tuple
    motivo: str


@dataclass(frozen=True)
class LecturaUc:
    """Resultado de una lectura del plano de datos.

    Attributes:
        grants (tuple[ItemGrant, ...]): privilegios directos leídos.
        fuentes_fallidas (tuple[FuenteFallida, ...]): fuentes con fallo.
        tipos_no_cubiertos (tuple[TipoObjeto, ...]): tipos sin vista.
        avisos_incompleto (tuple[str, ...]): motivos de posible incompleto.
    """

    grants: tuple = ()
    fuentes_fallidas: tuple = ()
    tipos_no_cubiertos: tuple = ()
    avisos_incompleto: tuple = field(default_factory=tuple)

    def Combinar(self, otra):
        """Une dos lecturas sin duplicar privilegios."""
        return LecturaUc(
            grants=tuple(dict.fromkeys(self.grants + otra.grants)),
            fuentes_fallidas=self.fuentes_fallidas + otra.fuentes_fallidas,
            tipos_no_cubiertos=tuple(dict.fromkeys(self.tipos_no_cubiertos + otra.tipos_no_cubiertos)),
            avisos_incompleto=self.avisos_incompleto + otra.avisos_incompleto,
        )


def PrivilegioUcCanonico(privilegio):
    """Forma de un privilegio de Unity Catalog como la usa `GRANT`/`REVOKE`.

    Las vistas de `system` escriben `APPLY_TAG` y `SHOW GRANTS`, `APPLY TAG`;
    ningún privilegio de Unity Catalog lleva guion bajo en su forma SQL, de
    modo que se unifican a la forma con espacio.
    """
    return NormalizarPrivilegio(" ".join(str(privilegio).replace("_", " ").split()))


def ContenedoresDe(objeto):
    """Esquema y catálogo que contienen un objeto de Unity Catalog.

    Args:
        objeto (ObjetoSecurable): objeto del plano de datos.

    Returns:
        tuple[ObjetoSecurable, ...]: del más cercano al más lejano.
    """
    partes = objeto.identificador.split(".")
    if objeto.tipo in TIPOS_EN_ESQUEMA and len(partes) == 3:
        return (
            ObjetoSecurable(".".join(partes[:2]), TipoObjeto.ESQUEMA),
            ObjetoSecurable(partes[0], TipoObjeto.CATALOGO),
        )
    if objeto.tipo is TipoObjeto.ESQUEMA and len(partes) == 2:
        return (ObjetoSecurable(partes[0], TipoObjeto.CATALOGO),)
    return ()


def _FuenteDeTipo(tipo):
    return next((fuente for fuente in FUENTES_VISTA_UC if tipo in fuente.tipos), None)


def _EsVistaInexistente(error):
    texto = str(error).upper()
    return any(marca in texto for marca in MARCAS_VISTA_INEXISTENTE)


def _CondicionObjetos(columnas, objetos, alias="p"):
    """Condición `(c0 = :o0_0 AND ...) OR ...` y sus parámetros."""
    condiciones, parametros = [], {}
    for indice, objeto in enumerate(objetos):
        partes = objeto.identificador.split(".")
        terminos = []
        for posicion, columna in enumerate(columnas):
            nombre = f"o{indice}_{posicion}"
            parametros[nombre] = partes[posicion]
            terminos.append(f"{alias}.{columna} = :{nombre}")
        condiciones.append("(" + " AND ".join(terminos) + ")")
    return "(" + " OR ".join(condiciones) + ")", parametros


class LectorPrivilegiosUc:
    """Lee privilegios, propietarios y pertenencias de Unity Catalog con la credencial OBO."""

    def __init__(self, sesion, canal_datos, maximo_objetos_consulta_por_objeto, registrador_errores=None, limitador=None):
        """Inicializa el lector.

        Args:
            sesion: sesión SQL del llamante con `EjecutarParametrizado`.
            canal_datos (CanalDatos): canal SQL del llamante, para la consulta
                objeto por objeto (`ListarGrantsDirectos`).
            maximo_objetos_consulta_por_objeto (int): tope de esa consulta.
            registrador_errores: bitácora de errores (opcional).
            limitador (LimitadorLecturas | None): cupo de lecturas simultáneas;
                None lee en serie.

        Raises:
            ValueError: si falta la sesión o el canal, o el tope no es positivo.
        """
        if sesion is None or not callable(getattr(sesion, "EjecutarParametrizado", None)):
            raise ValueError("El lector de Unity Catalog requiere una sesión SQL con consultas parametrizadas.")
        if canal_datos is None:
            raise ValueError("El lector de Unity Catalog requiere el canal de datos del llamante.")
        if not isinstance(maximo_objetos_consulta_por_objeto, int) or maximo_objetos_consulta_por_objeto < 1:
            raise ValueError("'maximo_objetos_consulta_por_objeto' debe ser un entero positivo.")
        self._sesion = sesion
        self._canal = canal_datos
        self._maximo = maximo_objetos_consulta_por_objeto
        self._registrador_errores = registrador_errores
        self._limitador = limitador if limitador is not None else LimitadorLecturas(1)

    # ------------------------------------------------------------------
    # Privilegios directos
    # ------------------------------------------------------------------

    def LeerPorPrincipal(self, principal):
        """Privilegios directos de un principal en todas las vistas.

        Args:
            principal (Principal): beneficiario consultado.

        Returns:
            LecturaUc: privilegios, fuentes fallidas y tipos no cubiertos
                (los de los modelos de ML siempre, y los de vistas inexistentes).
        """
        lectura = LecturaUc(tipos_no_cubiertos=TIPOS_SIN_VISTA_UC)
        parciales = self._limitador.EnParalelo(
            [lambda fuente=fuente: self._LeerVista(fuente, principal=principal) for fuente in FUENTES_VISTA_UC]
        )
        for parcial in parciales:
            lectura = lectura.Combinar(parcial)
        return lectura

    def LeerPorObjetos(self, objetos, principal=None):
        """Privilegios directos sobre objetos dados (de todos o de un principal).

        Usa la vista del tipo de cada objeto y, para los tipos sin vista o con
        la vista no disponible, la consulta objeto por objeto con tope.

        Args:
            objetos (Iterable[ObjetoSecurable]): objetos del plano de datos.
            principal (Principal | None): beneficiario, o None para todos.

        Returns:
            LecturaUc: privilegios leídos, fallos y avisos.
        """
        por_fuente, por_objeto = {}, []
        for objeto in dict.fromkeys(objetos):
            fuente = _FuenteDeTipo(objeto.tipo)
            if fuente is None:
                por_objeto.append(objeto)
            else:
                por_fuente.setdefault(fuente, []).append(objeto)
        lectura = LecturaUc()
        parciales = self._limitador.EnParalelo(
            [
                lambda fuente=fuente, objetos_fuente=objetos_fuente: self._LeerVista(fuente, principal=principal, objetos=objetos_fuente)
                for fuente, objetos_fuente in por_fuente.items()
            ]
        )
        for (fuente, objetos_fuente), parcial in zip(por_fuente.items(), parciales):
            if parcial.tipos_no_cubiertos or parcial.fuentes_fallidas:
                # La vista no está disponible: se recurre a la consulta por objeto.
                por_objeto.extend(objetos_fuente)
                continue
            lectura = lectura.Combinar(parcial)
        if por_objeto:
            lectura = lectura.Combinar(self.ConsultarPorObjeto(por_objeto, principal=principal))
        return lectura

    @staticmethod
    def TieneVista(tipo):
        """True si el tipo de objeto tiene vista de privilegios en `system`."""
        return _FuenteDeTipo(tipo) is not None

    def ConsultarPorObjeto(self, objetos, principal=None):
        """Privilegios directos objeto por objeto (`SHOW GRANTS`), con tope.

        Args:
            objetos (Iterable[ObjetoSecurable]): objetos en orden de prioridad.
            principal (Principal | None): beneficiario, o None para todos.

        Returns:
            LecturaUc: privilegios de los objetos consultados y, si se superó
                el tope, el aviso de posible incompleto.
        """
        objetos = list(dict.fromkeys(objetos))
        consultados = objetos[: self._maximo]
        grants, fallidas, avisos = [], [], []
        lecturas = self._limitador.EnParalelo([lambda objeto=objeto: self._ListarDirectos(objeto) for objeto in consultados])
        for objeto, directos in zip(consultados, lecturas):
            if isinstance(directos, Exception):
                fallidas.append(
                    FuenteFallida(
                        fuente=FUENTE_CONSULTA_POR_OBJETO,
                        tipos=(objeto.tipo,),
                        motivo=f"{objeto.tipo.value} '{objeto.identificador}': {directos}",
                    )
                )
                continue
            for grant in directos:
                if principal is not None and grant.principal.identificador.casefold() != principal.identificador.casefold():
                    continue
                grants.append(
                    ItemGrant(
                        principal=principal or grant.principal,
                        privilegio=PrivilegioUcCanonico(grant.privilegio),
                        objeto=objeto,
                    )
                )
        if len(objetos) > len(consultados):
            catalogos = list(dict.fromkeys(o.identificador.split(".")[0] for o in objetos[len(consultados) :]))
            ambito = ("el catálogo " if len(catalogos) == 1 else "los catálogos ") + ", ".join(catalogos)
            avisos.append(
                f"Se consultaron uno por uno {len(consultados)} de {len(objetos)} objetos (máximo "
                f"configurado: {self._maximo}); el resultado puede estar incompleto para {ambito}."
            )
        return LecturaUc(grants=tuple(dict.fromkeys(grants)), fuentes_fallidas=tuple(fallidas), avisos_incompleto=tuple(avisos))

    def _ListarDirectos(self, objeto):
        """Privilegios directos de un objeto, o la excepción si la consulta falló (ya registrada)."""
        try:
            return self._limitador.Ejecutar(self._canal.ListarGrantsDirectos, objeto)
        except Exception as excepcion:  # noqa: BLE001 - fallo por objeto
            self._RegistrarError(excepcion, f"consulta de privilegios de {objeto.tipo.value} '{objeto.identificador}'")
            return excepcion

    def _Ejecutar(self, consulta, parametros):
        """Ejecuta una sentencia parametrizada ocupando un lugar del cupo."""
        return self._limitador.Ejecutar(self._sesion.EjecutarParametrizado, consulta, parametros)

    def _LeerVista(self, fuente, principal=None, objetos=None, privilegio=None, solo_directos=True):
        """Lee una vista de privilegios con los filtros indicados."""
        condiciones, parametros = [], {}
        if solo_directos:
            condiciones.append("p.inherited_from = 'NONE'")
        if principal is not None:
            condiciones.append("p.grantee = :beneficiario")
            parametros["beneficiario"] = principal.identificador
        if privilegio is not None:
            condiciones.append("p.privilege_type = :privilegio")
            parametros["privilegio"] = privilegio
        if objetos:
            condicion, de_objetos = _CondicionObjetos(fuente.columnas_clave, objetos)
            condiciones.append(condicion)
            parametros.update(de_objetos)
        try:
            filas = self._Ejecutar(self._Consulta(fuente, condiciones), parametros)
        except Exception as excepcion:  # noqa: BLE001 - fallo por vista
            if _EsVistaInexistente(excepcion):
                return LecturaUc(tipos_no_cubiertos=fuente.tipos)
            self._RegistrarError(excepcion, f"lectura de {ESQUEMA_SISTEMA}.{fuente.vista}")
            return LecturaUc(fuentes_fallidas=(FuenteFallida(fuente=fuente.vista, tipos=fuente.tipos, motivo=str(excepcion)),))
        grants = [g for g in (self._GrantDeFila(fuente, fila, principal) for fila in filas) if g is not None]
        return LecturaUc(grants=tuple(dict.fromkeys(grants)))

    @staticmethod
    def _Consulta(fuente, condiciones):
        columnas = ["p.grantee", "p.privilege_type", *(f"p.{c}" for c in fuente.columnas_clave)]
        desde = f"{ESQUEMA_SISTEMA}.{fuente.vista} p"
        if fuente.con_tipo_tabla:
            columnas.append("t.table_type")
            union = " AND ".join(f"t.{c} = p.{c}" for c in fuente.columnas_clave)
            desde += f" LEFT JOIN {ESQUEMA_SISTEMA}.tables t ON {union}"
        consulta = f"SELECT {', '.join(columnas)} FROM {desde}"
        if condiciones:
            consulta += " WHERE " + " AND ".join(condiciones)
        return consulta

    @staticmethod
    def _GrantDeFila(fuente, fila, principal):
        """Traduce una fila a un privilegio del dominio (None si no es válida)."""
        try:
            grantee, privilegio = fila[0], fila[1]
            partes = fila[2 : 2 + len(fuente.columnas_clave)]
            if not grantee or not privilegio or not all(partes):
                return None
            tipo = fuente.tipos[0]
            if fuente.con_tipo_tabla:
                tipo_tabla = fila[2 + len(fuente.columnas_clave)] if len(fila) > 2 + len(fuente.columnas_clave) else None
                if tipo_tabla is not None:
                    tipo = TABLE_TYPE_A_TIPO_OBJETO.get(str(tipo_tabla).upper())
                    if tipo is None:
                        return None  # Tipo tabular que la App no gestiona.
            beneficiario = principal or Principal(identificador=grantee, tipo=InferirTipoPrincipal(grantee))
            return ItemGrant(
                principal=beneficiario,
                privilegio=PrivilegioUcCanonico(privilegio),
                objeto=ObjetoSecurable(".".join(partes), tipo),
            )
        except (ErrorDominio, IndexError, TypeError):
            return None

    # ------------------------------------------------------------------
    # Propietarios, MANAGE y pertenencia
    # ------------------------------------------------------------------

    def LeerPropietarios(self, objetos, fallos=None):
        """Propietario de cada objeto y de sus contenedores.

        Args:
            objetos (Iterable[ObjetoSecurable]): objetos del plano de datos.
            fallos (list | None): lista donde añadir las fuentes fallidas.

        Returns:
            dict[ObjetoSecurable, str]: propietario de cada objeto conocido.
        """
        por_fuente = {}
        for objeto in self._ConContenedores(objetos):
            fuente = PROPIETARIOS_UC.get(objeto.tipo)
            if fuente is not None:
                por_fuente.setdefault(fuente, []).append(objeto)
        propietarios = {}
        lecturas = self._limitador.EnParalelo(
            [
                lambda fuente=fuente, objetos_fuente=objetos_fuente: self._LeerFuentePropietarios(fuente, objetos_fuente)
                for fuente, objetos_fuente in por_fuente.items()
            ]
        )
        for (fuente, objetos_fuente), filas in zip(por_fuente.items(), lecturas):
            if isinstance(filas, Exception):
                if fallos is not None:
                    fallos.append(FuenteFallida(fuente=fuente.vista, tipos=tuple(dict.fromkeys(o.tipo for o in objetos_fuente)), motivo=str(filas)))
                continue
            por_nombre = {objeto.identificador: objeto for objeto in objetos_fuente}
            cantidad = len(fuente.columnas_clave)
            for fila in filas:
                nombre = ".".join(str(parte) for parte in fila[:cantidad]).lower()
                objeto = por_nombre.get(nombre)
                if objeto is not None and fila[cantidad]:
                    propietarios[objeto] = fila[cantidad]
        return propietarios

    def _LeerFuentePropietarios(self, fuente, objetos_fuente):
        """Filas de propietarios de una vista, o la excepción si falló (ya registrada)."""
        condicion, parametros = _CondicionObjetos(fuente.columnas_clave, objetos_fuente, alias="o")
        columnas = ", ".join(f"o.{c}" for c in (*fuente.columnas_clave, fuente.columna_propietario))
        consulta = f"SELECT {columnas} FROM {ESQUEMA_SISTEMA}.{fuente.vista} o WHERE {condicion}"
        try:
            return self._Ejecutar(consulta, parametros)
        except Exception as excepcion:  # noqa: BLE001 - fallo por vista
            self._RegistrarError(excepcion, f"lectura de propietarios en {ESQUEMA_SISTEMA}.{fuente.vista}")
            return excepcion

    def LeerTitularesManage(self, objetos, fallos=None):
        """Beneficiarios con `MANAGE` sobre cada objeto o sus contenedores.

        Args:
            objetos (Iterable[ObjetoSecurable]): objetos del plano de datos.
            fallos (list | None): lista donde añadir las fuentes fallidas.

        Returns:
            dict[ObjetoSecurable, set[str]]: objeto -> beneficiarios con MANAGE.
        """
        por_fuente = {}
        for objeto in self._ConContenedores(objetos):
            fuente = _FuenteDeTipo(objeto.tipo)
            if fuente is not None:
                por_fuente.setdefault(fuente, []).append(objeto)
        titulares = {}
        lecturas = self._limitador.EnParalelo(
            [
                lambda fuente=fuente, objetos_fuente=objetos_fuente: self._LeerVista(
                    fuente, objetos=objetos_fuente, privilegio=PRIVILEGIO_MANAGE, solo_directos=False
                )
                for fuente, objetos_fuente in por_fuente.items()
            ]
        )
        for objetos_fuente, lectura in zip(por_fuente.values(), lecturas):
            if fallos is not None:
                fallos.extend(lectura.fuentes_fallidas)
            buscados = set(objetos_fuente)
            for grant in lectura.grants:
                objeto = next((o for o in buscados if o.identificador == grant.objeto.identificador), None)
                if objeto is not None:
                    titulares.setdefault(objeto, set()).add(grant.principal.identificador)
        return titulares

    def GruposDelLlamante(self, nombres):
        """Cuáles de los grupos indicados tienen al llamante como miembro.

        Usa `is_account_group_member` con la credencial del llamante, que
        resuelve la pertenencia anidada.

        Args:
            nombres (Iterable[str]): nombres de grupo a comprobar.

        Returns:
            set[str] | None: grupos de los que es miembro, o None si la función
                no pudo evaluarse.
        """
        nombres = list(dict.fromkeys(n for n in nombres if n))
        if not nombres:
            return set()
        parametros = {f"g{indice}": nombre for indice, nombre in enumerate(nombres)}
        columnas = ", ".join(f"is_account_group_member(:{clave}) AS m{indice}" for indice, clave in enumerate(parametros))
        try:
            filas = self._Ejecutar(f"SELECT {columnas}", parametros)
        except Exception as excepcion:  # noqa: BLE001 - se informa con None
            self._RegistrarError(excepcion, "evaluación de is_account_group_member")
            return None
        if not filas:
            return None
        return {nombre for nombre, valor in zip(nombres, filas[0]) if str(valor).strip().lower() == "true"}

    @staticmethod
    def _ConContenedores(objetos):
        todos = []
        for objeto in objetos:
            todos.append(objeto)
            todos.extend(ContenedoresDe(objeto))
        return list(dict.fromkeys(todos))

    def _RegistrarError(self, excepcion, contexto):
        try:
            if self._registrador_errores is None:
                raise RuntimeError("sin bitácora de errores")
            self._registrador_errores.Registrar(excepcion, modulo=MODULO_BITACORA_ERRORES, contexto=contexto)
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            print(f"[INVENTARIO] Falló la {contexto}: {excepcion}", file=sys.stderr)
