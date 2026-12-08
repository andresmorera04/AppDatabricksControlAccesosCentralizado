"""Resolución de nombres de objetos sin tipo indicado (change `fronted-mejorado-revocar`, tarea 6.2).

Delta de `name-resolution` y design.md D7. Sobre `ResolutorObjetos`:

1. rechaza la operación si los nombres distintos superan el máximo, sin
   consultar el workspace;
2. cuenta las partes de cada nombre (con los mismos separadores y
   delimitadores que la resolución con tipo) y elige los grupos de tipo de
   ese formato (`FORMATO_POR_GRUPO`): tres partes → Tablas / Vistas, volumen y
   modelo de ML; dos → esquema; una → catálogo, external location,
   connection y los tipos del plano de control. Otra cantidad, o una parte
   vacía, es formato inválido;
3. resuelve, con **una pasada por grupo compatible**, todos los nombres de
   ese formato;
4. combina por nombre: un único objeto → válido; objetos de más de un tipo →
   ambiguo con los candidatos; ninguno → inexistente o, si la comprobación de
   algún tipo falló, no verificable.

Limitación conocida: un objeto del plano de control cuyo nombre contiene el
separador de partes no se reconoce como nombre simple sin tipo; se resuelve
eligiendo su tipo.
"""

from control_accesos.seleccion.formato import FORMATO_POR_GRUPO, FORMATO_DOS_PARTES, FORMATO_TRES_PARTES, FORMATO_UNA_PARTE, ValidadorFormato
from control_accesos.seleccion.resolucion_objetos import MOTIVO_NO_VERIFICABLE
from control_accesos.seleccion.resultados import Candidato, EstadoResolucion, ResultadoResolucion
from control_accesos.seleccion.separacion import NormalizadorNombres

# Grupos de tipo compatibles con cada cantidad de partes, en orden de la tabla.
GRUPOS_POR_PARTES = {}
for _grupo, _formato in FORMATO_POR_GRUPO.items():
    GRUPOS_POR_PARTES.setdefault(_formato.partes, []).append(_grupo)

FORMAS_ADMITIDAS = ", ".join(f.forma for f in (FORMATO_UNA_PARTE, FORMATO_DOS_PARTES, FORMATO_TRES_PARTES))
MOTIVO_PARTES_NO_ADMITIDAS = "El nombre {nombre!r} tiene {partes} partes; se admite {formas}."
MOTIVO_INEXISTENTE = "No existe ningún objeto visible con el nombre {nombre!r} en los tipos de ese formato."
MOTIVO_AMBIGUO = "El nombre {nombre!r} corresponde a {cantidad} objetos de tipos distintos; elija uno."


class ResolutorObjetosSinTipo:
    """Resuelve nombres de objetos contra todos los tipos de su formato."""

    def __init__(self, resolutor_objetos, reglas):
        """Inicializa el resolutor.

        Args:
            resolutor_objetos (ResolutorObjetos): resolutor con tipo, con la
                credencial del llamante.
            reglas (ReglasSeleccion): separadores, máximos y tamaño de lote.
        """
        self._resolutor = resolutor_objetos
        self._normalizador = NormalizadorNombres(reglas)
        self._validador = ValidadorFormato(self._normalizador)

    def Resolver(self, nombres):
        """Devuelve un resultado por nombre, en el orden recibido.

        Args:
            nombres (Iterable[str]): nombres escritos o pegados.

        Returns:
            list[ResultadoResolucion]: un resultado por nombre.

        Raises:
            ErrorSeleccionNombres: si los nombres distintos superan el máximo.
        """
        lista = [nombre if isinstance(nombre, str) else "" for nombre in (nombres or [])]
        self._resolutor.ValidarMaximo(lista)

        clasificados, por_grupo = [], {}
        for nombre in lista:
            partes = len(self._normalizador.NormalizarObjeto(nombre, partes_esperadas=FORMATO_TRES_PARTES.partes).partes)
            grupos = GRUPOS_POR_PARTES.get(partes)
            if not nombre.strip():
                grupos = None
            if not grupos:
                motivo = (
                    MOTIVO_PARTES_NO_ADMITIDAS.format(nombre=nombre.strip(), partes=partes, formas=FORMAS_ADMITIDAS)
                    if nombre.strip()
                    else f"El nombre está vacío; se admite {FORMAS_ADMITIDAS}."
                )
                clasificados.append((nombre, None, motivo))
                continue
            formato = self._validador.Validar(nombre, grupos[0])
            if not formato.valido:
                clasificados.append((nombre, None, formato.motivo))
                continue
            clave = formato.nombre.clave
            clasificados.append((nombre, (grupos, clave), None))
            for grupo in grupos:
                por_grupo.setdefault(grupo, {}).setdefault(clave, nombre)

        resultados_por_clave = {}
        for grupo, nombres_grupo in por_grupo.items():
            claves = list(nombres_grupo)
            for clave, resultado in zip(claves, self._resolutor.Resolver([nombres_grupo[c] for c in claves], grupo)):
                resultados_por_clave.setdefault(clave, []).append(resultado)

        resultados = []
        for nombre, compatibles, motivo in clasificados:
            if compatibles is None:
                resultados.append(ResultadoResolucion.FormatoInvalido(nombre, motivo))
            else:
                resultados.append(self._Combinar(nombre, resultados_por_clave.get(compatibles[1], [])))
        return resultados

    @staticmethod
    def _Combinar(nombre, resultados):
        candidatos, no_verificable = {}, False
        for resultado in resultados:
            if resultado.estado is EstadoResolucion.VALIDO:
                candidatos.setdefault(resultado.elemento, Candidato(resultado.elemento, resultado.etiqueta))
            elif resultado.estado is EstadoResolucion.AMBIGUO:
                for candidato in resultado.candidatos:
                    candidatos.setdefault(candidato.elemento, candidato)
            elif resultado.estado is EstadoResolucion.NO_VERIFICABLE:
                no_verificable = True
        if len(candidatos) == 1:
            (candidato,) = candidatos.values()
            return ResultadoResolucion.Valido(nombre, candidato.elemento, candidato.etiqueta)
        if candidatos:
            return ResultadoResolucion.Ambiguo(
                nombre, tuple(candidatos.values()), MOTIVO_AMBIGUO.format(nombre=nombre.strip(), cantidad=len(candidatos))
            )
        if no_verificable:
            return ResultadoResolucion.NoVerificable(nombre, MOTIVO_NO_VERIFICABLE)
        return ResultadoResolucion.Inexistente(nombre, MOTIVO_INEXISTENTE.format(nombre=nombre.strip()))
