"""Pruebas unitarias del modelo de lote (SolicitudLoteGrant).

Trazabilidad:
- spec `batch-grant-operations` - "Normalización de lotes a ítems atómicos"
- spec `batch-grant-operations` - "Validación de la solicitud por lote"
- spec `grant-domain-model` (MODIFIED) - cardinalidades 1 a N, N a 1, N a M

Convención del proyecto (README.md): clases, funciones y métodos en PascalCase
(pytest.ini registra `python_functions = Test*`); errores del dominio como
`ErrorDominio` con mensaje explícito en español.
"""

import pytest

from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import (
    ItemGrant,
    ObjetoSecurable,
    Principal,
    SolicitudGrant,
    SolicitudLoteGrant,
)


class TestNormalizacionLotes:
    """Verifica que SolicitudLoteGrant normaliza correctamente a ítems atómicos."""

    def TestLote1aNnormalizadoPorObjetoYPrivilegio(self):
        """Scenario: Lote 1 a N normalizado por objeto y privilegio.

        WHEN se normaliza un lote 1 a N con un principal, dos privilegios y
        tres objetos THEN produce seis ítems atómicos recorriendo los objetos
        en su orden de entrada y, dentro de cada uno, los privilegios en su
        orden de entrada.
        """
        principal = Principal(identificador="user@example.com", tipo="usuario")
        privilegios = ["SELECT", "MODIFY"]
        objetos = [
            ObjetoSecurable(
                identificador="catalogo1.schema1.tabla1", tipo=TipoObjeto.TABLA_DELTA
            ),
            ObjetoSecurable(
                identificador="catalogo1.schema1.tabla2", tipo=TipoObjeto.TABLA_DELTA
            ),
            ObjetoSecurable(
                identificador="catalogo1.schema1.tabla3", tipo=TipoObjeto.TABLA_DELTA
            ),
        ]

        lote = SolicitudLoteGrant(
            principales=[principal], privilegios=privilegios, objetos=objetos
        )
        items = lote.NormalizarAItems()

        assert len(items) == 6
        esperado = [
            ItemGrant(principal=principal, privilegio="SELECT", objeto=objetos[0]),
            ItemGrant(principal=principal, privilegio="MODIFY", objeto=objetos[0]),
            ItemGrant(principal=principal, privilegio="SELECT", objeto=objetos[1]),
            ItemGrant(principal=principal, privilegio="MODIFY", objeto=objetos[1]),
            ItemGrant(principal=principal, privilegio="SELECT", objeto=objetos[2]),
            ItemGrant(principal=principal, privilegio="MODIFY", objeto=objetos[2]),
        ]
        assert items == esperado

    def TestLoteNa1NormalizadoPorPrincipalYPrivilegio(self):
        """Scenario: Lote N a 1 normalizado por principal y privilegio.

        WHEN se normaliza un lote N a 1 con tres principals, dos privilegios y
        un objeto THEN produce seis ítems atómicos recorriendo los principals
        en su orden de entrada y, dentro de cada uno, los privilegios en su
        orden de entrada.
        """
        principales = [
            Principal(identificador="user1@example.com", tipo="usuario"),
            Principal(identificador="user2@example.com", tipo="usuario"),
            Principal(identificador="user3@example.com", tipo="usuario"),
        ]
        privilegios = ["SELECT", "MODIFY"]
        objeto = ObjetoSecurable(
            identificador="catalogo1.schema1.tabla1", tipo=TipoObjeto.TABLA_DELTA
        )

        lote = SolicitudLoteGrant(
            principales=principales, privilegios=privilegios, objetos=[objeto]
        )
        items = lote.NormalizarAItems()

        assert len(items) == 6
        esperado = [
            ItemGrant(principal=principales[0], privilegio="SELECT", objeto=objeto),
            ItemGrant(principal=principales[0], privilegio="MODIFY", objeto=objeto),
            ItemGrant(principal=principales[1], privilegio="SELECT", objeto=objeto),
            ItemGrant(principal=principales[1], privilegio="MODIFY", objeto=objeto),
            ItemGrant(principal=principales[2], privilegio="SELECT", objeto=objeto),
            ItemGrant(principal=principales[2], privilegio="MODIFY", objeto=objeto),
        ]
        assert items == esperado

    def TestLoteDegeneradoEquivalenteASolicitud1a1(self):
        """Scenario: Lote degenerado equivalente a una solicitud 1 a 1.

        WHEN se normaliza un lote con un solo principal y un solo objeto THEN
        produce los mismos ítems atómicos que la solicitud 1 a 1 equivalente.
        """
        principal = Principal(identificador="user@example.com", tipo="usuario")
        privilegios = ["SELECT"]
        objeto = ObjetoSecurable(
            identificador="catalogo1.schema1.tabla1", tipo=TipoObjeto.TABLA_DELTA
        )

        lote = SolicitudLoteGrant(
            principales=[principal], privilegios=privilegios, objetos=[objeto]
        )
        items_lote = lote.NormalizarAItems()

        solicitud_1a1 = SolicitudGrant.Crear(
            principal=principal, privilegios=privilegios, objeto=objeto
        )
        items_1a1 = [
            ItemGrant(
                principal=solicitud_1a1.principal,
                privilegio=privilegio,
                objeto=solicitud_1a1.objeto,
            )
            for privilegio in solicitud_1a1.privilegios
        ]

        assert items_lote == items_1a1


class TestValidacionLote:
    """Verifica que SolicitudLoteGrant valida la solicitud por lote."""

    def TestLoteSinPrincipalesRechazado(self):
        """Scenario: Lote sin principals.

        WHEN llega una solicitud por lote cuya lista de principals está vacía
        THEN el sistema la rechaza con un error explícito que indica que falta
        al menos un principal, sin generar ítems ni ejecutar fase alguna.
        """
        objeto = ObjetoSecurable(
            identificador="catalogo1.schema1.tabla1", tipo=TipoObjeto.TABLA_DELTA
        )
        with pytest.raises(ErrorDominio) as excinfo:
            SolicitudLoteGrant(
                principales=[], privilegios=["SELECT"], objetos=[objeto]
            )
        assert "principal" in str(excinfo.value).lower()

    def TestLoteSinObjetosRechazado(self):
        """Scenario: Lote sin objetos.

        WHEN llega una solicitud por lote cuya lista de objetos está vacía
        THEN el sistema la rechaza con un error explícito que indica que falta
        al menos un objeto.
        """
        principal = Principal(identificador="user@example.com", tipo="usuario")
        with pytest.raises(ErrorDominio) as excinfo:
            SolicitudLoteGrant(
                principales=[principal], privilegios=["SELECT"], objetos=[]
            )
        assert "objeto" in str(excinfo.value).lower()

    def TestLoteSinPrivilegiosRechazado(self):
        """Scenario: Lote sin privilegios.

        WHEN llega una solicitud por lote cuya lista de privilegios está vacía
        THEN el sistema la rechaza con un error explícito que indica que falta
        al menos un privilegio.
        """
        objeto = ObjetoSecurable(
            identificador="catalogo1.schema1.tabla1", tipo=TipoObjeto.TABLA_DELTA
        )
        principal = Principal(identificador="user@example.com", tipo="usuario")
        with pytest.raises(ErrorDominio) as excinfo:
            SolicitudLoteGrant(
                principales=[principal], privilegios=[], objetos=[objeto]
            )
        assert "privilegio" in str(excinfo.value).lower()


class TestLoteNaM:
    """N a M sobre un único tipo de objeto (change `fronted-mejorado-seleccion`).

    Spec `batch-grant-operations` - «Lote N a M sobre un único tipo de objeto»
    y «Normalización de lotes a ítems atómicos» (MODIFIED).
    """

    @staticmethod
    def _Principales(cantidad):
        return [
            Principal(identificador=f"user{indice}@example.com", tipo="usuario")
            for indice in range(1, cantidad + 1)
        ]

    @staticmethod
    def _Objetos(tipo, prefijo, cantidad):
        return [
            ObjetoSecurable(identificador=f"{prefijo}{indice}", tipo=tipo)
            for indice in range(1, cantidad + 1)
        ]

    def TestLoteNaMDeTablasYVistasAceptado(self):
        """Scenario: Lote N a M de tablas y vistas (5 x (5 + 2) x 1 = 35 ítems)."""
        objetos = self._Objetos(
            TipoObjeto.TABLA_DELTA, "ventas.core.tabla", 5
        ) + self._Objetos(TipoObjeto.VISTA_MATERIALIZADA, "ventas.core.vm", 2)
        lote = SolicitudLoteGrant(
            principales=self._Principales(5), privilegios=["SELECT"], objetos=objetos
        )
        items = lote.NormalizarAItems()
        assert len(items) == 35
        # Cada ítem conserva el tipo real de su objeto.
        assert {item.objeto.tipo for item in items} == {
            TipoObjeto.TABLA_DELTA,
            TipoObjeto.VISTA_MATERIALIZADA,
        }

    def TestLoteNaMDeUnTipoDelPlanoDeControlAceptado(self):
        """Scenario: Lote N a M de un tipo del plano de control (4 x 2 = 8 ítems)."""
        lote = SolicitudLoteGrant(
            principales=self._Principales(4),
            privilegios=["CAN_USE"],
            objetos=self._Objetos(TipoObjeto.SQL_WAREHOUSE, "wh-", 2),
        )
        assert len(lote.NormalizarAItems()) == 8

    def TestLoteNaMConTiposDistintosRechazado(self):
        """Scenario: Lote N a M con tipos distintos; nombra los tipos mezclados."""
        objetos = self._Objetos(
            TipoObjeto.TABLA_DELTA, "ventas.core.tabla", 2
        ) + self._Objetos(TipoObjeto.COMPUTO_CLASICO, "cluster-", 2)
        with pytest.raises(ErrorDominio) as excinfo:
            SolicitudLoteGrant(
                principales=self._Principales(3), privilegios=["SELECT"], objetos=objetos
            )
        mensaje = str(excinfo.value)
        assert "único tipo de objeto" in mensaje
        assert "tabla_delta" in mensaje and "computo_clasico" in mensaje

    def TestLote1aNConTiposDistintosConservaSuComportamiento(self):
        """Scenario: Lote 1 a N con tipos distintos (catálogo y tabla delta) aceptado."""
        objetos = [
            ObjetoSecurable(identificador="ventas", tipo=TipoObjeto.CATALOGO),
            ObjetoSecurable(identificador="ventas.core.t1", tipo=TipoObjeto.TABLA_DELTA),
        ]
        lote = SolicitudLoteGrant(
            principales=self._Principales(1), privilegios=["SELECT"], objetos=objetos
        )
        items = lote.NormalizarAItems()
        assert [item.objeto.tipo for item in items] == [
            TipoObjeto.CATALOGO,
            TipoObjeto.TABLA_DELTA,
        ]

    def TestLoteNaMNormalizadoPorPrincipalObjetoYPrivilegio(self):
        """Scenario: Lote N a M normalizado (2 principals, 2 privilegios, 3 objetos = 12)."""
        principales = self._Principales(2)
        objetos = self._Objetos(TipoObjeto.TABLA_DELTA, "ventas.core.tabla", 3)
        lote = SolicitudLoteGrant(
            principales=principales, privilegios=["SELECT", "MODIFY"], objetos=objetos
        )
        items = lote.NormalizarAItems()
        esperado = [
            ItemGrant(principal=principal, privilegio=privilegio, objeto=objeto)
            for principal in principales
            for objeto in objetos
            for privilegio in ("SELECT", "MODIFY")
        ]
        assert items == esperado

    def TestEntradasRepetidasNoDuplicanItems(self):
        """Scenario: Entradas repetidas en un lote; un ítem por combinación distinta."""
        principal = self._Principales(1)[0]
        objeto = self._Objetos(TipoObjeto.TABLA_DELTA, "ventas.core.tabla", 1)[0]
        otro_objeto = ObjetoSecurable(
            identificador="VENTAS.core.tabla2", tipo=TipoObjeto.TABLA_DELTA
        )
        lote = SolicitudLoteGrant(
            principales=[principal, principal],
            privilegios=["select", "SELECT"],
            objetos=[objeto, otro_objeto, objeto],
        )
        items = lote.NormalizarAItems()
        assert items == [
            ItemGrant(principal=principal, privilegio="SELECT", objeto=objeto),
            ItemGrant(principal=principal, privilegio="SELECT", objeto=otro_objeto),
        ]

    def TestRepetidosQueOcultanUnNaMMezcladoNoLoRechazan(self):
        """Un principal repetido no convierte un 1 a N mixto en un N a M rechazado."""
        principal = self._Principales(1)[0]
        objetos = [
            ObjetoSecurable(identificador="ventas", tipo=TipoObjeto.CATALOGO),
            ObjetoSecurable(identificador="ventas.core.t1", tipo=TipoObjeto.TABLA_DELTA),
        ]
        lote = SolicitudLoteGrant(
            principales=[principal, principal], privilegios=["SELECT"], objetos=objetos
        )
        assert len(lote.NormalizarAItems()) == 2
