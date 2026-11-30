"""Descubrimiento del cómputo serverless (change `ui-uso-real`, tarea 4.2, D9).

Observación 6 de H5: «Default Automated Compute» sale del listado de políticas
de cómputo y se ofrece junto al interactivo, ambos con su nombre.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from control_accesos.canales.reales.descubrimiento_control import (
    DescubridorControl,
    ErrorListadoControl,
)
from control_accesos.dominio.enumeraciones import TipoObjeto
from control_accesos.ui.servicio_descubrimiento import ServicioDescubrimientoUi

RAIZ = Path(__file__).resolve().parents[2]
INTERACTIVO = SimpleNamespace(serverless_compute_id="id-int", name="Interactivo")
AUTOMATIZADO = SimpleNamespace(compute_policy_id="id-aut", display_name="Automatizado")


def _Servicio(registros):
    def listar():
        if isinstance(registros, Exception):
            raise registros
        return list(registros)

    return listar


def _Descubridor(politicas=(AUTOMATIZADO,), limite=None):
    vacio = SimpleNamespace(list=lambda: [])
    sp = SimpleNamespace(
        clusters=vacio,
        serverless_compute_service=SimpleNamespace(
            list=_Servicio([INTERACTIVO]),
            list_compute_policies=_Servicio(politicas),
        ),
    )
    return DescubridorControl(
        cliente_sp=sp,
        cliente_obo=SimpleNamespace(warehouses=vacio, apps=vacio),
        identificador_logico_token="workspace",
        limite=limite,
    )


def TestSeOfrecenAmbosComputosServerless():
    objetos = _Descubridor().ListarServerless()

    assert [(o.identificador, o.nombre) for o in objetos] == [
        ("id-int", "Interactivo"),
        ("id-aut", "Automatizado"),
    ]
    assert {o.tipo for o in objetos} == {TipoObjeto.COMPUTO_SERVERLESS}


def TestElFalloDeUnListadoNoProduceUnaListaParcial():
    with pytest.raises(ErrorListadoControl):
        _Descubridor(politicas=RuntimeError("denegado")).ListarServerless()


def TestElLimiteAplicaAlConjunto():
    assert len(_Descubridor(limite=1).ListarServerless()) == 1


def TestElServicioExponeElNombreDeCadaObjeto():
    servicio = ServicioDescubrimientoUi(descubridor_control=_Descubridor())

    objetos = servicio.DescubrirServerless()

    assert [servicio.EtiquetaDe(o) for o in objetos] == [
        "Interactivo",
        "Automatizado",
    ]


def TestElModuloNoEmbebeNombresNiIdentificadores():
    codigo = (
        RAIZ / "control_accesos/canales/reales/descubrimiento_control.py"
    ).read_text(encoding="utf-8")

    assert "Default Automated Compute" not in codigo
    assert "Default Interactive Compute" not in codigo
