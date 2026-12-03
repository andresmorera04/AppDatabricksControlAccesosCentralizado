"""Volúmenes y external locations por SQL con OBO (change `ui-uso-real`, 4.1, D8).

Observación 5 de H5: el token OBO no puede obtener un scope para esas APIs, así
que se listan con `SHOW` por la sesión SQL del llamante (scope `sql`).
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from control_accesos.canales.reales.descubrimiento_uc import (
    DescubridorUc,
    ErrorListadoUc,
)
from control_accesos.dominio.enumeraciones import TipoObjeto

RAIZ = Path(__file__).resolve().parents[2]


class SesionFalsa:
    def __init__(self, filas=(), excepcion=None):
        self.filas = list(filas)
        self.excepcion = excepcion
        self.sentencias = []

    def sql(self, sentencia):
        self.sentencias.append(sentencia)
        if self.excepcion is not None:
            raise self.excepcion
        return self.filas


def _SdkProhibido():
    """Cliente SDK cuyas APIs de volúmenes y external locations no deben usarse."""

    def prohibido(**_):
        raise AssertionError("El token OBO no puede usar esta API.")

    servicio = SimpleNamespace(list=prohibido)
    nombres = (
        "catalogs", "schemas", "tables", "volumes", "registered_models",
        "external_locations", "connections",
    )
    return SimpleNamespace(**{nombre: servicio for nombre in nombres})


def _Descubridor(sesion, limite=None, cliente=None):
    return DescubridorUc(
        cliente=cliente or _SdkProhibido(), limite=limite, sesion_sql=sesion
    )


def TestVolumenesPorShowConNombreCalificado():
    sesion = SesionFalsa([["oro", "archivos"], ["oro", "modelos"]])

    objetos = _Descubridor(sesion).ListarVolumenes("ventas", "oro")

    assert sesion.sentencias == ["SHOW VOLUMES IN `ventas`.`oro`"]
    assert [o.identificador for o in objetos] == [
        "ventas.oro.archivos", "ventas.oro.modelos",
    ]
    assert {o.tipo for o in objetos} == {TipoObjeto.VOLUMEN}


def TestExternalLocationsPorShow():
    sesion = SesionFalsa([["zona", "s3://bucket/zona", ""]])

    (objeto,) = _Descubridor(sesion).ListarExternalLocations()

    assert sesion.sentencias == ["SHOW EXTERNAL LOCATIONS"]
    assert (objeto.identificador, objeto.tipo) == (
        "zona", TipoObjeto.EXTERNAL_LOCATION,
    )


def TestLosIdentificadoresSeEntrecomillanSinPermitirInyeccion():
    sesion = SesionFalsa()

    _Descubridor(sesion).ListarVolumenes("ven`tas", "oro; DROP TABLE x")

    assert sesion.sentencias == [
        "SHOW VOLUMES IN `ven``tas`.`oro; DROP TABLE x`"
    ]


@pytest.mark.parametrize(
    "listar",
    [
        lambda d: d.ListarVolumenes("ventas", "oro"),
        lambda d: d.ListarExternalLocations(),
    ],
)
def TestElFalloEsControladoYDistintoDeListaVacia(listar):
    assert listar(_Descubridor(SesionFalsa())) == ()
    with pytest.raises(ErrorListadoUc, match="denegado"):
        listar(_Descubridor(SesionFalsa(excepcion=RuntimeError("denegado"))))


def TestSinSesionSqlElListadoFallaDeFormaControlada():
    with pytest.raises(ErrorListadoUc):
        _Descubridor(None).ListarExternalLocations()


def TestElLimiteDeOpcionesAplica():
    sesion = SesionFalsa([["oro", f"v{i}"] for i in range(5)])

    assert len(_Descubridor(sesion, limite=2).ListarVolumenes("c", "oro")) == 2


def TestLaComposicionUsaLaSesionDelLlamante():
    codigo = (RAIZ / "control_accesos/ui/composicion.py").read_text(
        encoding="utf-8"
    )

    assert "sesion_sql=contexto_llamante.sesion_sql" in codigo


def TestElRecorteAlTopeSeInforma():
    """Change `fronted-mejorado-seleccion`, tarea 4.4: el recorte ya no es silencioso."""
    sesion = SesionFalsa([["oro", f"v{i}"] for i in range(5)])
    descubridor = _Descubridor(sesion, limite=2)
    descubridor.ListarVolumenes("c", "oro")
    assert descubridor.ultimo_listado_truncado is True

    sin_recorte = _Descubridor(sesion, limite=5)
    sin_recorte.ListarVolumenes("c", "oro")
    assert sin_recorte.ultimo_listado_truncado is False

    sin_tope = _Descubridor(sesion)
    sin_tope.ListarVolumenes("c", "oro")
    assert sin_tope.ultimo_listado_truncado is False
