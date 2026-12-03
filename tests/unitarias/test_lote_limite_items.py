"""Pruebas unitarias del límite de ítems por lote (change `fronted-mejorado-seleccion`).

Spec `batch-grant-operations` - «Límite de ítems por lote» (design.md D9,
tarea 1.5): todo lote cuya normalización supere el límite configurado
(`limite_items_por_lote` del archivo de propiedades) se rechaza antes de
generar ítems, con un mensaje que indica el límite y la cantidad calculada.
El límite se aplica en la entrada del lote (dominio), en el planificador y
pipeline que la construyen, y en el servicio de solicitud de la interfaz.
"""

import pytest

from control_accesos.canales.simulados.canales_simulados import (
    CanalControlSimulado,
    CanalDatosSimulado,
)
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.dominio.errores import ErrorDominio
from control_accesos.dominio.modelos import ObjetoSecurable, Principal, SolicitudLoteGrant
from control_accesos.pipeline.pipeline_grants import PipelineGrants
from control_accesos.pipeline.planificador import Planificador
from control_accesos.ui.servicio_solicitud import ErrorSolicitudUi, ServicioSolicitudGrantsUi

# Límite pequeño para que las pruebas sean legibles; el valor real sale de la
# configuración (`limite_items_por_lote`).
LIMITE_PRUEBA = 6


def _Principales(cantidad):
    return [
        Principal(identificador=f"usuario{indice}@example.com", tipo=TipoPrincipal.USUARIO)
        for indice in range(1, cantidad + 1)
    ]


def _Tablas(cantidad):
    return [
        ObjetoSecurable(identificador=f"ventas.core.t{indice}", tipo=TipoObjeto.TABLA_DELTA)
        for indice in range(1, cantidad + 1)
    ]


class TestLimiteEnElDominio:
    """`SolicitudLoteGrant` aplica el límite recibido antes de generar ítems."""

    def TestLoteIgualAlLimiteSeAcepta(self):
        """Scenario: Lote dentro del límite (2 × 3 × 1 = 6 = límite)."""
        lote = SolicitudLoteGrant(
            principales=_Principales(2),
            privilegios=["SELECT"],
            objetos=_Tablas(3),
            limite_items=LIMITE_PRUEBA,
        )
        assert len(lote.NormalizarAItems()) == LIMITE_PRUEBA

    def TestLotePorEncimaDelLimiteSeRechazaConLimiteYCantidad(self):
        """Scenario: Lote por encima del límite (2 × 2 × 2 = 8 > 6)."""
        with pytest.raises(ErrorDominio) as error:
            SolicitudLoteGrant(
                principales=_Principales(2),
                privilegios=["SELECT", "MODIFY"],
                objetos=_Tablas(2),
                limite_items=LIMITE_PRUEBA,
            )
        mensaje = str(error.value)
        assert "6" in mensaje and "8" in mensaje
        assert "límite" in mensaje

    def TestLosRepetidosNoCuentanParaElLimite(self):
        """El límite se calcula sobre las combinaciones distintas, no sobre la entrada cruda."""
        principales = _Principales(2)
        lote = SolicitudLoteGrant(
            principales=principales + principales,
            privilegios=["SELECT"],
            objetos=_Tablas(3),
            limite_items=LIMITE_PRUEBA,
        )
        assert lote.CantidadDeItems() == LIMITE_PRUEBA

    def TestSinLimiteNoSeRestringe(self):
        """Sin límite (None) el lote conserva el comportamiento previo."""
        lote = SolicitudLoteGrant(
            principales=_Principales(3), privilegios=["SELECT"], objetos=_Tablas(4)
        )
        assert lote.CantidadDeItems() == 12

    @pytest.mark.parametrize("limite_invalido", [0, -1, "200", 2.5, True])
    def TestLimiteInvalidoSeRechaza(self, limite_invalido):
        """Un límite que no es un entero positivo es un error de configuración explícito."""
        with pytest.raises(ErrorDominio, match="límite"):
            SolicitudLoteGrant(
                principales=_Principales(1),
                privilegios=["SELECT"],
                objetos=_Tablas(1),
                limite_items=limite_invalido,
            )

    def TestElLimiteNoParticipaEnLaIgualdad(self):
        """Dos lotes con las mismas entradas son iguales aunque difiera el límite."""
        comun = dict(principales=_Principales(1), privilegios=["SELECT"], objetos=_Tablas(1))
        assert SolicitudLoteGrant(**comun, limite_items=10) == SolicitudLoteGrant(**comun)


class TestLimiteEnPlanificadorYPipeline:
    """El planificador y el pipeline pasan el límite configurado a la entrada del lote."""

    def TestPlanificadorRechazaElExcesoSinGenerarItems(self):
        planificador = Planificador(limite_items_por_lote=LIMITE_PRUEBA)
        with pytest.raises(ErrorDominio, match="límite"):
            planificador.PlanificarLoteDesdeEntradas(
                principales=_Principales(7), privilegios=["SELECT"], objetos=_Tablas(1)
            )

    def TestPipelineRechazaElExcesoSinInvocarCanales(self):
        canal_datos = CanalDatosSimulado()
        canal_control = CanalControlSimulado()
        pipeline = PipelineGrants(
            canal_datos=canal_datos,
            canal_control=canal_control,
            limite_items_por_lote=LIMITE_PRUEBA,
        )
        with pytest.raises(ErrorDominio, match="límite"):
            pipeline.ProcesarLoteDesdeEntradas(
                principales=_Principales(3), privilegios=["SELECT"], objetos=_Tablas(3)
            )
        assert not canal_datos.operaciones_ejecutadas
        assert not canal_control.operaciones_ejecutadas


class TestLimiteEnElServicioDeSolicitud:
    """El servicio de solicitud de la interfaz rechaza el exceso antes de previsualizar."""

    def TestSolicitudPorEncimaDelLimiteSeRechaza(self):
        servicio = ServicioSolicitudGrantsUi(limite_items_por_lote=LIMITE_PRUEBA)
        with pytest.raises(ErrorSolicitudUi) as error:
            servicio.Construir(_Principales(2), ["SELECT", "MODIFY"], _Tablas(2))
        mensaje = str(error.value)
        assert "6" in mensaje and "8" in mensaje

    def TestSolicitudUnoAUnoConMasPrivilegiosQueElLimiteSeRechaza(self):
        """El límite cuenta ítems: también aplica a 1 a 1 con muchos privilegios."""
        servicio = ServicioSolicitudGrantsUi(limite_items_por_lote=1)
        with pytest.raises(ErrorSolicitudUi, match="límite"):
            servicio.Construir(_Principales(1), ["SELECT", "MODIFY"], _Tablas(1))

    def TestSolicitudDentroDelLimiteSeAcepta(self):
        servicio = ServicioSolicitudGrantsUi(limite_items_por_lote=LIMITE_PRUEBA)
        solicitud = servicio.Construir(_Principales(2), ["SELECT"], _Tablas(3))
        assert solicitud.CantidadDeItems() == LIMITE_PRUEBA
