"""Pruebas unitarias de la etiqueta de los service principals (change `fronted-mejorado-seleccion`).

Tarea 4.3 (design.md D5). Spec `grant-management-ui` - «Etiqueta de los
service principals»: todo service principal se muestra como
`Client Id (Display Name)` en la lista, las fichas, la previsualización y el
reporte; sin nombre para mostrar, solo el Client Id. Un único presentador en
Python construye la etiqueta.
"""

from control_accesos.canales.reales.descubrimiento_principales import PrincipalDescubierto
from control_accesos.dominio.enumeraciones import TipoPrincipal
from control_accesos.dominio.modelos import Principal
from control_accesos.seleccion.etiquetas import (
    EtiquetadorPrincipales,
    EtiquetaDePrincipalDescubierto,
    EtiquetaServicePrincipal,
)
from control_accesos.ui.servicio_descubrimiento import ServicioDescubrimientoUi
from _soporte_resolucion import ClienteScimFalso, RegistradorErroresFalso

CLIENT_ID = "aaaaaa878a67d67ad7uahudha878a687a"
SP = Principal(identificador=CLIENT_ID, tipo=TipoPrincipal.SERVICE_PRINCIPAL)
SP_SIN_NOMBRE = Principal(identificador="eeee-4444", tipo=TipoPrincipal.SERVICE_PRINCIPAL)
USUARIO = Principal(identificador="ana@empresa.com", tipo=TipoPrincipal.USUARIO)
GRUPO = Principal(identificador="Equipo de Datos", tipo=TipoPrincipal.GRUPO)


def _Cliente():
    return ClienteScimFalso(
        usuarios=(("ana@empresa.com", "Ana"),),
        grupos=("Equipo de Datos",),
        service_principals=((CLIENT_ID, "SP-Databricks-Jobs"), ("eeee-4444", None)),
    )


class TestFormato:
    def TestConNombreParaMostrar(self):
        """Scenario: Service principal con nombre para mostrar."""
        assert EtiquetaServicePrincipal(CLIENT_ID, "SP-Databricks-Jobs") == f"{CLIENT_ID} (SP-Databricks-Jobs)"

    def TestSinNombreParaMostrarSinParentesisVacios(self):
        """Scenario: Service principal sin nombre para mostrar."""
        assert EtiquetaServicePrincipal(CLIENT_ID, None) == CLIENT_ID
        assert EtiquetaServicePrincipal(CLIENT_ID, "   ") == CLIENT_ID

    def TestNombreIgualAlClientIdNoSeRepite(self):
        assert EtiquetaServicePrincipal(CLIENT_ID, CLIENT_ID) == CLIENT_ID

    def TestUsuariosYGruposSeMuestranPorSuIdentificador(self):
        usuario = PrincipalDescubierto(TipoPrincipal.USUARIO, "ana@empresa.com", "Ana")
        grupo = PrincipalDescubierto(TipoPrincipal.GRUPO, "Equipo de Datos", "Equipo de Datos")
        assert EtiquetaDePrincipalDescubierto(usuario) == "ana@empresa.com"
        assert EtiquetaDePrincipalDescubierto(grupo) == "Equipo de Datos"


class TestEtiquetador:
    """Etiquetas de los principals de una previsualización o un reporte."""

    def TestUnaConsultaParaLosServicePrincipalsYNingunaParaLosDemas(self):
        cliente = _Cliente()
        etiquetas = EtiquetadorPrincipales(cliente_sp=cliente).EtiquetasDe([SP, SP_SIN_NOMBRE, USUARIO, GRUPO, SP])
        assert etiquetas == {
            SP: f"{CLIENT_ID} (SP-Databricks-Jobs)",
            SP_SIN_NOMBRE: "eeee-4444",
            USUARIO: "ana@empresa.com",
            GRUPO: "Equipo de Datos",
        }
        assert len(cliente.service_principals.filtros) == 1
        assert cliente.users.filtros == [] and cliente.groups.filtros == []

    def TestSinServicePrincipalsNoConsulta(self):
        cliente = _Cliente()
        EtiquetadorPrincipales(cliente_sp=cliente).EtiquetasDe([USUARIO])
        assert cliente.TotalDeLlamadas() == 0

    def TestFalloDeLaConsultaDejaElClientIdYSeRegistra(self):
        class _ServicioQueFalla:
            def list(self, **_):
                raise RuntimeError("SCIM 503")

        cliente = _Cliente()
        cliente.service_principals = _ServicioQueFalla()
        registrador = RegistradorErroresFalso()
        etiquetas = EtiquetadorPrincipales(cliente_sp=cliente, registrador_errores=registrador).EtiquetasDe([SP])
        assert etiquetas == {SP: CLIENT_ID}
        assert registrador.errores

    def TestSinClienteDevuelveLosIdentificadores(self):
        assert EtiquetadorPrincipales().EtiquetasDe([SP]) == {SP: CLIENT_ID}


class TestListado:
    """El listado de principals ofrece la etiqueta completa (búsqueda por ambos)."""

    def TestServicioDeDescubrimientoConservaLaEtiqueta(self):
        class _Descubridor:
            def ListarServicePrincipals(self):
                return (
                    PrincipalDescubierto(TipoPrincipal.SERVICE_PRINCIPAL, CLIENT_ID, "SP-Databricks-Jobs", CLIENT_ID),
                    PrincipalDescubierto(TipoPrincipal.SERVICE_PRINCIPAL, "eeee-4444", None, "eeee-4444"),
                )

        servicio = ServicioDescubrimientoUi(descubridor_principales=_Descubridor())
        principales = servicio.DescubrirServicePrincipals()
        assert [servicio.EtiquetaDePrincipal(principal) for principal in principales] == [
            f"{CLIENT_ID} (SP-Databricks-Jobs)",
            "eeee-4444",
        ]

    def TestPrincipalNoListadoSeEtiquetaConSuIdentificador(self):
        servicio = ServicioDescubrimientoUi()
        assert servicio.EtiquetaDePrincipal(SP) == CLIENT_ID
