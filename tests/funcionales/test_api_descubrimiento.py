"""Pruebas funcionales de las operaciones de descubrimiento (tarea 6.4).

Change `fronted-mejorado-base`, capabilities `app-web-api` y
`grant-management-ui` («Descubrimiento de principals y objetos» y «Selección
de contenedores en cascada»).

- principals por tipo, catálogos, esquemas de un catálogo y objetos de un tipo
  dentro de sus contenedores;
- un fallo de descubrimiento responde con un código propio y un mensaje
  redactado, distinguible de una lista vacía;
- los contenedores exigidos por el tipo son obligatorios.
"""

from _soporte_api import SECRETO, DescubrimientoFalso, ErrorDeDescubrimiento, MontarApi


def TestPrincipalesPorTipo():
    """Los principals se listan por tipo, con identificador y etiqueta."""
    entorno = MontarApi()

    usuarios = entorno.cliente.get(
        entorno.Ruta("ruta_principales"), params={"tipo_principal": "usuario"}, headers=entorno.Encabezados()
    ).json()
    grupos = entorno.cliente.get(
        entorno.Ruta("ruta_principales"), params={"tipo_principal": "grupo"}, headers=entorno.Encabezados()
    ).json()

    assert usuarios == {
        "opciones": [{"tipo": "usuario", "identificador": "ana@empresa.com", "etiqueta": "ana@empresa.com"}],
        "truncado": False,
    }
    assert [opcion["tipo"] for opcion in grupos["opciones"]] == ["grupo"]


def TestCatalogos():
    """Los catálogos se listan por nombre."""
    entorno = MontarApi()

    datos = entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados()).json()

    assert datos == {"opciones": ["ventas"], "truncado": False}


def TestEsquemasDeUnCatalogo():
    """Los esquemas de un catálogo se listan por su nombre simple."""
    entorno = MontarApi()

    datos = entorno.cliente.get(
        entorno.Ruta("ruta_esquemas"), params={"catalogo": "ventas"}, headers=entorno.Encabezados()
    ).json()

    assert datos == {"opciones": ["core"], "truncado": False}


def TestEsquemasExigenCatalogo():
    """Sin catálogo, el listado de esquemas se rechaza como entrada inválida."""
    entorno = MontarApi()

    respuesta = entorno.cliente.get(entorno.Ruta("ruta_esquemas"), headers=entorno.Encabezados())

    assert respuesta.status_code == 422


def TestObjetosDeUnTipoEnSusContenedores():
    """Las tablas se listan con catálogo y esquema, solo del tipo pedido."""
    entorno = MontarApi()

    datos = entorno.cliente.get(
        entorno.Ruta("ruta_objetos"),
        params={"tipo_objeto": "tabla_delta", "catalogo": "ventas", "esquema": "core"},
        headers=entorno.Encabezados(),
    ).json()

    assert datos == {
        "opciones": [
            {"tipo": "tabla_delta", "identificador": "ventas.core.clientes", "etiqueta": "ventas.core.clientes"}
        ],
        "truncado": False,
    }


def TestObjetosSinElContenedorExigido():
    """Un tipo contenido en un esquema exige catálogo y esquema."""
    entorno = MontarApi()

    respuesta = entorno.cliente.get(
        entorno.Ruta("ruta_objetos"),
        params={"tipo_objeto": "tabla_delta", "catalogo": "ventas"},
        headers=entorno.Encabezados(),
    )

    assert respuesta.status_code == 422
    assert any(error["campo"] == "esquema" for error in respuesta.json()["errores"])


def TestObjetosDelPlanoDeControlConNombre():
    """Un objeto del plano de control se ofrece con su nombre y su identificador."""
    entorno = MontarApi()

    datos = entorno.cliente.get(
        entorno.Ruta("ruta_objetos"), params={"tipo_objeto": "sql_warehouse"}, headers=entorno.Encabezados()
    ).json()

    assert datos["opciones"] == [
        {"tipo": "sql_warehouse", "identificador": "abc123", "etiqueta": "Warehouse de ventas (abc123)"}
    ]


def TestListaVaciaNoEsUnFallo():
    """Un contenedor sin objetos responde una lista vacía, no un error."""
    entorno = MontarApi(DescubrimientoFalso(catalogos=()))

    respuesta = entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados())

    assert respuesta.status_code == 200
    assert respuesta.json() == {"opciones": [], "truncado": False}


def TestFalloDeDescubrimientoDistinguibleYRedactado():
    """Un fallo responde 503 con su código y un mensaje sin el secreto."""
    entorno = MontarApi(DescubrimientoFalso(fallo=ErrorDeDescubrimiento()))

    respuesta = entorno.cliente.get(entorno.Ruta("ruta_catalogos"), headers=entorno.Encabezados())

    assert respuesta.status_code == 503
    assert respuesta.json()["codigo"] == "descubrimiento_fallido"
    assert respuesta.json()["mensaje"]
    assert SECRETO not in respuesta.text


def TestDescubrimientoExigeIdentidad():
    """Las operaciones de descubrimiento exigen identidad."""
    entorno = MontarApi()

    assert entorno.cliente.get(entorno.Ruta("ruta_catalogos")).status_code == 401
    assert entorno.verticales_creadas == []
