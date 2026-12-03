"""Formato de nombre exigido por grupo de tipos (change `fronted-mejorado-seleccion`, design.md D3).

Spec `name-resolution` - «Formato exigido por tipo de objeto». La cantidad de
partes se declara como dato en `FORMATO_POR_GRUPO` (no como lógica dispersa):

| Grupo | Partes | Forma |
|---|---|---|
| Tablas / Vistas, volumen, modelo de ML | 3 | `catalogo.esquema.objeto` |
| Esquema | 2 | `catalogo.esquema` |
| Catálogo, external location, connection y tipos del plano de control | 1 | nombre |
"""

from dataclasses import dataclass
from typing import Optional

from control_accesos.dominio.enumeraciones import GrupoTipoObjeto
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.seleccion.separacion import NombreNormalizado


@dataclass(frozen=True)
class FormatoNombre:
    """Formato de nombre de un grupo de tipos.

    Attributes:
        partes (int): cantidad de partes exigida.
        forma (str): descripción del formato para los mensajes y la interfaz.
    """

    partes: int
    forma: str


# Formas descritas una sola vez y reutilizadas por la tabla.
FORMATO_TRES_PARTES = FormatoNombre(partes=3, forma="catalogo.esquema.objeto")
FORMATO_DOS_PARTES = FormatoNombre(partes=2, forma="catalogo.esquema")
FORMATO_UNA_PARTE = FormatoNombre(partes=1, forma="nombre")

# Tabla declarativa grupo -> formato; cubre todos los grupos.
FORMATO_POR_GRUPO = {
    GrupoTipoObjeto.TABLAS_VISTAS: FORMATO_TRES_PARTES,
    GrupoTipoObjeto.VOLUMEN: FORMATO_TRES_PARTES,
    GrupoTipoObjeto.MODELO_ML: FORMATO_TRES_PARTES,
    GrupoTipoObjeto.ESQUEMA: FORMATO_DOS_PARTES,
    GrupoTipoObjeto.CATALOGO: FORMATO_UNA_PARTE,
    GrupoTipoObjeto.EXTERNAL_LOCATION: FORMATO_UNA_PARTE,
    GrupoTipoObjeto.CONNECTION: FORMATO_UNA_PARTE,
    GrupoTipoObjeto.COMPUTO_CLASICO: FORMATO_UNA_PARTE,
    GrupoTipoObjeto.COMPUTO_SERVERLESS: FORMATO_UNA_PARTE,
    GrupoTipoObjeto.SQL_WAREHOUSE: FORMATO_UNA_PARTE,
    GrupoTipoObjeto.DATABRICK_APP: FORMATO_UNA_PARTE,
    GrupoTipoObjeto.USO_TOKEN: FORMATO_UNA_PARTE,
}


def NormalizarGrupo(grupo):
    """Convierte el grupo recibido (miembro o valor en texto) en `GrupoTipoObjeto`.

    Raises:
        ErrorDominio: si el grupo no pertenece a la enumeración.
    """
    if isinstance(grupo, GrupoTipoObjeto):
        return grupo
    try:
        return GrupoTipoObjeto(grupo)
    except ValueError:
        validos = ", ".join(miembro.value for miembro in GrupoTipoObjeto)
        raise ErrorDominio(
            f"Grupo de tipos de objeto no soportado: se recibió {grupo!r}. "
            f"Los grupos válidos son: {validos}."
        ) from None


def FormatoDelGrupo(grupo):
    """Devuelve el formato de nombre declarado para un grupo de tipos.

    Args:
        grupo (GrupoTipoObjeto | str): grupo o su valor en texto.

    Returns:
        FormatoNombre: formato del grupo.
    """
    return FORMATO_POR_GRUPO[NormalizarGrupo(grupo)]


@dataclass(frozen=True)
class ResultadoFormato:
    """Resultado de validar el formato de un nombre.

    Attributes:
        nombre (NombreNormalizado): nombre normalizado según el formato.
        valido (bool): True si el nombre cumple el formato del grupo.
        formato_esperado (str): forma exigida por el grupo.
        motivo (str | None): explicación en español cuando no es válido.
    """

    nombre: NombreNormalizado
    valido: bool
    formato_esperado: str
    motivo: Optional[str] = None


class ValidadorFormato:
    """Valida que un nombre tenga el formato exigido por su grupo de tipos."""

    def __init__(self, normalizador):
        """Args:
            normalizador (NormalizadorNombres): normalizador configurado.
        """
        self._normalizador = normalizador

    def Validar(self, nombre, grupo):
        """Normaliza el nombre y comprueba su cantidad de partes.

        Args:
            nombre (str): nombre recibido.
            grupo (GrupoTipoObjeto | str): grupo de tipos de la selección.

        Returns:
            ResultadoFormato: resultado con el nombre normalizado y, si no es
                válido, el motivo y el formato esperado.
        """
        formato = FormatoDelGrupo(grupo)
        normalizado = self._normalizador.NormalizarObjeto(nombre, partes_esperadas=formato.partes)
        motivo = self._Motivo(normalizado, formato)
        return ResultadoFormato(
            nombre=normalizado,
            valido=motivo is None,
            formato_esperado=formato.forma,
            motivo=motivo,
        )

    @staticmethod
    def _Motivo(normalizado, formato):
        """Devuelve el motivo del formato inválido, o None si es válido."""
        if not normalizado.texto and len(normalizado.partes) == 1:
            return f"El nombre está vacío; se espera {formato.forma}."
        if len(normalizado.partes) != formato.partes:
            return (
                f"El nombre {normalizado.original.strip()!r} tiene "
                f"{len(normalizado.partes)} parte(s); se espera {formato.forma}."
            )
        if any(not parte for parte in normalizado.partes):
            return (
                f"El nombre {normalizado.original.strip()!r} tiene una parte "
                f"vacía; se espera {formato.forma}."
            )
        return None
