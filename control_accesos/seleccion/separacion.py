"""Separación y normalización de nombres (change `fronted-mejorado-seleccion`, design.md D2).

`SeparadorNombres` convierte un texto pegado o escrito en la lista de
elementos (un elemento por nombre) y `NormalizadorNombres` normaliza cada
nombre antes de comprobarlo. Ambos son la referencia autoritativa: el
navegador separa para pintar las fichas al instante, pero el servidor vuelve a
separar el texto original y su resultado es el que vale (design.md D1). Una
prueba de contrato comprueba que los dos producen los mismos elementos.

Acentos graves: un nombre (o una parte) entre acentos graves protege su
contenido; los separadores que contenga no separan. Un acento grave sin
cerrar protege hasta el final del texto, sin perder ni inventar caracteres.
"""

from dataclasses import dataclass

from control_accesos.seleccion.errores import ErrorSeleccionNombres

# Delimitador de identificadores (acento grave), como en Databricks SQL.
DELIMITADOR_IDENTIFICADOR = "`"


@dataclass(frozen=True)
class NombreNormalizado:
    """Nombre normalizado, listo para validar su formato y comprobarlo.

    Attributes:
        original (str): texto exactamente como llegó.
        partes (tuple[str, ...]): partes recortadas y sin acentos graves; un
            principal o un tipo de una sola parte tiene una única parte.
        texto (str): forma normalizada para mostrar (partes unidas por el
            separador canónico; una parte que contenga un separador conserva
            sus acentos graves).
        clave (str): forma de comparación sin distinguir mayúsculas; dos
            escrituras del mismo nombre comparten clave.
    """

    original: str
    partes: tuple
    texto: str
    clave: str


class SeparadorNombres:
    """Separa un texto en nombres según los separadores configurados."""

    def __init__(self, reglas):
        """Args:
            reglas (ReglasSeleccion): reglas de selección validadas.
        """
        self._reglas = reglas
        self._separadores = frozenset(reglas.separadores_de_elementos)

    def Separar(self, texto):
        """Devuelve los nombres distintos del texto, en su orden de aparición.

        Recorta los espacios exteriores de cada elemento, descarta los vacíos
        y conserva la primera escritura de los repetidos (comparación sin
        distinguir mayúsculas).

        Args:
            texto (str | None): texto escrito o pegado.

        Returns:
            list[str]: nombres distintos.

        Raises:
            ErrorSeleccionNombres: si los nombres distintos superan el máximo
                configurado; el mensaje indica el máximo y la cantidad.
        """
        elementos = _DividirFueraDeDelimitadores(texto or "", self._separadores)
        distintos = {}
        for elemento in elementos:
            recortado = elemento.strip()
            if recortado:
                distintos.setdefault(recortado.casefold(), recortado)
        nombres = list(distintos.values())
        maximo = self._reglas.maximo_nombres_por_pegado
        if len(nombres) > maximo:
            raise ErrorSeleccionNombres(
                f"Se recibieron {len(nombres)} nombres y el máximo por pegado es "
                f"{maximo}. Pegue los nombres en varias tandas."
            )
        return nombres


class NormalizadorNombres:
    """Normaliza nombres de objetos y de principals antes de comprobarlos."""

    def __init__(self, reglas):
        """Args:
            reglas (ReglasSeleccion): reglas de selección validadas.
        """
        self._reglas = reglas

    def NormalizarObjeto(self, nombre, partes_esperadas):
        """Normaliza el nombre de un objeto según la cantidad de partes de su tipo.

        Solo los tipos de varias partes interpretan los separadores de partes
        (y convierten la barra inclinada en punto); en un tipo de una sola
        parte el nombre se toma completo. Las partes vacías se conservan para
        que el validador de formato las rechace.

        Args:
            nombre (str): nombre recibido.
            partes_esperadas (int): partes del formato del tipo (1, 2 o 3).

        Returns:
            NombreNormalizado: nombre normalizado.
        """
        original = nombre if isinstance(nombre, str) else ""
        if partes_esperadas > 1:
            separadores = frozenset(self._reglas.separadores_de_partes)
            partes_crudas = _DividirFueraDeDelimitadores(original.strip(), separadores)
        else:
            partes_crudas = [original.strip()]
        partes = tuple(_QuitarDelimitadores(parte.strip()) for parte in partes_crudas)
        canonico = self._reglas.separador_canonico_de_partes
        texto = canonico.join(self._ParteParaMostrar(parte) for parte in partes) if partes_esperadas > 1 else partes[0]
        return NombreNormalizado(
            original=original,
            partes=partes,
            texto=texto,
            clave=canonico.join(parte.casefold() for parte in partes),
        )

    def NormalizarPrincipal(self, nombre):
        """Normaliza el nombre de un principal: completo, sin separar partes.

        Args:
            nombre (str): correo, nombre de grupo, Client Id o nombre para
                mostrar de un service principal.

        Returns:
            NombreNormalizado: nombre con una única parte.
        """
        original = nombre if isinstance(nombre, str) else ""
        texto = original.strip()
        return NombreNormalizado(original=original, partes=(texto,), texto=texto, clave=texto.casefold())

    def _ParteParaMostrar(self, parte):
        """Delimita con acentos graves la parte que contiene un separador o un acento grave."""
        if DELIMITADOR_IDENTIFICADOR in parte or any(
            separador in parte for separador in self._reglas.separadores_de_partes
        ):
            escapada = parte.replace(DELIMITADOR_IDENTIFICADOR, DELIMITADOR_IDENTIFICADOR * 2)
            return f"{DELIMITADOR_IDENTIFICADOR}{escapada}{DELIMITADOR_IDENTIFICADOR}"
        return parte


def _DividirFueraDeDelimitadores(texto, separadores):
    """Divide el texto por los separadores que estén fuera de acentos graves.

    Un recorrido carácter a carácter es necesario aquí: ninguna función de la
    biblioteca estándar divide respetando delimitadores (el texto tiene, como
    mucho, el tamaño de un pegado).

    Args:
        texto (str): texto a dividir.
        separadores (frozenset[str]): caracteres separadores.

    Returns:
        list[str]: fragmentos, incluidos los vacíos.
    """
    fragmentos = []
    actual = []
    dentro_de_delimitador = False
    # `\r\n` cuenta como un único salto de línea.
    for caracter in texto.replace("\r\n", "\n"):
        if caracter == DELIMITADOR_IDENTIFICADOR:
            dentro_de_delimitador = not dentro_de_delimitador
            actual.append(caracter)
        elif caracter in separadores and not dentro_de_delimitador:
            fragmentos.append("".join(actual))
            actual = []
        else:
            actual.append(caracter)
    fragmentos.append("".join(actual))
    return fragmentos


def _QuitarDelimitadores(parte):
    """Quita los acentos graves que delimitan una parte completa.

    Dentro de una parte delimitada, dos acentos graves seguidos representan un
    acento grave literal (mismo escape que Databricks SQL), que se deshace.
    """
    if (
        len(parte) >= 2
        and parte.startswith(DELIMITADOR_IDENTIFICADOR)
        and parte.endswith(DELIMITADOR_IDENTIFICADOR)
    ):
        return parte[1:-1].replace(DELIMITADOR_IDENTIFICADOR * 2, DELIMITADOR_IDENTIFICADOR)
    return parte
