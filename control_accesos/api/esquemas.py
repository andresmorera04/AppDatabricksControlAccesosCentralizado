"""Contrato del API de otorgamiento (change `fronted-mejorado-base`, tarea 6.1).

Spec `app-web-api`, «Validación de las entradas en el servidor» y
«Estabilidad del contrato para la interfaz»; design.md D3 y D11.

- Campos en snake_case y en español, tal como los consume la interfaz.
- Validación autoritativa en el servidor: no se admiten campos de más, los
  tipos deben pertenecer a las enumeraciones del dominio, los conjuntos
  obligatorios no pueden estar vacíos y los identificadores no pueden estar
  en blanco.
- Los límites de tamaño y cantidad salen de `limites_entrada` en el archivo
  de propiedades y se comprueban con `ValidarLimites`, que devuelve los
  errores con la misma forma (`campo`, `motivo`) que las validaciones.

La interfaz no es una frontera de confianza: cualquier cliente que llegue al
API pasa por estas mismas reglas.
"""

from dataclasses import dataclass
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto, TipoObjeto, TipoPrincipal
from control_accesos.dominio.modelos import ObjetoSecurable, Principal

# Atributo del archivo de propiedades con los límites de entrada.
ATRIBUTO_LIMITES_ENTRADA = "limites_entrada"

# Tipos admitidos, derivados de las enumeraciones del dominio.
TipoPrincipalEntrada = Literal[tuple(tipo.value for tipo in TipoPrincipal)]
# Atributo de configuración del tope de ítems de una solicitud.
ATRIBUTO_LIMITE_ITEMS_POR_LOTE = "limite_items_por_lote"

TipoObjetoEntrada = Literal[tuple(tipo.value for tipo in TipoObjeto)]

# Grupos de tipo de objeto admitidos (change `fronted-mejorado-seleccion`, D3).
GrupoTipoObjetoEntrada = Literal[tuple(grupo.value for grupo in GrupoTipoObjeto)]


class _Contrato(BaseModel):
    """Base del contrato: sin campos de más y sin espacios exteriores."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _TextoNoVacio(valor):
    """Rechaza textos vacíos o en blanco (ya recortados)."""
    if not valor:
        raise ValueError("no puede estar vacío")
    return valor


class PrincipalEntrada(_Contrato):
    """Principal elegido por el usuario."""

    tipo: TipoPrincipalEntrada
    identificador: str

    _validar_identificador = field_validator("identificador")(_TextoNoVacio)


class ObjetoEntrada(_Contrato):
    """Objeto elegido por el usuario, con su tipo real.

    `nombre` es el nombre legible que la API devuelve para los objetos del
    plano de control (tarea 7.11): se acepta para que el cliente pueda
    reenviar el objeto tal como lo recibió, pero se ignora; la identidad del
    objeto es su tipo y su identificador.
    """

    tipo: TipoObjetoEntrada
    identificador: str
    nombre: Optional[str] = None

    _validar_identificador = field_validator("identificador")(_TextoNoVacio)


class SeleccionGrant(_Contrato):
    """Selección completa de una solicitud de otorgamiento."""

    principales: list[PrincipalEntrada] = Field(min_length=1)
    objetos: list[ObjetoEntrada] = Field(min_length=1)
    privilegios: list[str] = Field(min_length=1)

    @field_validator("privilegios")
    @classmethod
    def _PrivilegiosNoVacios(cls, privilegios):
        """Cada privilegio debe ser un texto no vacío."""
        if any(not privilegio.strip() for privilegio in privilegios):
            raise ValueError("ningún privilegio puede estar vacío")
        return [privilegio.strip() for privilegio in privilegios]

    def ADominio(self):
        """Convierte la selección a los modelos del dominio.

        Returns:
            tuple: (principals, objetos, privilegios) como tuplas del dominio.
        """
        return (
            tuple(
                Principal(identificador=p.identificador, tipo=TipoPrincipal(p.tipo))
                for p in self.principales
            ),
            tuple(
                ObjetoSecurable(identificador=o.identificador, tipo=TipoObjeto(o.tipo))
                for o in self.objetos
            ),
            tuple(self.privilegios),
        )


class SolicitudResolucionPrincipales(_Contrato):
    """Nombres de principals a resolver (change `fronted-mejorado-seleccion`)."""

    nombres: list[str]


class SolicitudResolucionObjetos(_Contrato):
    """Grupo de tipo y nombres de objetos a resolver (change `fronted-mejorado-seleccion`)."""

    grupo: GrupoTipoObjetoEntrada
    nombres: list[str]


class SolicitudResolucionObjetosSinTipo(_Contrato):
    """Nombres de objetos a resolver sin indicar su tipo (change `fronted-mejorado-revocar`)."""

    nombres: list[str]


class SolicitudPrevisualizacion(_Contrato):
    """Petición de previsualización."""

    seleccion: SeleccionGrant


class SolicitudConfirmacion(_Contrato):
    """Petición de confirmación de una previsualización vigente."""

    id_previsualizacion: str
    seleccion: SeleccionGrant

    _validar_identificador = field_validator("id_previsualizacion")(_TextoNoVacio)


class FilaSalida(BaseModel):
    """Fila de previsualización o de reporte (refleja `FilaPresentacion`)."""

    principal_identificador: str
    principal_tipo: str
    privilegio: str
    objeto_identificador: str
    objeto_tipo: str
    estado: str
    detalle: Optional[str] = None
    trazabilidad: list[str] = Field(default_factory=list)
    privilegio_requerido: Optional[str] = None
    privilegio_faltante: Optional[str] = None
    indicacion: Optional[str] = None
    motivo: Optional[str] = None
    principal_etiqueta: Optional[str] = None


@dataclass(frozen=True)
class LimitesEntrada:
    """Límites configurados de tamaño y cantidad de las entradas."""

    longitud_maxima_identificador: int
    maximo_elementos_por_lista: int
    # Tope de ítems de una solicitud (change `fronted-mejorado-seleccion`, D9);
    # None no lo aplica en el API.
    limite_items_por_lote: Optional[int] = None

    @classmethod
    def DesdeConfiguracion(cls, configuracion):
        """Lee los límites de `limites_entrada` y `limite_items_por_lote`."""
        datos = configuracion.ObtenerAtributo(ATRIBUTO_LIMITES_ENTRADA)
        return cls(
            longitud_maxima_identificador=int(datos["longitud_maxima_identificador"]),
            maximo_elementos_por_lista=int(datos["maximo_elementos_por_lista"]),
            limite_items_por_lote=configuracion.ObtenerAtributo(ATRIBUTO_LIMITE_ITEMS_POR_LOTE),
        )


def ValidarLimites(seleccion, limites):
    """Comprueba la selección contra los límites configurados.

    Args:
        seleccion (SeleccionGrant): selección ya validada en su forma.
        limites (LimitesEntrada): límites de la configuración.

    Returns:
        list[dict]: errores `{campo, motivo}`; vacía si cumple.
    """
    errores = []
    for nombre in ("principales", "objetos", "privilegios"):
        cantidad = len(getattr(seleccion, nombre))
        if cantidad > limites.maximo_elementos_por_lista:
            errores.append(
                {
                    "campo": nombre,
                    "motivo": (
                        f"debe tener como máximo {limites.maximo_elementos_por_lista} elementos"
                        f" y se recibieron {cantidad}"
                    ),
                }
            )
    for nombre in ("principales", "objetos"):
        for indice, elemento in enumerate(getattr(seleccion, nombre)):
            if len(elemento.identificador) > limites.longitud_maxima_identificador:
                errores.append(
                    {
                        "campo": f"{nombre}.{indice}.identificador",
                        "motivo": (
                            f"debe tener como máximo "
                            f"{limites.longitud_maxima_identificador} caracteres"
                        ),
                    }
                )
    for indice, privilegio in enumerate(seleccion.privilegios):
        if len(privilegio) > limites.longitud_maxima_identificador:
            errores.append(
                {
                    "campo": f"privilegios.{indice}",
                    "motivo": (
                        f"debe tener como máximo {limites.longitud_maxima_identificador} caracteres"
                    ),
                }
            )
    return errores


# ----------------------------------------------------------------------
# Inventario y revocación (change `fronted-mejorado-revocar`, design.md D7)
# ----------------------------------------------------------------------

# Planos que pueden pedirse por separado para la carga incremental.
PlanoEntrada = Literal["datos", "control"]


class SolicitudInventario(_Contrato):
    """Consulta del inventario: un principal, objetos, o ambos."""

    principal: Optional[PrincipalEntrada] = None
    objetos: list[ObjetoEntrada] = Field(default_factory=list)
    planos: list[PlanoEntrada] = Field(default_factory=lambda: ["datos", "control"], min_length=1)

    def ADominio(self):
        """Devuelve (principal | None, objetos) como modelos del dominio."""
        principal = None
        if self.principal is not None:
            principal = Principal(identificador=self.principal.identificador, tipo=TipoPrincipal(self.principal.tipo))
        objetos = tuple(ObjetoSecurable(identificador=o.identificador, tipo=TipoObjeto(o.tipo)) for o in self.objetos)
        return principal, objetos


def ValidarLimitesListas(listas, limites):
    """Comprueba cantidad e identificadores de listas de principals u objetos.

    Args:
        listas (dict[str, list]): nombre del campo -> elementos con `identificador`.
        limites (LimitesEntrada): límites de la configuración.

    Returns:
        list[dict]: errores `{campo, motivo}`; vacía si cumple.
    """
    errores = []
    for nombre, elementos in listas.items():
        if len(elementos) > limites.maximo_elementos_por_lista:
            errores.append(
                {
                    "campo": nombre,
                    "motivo": (
                        f"debe tener como máximo {limites.maximo_elementos_por_lista} elementos"
                        f" y se recibieron {len(elementos)}"
                    ),
                }
            )
        for indice, elemento in enumerate(elementos):
            if len(elemento.identificador) > limites.longitud_maxima_identificador:
                errores.append(
                    {
                        "campo": f"{nombre}.{indice}.identificador",
                        "motivo": f"debe tener como máximo {limites.longitud_maxima_identificador} caracteres",
                    }
                )
    return errores


class ItemRevocacionEntrada(_Contrato):
    """Privilegio directo a revocar: principal, privilegio y objeto."""

    principal: PrincipalEntrada
    privilegio: str
    objeto: ObjetoEntrada

    _validar_privilegio = field_validator("privilegio")(_TextoNoVacio)

    def ADominio(self):
        from control_accesos.dominio.modelos import ItemGrant

        return ItemGrant(
            principal=Principal(identificador=self.principal.identificador, tipo=TipoPrincipal(self.principal.tipo)),
            privilegio=self.privilegio,
            objeto=ObjetoSecurable(identificador=self.objeto.identificador, tipo=TipoObjeto(self.objeto.tipo)),
        )


class SolicitudClasificacionRevocacion(_Contrato):
    """Lote de revocación a clasificar."""

    items: list[ItemRevocacionEntrada] = Field(min_length=1)


class SolicitudConfirmacionRevocacion(_Contrato):
    """Confirmación de un lote de revocación clasificado."""

    id_confirmacion: str
    items: list[ItemRevocacionEntrada] = Field(min_length=1)

    _validar_identificador = field_validator("id_confirmacion")(_TextoNoVacio)


def ValidarLimitesItems(items, limites):
    """Longitud de los identificadores y privilegios de un lote de revocación.

    La cantidad de ítems la limita `limite_items_por_lote` en el pipeline.

    Args:
        items (list[ItemRevocacionEntrada]): ítems recibidos.
        limites (LimitesEntrada): límites de la configuración.

    Returns:
        list[dict]: errores `{campo, motivo}`; vacía si cumple.
    """
    maximo = limites.longitud_maxima_identificador
    motivo = f"debe tener como máximo {maximo} caracteres"
    errores = []
    for indice, item in enumerate(items):
        for campo, valor in (
            ("principal.identificador", item.principal.identificador),
            ("objeto.identificador", item.objeto.identificador),
            ("privilegio", item.privilegio),
        ):
            if len(valor) > maximo:
                errores.append({"campo": f"items.{indice}.{campo}", "motivo": motivo})
    return errores
