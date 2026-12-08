"""Resolución de nombres de objetos contra el workspace (change `fronted-mejorado-seleccion`).

Design.md D4, spec `name-resolution`. `ResolutorObjetos.Resolver(nombres,
grupo)` devuelve un resultado por nombre, en el orden recibido:

1. rechaza la operación si los nombres distintos superan el máximo, sin
   consultar el workspace;
2. valida el formato de cada nombre según su grupo (`ValidadorFormato`);
3. comprueba la existencia de los nombres bien formados, sin repetir los que
   solo difieren en mayúsculas, con una estrategia por familia de tipo y por
   lotes de `tamano_lote_resolucion`.

Estrategias:

- Unity Catalog (catálogos, esquemas, Tablas / Vistas y volúmenes): con la
  credencial OBO del llamante. Primero se listan los catálogos visibles; un
  catálogo que el llamante no ve hace inexistentes todos sus nombres sin
  consultar nada más. Después, una consulta por catálogo y lote a su
  `information_schema`, con los nombres como **parámetros** (nunca
  concatenados) y el catálogo del `FROM` tomado del listado, entrecomillado.
  `information_schema` solo muestra lo que el llamante puede ver, de modo que
  lo invisible resulta inexistente sin revelar que existe.
- Modelos de ML: con la credencial OBO, un listado sin tope por cada esquema
  pedido (`registered_models.list`); un esquema inexistente deja sus nombres
  inexistentes.
- External locations (`SHOW EXTERNAL LOCATIONS` por la sesión SQL OBO) y
  connections (`connections.list` OBO): contra el listado completo.
- Plano de control (cómputo clásico y serverless, SQL warehouses, Databricks
  Apps y uso de tokens): contra el listado del descubridor de control, que la
  composición construye **sin tope** para la resolución, por nombre o por id.
  Dos objetos con el mismo nombre dejan el nombre ambiguo con sus candidatos.

Ningún listado de la resolución tiene tope, de modo que la existencia nunca
depende del límite de los listados de la interfaz.

Un fallo del workspace deja como no verificables los nombres del lote
afectado, se registra en la bitácora de errores con el usuario llamante y no
impide resolver los demás lotes. La resolución es de solo lectura.
"""

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto
from control_accesos.dominio.modelos import ObjetoSecurable
from control_accesos.canales.reales.descubrimiento_uc import (
    COLUMNA_NOMBRE_EXTERNAL_LOCATION,
    SENTENCIA_SHOW_EXTERNAL_LOCATIONS,
    TABLE_TYPE_A_TIPO_OBJETO,
)
from control_accesos.seleccion.resultados import Candidato
from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.formato import NormalizarGrupo, ValidadorFormato
from control_accesos.seleccion.resultados import ResultadoResolucion
from control_accesos.seleccion.separacion import NormalizadorNombres

# Identificador del módulo para la bitácora de errores (convención del proyecto).
MODULO_RESOLUCION_OBJETOS = "seleccion.resolucion_objetos"

# Descripción de cada grupo en los mensajes de inexistencia.
DESCRIPCION_POR_GRUPO = {
    GrupoTipoObjeto.TABLAS_VISTAS: "una tabla o vista",
    GrupoTipoObjeto.CATALOGO: "un catálogo",
    GrupoTipoObjeto.ESQUEMA: "un esquema",
    GrupoTipoObjeto.VOLUMEN: "un volumen",
    GrupoTipoObjeto.MODELO_ML: "un modelo de ML",
    GrupoTipoObjeto.EXTERNAL_LOCATION: "una external location",
    GrupoTipoObjeto.CONNECTION: "una connection",
    GrupoTipoObjeto.COMPUTO_CLASICO: "un cómputo clásico",
    GrupoTipoObjeto.COMPUTO_SERVERLESS: "un cómputo serverless",
    GrupoTipoObjeto.SQL_WAREHOUSE: "un SQL warehouse",
    GrupoTipoObjeto.DATABRICK_APP: "una Databricks App",
    GrupoTipoObjeto.USO_TOKEN: "un objeto de uso de tokens",
}

# Mensaje de un nombre que no pudo comprobarse: nunca incluye el detalle del
# fallo (puede contener datos internos); ese detalle va a la bitácora.
MOTIVO_NO_VERIFICABLE = (
    "No se pudo comprobar el nombre por un error del workspace. Vuelva a "
    "intentarlo; el error quedó registrado."
)

# Consultas de existencia en el `information_schema` de un catálogo. El
# catálogo se sustituye ya entrecomillado y tomado del listado de catálogos
# visibles; los nombres viajan solo como parámetros con nombre (`:esquema_i`,
# `:nombre_i`), en minúsculas (Unity Catalog guarda los nombres así).
PLANTILLA_TABLAS = (
    "SELECT table_schema, table_name, table_type "
    "FROM {catalogo}.information_schema.tables WHERE {condicion}"
)
PLANTILLA_VOLUMENES = (
    "SELECT volume_schema, volume_name "
    "FROM {catalogo}.information_schema.volumes WHERE {condicion}"
)
PLANTILLA_ESQUEMAS = (
    "SELECT schema_name "
    "FROM {catalogo}.information_schema.schemata WHERE lower(schema_name) IN ({marcadores})"
)
# Códigos con los que el SDK informa que el contenedor pedido no existe (un
# esquema inexistente al listar sus modelos): no es un fallo del workspace.
CODIGOS_NO_ENCONTRADO = frozenset(
    {"NOT_FOUND", "SCHEMA_DOES_NOT_EXIST", "CATALOG_DOES_NOT_EXIST", "RESOURCE_DOES_NOT_EXIST"}
)
NOMBRES_EXCEPCION_NO_ENCONTRADO = frozenset({"NotFound", "ResourceDoesNotExist"})

# Método del descubridor de control que lista cada grupo del plano de control.
LISTADO_DE_CONTROL_POR_GRUPO = {
    GrupoTipoObjeto.COMPUTO_CLASICO: "ListarClusters",
    GrupoTipoObjeto.COMPUTO_SERVERLESS: "ListarServerless",
    GrupoTipoObjeto.SQL_WAREHOUSE: "ListarWarehouses",
    GrupoTipoObjeto.DATABRICK_APP: "ListarApps",
    GrupoTipoObjeto.USO_TOKEN: "ListarUsoTokens",
}

CONDICION_PAR_TABLA = "(lower(table_schema) = :esquema_{indice} AND lower(table_name) = :nombre_{indice})"
CONDICION_PAR_VOLUMEN = "(lower(volume_schema) = :esquema_{indice} AND lower(volume_name) = :nombre_{indice})"


class ResolutorObjetos:
    """Resuelve nombres de objetos de un grupo de tipos contra el workspace.

    Attributes:
        reglas (ReglasSeleccion): máximos y tamaño de lote.
        cliente_obo: `WorkspaceClient` con la credencial OBO del llamante.
        sesion_sql: sesión SQL OBO con `EjecutarParametrizado` y `sql`.
        descubridor_control: `DescubridorControl` sin tope para los tipos del
            plano de control (opcional; sin él esos nombres no son verificables).
        registrador_errores: bitácora de errores (opcional).
        usuario (str | None): usuario llamante para la bitácora.
    """

    def __init__(
        self, reglas, cliente_obo, sesion_sql, descubridor_control=None, registrador_errores=None, usuario=None
    ):
        self._reglas = reglas
        self._cliente_obo = cliente_obo
        self._sesion_sql = sesion_sql
        self._descubridor_control = descubridor_control
        self._registrador_errores = registrador_errores
        self._usuario = usuario
        self._validador = ValidadorFormato(NormalizadorNombres(reglas))
        # Estrategia de existencia por grupo: recibe los nombres normalizados
        # distintos y devuelve {clave: ResultadoResolucion}.
        self._estrategias = {
            GrupoTipoObjeto.CATALOGO: self._ResolverCatalogos,
            GrupoTipoObjeto.ESQUEMA: self._ResolverEsquemas,
            GrupoTipoObjeto.TABLAS_VISTAS: self._ResolverTablasVistas,
            GrupoTipoObjeto.VOLUMEN: self._ResolverVolumenes,
            GrupoTipoObjeto.MODELO_ML: self._ResolverModelosMl,
            GrupoTipoObjeto.EXTERNAL_LOCATION: self._ResolverExternalLocations,
            GrupoTipoObjeto.CONNECTION: self._ResolverConexiones,
        }
        for grupo_de_control in LISTADO_DE_CONTROL_POR_GRUPO:
            self._estrategias[grupo_de_control] = self._ResolverPlanoDeControl

    def Resolver(self, nombres, grupo):
        """Devuelve un resultado por nombre, en el orden recibido.

        Args:
            nombres (Iterable[str]): nombres escritos o pegados.
            grupo (GrupoTipoObjeto | str): grupo de tipos de la selección.

        Returns:
            list[ResultadoResolucion]: un resultado por nombre recibido.

        Raises:
            ErrorSeleccionNombres: si los nombres distintos superan el máximo
                por operación; no se consulta el workspace.
            ErrorDominio: si el grupo no existe.
        """
        grupo_normalizado = NormalizarGrupo(grupo)
        lista_nombres = [nombre if isinstance(nombre, str) else "" for nombre in (nombres or [])]
        self._ValidarMaximo(lista_nombres)

        formatos = [self._validador.Validar(nombre, grupo_normalizado) for nombre in lista_nombres]
        # Nombres bien formados distintos (por clave), en su orden de aparición.
        distintos = {}
        for formato in formatos:
            if formato.valido:
                distintos.setdefault(formato.nombre.clave, formato.nombre)

        estrategia = self._estrategias[grupo_normalizado]
        resueltos = estrategia(list(distintos.values()), grupo_normalizado) if distintos else {}

        resultados = []
        for nombre, formato in zip(lista_nombres, formatos):
            if not formato.valido:
                resultados.append(ResultadoResolucion.FormatoInvalido(nombre, formato.motivo))
            else:
                resultados.append(resueltos[formato.nombre.clave].ConNombre(nombre))
        return resultados

    # ------------------------------------------------------------------ #
    # Validaciones de la operación.
    # ------------------------------------------------------------------ #

    def ValidarMaximo(self, nombres):
        """Rechaza la operación si los nombres distintos superan el máximo (uso externo)."""
        self._ValidarMaximo(nombres)

    def _ValidarMaximo(self, nombres):
        """Rechaza la operación si los nombres distintos superan el máximo."""
        cantidad = len({nombre.strip().casefold() for nombre in nombres})
        maximo = self._reglas.maximo_nombres_por_pegado
        if cantidad > maximo:
            raise ErrorSeleccionNombres(
                f"Se recibieron {cantidad} nombres y el máximo por operación es {maximo}."
            )

    # ------------------------------------------------------------------ #
    # Estrategias de Unity Catalog (credencial OBO).
    # ------------------------------------------------------------------ #

    def _ResolverCatalogos(self, nombres, grupo):
        """Compara los nombres con el listado de catálogos visibles."""
        try:
            visibles = self._CatalogosVisibles()
        except Exception as excepcion:  # noqa: BLE001 - todos quedan no verificables
            return self._TodosNoVerificables(nombres, excepcion, "listado de catálogos visibles")
        resultados = {}
        for nombre in nombres:
            canonico = visibles.get(nombre.partes[0].casefold())
            if canonico is None:
                resultados[nombre.clave] = self._Inexistente(nombre, grupo)
            else:
                objeto = ObjetoSecurable(identificador=canonico, tipo=TipoObjeto.CATALOGO)
                resultados[nombre.clave] = ResultadoResolucion.Valido(nombre.original, objeto, canonico)
        return resultados

    def _ResolverEsquemas(self, nombres, grupo):
        """Consulta `information_schema.schemata` de cada catálogo visible."""

        def ConsultarLote(catalogo, lote):
            marcadores = ", ".join(f":esquema_{indice}" for indice in range(len(lote)))
            parametros = {f"esquema_{indice}": nombre.partes[1].casefold() for indice, nombre in enumerate(lote)}
            sentencia = PLANTILLA_ESQUEMAS.format(catalogo=_Entrecomillar(catalogo), marcadores=marcadores)
            encontrados = {fila[0].casefold(): fila[0] for fila in self._sesion_sql.EjecutarParametrizado(sentencia, parametros)}
            resultados = {}
            for nombre in lote:
                esquema = encontrados.get(nombre.partes[1].casefold())
                if esquema is None:
                    resultados[nombre.clave] = self._Inexistente(nombre, grupo)
                else:
                    identificador = f"{catalogo}.{esquema}"
                    objeto = ObjetoSecurable(identificador=identificador, tipo=TipoObjeto.ESQUEMA)
                    resultados[nombre.clave] = ResultadoResolucion.Valido(nombre.original, objeto, identificador)
            return resultados

        return self._ResolverPorCatalogo(nombres, grupo, ConsultarLote)

    def _ResolverTablasVistas(self, nombres, grupo):
        """Consulta `information_schema.tables` y clasifica el tipo real."""
        return self._ResolverTresPartes(
            nombres,
            grupo,
            plantilla=PLANTILLA_TABLAS,
            condicion=CONDICION_PAR_TABLA,
            # El tercer campo es `table_type`; un tipo no tabular del dominio
            # (por ejemplo, una tabla foránea) no es una tabla o vista.
            tipo_de_fila=lambda fila: TABLE_TYPE_A_TIPO_OBJETO.get(str(fila[2]).upper()),
        )

    def _ResolverVolumenes(self, nombres, grupo):
        """Consulta `information_schema.volumes`."""
        return self._ResolverTresPartes(
            nombres,
            grupo,
            plantilla=PLANTILLA_VOLUMENES,
            condicion=CONDICION_PAR_VOLUMEN,
            tipo_de_fila=lambda fila: TipoObjeto.VOLUMEN,
        )

    def _ResolverTresPartes(self, nombres, grupo, plantilla, condicion, tipo_de_fila):
        """Resuelve nombres `catalogo.esquema.objeto` por pares (esquema, objeto)."""

        def ConsultarLote(catalogo, lote):
            condiciones = " OR ".join(condicion.format(indice=indice) for indice in range(len(lote)))
            parametros = {}
            for indice, nombre in enumerate(lote):
                parametros[f"esquema_{indice}"] = nombre.partes[1].casefold()
                parametros[f"nombre_{indice}"] = nombre.partes[2].casefold()
            sentencia = plantilla.format(catalogo=_Entrecomillar(catalogo), condicion=condiciones)
            filas = self._sesion_sql.EjecutarParametrizado(sentencia, parametros)
            encontrados = {}
            for fila in filas:
                tipo = tipo_de_fila(fila)
                if tipo is not None:
                    encontrados[(str(fila[0]).casefold(), str(fila[1]).casefold())] = (fila[0], fila[1], tipo)
            resultados = {}
            for nombre in lote:
                hallado = encontrados.get((nombre.partes[1].casefold(), nombre.partes[2].casefold()))
                if hallado is None:
                    resultados[nombre.clave] = self._Inexistente(nombre, grupo)
                else:
                    esquema, objeto_nombre, tipo = hallado
                    identificador = f"{catalogo}.{esquema}.{objeto_nombre}"
                    objeto = ObjetoSecurable(identificador=identificador, tipo=tipo)
                    resultados[nombre.clave] = ResultadoResolucion.Valido(nombre.original, objeto, identificador)
            return resultados

        return self._ResolverPorCatalogo(nombres, grupo, ConsultarLote)

    def _ResolverPorCatalogo(self, nombres, grupo, consultar_lote):
        """Agrupa por catálogo visible y consulta por lotes, aislando los fallos.

        Args:
            nombres (list[NombreNormalizado]): nombres distintos bien formados.
            grupo (GrupoTipoObjeto): grupo de la selección.
            consultar_lote (callable): (catalogo_canonico, lote) -> {clave: resultado}.

        Returns:
            dict[str, ResultadoResolucion]: resultado por clave.
        """
        try:
            visibles = self._CatalogosVisibles()
        except Exception as excepcion:  # noqa: BLE001 - todos quedan no verificables
            return self._TodosNoVerificables(nombres, excepcion, "listado de catálogos visibles")
        resultados = {}
        por_catalogo = {}
        for nombre in nombres:
            canonico = visibles.get(nombre.partes[0].casefold())
            if canonico is None:
                # Catálogo inexistente o invisible: inexistente, sin consultar.
                resultados[nombre.clave] = self._Inexistente(nombre, grupo)
            else:
                por_catalogo.setdefault(canonico, []).append(nombre)
        tamano = self._reglas.tamano_lote_resolucion
        for catalogo, nombres_del_catalogo in por_catalogo.items():
            for inicio in range(0, len(nombres_del_catalogo), tamano):
                lote = nombres_del_catalogo[inicio : inicio + tamano]
                try:
                    resultados.update(consultar_lote(catalogo, lote))
                except Exception as excepcion:  # noqa: BLE001 - el lote queda no verificable
                    resultados.update(
                        self._TodosNoVerificables(
                            lote, excepcion, f"existencia de {len(lote)} nombre(s) en el catálogo {catalogo}"
                        )
                    )
        return resultados

    def _ResolverModelosMl(self, nombres, grupo):
        """Lista sin tope los modelos de cada esquema pedido y compara los nombres."""
        try:
            visibles = self._CatalogosVisibles()
        except Exception as excepcion:  # noqa: BLE001 - todos quedan no verificables
            return self._TodosNoVerificables(nombres, excepcion, "listado de catálogos visibles")
        resultados = {}
        por_esquema = {}
        for nombre in nombres:
            catalogo = visibles.get(nombre.partes[0].casefold())
            if catalogo is None:
                resultados[nombre.clave] = self._Inexistente(nombre, grupo)
            else:
                por_esquema.setdefault((catalogo, nombre.partes[1].casefold()), []).append(nombre)
        for (catalogo, esquema), nombres_del_esquema in por_esquema.items():
            try:
                modelos = {
                    str(modelo.name).casefold(): modelo
                    for modelo in self._ListarOVacio(
                        lambda: self._cliente_obo.registered_models.list(catalog_name=catalogo, schema_name=esquema)
                    )
                    if getattr(modelo, "name", None)
                }
            except Exception as excepcion:  # noqa: BLE001 - el esquema queda no verificable
                resultados.update(
                    self._TodosNoVerificables(nombres_del_esquema, excepcion, f"modelos de {catalogo}.{esquema}")
                )
                continue
            for nombre in nombres_del_esquema:
                modelo = modelos.get(nombre.partes[2].casefold())
                if modelo is None:
                    resultados[nombre.clave] = self._Inexistente(nombre, grupo)
                else:
                    esquema_canonico = getattr(modelo, "schema_name", None) or esquema
                    identificador = f"{catalogo}.{esquema_canonico}.{modelo.name}"
                    objeto = ObjetoSecurable(identificador=identificador, tipo=TipoObjeto.MODELO_ML)
                    resultados[nombre.clave] = ResultadoResolucion.Valido(nombre.original, objeto, identificador)
        return resultados

    def _ResolverExternalLocations(self, nombres, grupo):
        """Compara con el listado completo de external locations (SQL OBO)."""
        return self._ResolverContraListado(
            nombres,
            grupo,
            listar=lambda: [
                fila[COLUMNA_NOMBRE_EXTERNAL_LOCATION]
                for fila in self._sesion_sql.sql(SENTENCIA_SHOW_EXTERNAL_LOCATIONS)
            ],
            tipo=TipoObjeto.EXTERNAL_LOCATION,
        )

    def _ResolverConexiones(self, nombres, grupo):
        """Compara con el listado completo de connections (REST OBO)."""
        return self._ResolverContraListado(
            nombres,
            grupo,
            listar=lambda: [conexion.name for conexion in self._cliente_obo.connections.list()],
            tipo=TipoObjeto.CONNECTION,
        )

    def _ResolverContraListado(self, nombres, grupo, listar, tipo):
        """Resuelve nombres simples contra un listado completo de nombres."""
        try:
            disponibles = {str(nombre).strip().casefold(): str(nombre).strip() for nombre in listar() if nombre}
        except Exception as excepcion:  # noqa: BLE001 - todos quedan no verificables
            return self._TodosNoVerificables(nombres, excepcion, f"listado de {tipo.value}")
        resultados = {}
        for nombre in nombres:
            canonico = disponibles.get(nombre.partes[0].casefold())
            if canonico is None:
                resultados[nombre.clave] = self._Inexistente(nombre, grupo)
            else:
                objeto = ObjetoSecurable(identificador=canonico, tipo=tipo)
                resultados[nombre.clave] = ResultadoResolucion.Valido(nombre.original, objeto, canonico)
        return resultados

    def _ResolverPlanoDeControl(self, nombres, grupo):
        """Compara con el listado sin tope del descubridor de control, por nombre o por id."""
        if self._descubridor_control is None:
            return self._TodosNoVerificables(
                nombres,
                RuntimeError("No hay descubridor del plano de control para resolver nombres."),
                f"listado de {grupo.value}",
            )
        try:
            listados = getattr(self._descubridor_control, LISTADO_DE_CONTROL_POR_GRUPO[grupo])()
        except Exception as excepcion:  # noqa: BLE001 - todos quedan no verificables
            return self._TodosNoVerificables(nombres, excepcion, f"listado de {grupo.value}")
        resultados = {}
        for nombre in nombres:
            buscado = nombre.partes[0].casefold()
            coincidencias = [
                objeto
                for objeto in listados
                if objeto.identificador.casefold() == buscado
                or (objeto.nombre is not None and objeto.nombre.casefold() == buscado)
            ]
            if not coincidencias:
                resultados[nombre.clave] = self._Inexistente(nombre, grupo)
            elif len(coincidencias) == 1:
                (objeto_control,) = coincidencias
                objeto = ObjetoSecurable(identificador=objeto_control.identificador, tipo=objeto_control.tipo)
                resultados[nombre.clave] = ResultadoResolucion.Valido(
                    nombre.original, objeto, objeto_control.nombre or objeto_control.identificador
                )
            else:
                candidatos = [
                    Candidato(
                        elemento=ObjetoSecurable(identificador=objeto_control.identificador, tipo=objeto_control.tipo),
                        etiqueta=f"{objeto_control.nombre or objeto_control.identificador} ({objeto_control.identificador})",
                    )
                    for objeto_control in coincidencias
                ]
                resultados[nombre.clave] = ResultadoResolucion.Ambiguo(
                    nombre.original,
                    candidatos,
                    f"El nombre {nombre.texto!r} corresponde a {len(candidatos)} objetos; elija uno.",
                )
        return resultados

    @staticmethod
    def _ListarOVacio(operacion):
        """Materializa un listado del SDK; «no encontrado» del contenedor equivale a vacío."""
        try:
            return list(operacion())
        except Exception as excepcion:  # noqa: BLE001 - se reclasifica o se propaga
            codigo = getattr(excepcion, "error_code", None)
            if codigo in CODIGOS_NO_ENCONTRADO or type(excepcion).__name__ in NOMBRES_EXCEPCION_NO_ENCONTRADO:
                return []
            raise

    def _CatalogosVisibles(self):
        """Lista los catálogos que el llamante ve: {clave: nombre del workspace}.

        Raises:
            Exception: el fallo del listado se propaga para que el llamador deje
                los nombres como no verificables.
        """
        return {
            str(catalogo.name).casefold(): str(catalogo.name)
            for catalogo in self._cliente_obo.catalogs.list()
            if getattr(catalogo, "name", None)
        }

    # ------------------------------------------------------------------ #
    # Utilidades.
    # ------------------------------------------------------------------ #

    def _TodosNoVerificables(self, nombres, excepcion, contexto):
        """Registra el fallo y deja como no verificables los nombres afectados."""
        self._RegistrarFallo(excepcion, contexto)
        return {
            nombre.clave: ResultadoResolucion.NoVerificable(nombre.original, MOTIVO_NO_VERIFICABLE)
            for nombre in nombres
        }

    def _Inexistente(self, nombre, grupo):
        """Resultado inexistente con un motivo que no revela si el objeto existe."""
        return ResultadoResolucion.Inexistente(
            nombre.original,
            f"No existe {DESCRIPCION_POR_GRUPO[grupo]} con el nombre {nombre.texto!r} "
            "que usted pueda ver.",
        )

    def _RegistrarFallo(self, excepcion, contexto):
        """Registra el fallo en la bitácora de errores con el usuario llamante, sin propagar."""
        if self._registrador_errores is None:
            return
        try:
            self._registrador_errores.Registrar(
                excepcion,
                modulo=MODULO_RESOLUCION_OBJETOS,
                usuario=self._usuario,
                contexto=f"resolución de nombres: {contexto}",
            )
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            return


def _Entrecomillar(identificador):
    """Entrecomilla un identificador SQL escapando los acentos graves."""
    return "`" + str(identificador).replace("`", "``") + "`"
