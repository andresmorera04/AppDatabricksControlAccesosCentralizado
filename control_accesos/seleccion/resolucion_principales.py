"""Resolución de principals sin tipo (change `fronted-mejorado-seleccion`).

Design.md D5, spec `name-resolution`. `ResolutorPrincipales.Resolver(nombres)`
devuelve un resultado por nombre, en el orden recibido, sin que el usuario
indique el tipo:

- usuario por correo (`userName`);
- grupo por nombre (`displayName`);
- service principal por Client Id (`applicationId`) o por nombre para mostrar
  (`displayName`); su identificador estable es siempre el Client Id y su
  etiqueta `Client Id (Display Name)`.

Un nombre que coincide con más de un principal (un grupo y un SP con el mismo
nombre, o dos SP con el mismo nombre para mostrar) queda ambiguo con sus
candidatos.

La existencia se comprueba con la identidad de la App (SCIM no tiene vista por
llamante):

- si se dispone del listado completo (no truncado) en caché, contra él, sin
  llamadas;
- si no, por lotes de `tamano_lote_resolucion`, con un filtro SCIM de
  igualdades por servicio y lote; los valores viajan escapados dentro del
  literal SCIM. Así un principal fuera del tope de los listados se resuelve
  igual.

El fallo de un servicio deja como no verificables los nombres de su lote, se
registra con el usuario llamante y no impide los demás lotes.
"""

from control_accesos.canales.reales.descubrimiento_principales import (
    _PrincipalDesdeGrupo,
    _PrincipalDesdeServicePrincipal,
    _PrincipalDesdeUsuario,
)
from control_accesos.dominio.enumeraciones import TipoPrincipal
from control_accesos.dominio.modelos import Principal
from control_accesos.seleccion.errores import ErrorSeleccionNombres
from control_accesos.seleccion.etiquetas import EtiquetaDePrincipalDescubierto as EtiquetaPrincipal
from control_accesos.seleccion.resultados import Candidato, ResultadoResolucion
from control_accesos.seleccion.separacion import NormalizadorNombres

# Identificador del módulo para la bitácora de errores.
MODULO_RESOLUCION_PRINCIPALES = "seleccion.resolucion_principales"

MOTIVO_NOMBRE_VACIO = "El nombre está vacío."
MOTIVO_NO_VERIFICABLE = (
    "No se pudo comprobar el nombre por un error del workspace. Vuelva a "
    "intentarlo; el error quedó registrado."
)

# Atributos SCIM comparados por servicio.
ATRIBUTOS_SCIM_USUARIOS = ("userName",)
ATRIBUTOS_SCIM_GRUPOS = ("displayName",)
ATRIBUTOS_SCIM_SERVICE_PRINCIPALS = ("applicationId", "displayName")
OPERADOR_UNION_SCIM = " or "


def EscaparValorScim(valor):
    """Escapa barras invertidas y comillas para un literal de filtro SCIM."""
    return str(valor).replace("\\", "\\\\").replace('"', '\\"')


def FiltroScim(atributos, valores):
    """Construye `atr eq "v1" or atr eq "v2" ...` con los valores escapados."""
    return OPERADOR_UNION_SCIM.join(
        f'{atributo} eq "{EscaparValorScim(valor)}"' for valor in valores for atributo in atributos
    )


def _Coincide(descubierto, clave):
    """Indica si un principal descubierto corresponde a la clave buscada."""
    if descubierto.identificador.casefold() == clave:
        return True
    if descubierto.tipo is TipoPrincipal.SERVICE_PRINCIPAL:
        return bool(descubierto.nombre_mostrable) and descubierto.nombre_mostrable.casefold() == clave
    return False


class ResolutorPrincipales:
    """Resuelve nombres de principals de tipos mixtos.

    Attributes:
        reglas (ReglasSeleccion): máximo por operación y tamaño de lote.
        cliente_sp: `WorkspaceClient` de la App con `users`, `groups` y
            `service_principals`.
        listado_completo (tuple[PrincipalDescubierto] | None): listado no
            truncado en caché; None obliga a consultar por nombre.
        registrador_errores: bitácora de errores (opcional).
        usuario (str | None): usuario llamante para la bitácora.
    """

    def __init__(self, reglas, cliente_sp, listado_completo=None, registrador_errores=None, usuario=None):
        self._reglas = reglas
        self._cliente_sp = cliente_sp
        self._listado_completo = None if listado_completo is None else tuple(listado_completo)
        self._registrador_errores = registrador_errores
        self._usuario = usuario
        self._normalizador = NormalizadorNombres(reglas)

    def Resolver(self, nombres):
        """Devuelve un resultado por nombre, en el orden recibido.

        Raises:
            ErrorSeleccionNombres: si los nombres distintos superan el máximo;
                no se consulta el workspace.
        """
        normalizados = [self._normalizador.NormalizarPrincipal(nombre) for nombre in (nombres or [])]
        cantidad = len({nombre.clave for nombre in normalizados})
        maximo = self._reglas.maximo_nombres_por_pegado
        if cantidad > maximo:
            raise ErrorSeleccionNombres(
                f"Se recibieron {cantidad} nombres y el máximo por operación es {maximo}."
            )
        distintos = {}
        for nombre in normalizados:
            if nombre.texto:
                distintos.setdefault(nombre.clave, nombre)

        if self._listado_completo is not None:
            resueltos = {
                clave: self._Clasificar(nombre, self._listado_completo) for clave, nombre in distintos.items()
            }
        else:
            resueltos = self._ResolverPorLotes(list(distintos.values()))

        resultados = []
        for nombre in normalizados:
            if not nombre.texto:
                resultados.append(ResultadoResolucion.FormatoInvalido(nombre.original, MOTIVO_NOMBRE_VACIO))
            else:
                resultados.append(resueltos[nombre.clave].ConNombre(nombre.original))
        return resultados

    def _ResolverPorLotes(self, nombres):
        """Consulta SCIM por lotes: un filtro por servicio y lote."""
        resultados = {}
        tamano = self._reglas.tamano_lote_resolucion
        for inicio in range(0, len(nombres), tamano):
            lote = nombres[inicio : inicio + tamano]
            textos = [nombre.texto for nombre in lote]
            try:
                encontrados = (
                    self._Consultar(self._cliente_sp.users, ATRIBUTOS_SCIM_USUARIOS, textos, _PrincipalDesdeUsuario)
                    + self._Consultar(self._cliente_sp.groups, ATRIBUTOS_SCIM_GRUPOS, textos, _PrincipalDesdeGrupo)
                    + self._Consultar(
                        self._cliente_sp.service_principals,
                        ATRIBUTOS_SCIM_SERVICE_PRINCIPALS,
                        textos,
                        _PrincipalDesdeServicePrincipal,
                    )
                )
            except Exception as excepcion:  # noqa: BLE001 - el lote queda no verificable
                self._RegistrarFallo(excepcion, f"búsqueda SCIM de {len(lote)} principal(es)")
                for nombre in lote:
                    resultados[nombre.clave] = ResultadoResolucion.NoVerificable(nombre.original, MOTIVO_NO_VERIFICABLE)
                continue
            for nombre in lote:
                resultados[nombre.clave] = self._Clasificar(nombre, encontrados)
        return resultados

    @staticmethod
    def _Consultar(servicio, atributos, textos, traductor):
        """Lista un servicio SCIM filtrado y traduce los registros."""
        registros = servicio.list(filter=FiltroScim(atributos, textos))
        return tuple(
            principal for principal in (traductor(registro) for registro in registros) if principal is not None
        )

    @staticmethod
    def _Clasificar(nombre, descubiertos):
        """Clasifica el nombre como válido, inexistente o ambiguo."""
        coincidencias = []
        vistos = set()
        for descubierto in descubiertos:
            llave = (descubierto.tipo, descubierto.identificador)
            if _Coincide(descubierto, nombre.clave) and llave not in vistos:
                vistos.add(llave)
                coincidencias.append(descubierto)
        if not coincidencias:
            return ResultadoResolucion.Inexistente(
                nombre.original,
                f"No existe un usuario, grupo o service principal con el nombre {nombre.texto!r}.",
            )
        if len(coincidencias) == 1:
            (unico,) = coincidencias
            return ResultadoResolucion.Valido(
                nombre.original, Principal(identificador=unico.identificador, tipo=unico.tipo), EtiquetaPrincipal(unico)
            )
        candidatos = [
            Candidato(
                elemento=Principal(identificador=descubierto.identificador, tipo=descubierto.tipo),
                etiqueta=EtiquetaPrincipal(descubierto),
            )
            for descubierto in coincidencias
        ]
        return ResultadoResolucion.Ambiguo(
            nombre.original,
            candidatos,
            f"El nombre {nombre.texto!r} corresponde a {len(candidatos)} principals; elija uno.",
        )

    def _RegistrarFallo(self, excepcion, contexto):
        """Registra el fallo con el usuario llamante, sin propagar."""
        if self._registrador_errores is None:
            return
        try:
            self._registrador_errores.Registrar(
                excepcion,
                modulo=MODULO_RESOLUCION_PRINCIPALES,
                usuario=self._usuario,
                contexto=f"resolución de nombres: {contexto}",
            )
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            return
