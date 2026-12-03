"""Presentador único de la etiqueta de los principals (change `fronted-mejorado-seleccion`).

Design.md D5, spec `grant-management-ui` - «Etiqueta de los service
principals». Los service principals se muestran como
`Client Id (Display Name)`, o solo con su Client Id si no tienen nombre para
mostrar; los usuarios y los grupos, por su identificador. La lista, las
fichas, la previsualización y el reporte usan estas funciones, de modo que la
etiqueta se construye en un único lugar.

`EtiquetadorPrincipales` obtiene los nombres para mostrar de los service
principals de una previsualización o un reporte con una consulta SCIM por lote
(identidad de la App); si la consulta falla, la etiqueta es el Client Id y el
fallo se registra: nunca impide presentar las filas.
"""

from control_accesos.dominio.enumeraciones import TipoPrincipal

# Identificador del módulo para la bitácora de errores.
MODULO_ETIQUETAS = "seleccion.etiquetas"

# Atributo SCIM del Client Id de un service principal.
ATRIBUTO_SCIM_CLIENT_ID = "applicationId"


def EtiquetaServicePrincipal(client_id, nombre_mostrable):
    """Devuelve `Client Id (Display Name)` o solo el Client Id."""
    nombre = (nombre_mostrable or "").strip()
    if not nombre or nombre == client_id:
        return client_id
    return f"{client_id} ({nombre})"


def EtiquetaDePrincipalDescubierto(descubierto):
    """Etiqueta de un `PrincipalDescubierto` (o de cualquier objeto con tipo, identificador y nombre)."""
    if descubierto.tipo is TipoPrincipal.SERVICE_PRINCIPAL:
        return EtiquetaServicePrincipal(descubierto.identificador, descubierto.nombre_mostrable)
    return descubierto.identificador


class EtiquetadorPrincipales:
    """Etiquetas de un conjunto de principals del dominio.

    Attributes:
        cliente_sp: `WorkspaceClient` de la App con `service_principals.list`
            (opcional; sin él, la etiqueta es el identificador).
        tamano_lote (int | None): Client Ids por consulta; None no divide.
        registrador_errores: bitácora de errores (opcional).
    """

    def __init__(self, cliente_sp=None, tamano_lote=None, registrador_errores=None):
        self._cliente_sp = cliente_sp
        self._tamano_lote = tamano_lote
        self._registrador_errores = registrador_errores

    def EtiquetasDe(self, principales):
        """Devuelve {Principal: etiqueta} para los principals distintos recibidos."""
        distintos = list(dict.fromkeys(principales))
        etiquetas = {principal: principal.identificador for principal in distintos}
        client_ids = [p.identificador for p in distintos if p.tipo is TipoPrincipal.SERVICE_PRINCIPAL]
        if not client_ids or self._cliente_sp is None:
            return etiquetas
        nombres = self._NombresParaMostrar(client_ids)
        for principal in distintos:
            if principal.tipo is TipoPrincipal.SERVICE_PRINCIPAL:
                etiquetas[principal] = EtiquetaServicePrincipal(
                    principal.identificador, nombres.get(principal.identificador.casefold())
                )
        return etiquetas

    def _NombresParaMostrar(self, client_ids):
        """Consulta SCIM los nombres para mostrar: {client_id en minúsculas: nombre}."""
        # Importación diferida para no acoplar el módulo al de resolución al importarse.
        from control_accesos.seleccion.resolucion_principales import FiltroScim

        tamano = self._tamano_lote or len(client_ids)
        nombres = {}
        for inicio in range(0, len(client_ids), tamano):
            lote = client_ids[inicio : inicio + tamano]
            try:
                for registro in self._cliente_sp.service_principals.list(
                    filter=FiltroScim((ATRIBUTO_SCIM_CLIENT_ID,), lote)
                ):
                    client_id = getattr(registro, "application_id", None)
                    if client_id:
                        nombres[str(client_id).casefold()] = getattr(registro, "display_name", None)
            except Exception as excepcion:  # noqa: BLE001 - la etiqueta cae al Client Id
                self._RegistrarFallo(excepcion)
        return nombres

    def _RegistrarFallo(self, excepcion):
        """Registra el fallo sin propagarlo."""
        if self._registrador_errores is None:
            return
        try:
            self._registrador_errores.Registrar(
                excepcion,
                modulo=MODULO_ETIQUETAS,
                usuario=None,
                contexto="nombres para mostrar de service principals (etiquetas)",
            )
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            return
