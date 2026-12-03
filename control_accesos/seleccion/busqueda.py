"""Búsqueda remota de opciones para listados truncados (change `fronted-mejorado-seleccion`).

Design.md D6. Cuando un listado de la interfaz quedó recortado al tope, el
selector busca en el workspace con el texto escrito:

- principals: SCIM con la identidad de la App y un filtro `co` (contiene) por
  servicio; el fallo de un tipo no impide los demás (`tipos_fallidos`);
- Unity Catalog: con la credencial OBO del llamante; esquemas, Tablas / Vistas
  y volúmenes con `LIKE` **parametrizado** sobre `information_schema` (el
  texto nunca se concatena en el SQL y sus comodines se escapan); catálogos,
  modelos de ML, external locations y connections filtrando su listado;
- plano de control: filtrando el listado del descubridor de control.

Cada búsqueda devuelve como mucho `limite` opciones e indica si había más
(`truncado`). Es de solo lectura.
"""

from control_accesos.canales.reales.descubrimiento_principales import (
    _PrincipalDesdeGrupo,
    _PrincipalDesdeServicePrincipal,
    _PrincipalDesdeUsuario,
)
from control_accesos.canales.reales.descubrimiento_uc import (
    COLUMNA_NOMBRE_EXTERNAL_LOCATION,
    SENTENCIA_SHOW_EXTERNAL_LOCATIONS,
    TABLE_TYPE_A_TIPO_OBJETO,
)
from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, TiposDelGrupo
from control_accesos.seleccion.etiquetas import EtiquetaDePrincipalDescubierto
from control_accesos.seleccion.formato import NormalizarGrupo
from control_accesos.seleccion.resolucion_objetos import LISTADO_DE_CONTROL_POR_GRUPO
from control_accesos.seleccion.resolucion_principales import EscaparValorScim

# Identificador del módulo para la bitácora de errores.
MODULO_BUSQUEDA = "seleccion.busqueda"

# Carácter de escape de los comodines de `LIKE` (evita la ambigüedad de la
# barra invertida dentro de los literales de Databricks SQL).
CARACTER_ESCAPE_LIKE = "!"
COMODINES_LIKE = ("%", "_")

PLANTILLA_BUSQUEDA_TABLAS = (
    "SELECT table_schema, table_name, table_type FROM {catalogo}.information_schema.tables "
    "WHERE lower(table_schema) = :esquema AND lower(table_name) LIKE :patron ESCAPE '{escape}' "
    "ORDER BY table_name LIMIT {filas}"
)
PLANTILLA_BUSQUEDA_VOLUMENES = (
    "SELECT volume_schema, volume_name FROM {catalogo}.information_schema.volumes "
    "WHERE lower(volume_schema) = :esquema AND lower(volume_name) LIKE :patron ESCAPE '{escape}' "
    "ORDER BY volume_name LIMIT {filas}"
)
PLANTILLA_BUSQUEDA_ESQUEMAS = (
    "SELECT schema_name FROM {catalogo}.information_schema.schemata "
    "WHERE lower(schema_name) LIKE :patron ESCAPE '{escape}' ORDER BY schema_name LIMIT {filas}"
)

# Atributos SCIM comparados por servicio en la búsqueda por contenido.
ATRIBUTOS_BUSQUEDA_POR_TIPO = (
    (TipoPrincipal.USUARIO, "users", ("userName", "displayName"), _PrincipalDesdeUsuario),
    (TipoPrincipal.GRUPO, "groups", ("displayName",), _PrincipalDesdeGrupo),
    (
        TipoPrincipal.SERVICE_PRINCIPAL,
        "service_principals",
        ("applicationId", "displayName"),
        _PrincipalDesdeServicePrincipal,
    ),
)


class ErrorBusquedaOpciones(RuntimeError):
    """La búsqueda remota no pudo completarse (distinto de «sin resultados»)."""


def PatronLike(texto):
    """Patrón `%texto%` en minúsculas con los comodines del texto escapados."""
    escapado = texto.casefold().replace(CARACTER_ESCAPE_LIKE, CARACTER_ESCAPE_LIKE * 2)
    for comodin in COMODINES_LIKE:
        escapado = escapado.replace(comodin, CARACTER_ESCAPE_LIKE + comodin)
    return f"%{escapado}%"


def _Entrecomillar(identificador):
    return "`" + str(identificador).replace("`", "``") + "`"


def _Contiene(texto, *valores):
    buscado = texto.casefold()
    return any(valor and buscado in str(valor).casefold() for valor in valores)


def _Recortar(elementos, limite):
    """Devuelve (primeros `limite`, truncado)."""
    elementos = list(elementos)
    if limite is not None and len(elementos) > limite:
        return elementos[:limite], True
    return elementos, False


class _ConRegistro:
    """Registro de fallos común a los buscadores."""

    def __init__(self, registrador_errores=None, usuario=None):
        self._registrador_errores = registrador_errores
        self._usuario = usuario

    def _RegistrarFallo(self, excepcion, contexto):
        if self._registrador_errores is None:
            return
        try:
            self._registrador_errores.Registrar(
                excepcion, modulo=MODULO_BUSQUEDA, usuario=self._usuario, contexto=f"búsqueda remota: {contexto}"
            )
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            return


class BuscadorPrincipales(_ConRegistro):
    """Búsqueda SCIM por contenido de los tres tipos de principal."""

    def __init__(self, cliente_sp, limite=None, registrador_errores=None, usuario=None):
        super().__init__(registrador_errores, usuario)
        self._cliente_sp = cliente_sp
        self._limite = limite

    def Buscar(self, texto):
        """Devuelve {opciones, truncado, tipos_fallidos}."""
        opciones = []
        tipos_fallidos = []
        truncado = False
        valor = EscaparValorScim(texto)
        for tipo, servicio, atributos, traductor in ATRIBUTOS_BUSQUEDA_POR_TIPO:
            filtro = " or ".join(f'{atributo} co "{valor}"' for atributo in atributos)
            try:
                registros = getattr(self._cliente_sp, servicio).list(filter=filtro)
                descubiertos = [p for p in (traductor(r) for r in registros) if p is not None]
            except Exception as excepcion:  # noqa: BLE001 - fallo parcial por tipo
                self._RegistrarFallo(excepcion, f"principals de tipo {tipo.value}")
                tipos_fallidos.append(tipo.value)
                continue
            descubiertos, recortado = _Recortar(descubiertos, self._limite)
            truncado = truncado or recortado
            opciones.extend(
                {
                    "tipo": d.tipo.value,
                    "identificador": d.identificador,
                    "etiqueta": EtiquetaDePrincipalDescubierto(d),
                }
                for d in descubiertos
            )
        return {"opciones": opciones, "truncado": truncado, "tipos_fallidos": tipos_fallidos}


class BuscadorObjetos(_ConRegistro):
    """Búsqueda de objetos de un grupo de tipo con la visibilidad del llamante."""

    def __init__(
        self, cliente_obo, sesion_sql, descubridor_control=None, limite=None, registrador_errores=None, usuario=None
    ):
        super().__init__(registrador_errores, usuario)
        self._cliente_obo = cliente_obo
        self._sesion_sql = sesion_sql
        self._descubridor_control = descubridor_control
        self._limite = limite

    def Buscar(self, grupo, texto, catalogo=None, esquema=None):
        """Devuelve {opciones, truncado}.

        Raises:
            ErrorBusquedaOpciones: si el workspace falla (registrado).
        """
        grupo = NormalizarGrupo(grupo)
        try:
            objetos = self._Buscar(grupo, texto, catalogo, esquema)
        except Exception as excepcion:  # noqa: BLE001 - se tipifica y registra
            self._RegistrarFallo(excepcion, f"objetos del grupo {grupo.value}")
            raise ErrorBusquedaOpciones(
                f"[{MODULO_BUSQUEDA}] No se pudo buscar en el workspace: {excepcion}"
            ) from excepcion
        objetos, truncado = _Recortar(objetos, self._limite)
        return {
            "opciones": [
                {"tipo": objeto.tipo.value, "identificador": objeto.identificador, "etiqueta": etiqueta}
                for objeto, etiqueta in objetos
            ],
            "truncado": truncado,
        }

    # Cada estrategia devuelve [(ObjetoSecurable, etiqueta)], con una fila más
    # que el límite como mucho para poder informar el recorte.

    def _Buscar(self, grupo, texto, catalogo, esquema):
        if grupo in LISTADO_DE_CONTROL_POR_GRUPO:
            return self._BuscarEnControl(grupo, texto)
        if grupo is GrupoTipoObjeto.CATALOGO:
            return [
                (ObjetoSecurable(identificador=nombre, tipo=TipoObjeto.CATALOGO), nombre)
                for nombre in self._CatalogosVisibles().values()
                if _Contiene(texto, nombre)
            ]
        if grupo is GrupoTipoObjeto.EXTERNAL_LOCATION:
            nombres = [fila[COLUMNA_NOMBRE_EXTERNAL_LOCATION] for fila in self._sesion_sql.sql(SENTENCIA_SHOW_EXTERNAL_LOCATIONS)]
            return self._DeNombres(nombres, texto, TipoObjeto.EXTERNAL_LOCATION)
        if grupo is GrupoTipoObjeto.CONNECTION:
            nombres = [conexion.name for conexion in self._cliente_obo.connections.list()]
            return self._DeNombres(nombres, texto, TipoObjeto.CONNECTION)

        catalogo_canonico = self._CatalogosVisibles().get((catalogo or "").strip().casefold())
        if catalogo_canonico is None:
            # Catálogo inexistente o invisible para el llamante: sin resultados.
            return []
        filas = self._FilasMaximas()
        patron = PatronLike(texto)
        if grupo is GrupoTipoObjeto.ESQUEMA:
            sentencia = PLANTILLA_BUSQUEDA_ESQUEMAS.format(
                catalogo=_Entrecomillar(catalogo_canonico), escape=CARACTER_ESCAPE_LIKE, filas=filas
            )
            return [
                (ObjetoSecurable(identificador=f"{catalogo_canonico}.{fila[0]}", tipo=TipoObjeto.ESQUEMA), f"{catalogo_canonico}.{fila[0]}")
                for fila in self._sesion_sql.EjecutarParametrizado(sentencia, {"patron": patron})
            ]
        esquema_buscado = (esquema or "").strip().casefold()
        if grupo is GrupoTipoObjeto.MODELO_ML:
            modelos = self._cliente_obo.registered_models.list(catalog_name=catalogo_canonico, schema_name=esquema_buscado)
            return [
                (ObjetoSecurable(identificador=identificador, tipo=TipoObjeto.MODELO_ML), identificador)
                for identificador in (
                    f"{catalogo_canonico}.{getattr(m, 'schema_name', None) or esquema_buscado}.{m.name}"
                    for m in modelos
                    if _Contiene(texto, getattr(m, "name", None))
                )
            ]
        plantilla = PLANTILLA_BUSQUEDA_TABLAS if grupo is GrupoTipoObjeto.TABLAS_VISTAS else PLANTILLA_BUSQUEDA_VOLUMENES
        sentencia = plantilla.format(catalogo=_Entrecomillar(catalogo_canonico), escape=CARACTER_ESCAPE_LIKE, filas=filas)
        tipos_admitidos = set(TiposDelGrupo(grupo))
        resultado = []
        for fila in self._sesion_sql.EjecutarParametrizado(sentencia, {"esquema": esquema_buscado, "patron": patron}):
            if grupo is GrupoTipoObjeto.TABLAS_VISTAS:
                tipo = TABLE_TYPE_A_TIPO_OBJETO.get(str(fila[2]).upper())
            else:
                tipo = TipoObjeto.VOLUMEN
            if tipo in tipos_admitidos:
                identificador = f"{catalogo_canonico}.{fila[0]}.{fila[1]}"
                resultado.append((ObjetoSecurable(identificador=identificador, tipo=tipo), identificador))
        return resultado

    def _BuscarEnControl(self, grupo, texto):
        if self._descubridor_control is None:
            raise RuntimeError("No hay descubridor del plano de control para buscar.")
        resultado = []
        for objeto in getattr(self._descubridor_control, LISTADO_DE_CONTROL_POR_GRUPO[grupo])():
            if _Contiene(texto, objeto.identificador, objeto.nombre):
                nombre = objeto.nombre or objeto.identificador
                etiqueta = nombre if nombre == objeto.identificador else f"{nombre} ({objeto.identificador})"
                resultado.append((ObjetoSecurable(identificador=objeto.identificador, tipo=objeto.tipo), etiqueta))
        return resultado

    @staticmethod
    def _DeNombres(nombres, texto, tipo):
        return [
            (ObjetoSecurable(identificador=str(nombre).strip(), tipo=tipo), str(nombre).strip())
            for nombre in nombres
            if nombre and _Contiene(texto, nombre)
        ]

    def _CatalogosVisibles(self):
        return {
            str(catalogo.name).casefold(): str(catalogo.name)
            for catalogo in self._cliente_obo.catalogs.list()
            if getattr(catalogo, "name", None)
        }

    def _FilasMaximas(self):
        """Filas que se piden al SQL: el límite más una para detectar el recorte."""
        if self._limite is None:
            return 2**31 - 1
        return int(self._limite) + 1


class ServicioBusquedaOpciones:
    """Búsqueda remota de principals y de objetos de una petición."""

    def __init__(self, buscador_principales, buscador_objetos):
        self._buscador_principales = buscador_principales
        self._buscador_objetos = buscador_objetos

    def BuscarPrincipales(self, texto):
        return self._buscador_principales.Buscar(texto)

    def BuscarObjetos(self, grupo, texto, catalogo=None, esquema=None):
        return self._buscador_objetos.Buscar(grupo, texto, catalogo=catalogo, esquema=esquema)
