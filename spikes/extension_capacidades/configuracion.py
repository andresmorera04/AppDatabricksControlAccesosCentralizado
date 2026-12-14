"""Cargador de la configuración del spike de extensión de capacidades (design.md D2).

Las sondas no embeben ningún valor: tamaños de muestra, duraciones de la sonda
de corte, margen de S1, nombres de los objetos de prueba y bibliotecas
candidatas salen de `configuracion_spike.json`, junto a este módulo. Si falta
un atributo obligatorio, la carga falla con un mensaje que nombra la ruta
completa del atributo y el archivo, para que la causa sea evidente.
"""

import json
from pathlib import Path
from types import MappingProxyType

# Archivo de configuración por defecto, derivado de la ubicación de este módulo.
RUTA_CONFIGURACION_POR_DEFECTO = Path(__file__).resolve().parent / "configuracion_spike.json"

# Separador de las rutas de atributos anidados (`s1.margen_corte`).
SEPARADOR_RUTA = "."

# Atributos que toda sonda puede necesitar. Se validan al cargar, de modo que
# un archivo incompleto falla antes de crear ningún objeto en el workspace.
ATRIBUTOS_OBLIGATORIOS = (
    "identificador_spike",
    "directorio_resultados",
    "perfiles.primario",
    "perfiles.azure",
    "catalogo_por_perfil",
    "beneficiario_prueba_por_perfil",
    "beneficiario_plano_control_por_perfil",
    "variable_entorno_secreto_sp_restringido",
    "warehouse_por_perfil",
    "sp_restringido_por_perfil",
    "objetos_prueba.prefijo_esquema",
    "objetos_prueba.prefijo_catalogo_desechable",
    "objetos_prueba.tabla_delta",
    "objetos_prueba.streaming_table",
    "objetos_prueba.vista_materializada",
    "objetos_prueba.funcion_filtro",
    "objetos_prueba.funcion_mascara",
    "objetos_prueba.funcion_sin_execute",
    "objetos_prueba.prefijo_tabla_tiempos",
    "objetos_prueba.prefijo_politica",
    "s1.cantidad_items_muestra",
    "s1.cantidad_objetos_clasificacion",
    "s1.items_proyeccion",
    "s1.margen_corte",
    "s1.privilegio_plano_datos",
    "s1.nombre_warehouse_plano_control",
    "s1.nivel_permiso_plano_control",
    "s1.duraciones_sonda_corte_segundos",
    "s1.segundos_holgura_cliente_corte",
    "app_spike.directorio",
    "app_spike.nombre_app",
    "app_spike.ruta_sonda_retencion",
    "s4.ruta_ciclo_sql_obo",
    "s2.directorio_excel",
    "s2.columnas_formato",
    "s2.nombre_columna_motivo",
    "s2.filas_archivo_grande",
    "s2.maximo_finalistas",
    "s2.candidatas",
    "s3.etiqueta_gobernada.clave",
    "s3.etiqueta_gobernada.valor",
    "s3.columna_enmascarada",
    "s3.columna_filtro",
    "s3.principal_politica",
    "s3.maximo_principales_sonda_cuota",
    "s3.maximo_condiciones_sonda_cuota",
    "s4.sufijo_politica_sdk",
    "s4.sufijo_politica_obo",
    "s4.ruta_sondas_obo",
)


class ErrorConfiguracionSpike(Exception):
    """La configuración del spike no existe, no es JSON o está incompleta."""


def _Congelar(valor):
    """Copia de solo lectura: diccionarios inmutables y listas como tuplas."""
    if isinstance(valor, dict):
        return MappingProxyType({clave: _Congelar(interno) for clave, interno in valor.items()})
    if isinstance(valor, list):
        return tuple(_Congelar(interno) for interno in valor)
    return valor


class ConfiguracionSpikeExtension:
    """Configuración de solo lectura de las sondas del spike.

    Attributes:
        ruta (Path): archivo del que se cargó la configuración.
    """

    def __init__(self, ruta, valores):
        self.ruta = ruta
        self._valores = _Congelar(valores)

    @classmethod
    def Cargar(cls, ruta=None):
        """Lee y valida el archivo de configuración.

        Args:
            ruta (Path | str | None): archivo a leer; por defecto, el del spike.

        Returns:
            ConfiguracionSpikeExtension: configuración validada.

        Raises:
            ErrorConfiguracionSpike: si el archivo no existe, no es un objeto
                JSON válido o le falta un atributo obligatorio.
        """
        ruta = Path(ruta) if ruta is not None else RUTA_CONFIGURACION_POR_DEFECTO
        try:
            texto = ruta.read_text(encoding="utf-8")
        except FileNotFoundError as excepcion:
            raise ErrorConfiguracionSpike(f"No existe el archivo de configuración del spike: {ruta}") from excepcion
        try:
            valores = json.loads(texto)
        except json.JSONDecodeError as excepcion:
            raise ErrorConfiguracionSpike(
                f"El archivo de configuración del spike no es un JSON válido ({ruta}): {excepcion}"
            ) from excepcion
        if not isinstance(valores, dict):
            raise ErrorConfiguracionSpike(f"La raíz del archivo de configuración del spike debe ser un objeto: {ruta}")

        configuracion = cls(ruta, valores)
        for ruta_atributo in ATRIBUTOS_OBLIGATORIOS:
            configuracion.Obtener(ruta_atributo)
        return configuracion

    def Obtener(self, ruta_atributo):
        """Valor de un atributo, indicado con una ruta de puntos.

        Args:
            ruta_atributo (str): por ejemplo, `s1.margen_corte`.

        Returns:
            object: el valor (diccionarios y listas, de solo lectura).

        Raises:
            ErrorConfiguracionSpike: si el atributo no existe.
        """
        actual = self._valores
        for parte in ruta_atributo.split(SEPARADOR_RUTA):
            try:
                actual = actual[parte]
            except (KeyError, TypeError) as excepcion:
                raise ErrorConfiguracionSpike(
                    f"Falta el atributo obligatorio '{ruta_atributo}' en la configuración del spike ({self.ruta})."
                ) from excepcion
        return actual
