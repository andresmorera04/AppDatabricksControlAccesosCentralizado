"""Modelos (dataclasses) del dominio de grants (capability `grant-domain-model`).

Este módulo crecerá a lo largo del change con las entidades del dominio
(`Principal`, `ObjetoSecurable`, `SolicitudGrant`, `SolicitudLoteGrant`,
`ItemGrant`, `ResultadoItem`). Todas son dataclasses inmutables con validación
en su constructor, y todo error se lanza como `ErrorDominio` con mensaje
explícito en español (ver design.md D2 y el spec `grant-domain-model`).
"""

from dataclasses import dataclass, field
from typing import Optional

from control_accesos.dominio.enumeraciones import (
    EstadoItem,
    GrupoTipoObjeto,
    ListarValoresDeEnumeracion,
    Plano,
    TipoObjeto,
    TipoPrincipal,
)
from control_accesos.dominio.errores import ErrorDominio

# Mapa declarativo TipoObjeto -> Plano (design.md D2): el plano de un objeto se
# deriva de su tipo consultando este mapa, sin lógica if dispersa en el código.
# Cubre los 15 tipos del README: 10 del plano de datos (Unity Catalog, canal
# SQL) y 5 del plano de control (workspace, canal SDK/REST Permissions API).
MAPA_TIPO_OBJETO_A_PLANO = {
    # Plano de datos (Unity Catalog).
    TipoObjeto.CATALOGO: Plano.DATOS,
    TipoObjeto.ESQUEMA: Plano.DATOS,
    TipoObjeto.TABLA_DELTA: Plano.DATOS,
    TipoObjeto.STREAMING_TABLE: Plano.DATOS,
    TipoObjeto.VISTA_MATERIALIZADA: Plano.DATOS,
    TipoObjeto.VISTA_SQL: Plano.DATOS,
    TipoObjeto.VOLUMEN: Plano.DATOS,
    TipoObjeto.MODELO_ML: Plano.DATOS,
    TipoObjeto.EXTERNAL_LOCATION: Plano.DATOS,
    TipoObjeto.CONNECTION: Plano.DATOS,
    # Plano de control (workspace).
    TipoObjeto.COMPUTO_CLASICO: Plano.CONTROL,
    TipoObjeto.COMPUTO_SERVERLESS: Plano.CONTROL,
    TipoObjeto.SQL_WAREHOUSE: Plano.CONTROL,
    TipoObjeto.DATABRICK_APP: Plano.CONTROL,
    TipoObjeto.USO_TOKEN: Plano.CONTROL,
}

# Mapa declarativo TipoObjeto -> GrupoTipoObjeto (change
# `fronted-mejorado-seleccion`, design.md D3): define qué tipos se consideran
# un mismo tipo para la selección y para la regla de un único tipo por
# solicitud N a M. Es dato, no lógica: agregar un tipo al grupo tabular o un
# grupo nuevo se hace aquí. Cubre los 15 tipos.
MAPA_TIPO_OBJETO_A_GRUPO = {
    # Grupo «Tablas / Vistas»: las cuatro variantes tabulares.
    TipoObjeto.TABLA_DELTA: GrupoTipoObjeto.TABLAS_VISTAS,
    TipoObjeto.STREAMING_TABLE: GrupoTipoObjeto.TABLAS_VISTAS,
    TipoObjeto.VISTA_SQL: GrupoTipoObjeto.TABLAS_VISTAS,
    TipoObjeto.VISTA_MATERIALIZADA: GrupoTipoObjeto.TABLAS_VISTAS,
    # Grupos de un solo tipo (plano de datos).
    TipoObjeto.CATALOGO: GrupoTipoObjeto.CATALOGO,
    TipoObjeto.ESQUEMA: GrupoTipoObjeto.ESQUEMA,
    TipoObjeto.VOLUMEN: GrupoTipoObjeto.VOLUMEN,
    TipoObjeto.MODELO_ML: GrupoTipoObjeto.MODELO_ML,
    TipoObjeto.EXTERNAL_LOCATION: GrupoTipoObjeto.EXTERNAL_LOCATION,
    TipoObjeto.CONNECTION: GrupoTipoObjeto.CONNECTION,
    # Grupos de un solo tipo (plano de control).
    TipoObjeto.COMPUTO_CLASICO: GrupoTipoObjeto.COMPUTO_CLASICO,
    TipoObjeto.COMPUTO_SERVERLESS: GrupoTipoObjeto.COMPUTO_SERVERLESS,
    TipoObjeto.SQL_WAREHOUSE: GrupoTipoObjeto.SQL_WAREHOUSE,
    TipoObjeto.DATABRICK_APP: GrupoTipoObjeto.DATABRICK_APP,
    TipoObjeto.USO_TOKEN: GrupoTipoObjeto.USO_TOKEN,
}


def GrupoDeTipo(tipo):
    """Devuelve el grupo de tipos al que pertenece un tipo de objeto.

    Args:
        tipo (TipoObjeto | str): tipo de objeto o su valor en texto.

    Returns:
        GrupoTipoObjeto: grupo declarado para el tipo.

    Raises:
        ErrorDominio: si el tipo no pertenece a la enumeración `TipoObjeto`.
    """
    try:
        tipo_normalizado = tipo if isinstance(tipo, TipoObjeto) else TipoObjeto(tipo)
    except ValueError:
        valores_validos = ", ".join(ListarValoresDeEnumeracion(TipoObjeto))
        raise ErrorDominio(
            f"Tipo de objeto no soportado: se recibió {tipo!r}. "
            f"Los tipos válidos son: {valores_validos}."
        ) from None
    return MAPA_TIPO_OBJETO_A_GRUPO[tipo_normalizado]


def TiposDelGrupo(grupo):
    """Devuelve los tipos de objeto de un grupo, en el orden de `TipoObjeto`.

    Args:
        grupo (GrupoTipoObjeto | str): grupo o su valor en texto.

    Returns:
        tuple[TipoObjeto, ...]: tipos que componen el grupo.

    Raises:
        ErrorDominio: si el grupo no pertenece a la enumeración.
    """
    try:
        grupo_normalizado = (
            grupo if isinstance(grupo, GrupoTipoObjeto) else GrupoTipoObjeto(grupo)
        )
    except ValueError:
        valores_validos = ", ".join(ListarValoresDeEnumeracion(GrupoTipoObjeto))
        raise ErrorDominio(
            f"Grupo de tipos de objeto no soportado: se recibió {grupo!r}. "
            f"Los grupos válidos son: {valores_validos}."
        ) from None
    return tuple(
        tipo
        for tipo, grupo_del_tipo in MAPA_TIPO_OBJETO_A_GRUPO.items()
        if grupo_del_tipo is grupo_normalizado
    )


def MismoGrupoDeTipo(tipos):
    """Indica si todos los tipos recibidos pertenecen a un mismo grupo.

    Es la comprobación de la regla de un único tipo de objeto por solicitud
    N a M (spec `batch-grant-operations`): las variantes de «Tablas / Vistas»
    cuentan como un mismo tipo.

    Args:
        tipos (Iterable[TipoObjeto | str]): tipos a comparar.

    Returns:
        bool: True si hay como máximo un grupo entre los tipos recibidos.
    """
    return len({GrupoDeTipo(tipo) for tipo in tipos}) <= 1


def ValidarUnicoGrupoNaM(principales, objetos):
    """Aplica la regla de un único tipo de objeto a una solicitud N a M.

    Spec `batch-grant-operations` - «Lote N a M sobre un único tipo de objeto»
    y spec `grant-domain-model` (change `fronted-mejorado-seleccion`): con
    varios principals y varios objetos, todos los objetos deben pertenecer a un
    mismo `GrupoTipoObjeto`. Las cardinalidades 1 a N y N a 1 no se restringen.

    Args:
        principales (Sequence[Principal]): principals distintos de la solicitud.
        objetos (Sequence[ObjetoSecurable]): objetos distintos de la solicitud.

    Raises:
        ErrorDominio: si la solicitud es N a M y mezcla grupos de tipos; el
            mensaje nombra los tipos recibidos en su orden de aparición.
    """
    if len(principales) <= 1 or len(objetos) <= 1:
        return
    tipos = [objeto.tipo for objeto in objetos]
    if MismoGrupoDeTipo(tipos):
        return
    # Tipos distintos en orden de primera aparición, sin repetir.
    tipos_recibidos = ", ".join(dict.fromkeys(tipo.value for tipo in tipos))
    raise ErrorDominio(
        "Una solicitud N a M (varios principals y varios objetos) admite un "
        "único tipo de objeto; las variantes de tablas y vistas cuentan como "
        f"un mismo tipo. Se recibieron objetos de los tipos: {tipos_recibidos}. "
        "Separe una solicitud por cada tipo de objeto."
    )


def ValidarLimiteItems(cantidad_items, limite_items):
    """Rechaza una solicitud cuya normalización supere el límite de ítems.

    Spec `batch-grant-operations` - «Límite de ítems por lote» (change
    `fronted-mejorado-seleccion`): el límite proviene del archivo de
    propiedades (`limite_items_por_lote`) y lo entrega quien construye el
    lote; None significa que el llamador no aplica límite.

    Args:
        cantidad_items (int): ítems que produciría la normalización.
        limite_items (int | None): límite configurado.

    Raises:
        ErrorDominio: si el límite no es un entero positivo, o si la cantidad
            lo supera; el mensaje indica el límite y la cantidad calculada.
    """
    if limite_items is None:
        return
    # bool es subclase de int: se excluye para no aceptar True como 1.
    if isinstance(limite_items, bool) or not isinstance(limite_items, int) or limite_items < 1:
        raise ErrorDominio(
            "El límite de ítems por lote debe ser un entero positivo "
            f"(atributo limite_items_por_lote); se recibió {limite_items!r}."
        )
    if cantidad_items > limite_items:
        raise ErrorDominio(
            f"La solicitud produciría {cantidad_items} ítems y supera el límite "
            f"de {limite_items} ítems por solicitud. Reduzca los principals, "
            "los objetos o los privilegios, o divídala en varias solicitudes."
        )


def _SinRepetidos(elementos):
    """Devuelve los elementos sin repeticiones, conservando el orden de entrada."""
    return tuple(dict.fromkeys(elementos))


# Política declarativa de normalización de identificadores por plano: los
# nombres de Unity Catalog (plano de datos) no distinguen mayúsculas y
# minúsculas, mientras que los identificadores del plano de control (ids de
# clusters, warehouses, apps y tokens) sí los distinguen. Se declara como dato
# para que el requisito de normalización del spec se cumpla sin ramificaciones
# dispersas en el código.
NORMALIZAR_A_MINUSCULAS_POR_PLANO = {
    Plano.DATOS: True,
    Plano.CONTROL: False,
}


@dataclass(frozen=True)
class Principal:
    """Entidad que recibe o pierde privilegios: usuario, grupo o service principal.

    Attributes:
        identificador (str): identificador único del principal (por ejemplo, el
            nombre de usuario, el nombre del grupo o el id del service
            principal). No puede estar vacío ni ser nulo.
        tipo (TipoPrincipal): tipo del principal dentro de la enumeración
            soportada. Se acepta también su valor en texto (por ejemplo,
            "usuario") y se normaliza al miembro de la enumeración.
    """

    identificador: str
    tipo: TipoPrincipal

    def __post_init__(self):
        """Valida y normaliza los datos del principal al construirlo.

        Raises:
            ErrorDominio: si el identificador está vacío o es nulo, o si el
                tipo no pertenece a la enumeración `TipoPrincipal`.
        """
        # La dataclass es inmutable (frozen), por lo que la normalización de
        # los campos se aplica con object.__setattr__ dentro del constructor.
        object.__setattr__(self, "tipo", self._NormalizarTipo(self.tipo))
        object.__setattr__(
            self, "identificador", self._NormalizarIdentificador(self.identificador)
        )

    def _NormalizarTipo(self, tipo_recibido):
        """Convierte el tipo recibido en un miembro de `TipoPrincipal`.

        Acepta un miembro de la enumeración o su valor en texto (español).

        Args:
            tipo_recibido (TipoPrincipal | str): tipo recibido por el constructor.

        Returns:
            TipoPrincipal: miembro normalizado de la enumeración.

        Raises:
            ErrorDominio: si el tipo recibido no pertenece a la enumeración;
                el mensaje indica el tipo recibido y los tipos válidos.
        """
        # Caso 1: ya es un miembro de la enumeración -> se usa tal cual.
        if isinstance(tipo_recibido, TipoPrincipal):
            return tipo_recibido

        # Caso 2: es el valor en texto de un miembro -> se convierte.
        try:
            return TipoPrincipal(tipo_recibido)
        except ValueError:
            # Caso 3: fuera de la enumeración -> error explícito (spec:
            # "indica el tipo recibido y los tipos válidos").
            valores_validos = ", ".join(ListarValoresDeEnumeracion(TipoPrincipal))
            raise ErrorDominio(
                f"Tipo de principal no soportado: se recibió {tipo_recibido!r}. "
                f"Los tipos válidos son: {valores_validos}."
            ) from None

    def _NormalizarIdentificador(self, identificador_recibido):
        """Valida y recorta el identificador del principal.

        Args:
            identificador_recibido (str | None): identificador recibido.

        Returns:
            str: identificador recortado (sin espacios en los extremos).

        Raises:
            ErrorDominio: si el identificador es nulo, vacío o solo espacios.
        """
        if identificador_recibido is None:
            raise ErrorDominio(
                "El identificador del principal no puede ser nulo."
            )

        if not isinstance(identificador_recibido, str):
            raise ErrorDominio(
                "El identificador del principal debe ser texto; "
                f"se recibió {type(identificador_recibido).__name__}."
            )

        identificador_recortado = identificador_recibido.strip()
        if not identificador_recortado:
            raise ErrorDominio(
                "El identificador del principal no puede estar vacío."
            )

        return identificador_recortado


@dataclass(frozen=True)
class ObjetoSecurable:
    """Objeto de Databricks sobre el que se otorgan o revocan privilegios.

    El plano (datos o control) no se declara en el constructor: se deriva del
    tipo consultando `MAPA_TIPO_OBJETO_A_PLANO`, de modo que no haya lógica
    dispersa ni posibilidad de inconsistencia entre tipo y plano.

    Attributes:
        identificador (str): identificación completa del objeto (nombre
            calificado en el plano de datos, por ejemplo
            `catalogo.esquema.tabla`; id del objeto en el plano de control).
            Se normaliza según la política declarada por plano.
        tipo (TipoObjeto): tipo del objeto dentro de la enumeración soportada.
            Se acepta también su valor en texto y se normaliza al miembro.
    """

    identificador: str
    tipo: TipoObjeto

    @property
    def plano(self):
        """Plano de autorización del objeto, derivado de su tipo.

        Returns:
            Plano: DATOS si el objeto es de Unity Catalog; CONTROL si es del
                workspace (Permissions API).
        """
        return MAPA_TIPO_OBJETO_A_PLANO[self.tipo]

    def __post_init__(self):
        """Valida y normaliza los datos del objeto al construirlo.

        Raises:
            ErrorDominio: si el tipo no pertenece a la enumeración
                `TipoObjeto`, o si el identificador está vacío o es nulo.
        """
        # La dataclass es inmutable (frozen): la normalización se aplica con
        # object.__setattr__ dentro del constructor.
        tipo_normalizado = self._NormalizarTipo(self.tipo)
        object.__setattr__(self, "tipo", tipo_normalizado)
        object.__setattr__(
            self,
            "identificador",
            self._NormalizarIdentificador(self.identificador, tipo_normalizado),
        )

    def _NormalizarTipo(self, tipo_recibido):
        """Convierte el tipo recibido en un miembro de `TipoObjeto`.

        Args:
            tipo_recibido (TipoObjeto | str): tipo recibido por el constructor.

        Returns:
            TipoObjeto: miembro normalizado de la enumeración.

        Raises:
            ErrorDominio: si el tipo recibido no pertenece a la enumeración;
                el mensaje indica el tipo recibido y los tipos soportados.
        """
        if isinstance(tipo_recibido, TipoObjeto):
            return tipo_recibido

        try:
            return TipoObjeto(tipo_recibido)
        except ValueError:
            valores_validos = ", ".join(ListarValoresDeEnumeracion(TipoObjeto))
            raise ErrorDominio(
                f"Tipo de objeto no soportado: se recibió {tipo_recibido!r}. "
                f"Los tipos soportados son: {valores_validos}."
            ) from None

    def _NormalizarIdentificador(self, identificador_recibido, tipo_normalizado):
        """Valida y normaliza la identificación del objeto securable.

        La normalización sigue la política declarada por plano
        (`NORMALIZAR_A_MINUSCULAS_POR_PLANO`): en el plano de datos dos
        referencias con distinta escritura resuelven al mismo objeto; en el
        plano de control el identificador conserva su escritura original.

        Args:
            identificador_recibido (str | None): identificación recibida.
            tipo_normalizado (TipoObjeto): tipo ya validado, del que se deriva
                el plano para aplicar la política de normalización.

        Returns:
            str: identificador recortado y normalizado según el plano.

        Raises:
            ErrorDominio: si el identificador es nulo, vacío o solo espacios.
        """
        if identificador_recibido is None:
            raise ErrorDominio(
                "El identificador del objeto securable no puede ser nulo."
            )

        if not isinstance(identificador_recibido, str):
            raise ErrorDominio(
                "El identificador del objeto securable debe ser texto; "
                f"se recibió {type(identificador_recibido).__name__}."
            )

        identificador_recortado = identificador_recibido.strip()
        if not identificador_recortado:
            raise ErrorDominio(
                "El identificador del objeto securable no puede estar vacío."
            )

        # Política declarativa por plano: sin ramificaciones dispersas.
        plano_del_objeto = MAPA_TIPO_OBJETO_A_PLANO[tipo_normalizado]
        normalizar_a_minusculas = NORMALIZAR_A_MINUSCULAS_POR_PLANO[
            plano_del_objeto
        ]
        if normalizar_a_minusculas:
            return identificador_recortado.lower()

        return identificador_recortado


def NormalizarPrivilegio(privilegio_recibido, posicion=None):
    """Valida y normaliza un privilegio a su forma canónica en mayúsculas.

    Los privilegios de Databricks se escriben en mayúsculas (por ejemplo,
    `SELECT`, `USE CATALOG`, `CAN_USE`), por lo que se recortan y se
    normalizan para que la misma solicitud no se trate como distinta por su
    escritura.

    Args:
        privilegio_recibido (str): privilegio a normalizar.
        posicion (int | None): posición del privilegio en la lista, para
            construir un mensaje de error preciso cuando hay varios.

    Returns:
        str: privilegio recortado y en mayúsculas.

    Raises:
        ErrorDominio: si el privilegio no es texto o está vacío.
    """
    referencia = "" if posicion is None else f" en la posición {posicion + 1}"

    if not isinstance(privilegio_recibido, str):
        raise ErrorDominio(
            f"El privilegio{referencia} debe ser texto; "
            f"se recibió {type(privilegio_recibido).__name__}."
        )

    privilegio_normalizado = privilegio_recibido.strip().upper()
    if not privilegio_normalizado:
        raise ErrorDominio(f"El privilegio{referencia} no puede estar vacío.")

    return privilegio_normalizado


@dataclass(frozen=True)
class ItemGrant:
    """Unidad atómica de procesamiento: un principal, un privilegio, un objeto.

    El pipeline trabaja ítem por ítem (ver spec `grant-pipeline`): cada ítem se
    clasifica en pre-flight, se ejecuta por su canal, se verifica y se reporta
    de forma independiente, de modo que un fallo puntual no aborte la
    operación completa.

    Attributes:
        principal (Principal): entidad que recibe el privilegio.
        privilegio (str): privilegio en su forma canónica (mayúsculas).
        objeto (ObjetoSecurable): objeto sobre el que se otorga el privilegio.
    """

    principal: Principal
    privilegio: str
    objeto: ObjetoSecurable

    def __post_init__(self):
        """Valida los campos del ítem al construirlo.

        Raises:
            ErrorDominio: si el principal o el objeto no son del tipo esperado,
                o si el privilegio está vacío.
        """
        if not isinstance(self.principal, Principal):
            raise ErrorDominio(
                "El principal del ítem debe ser una instancia de Principal; "
                f"se recibió {type(self.principal).__name__}."
            )
        if not isinstance(self.objeto, ObjetoSecurable):
            raise ErrorDominio(
                "El objeto del ítem debe ser una instancia de ObjetoSecurable; "
                f"se recibió {type(self.objeto).__name__}."
            )
        # La dataclass es inmutable (frozen): se normaliza con __setattr__.
        object.__setattr__(
            self, "privilegio", NormalizarPrivilegio(self.privilegio)
        )


@dataclass(frozen=True)
class SolicitudLoteGrant:
    """Solicitud de otorgamiento por lote con cardinalidad 1 a N, N a 1 o N a M.

    Esta dataclass acepta lotes con uno o más principals y uno o más objetos,
    validando la forma en el constructor (spec `batch-grant-operations` -
    "Validación de la solicitud por lote"): conjuntos vacíos se rechazan con
    error explícito por conjunto, y una solicitud N a M (varios principals y
    varios objetos a la vez) se acepta solo si todos los objetos pertenecen a
    un mismo grupo de tipos (change `fronted-mejorado-seleccion`); si los
    mezcla, se rechaza nombrando los tipos (`ValidarUnicoGrupoNaM`).

    Las entradas repetidas se descartan conservando el orden de entrada, de
    modo que cada combinación distinta produce un único ítem.

    El método `NormalizarAItems()` produce la lista de ítems atómicos
    (`ItemGrant`) en el orden de la spec "Normalización de lotes a ítems
    atómicos": los principals en su orden de entrada, dentro de cada uno los
    objetos y, dentro de cada objeto, los privilegios. Para 1 a N y N a 1 ese
    recorrido coincide con el del eje múltiple.

    La solicitud 1 a 1 (`SolicitudGrant`) no cambia de forma: el lote es
    aditivo y se expresa como una sola solicitud que se normaliza a ítems
    (design.md D1).

    Attributes:
        principales (tuple[Principal, ...]): principals del lote, en el orden
            recibido; al menos uno.
        privilegios (tuple[str, ...]): privilegios en forma canónica
            (mayúsculas), en el orden recibido; al menos uno.
        objetos (tuple[ObjetoSecurable, ...]): objetos del lote, en el orden
            recibido; al menos uno.
        limite_items (int | None): límite de ítems de la normalización,
            tomado de `limite_items_por_lote` por quien construye el lote;
            None no aplica límite. No participa en la igualdad.

    Raises:
        ErrorDominio: si los conjuntos están vacíos o si una solicitud N a M
            mezcla grupos de tipos de objeto.
    """

    principales: tuple
    privilegios: tuple
    objetos: tuple
    limite_items: Optional[int] = field(default=None, compare=False)

    def __post_init__(self):
        """Valida la forma del lote al construirlo.

        Convierte las colecciones recibidas a tuplas inmutables sin
        repeticiones, valida que ningún conjunto esté vacío y aplica la regla
        de un único grupo de tipos a la cardinalidad N a M antes de cualquier
        normalización o ejecución.

        Raises:
            ErrorDominio: si la lista de principales, privilegios u objetos
                está vacía, si una solicitud N a M mezcla grupos de tipos o si
                la normalización superaría `limite_items`.
        """
        lista_principales = list(self.principales)
        lista_privilegios = list(self.privilegios)
        lista_objetos = list(self.objetos)

        # Validación de conjuntos vacíos (spec: error explícito por conjunto).
        if not lista_principales:
            raise ErrorDominio(
                "La solicitud por lote requiere al menos un principal; "
                "se recibió una lista de principales vacía."
            )
        if not lista_objetos:
            raise ErrorDominio(
                "La solicitud por lote requiere al menos un objeto; "
                "se recibió una lista de objetos vacía."
            )
        if not lista_privilegios:
            raise ErrorDominio(
                "La solicitud por lote requiere al menos un privilegio; "
                "se recibió una lista de privilegios vacía."
            )

        # Entradas repetidas: se descartan conservando el orden, antes de
        # decidir la cardinalidad (un principal repetido no convierte un 1 a N
        # en un N a M). Principal y ObjetoSecurable ya están normalizados, por
        # lo que dos escrituras del mismo nombre se consideran iguales.
        principales_distintos = _SinRepetidos(lista_principales)
        objetos_distintos = _SinRepetidos(lista_objetos)

        # Cardinalidad N a M: un único grupo de tipos de objeto.
        ValidarUnicoGrupoNaM(principales_distintos, objetos_distintos)

        # Normalizar las colecciones a tuplas inmutables y los privilegios a
        # su forma canónica (mayúsculas), sin repetir. La dataclass es
        # inmutable (frozen): se normaliza con object.__setattr__.
        object.__setattr__(self, "principales", principales_distintos)
        object.__setattr__(self, "objetos", objetos_distintos)
        object.__setattr__(
            self,
            "privilegios",
            _SinRepetidos(
                NormalizarPrivilegio(privilegio, posicion)
                for posicion, privilegio in enumerate(lista_privilegios)
            ),
        )

        # Límite de ítems: sobre las combinaciones distintas, antes de generar
        # ningún ítem.
        ValidarLimiteItems(self.CantidadDeItems(), self.limite_items)

    def NormalizarAItems(self):
        """Produce los ítems atómicos del lote en orden de entrada determinístico.

        Recorre los principals en su orden de entrada, dentro de cada uno los
        objetos y, dentro de cada objeto, los privilegios (spec
        `batch-grant-operations` - "Normalización de lotes a ítems
        atómicos"). Para 1 a N el recorrido es objeto → privilegio y para N a 1
        principal → privilegio, como hasta ahora; el lote degenerado (1
        principal, 1 objeto) produce los mismos ítems que la solicitud 1 a 1
        equivalente. Los conjuntos ya no tienen repetidos (constructor), por lo
        que cada combinación aparece una sola vez.

        Returns:
            list[ItemGrant]: ítems atómicos en orden determinístico.
        """
        return [
            ItemGrant(
                principal=principal,
                privilegio=privilegio,
                objeto=objeto,
            )
            for principal in self.principales
            for objeto in self.objetos
            for privilegio in self.privilegios
        ]

    def CantidadDeItems(self):
        """Cantidad de ítems que produce la normalización, sin generarlos.

        Returns:
            int: principals × objetos × privilegios distintos.
        """
        return len(self.principales) * len(self.objetos) * len(self.privilegios)


@dataclass(frozen=True)
class SolicitudGrant:
    """Solicitud de otorgamiento de privilegios con cardinalidad 1 a 1.

    Forma aceptada (spec `grant-domain-model`): exactamente un principal, uno
    o más privilegios y un objeto. Las cardinalidades 1 a N, N a 1 y N a M de
    un mismo grupo de tipos se procesan como lote (`SolicitudLoteGrant`); una
    solicitud N a M que mezcla grupos de tipos se rechaza nombrando los tipos
    (change `fronted-mejorado-seleccion`).

    Attributes:
        principal (Principal): entidad que recibe los privilegios.
        privilegios (tuple[str, ...]): privilegios en forma canónica
            (mayúsculas), en el orden recibido.
        objeto (ObjetoSecurable): objeto sobre el que se otorgan.
    """

    principal: Principal
    privilegios: tuple
    objeto: ObjetoSecurable

    def __post_init__(self):
        """Valida la forma de la solicitud al construirla.

        Raises:
            ErrorDominio: si el principal o el objeto no son del tipo
                esperado, o si la lista de privilegios está vacía o contiene
                un privilegio inválido.
        """
        if not isinstance(self.principal, Principal):
            raise ErrorDominio(
                "El principal de la solicitud debe ser una instancia de "
                f"Principal; se recibió {type(self.principal).__name__}."
            )
        if not isinstance(self.objeto, ObjetoSecurable):
            raise ErrorDominio(
                "El objeto de la solicitud debe ser una instancia de "
                f"ObjetoSecurable; se recibió {type(self.objeto).__name__}."
            )

        privilegios_recibidos = list(self.privilegios)
        if not privilegios_recibidos:
            raise ErrorDominio(
                "La solicitud de grant requiere al menos un privilegio; "
                "se recibió una lista de privilegios vacía."
            )

        privilegios_normalizados = tuple(
            NormalizarPrivilegio(privilegio, posicion)
            for posicion, privilegio in enumerate(privilegios_recibidos)
        )
        # La dataclass es inmutable (frozen): se normaliza con __setattr__.
        object.__setattr__(self, "privilegios", privilegios_normalizados)

    @classmethod
    def Crear(cls, principal, privilegios, objeto):
        """Fábrica de una solicitud 1 a 1 con validación de forma.

        Args:
            principal (Principal): entidad que recibe los privilegios.
            privilegios (list[str] | tuple[str, ...]): uno o más privilegios.
            objeto (ObjetoSecurable): objeto sobre el que se otorgan.

        Returns:
            SolicitudGrant: solicitud validada y lista para procesar.

        Raises:
            ErrorDominio: si la forma de la solicitud es inválida.
        """
        return cls(
            principal=principal, privilegios=tuple(privilegios), objeto=objeto
        )

    @classmethod
    def CrearDesdeConjuntos(cls, principales, privilegios, objetos):
        """Valida la cardinalidad recibida y crea la solicitud 1 a 1.

        Esta fábrica es el punto de entrada explícito de validación de
        cardinalidad (spec: rechazo antes de cualquier ejecución):

        - N a M que mezcla grupos de tipos de objeto: se rechaza con un
          mensaje que nombra los tipos (change `fronted-mejorado-seleccion`).
        - 1 a N, N a 1 o N a M de un mismo grupo: no son una solicitud 1 a 1;
          se rechazan indicando que se procesan como lote mediante
          `SolicitudLoteGrant`.
        - 1 a 1: se acepta y se devuelve la solicitud.

        Args:
            principales (list[Principal]): principals recibidos.
            privilegios (list[str]): privilegios recibidos.
            objetos (list[ObjetoSecurable]): objetos recibidos.

        Returns:
            SolicitudGrant: solicitud 1 a 1 validada.

        Raises:
            ErrorDominio: si la cardinalidad no es 1 a 1, o si los conjuntos
                recibidos están vacíos.
        """
        lista_principales = list(principales)
        lista_objetos = list(objetos)

        if not lista_principales:
            raise ErrorDominio(
                "La solicitud de grant requiere al menos un principal; "
                "se recibió una lista de principales vacía."
            )
        if not lista_objetos:
            raise ErrorDominio(
                "La solicitud de grant requiere al menos un objeto; "
                "se recibió una lista de objetos vacía."
            )

        varios_principales = len(lista_principales) > 1
        varios_objetos = len(lista_objetos) > 1

        # Cardinalidad N a M: un único grupo de tipos de objeto.
        ValidarUnicoGrupoNaM(lista_principales, lista_objetos)

        # Cardinalidades 1 a N, N a 1 y N a M de un mismo grupo: se procesan
        # como un lote normalizado a ítems atómicos, no como solicitud 1 a 1.
        if varios_principales or varios_objetos:
            raise ErrorDominio(
                "La cardinalidad de una solicitud de grant es 1 a 1 (un "
                "principal, uno o más privilegios, un objeto). Las "
                "cardinalidades 1 a N, N a 1 y N a M de un mismo tipo de "
                "objeto se procesan como lotes mediante SolicitudLoteGrant."
            )

        return cls.Crear(
            principal=lista_principales[0],
            privilegios=privilegios,
            objeto=lista_objetos[0],
        )


@dataclass(frozen=True)
class ResultadoItem:
    """Resultado del procesamiento de un ítem de grant (spec `grant-domain-model`).

    Cada ítem procesado produce exactamente un resultado con su estado final
    (otorgado, revocado, fallido o privilegios insuficientes) y, cuando aplica, el
    detalle del error o la causa que lo provocó. Es la unidad del reporte del
    pipeline (ver spec `grant-pipeline`).

    Attributes:
        item (ItemGrant): ítem procesado al que pertenece este resultado.
        estado (EstadoItem): estado final del ítem.
        detalle (str | None): detalle del error (FALLIDO) o causa
            (PRIVILEGIOS_INSUFICIENTES); None cuando el ítem fue otorgado.
    """

    item: ItemGrant
    estado: EstadoItem
    detalle: Optional[str]

    def __post_init__(self):
        """Valida el resultado al construirlo.

        Raises:
            ErrorDominio: si el ítem no es un `ItemGrant`, si el estado no
                pertenece a `EstadoItem`, o si falta el detalle obligatorio de
                un estado FALLIDO o PRIVILEGIOS_INSUFICIENTES.
        """
        if not isinstance(self.item, ItemGrant):
            raise ErrorDominio(
                "El resultado por ítem debe referenciar una instancia de "
                f"ItemGrant; se recibió {type(self.item).__name__}."
            )

        # La dataclass es inmutable (frozen): se normaliza con __setattr__.
        object.__setattr__(self, "estado", self._NormalizarEstado(self.estado))
        object.__setattr__(self, "detalle", self._NormalizarDetalle(self.detalle))

        # El detalle es obligatorio en los estados que explican un problema.
        if self.estado is EstadoItem.FALLIDO and not self.detalle:
            raise ErrorDominio(
                "Un resultado FALLIDO requiere el detalle del error ocurrido."
            )
        if self.estado is EstadoItem.PRIVILEGIOS_INSUFICIENTES and not self.detalle:
            raise ErrorDominio(
                "Un resultado PRIVILEGIOS_INSUFICIENTES requiere la causa que "
                "lo provocó."
            )

    def _NormalizarEstado(self, estado_recibido):
        """Convierte el estado recibido en un miembro de `EstadoItem`.

        Args:
            estado_recibido (EstadoItem | str): estado recibido.

        Returns:
            EstadoItem: miembro normalizado de la enumeración.

        Raises:
            ErrorDominio: si el estado no pertenece a la enumeración.
        """
        if isinstance(estado_recibido, EstadoItem):
            return estado_recibido

        try:
            return EstadoItem(estado_recibido)
        except ValueError:
            valores_validos = ", ".join(ListarValoresDeEnumeracion(EstadoItem))
            raise ErrorDominio(
                f"Estado de resultado no soportado: se recibió "
                f"{estado_recibido!r}. Los estados válidos de EstadoItem son: "
                f"{valores_validos}."
            ) from None

    def _NormalizarDetalle(self, detalle_recibido):
        """Normaliza el detalle del resultado a texto recortado o None.

        Args:
            detalle_recibido (str | None): detalle recibido.

        Returns:
            str | None: detalle recortado, o None si no se informó detalle.
        """
        if detalle_recibido is None:
            return None

        if not isinstance(detalle_recibido, str):
            raise ErrorDominio(
                "El detalle del resultado debe ser texto; "
                f"se recibió {type(detalle_recibido).__name__}."
            )

        detalle_recortado = detalle_recibido.strip()
        return detalle_recortado or None

    @classmethod
    def Otorgado(cls, item, detalle=None):
        """Fábrica de un resultado de ítem otorgado.

        Args:
            item (ItemGrant): ítem otorgado.
            detalle (str | None): detalle opcional (por ejemplo, la
                confirmación de la verificación posterior al grant).

        Returns:
            ResultadoItem: resultado con estado OTORGADO.
        """
        return cls(item=item, estado=EstadoItem.OTORGADO, detalle=detalle)

    @classmethod
    def Revocado(cls, item, detalle=None):
        """Fábrica de un resultado de ítem revocado (change `fronted-mejorado-revocar`).

        Args:
            item (ItemGrant): ítem cuyo privilegio se retiró.
            detalle (str | None): detalle opcional (por ejemplo, la
                confirmación de la verificación posterior).

        Returns:
            ResultadoItem: resultado con estado REVOCADO.
        """
        return cls(item=item, estado=EstadoItem.REVOCADO, detalle=detalle)

    @classmethod
    def Fallido(cls, item, detalle):
        """Fábrica de un resultado de ítem fallido.

        Args:
            item (ItemGrant): ítem que falló.
            detalle (str): detalle del error ocurrido (obligatorio).

        Returns:
            ResultadoItem: resultado con estado FALLIDO y su detalle.

        Raises:
            ErrorDominio: si el detalle está vacío.
        """
        if detalle is None or not str(detalle).strip():
            raise ErrorDominio(
                "Un resultado fallido requiere el detalle del error ocurrido "
                "(detalle vacío)."
            )
        return cls(item=item, estado=EstadoItem.FALLIDO, detalle=detalle)

    @classmethod
    def PrivilegiosInsuficientes(cls, item, causa):
        """Fábrica de un resultado por privilegios insuficientes del ejecutor.

        Args:
            item (ItemGrant): ítem que no se pudo otorgar.
            causa (str): causa del bloqueo (obligatoria), por ejemplo la
                respuesta PERMISSION_DENIED del sistema externo.

        Returns:
            ResultadoItem: resultado con estado PRIVILEGIOS_INSUFICIENTES.

        Raises:
            ErrorDominio: si la causa está vacía.
        """
        if causa is None or not str(causa).strip():
            raise ErrorDominio(
                "Un resultado por privilegios insuficientes requiere la causa "
                "que lo provocó (causa vacía)."
            )
        return cls(
            item=item,
            estado=EstadoItem.PRIVILEGIOS_INSUFICIENTES,
            detalle=causa,
        )
