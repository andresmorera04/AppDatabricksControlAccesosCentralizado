"""Lectura y validación de la marca visual (capability `ui-branding`, tarea 4.2).

Change `fronted-mejorado-base`, design.md D7. La marca visual vive en el
atributo `marca_visual` de `config/app_properties.json`:

- `nombre_aplicacion`: nombre visible; también es el respaldo del logo.
- `descripcion_aplicacion` (opcional): frase del menú principal que explica
  para qué sirve la aplicación.
- `paleta_colores`: lista de uno o varios elementos `{rol, color}`; el rol
  `primario` es obligatorio y el orden no altera el resultado.
- `tipografia`: lista de uno o varios elementos `{rol, familia, origen?}`; el
  rol `cuerpo` es obligatorio.
- `logo` (opcional, único): `{referencia, texto_alternativo?,
  tamano_maximo_bytes}`; la referencia es una URL `https`, una ruta de
  Volumes o una ubicación `abfss`.

La validación es estricta y sin valores parciales: el primer dato inválido
produce `ErrorConfiguracionMarca` con el atributo y el motivo, y no se
construye ninguna configuración. El resultado es inmutable.
"""

import re
from dataclasses import dataclass
from types import MappingProxyType

from control_accesos.marca.errores import ErrorConfiguracionMarca

# Atributo del archivo de propiedades que contiene la marca visual.
ATRIBUTO_MARCA_VISUAL = "marca_visual"

# Roles de color admitidos y obligatorios (spec `ui-branding`, «Paleta de
# colores como lista con roles»). El orden fija el orden de los mensajes.
ROLES_COLOR_ADMITIDOS = (
    "primario",
    "secundario",
    "acento",
    "fondo",
    "superficie",
    "texto",
    "exito",
    "advertencia",
    "error",
)
ROLES_COLOR_OBLIGATORIOS = ("primario",)

# Roles tipográficos admitidos y obligatorios (spec `ui-branding`,
# «Tipografía como lista con roles»).
ROLES_TIPOGRAFIA_ADMITIDOS = ("cuerpo", "titulos", "monoespaciada")
ROLES_TIPOGRAFIA_OBLIGATORIOS = ("cuerpo",)

# Origen de una familia: incluida en el frontend compilado o instalada en el
# equipo del usuario. Informativo para la interfaz.
ORIGENES_TIPOGRAFIA_ADMITIDOS = ("empaquetada", "sistema")

# Color hexadecimal admitido: #RGB o #RRGGBB.
PATRON_COLOR_HEXADECIMAL = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

# Caracteres que no pueden aparecer en el nombre de una familia: la familia se
# aplica como variable de estilo y estos caracteres permitirían cerrar la
# declaración o inyectar otras (comillas, punto y coma, llaves, ángulos y
# barra invertida).
CARACTERES_PROHIBIDOS_FAMILIA = set("\"';{}<>\\")

# Prefijos de las referencias de logo admitidas y el tipo que les corresponde.
TIPOS_REFERENCIA_LOGO = (
    ("https://", "remoto"),
    ("/Volumes/", "volumen"),
    ("abfss://", "abfss"),
)


@dataclass(frozen=True)
class ReferenciaLogo:
    """Logo único de la marca.

    Attributes:
        referencia (str): URL `https`, ruta de Volumes o ubicación `abfss`.
        tipo (str): `remoto`, `volumen` o `abfss`, derivado de la referencia.
        texto_alternativo (str): texto alternativo de la imagen.
        tamano_maximo_bytes (int): tamaño máximo admitido del archivo.
    """

    referencia: str
    tipo: str
    texto_alternativo: str
    tamano_maximo_bytes: int


@dataclass(frozen=True)
class ConfiguracionMarca:
    """Marca visual validada e inmutable.

    Attributes:
        nombre_aplicacion (str): nombre visible de la aplicación.
        descripcion_aplicacion (str | None): descripción del menú principal.
        colores (Mapping[str, str]): rol -> color hexadecimal normalizado
            (#RRGGBB en mayúsculas), solo de los roles declarados.
        familias (Mapping[str, str]): rol -> familia, solo de los declarados.
        origenes (Mapping[str, str | None]): rol -> origen declarado.
        logo (ReferenciaLogo | None): logo, si se declaró.
    """

    nombre_aplicacion: str
    descripcion_aplicacion: str | None
    colores: MappingProxyType
    familias: MappingProxyType
    origenes: MappingProxyType
    logo: ReferenciaLogo | None

    def __eq__(self, otra):
        """Dos marcas son iguales si declaran exactamente los mismos valores."""
        if not isinstance(otra, ConfiguracionMarca):
            return NotImplemented
        return (
            self.nombre_aplicacion == otra.nombre_aplicacion
            and self.descripcion_aplicacion == otra.descripcion_aplicacion
            and dict(self.colores) == dict(otra.colores)
            and dict(self.familias) == dict(otra.familias)
            and dict(self.origenes) == dict(otra.origenes)
            and self.logo == otra.logo
        )

    __hash__ = None

    def ColorDeclarado(self, rol):
        """Color declarado para un rol, o None si no se declaró."""
        return self.colores.get(rol)

    def FamiliaDeclarada(self, rol):
        """Familia declarada para un rol tipográfico, o None si no se declaró."""
        return self.familias.get(rol)

    @classmethod
    def DesdeConfiguracion(cls, configuracion):
        """Lee y valida la marca del atributo `marca_visual` de la configuración.

        Args:
            configuracion (ConfiguracionApp): configuración cargada.

        Returns:
            ConfiguracionMarca: marca validada.

        Raises:
            ErrorAtributoConfiguracionAusente: si no existe `marca_visual`.
            ErrorConfiguracionMarca: si la marca no es válida.
        """
        return cls.DesdeDiccionario(
            configuracion.ObtenerAtributo(ATRIBUTO_MARCA_VISUAL)
        )

    @classmethod
    def DesdeDiccionario(cls, datos):
        """Valida la marca a partir de su objeto JSON ya leído.

        Args:
            datos (dict): contenido del atributo `marca_visual`.

        Returns:
            ConfiguracionMarca: marca validada.

        Raises:
            ErrorConfiguracionMarca: en el primer dato inválido, sin valores
                parciales.
        """
        if not isinstance(datos, dict):
            raise ErrorConfiguracionMarca(
                ATRIBUTO_MARCA_VISUAL,
                "debe ser un objeto con nombre_aplicacion, paleta_colores, "
                "tipografia y, opcionalmente, logo.",
            )

        nombre = _ValidarNombreAplicacion(datos.get("nombre_aplicacion"))
        descripcion = _ValidarDescripcion(datos.get("descripcion_aplicacion"))
        colores = _ValidarPaleta(datos.get("paleta_colores"))
        familias, origenes = _ValidarTipografia(datos.get("tipografia"))
        logo = (
            _ValidarLogo(datos["logo"], nombre) if "logo" in datos else None
        )

        return cls(
            nombre_aplicacion=nombre,
            descripcion_aplicacion=descripcion,
            colores=MappingProxyType(colores),
            familias=MappingProxyType(familias),
            origenes=MappingProxyType(origenes),
            logo=logo,
        )


def _Atributo(nombre):
    """Ruta completa de un atributo dentro de `marca_visual`."""
    return f"{ATRIBUTO_MARCA_VISUAL}.{nombre}"


def _ValidarNombreAplicacion(nombre):
    """Valida que el nombre de la aplicación sea un texto no vacío."""
    if not isinstance(nombre, str) or not nombre.strip():
        raise ErrorConfiguracionMarca(
            _Atributo("nombre_aplicacion"),
            "es obligatorio y debe ser un texto no vacío; es el respaldo "
            "visible cuando el logo no está disponible.",
        )
    return nombre.strip()


def _ValidarDescripcion(descripcion):
    """Valida la descripción opcional: ausente, o un texto no vacío."""
    if descripcion is None:
        return None
    if not isinstance(descripcion, str) or not descripcion.strip():
        raise ErrorConfiguracionMarca(
            _Atributo("descripcion_aplicacion"),
            "si se declara, debe ser un texto no vacío.",
        )
    return descripcion.strip()


def _ValidarListaConRoles(lista, atributo, roles_admitidos, roles_obligatorios):
    """Validaciones comunes de una lista de elementos con rol.

    Comprueba que sea una lista no vacía de objetos, que cada rol esté
    admitido y no se repita, y que estén los roles obligatorios.

    Returns:
        list[dict]: elementos de la lista, ya comprobados.
    """
    if not isinstance(lista, list):
        raise ErrorConfiguracionMarca(
            atributo, "debe declararse como una lista de elementos con rol."
        )
    if not lista:
        raise ErrorConfiguracionMarca(
            atributo, "la lista está vacía; debe declarar al menos un elemento."
        )

    vistos = set()
    for elemento in lista:
        if not isinstance(elemento, dict):
            raise ErrorConfiguracionMarca(
                atributo, f"cada elemento debe ser un objeto; se recibió {elemento!r}."
            )
        rol = elemento.get("rol")
        if rol not in roles_admitidos:
            raise ErrorConfiguracionMarca(
                atributo,
                f"el rol '{rol}' no está admitido. Roles admitidos: "
                f"{', '.join(roles_admitidos)}.",
            )
        if rol in vistos:
            raise ErrorConfiguracionMarca(
                atributo, f"el rol '{rol}' está repetido; cada rol se declara una sola vez."
            )
        vistos.add(rol)

    for rol in roles_obligatorios:
        if rol not in vistos:
            raise ErrorConfiguracionMarca(
                atributo, f"falta el rol obligatorio '{rol}'."
            )
    return lista


def _ValidarPaleta(lista):
    """Valida la paleta y devuelve rol -> color normalizado (#RRGGBB)."""
    atributo = _Atributo("paleta_colores")
    colores = {}
    for elemento in _ValidarListaConRoles(
        lista, atributo, ROLES_COLOR_ADMITIDOS, ROLES_COLOR_OBLIGATORIOS
    ):
        rol, color = elemento["rol"], elemento.get("color")
        if not isinstance(color, str) or not PATRON_COLOR_HEXADECIMAL.match(color):
            raise ErrorConfiguracionMarca(
                atributo,
                f"el color del rol '{rol}' no es un valor hexadecimal válido "
                f"(#RGB o #RRGGBB); se recibió '{color}'.",
            )
        colores[rol] = NormalizarColor(color)
    return colores


def _ValidarTipografia(lista):
    """Valida la tipografía y devuelve (rol -> familia, rol -> origen)."""
    atributo = _Atributo("tipografia")
    familias, origenes = {}, {}
    for elemento in _ValidarListaConRoles(
        lista, atributo, ROLES_TIPOGRAFIA_ADMITIDOS, ROLES_TIPOGRAFIA_OBLIGATORIOS
    ):
        rol, familia = elemento["rol"], elemento.get("familia")
        if (
            not isinstance(familia, str)
            or not familia.strip()
            or CARACTERES_PROHIBIDOS_FAMILIA.intersection(familia)
        ):
            raise ErrorConfiguracionMarca(
                atributo,
                f"la familia del rol '{rol}' debe ser un nombre no vacío sin "
                f"comillas, punto y coma, llaves ni barras; se recibió '{familia}'.",
            )
        origen = elemento.get("origen")
        if origen is not None and origen not in ORIGENES_TIPOGRAFIA_ADMITIDOS:
            raise ErrorConfiguracionMarca(
                atributo,
                f"el origen '{origen}' del rol '{rol}' no está admitido. "
                f"Orígenes admitidos: {', '.join(ORIGENES_TIPOGRAFIA_ADMITIDOS)}.",
            )
        familias[rol] = familia.strip()
        origenes[rol] = origen
    return familias, origenes


def _ValidarLogo(datos, nombre_aplicacion):
    """Valida el logo único y devuelve su referencia."""
    atributo = _Atributo("logo")
    if isinstance(datos, list):
        raise ErrorConfiguracionMarca(
            atributo,
            "el logo es único: debe declararse como un objeto, no como una lista.",
        )
    if not isinstance(datos, dict):
        raise ErrorConfiguracionMarca(
            atributo, "debe ser un objeto con referencia y tamano_maximo_bytes."
        )

    referencia = datos.get("referencia")
    tipo = next(
        (
            tipo
            for prefijo, tipo in TIPOS_REFERENCIA_LOGO
            if isinstance(referencia, str) and referencia.startswith(prefijo)
            and len(referencia) > len(prefijo)
        ),
        None,
    )
    if tipo is None:
        raise ErrorConfiguracionMarca(
            atributo,
            f"la referencia '{referencia}' no está admitida: use una URL "
            "https, una ruta de Volumes (/Volumes/...) o una ubicación abfss.",
        )

    tamano = datos.get("tamano_maximo_bytes")
    if isinstance(tamano, bool) or not isinstance(tamano, int) or tamano <= 0:
        raise ErrorConfiguracionMarca(
            atributo,
            f"tamano_maximo_bytes debe ser un entero positivo; se recibió '{tamano}'.",
        )

    texto = datos.get("texto_alternativo")
    if texto is not None and (not isinstance(texto, str) or not texto.strip()):
        raise ErrorConfiguracionMarca(
            atributo, "texto_alternativo, si se declara, debe ser un texto no vacío."
        )

    return ReferenciaLogo(
        referencia=referencia,
        tipo=tipo,
        texto_alternativo=texto.strip() if texto else nombre_aplicacion,
        tamano_maximo_bytes=tamano,
    )


def NormalizarColor(color):
    """Normaliza un color hexadecimal a #RRGGBB en mayúsculas.

    Args:
        color (str): color #RGB o #RRGGBB ya validado.

    Returns:
        str: color de seis dígitos en mayúsculas.
    """
    digitos = color[1:]
    if len(digitos) == 3:
        digitos = "".join(caracter * 2 for caracter in digitos)
    return f"#{digitos.upper()}"
