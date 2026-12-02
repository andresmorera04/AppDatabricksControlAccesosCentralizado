"""Prueba unitaria del manifiesto de despliegue y la configuración de la UI.

Change C9 (`web-ui-minimalista`), capability `grant-management-ui`.

Fija dos contratos del empaquetado de la Databricks App (design.md D1/D11):

1. **Manifiesto ``app.yaml``** (documentación oficial de Databricks Apps,
   "Configure app execution"): arranca ``python app.py``, que lanza uvicorn
   con un único proceso en el puerto que inyecta la plataforma (change
   `fronted-mejorado-base`, tarea 9.1); declara el health check sobre la ruta
   de salud del API configurada en ``api`` y únicamente variables de entorno
   no sensibles.

2. **Configuración ``config/app_properties.json``**: la regla estricta "código
   NO hardcodeado" extiende a la UI sus valores parametrizables — nombres de
   atributos de entorno y del header OBO (protocolo de Databricks Apps),
   límites de descubrimiento/lote e identificador lógico del singleton
   ``USO_TOKEN`` —, leídos mediante ``ConfiguracionApp.Cargar()`` y
   ``ObtenerAtributo(nombre)`` sin modificar el cargador de C2.

Ninguno de los dos artefactos puede incrustar hosts, tokens, secretos ni ids
de recurso: el host llega por la variable de entorno que inyecta la
plataforma, los secretos por los mecanismos de Databricks Apps y los ids de
recurso por ``resources``/``valueFrom`` cuando el gate OBO (tarea 2.4) los
valide.
"""

from pathlib import Path

import yaml

from control_accesos.configuracion.configuracion_app import ConfiguracionApp

# Raíz del proyecto, derivada de la ubicación de este archivo de pruebas
# (tests/unitarias/ -> raíz), sin escribir rutas absolutas a mano.
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]

# Manifiesto de la Databricks App: nombre, ruta y contrato de arranque.
NOMBRE_ARCHIVO_MANIFIESTO = "app.yaml"
RUTA_ARCHIVO_MANIFIESTO = RAIZ_PROYECTO / NOMBRE_ARCHIVO_MANIFIESTO

# Nombre del punto de entrada de la App: el manifiesto debe arrancar
# exactamente este archivo.
NOMBRE_ARCHIVO_ENTRADA = "app.py"

# Comando de arranque exigido como secuencia (documentación oficial de
# app.yaml). Desde `fronted-mejorado-base` (tarea 9.1) la App arranca con
# Python: `app.py`
# lanza uvicorn en el puerto que inyecta la plataforma. El comando del
# manifiesto no se ejecuta en un shell, así que no podría expandir la variable
# del puerto por sí mismo.
COMANDO_ESPERADO_MANIFIESTO = ["python", NOMBRE_ARCHIVO_ENTRADA]

# Prefijo de las variables de entorno del framework de la interfaz anterior
# (retirado en la tarea 10.4): no deben volver al manifiesto.
PREFIJO_VARIABLES_STREAMLIT = "STREAMLIT"

# Ruta del health check: la operación de salud del API, tomada del archivo de
# propiedades para no repetirla.
def _RutaSaludDelApi():
    """Ruta de salud del API según el archivo de propiedades (tarea 3.1)."""
    rutas = ConfiguracionApp.Cargar().ObtenerAtributo("api")
    return f"{rutas['prefijo']}{rutas['ruta_salud']}"

# Patrones prohibidos en ambos artefactos: prefijo de personal access token
# de Databricks (`dapi...`) y URLs absolutas (el host del workspace lo inyecta
# la plataforma vía variable de entorno, nunca se incrusta).
PATRONES_SENSIBLES_PROHIBIDOS = ("dapi", "https://", "http://")

# Atributos de la UI en config/app_properties.json y sus valores de protocolo
# esperados (contratos de la plataforma Databricks Apps, no preferencias):
# - header del token OBO documentado por Databricks Apps;
# - variable de entorno del host del workspace inyectada por el runtime;
# - variable de entorno del cómputo serverless para Databricks Connect.
NOMBRE_ATRIBUTO_ENCABEZADO_TOKEN_OBO = "nombre_encabezado_token_obo"
VALOR_ESPERADO_ENCABEZADO_TOKEN_OBO = "x-forwarded-access-token"

NOMBRE_ATRIBUTO_VARIABLE_ENTORNO_HOST = "variable_entorno_host_workspace"
VALOR_ESPERADO_VARIABLE_ENTORNO_HOST = "DATABRICKS_HOST"

NOMBRE_ATRIBUTO_VARIABLE_ENTORNO_COMPUTE = (
    "variable_entorno_compute_serverless"
)
VALOR_ESPERADO_VARIABLE_ENTORNO_COMPUTE = "DATABRICKS_SERVERLESS_COMPUTE_ID"

# Atributos numéricos de la UI: límites de descubrimiento y de lote
# (design.md D6/D7). Sus valores concretos son política del proyecto y viven
# en el archivo de propiedades; aquí se exige tipo y coherencia, no un número.
NOMBRE_ATRIBUTO_LIMITE_OPCIONES = "limite_opciones_descubrimiento"
NOMBRE_ATRIBUTO_TAMANO_PAGINA = "tamano_pagina_descubrimiento"
NOMBRE_ATRIBUTO_LIMITE_ITEMS_LOTE = "limite_items_por_lote"

# Identificador lógico del singleton USO_TOKEN: el dominio rechaza
# identificadores vacíos y el canal real ya omite el segmento de id en la
# ruta `authorization/tokens` (C8), así que la UI necesita un valor lógico
# configurable y no vacío.
NOMBRE_ATRIBUTO_IDENTIFICADOR_TOKEN = "identificador_logico_uso_token"

# Warehouse del SQL OBO (decisión humana 2026-11-27, design.md D13):
# `IdWarehouse` es una cadena dinámica por entorno (vacía por defecto; cada
# despliegue Free/Azure la fija) y el nombre de su variable de entorno.
NOMBRE_ATRIBUTO_ID_WAREHOUSE = "id_warehouse"
NOMBRE_ATRIBUTO_VARIABLE_ENTORNO_ID_WAREHOUSE = "variable_entorno_id_warehouse"
VALOR_ESPERADO_VARIABLE_ENTORNO_ID_WAREHOUSE = "CONTROL_ACCESOS_ID_WAREHOUSE"

# Mapa atributo -> valor de protocolo esperado (aserción exacta).
ATRIBUTOS_CON_VALOR_DE_PROTOCOLO = {
    NOMBRE_ATRIBUTO_ENCABEZADO_TOKEN_OBO: VALOR_ESPERADO_ENCABEZADO_TOKEN_OBO,
    NOMBRE_ATRIBUTO_VARIABLE_ENTORNO_HOST: VALOR_ESPERADO_VARIABLE_ENTORNO_HOST,
    NOMBRE_ATRIBUTO_VARIABLE_ENTORNO_COMPUTE: (
        VALOR_ESPERADO_VARIABLE_ENTORNO_COMPUTE
    ),
    NOMBRE_ATRIBUTO_VARIABLE_ENTORNO_ID_WAREHOUSE: (
        VALOR_ESPERADO_VARIABLE_ENTORNO_ID_WAREHOUSE
    ),
}

# Atributos que deben ser cadenas no vacías (sin valor exacto exigido).
ATRIBUTOS_CADENA_NO_VACIA = (NOMBRE_ATRIBUTO_IDENTIFICADOR_TOKEN,)

# Atributos que deben ser enteros positivos.
ATRIBUTOS_ENTERO_POSITIVO = (
    NOMBRE_ATRIBUTO_LIMITE_OPCIONES,
    NOMBRE_ATRIBUTO_TAMANO_PAGINA,
    NOMBRE_ATRIBUTO_LIMITE_ITEMS_LOTE,
)


def _LeerTextoManifiesto():
    """Lee el texto crudo del manifiesto, exigiendo su existencia.

    Returns:
        str: contenido de app.yaml.

    Raises:
        AssertionError: si el manifiesto no existe en la raíz del proyecto.
    """
    assert RUTA_ARCHIVO_MANIFIESTO.is_file(), (
        f"El manifiesto {NOMBRE_ARCHIVO_MANIFIESTO} no existe en la raíz del "
        f"proyecto. Es obligatorio para desplegar la UI como Databricks App "
        f"(design.md D1)."
    )
    return RUTA_ARCHIVO_MANIFIESTO.read_text(encoding="utf-8")


def _CargarManifiesto():
    """Parsea el manifiesto con PyYAML y exige un mapeo raíz.

    Returns:
        dict: estructura del manifiesto.
    """
    datos = yaml.safe_load(_LeerTextoManifiesto())
    assert isinstance(datos, dict), (
        f"{NOMBRE_ARCHIVO_MANIFIESTO} debe contener un mapeo YAML de "
        f"configuración de la App; se encontró: {type(datos).__name__}"
    )
    return datos


def TestManifiestoArrancaLaEntradaDeLaApp():
    """app.yaml arranca `python app.py` (servidor FastAPI, tarea 9.1)."""
    datos = _CargarManifiesto()

    assert datos.get("command") == COMANDO_ESPERADO_MANIFIESTO, (
        f"El comando del manifiesto debe ser {COMANDO_ESPERADO_MANIFIESTO}; "
        f"se encontró: {datos.get('command')!r}"
    )


def TestEntradaArrancaUnSoloProcesoEnElPuertoDeLaPlataforma():
    """`app.py` arranca uvicorn con un único proceso en el puerto inyectado.

    El almacén de previsualizaciones vive en memoria (design.md D5): con más
    de un proceso, una confirmación podría llegar a otro sin el estado.
    """
    import app

    configuracion = ConfiguracionApp.Cargar()
    servidor = configuracion.ObtenerAtributo("servidor")
    llamadas = []

    app.Ejecutar(
        ejecutar_servidor=lambda *argumentos, **opciones: llamadas.append((argumentos, opciones)),
        entorno={servidor["variable_entorno_puerto"]: "8123"},
    )

    (argumentos, opciones), = llamadas
    assert opciones["workers"] == 1
    assert opciones["port"] == 8123
    assert opciones["host"] == servidor["anfitrion"]
    assert opciones["factory"] is True
    assert argumentos == ("control_accesos.api.aplicacion:CrearAplicacionDesdeConfiguracion",)


def TestEntradaUsaElPuertoPorDefectoSinVariable():
    """Sin la variable de la plataforma, la entrada usa el puerto por defecto."""
    import app

    servidor = ConfiguracionApp.Cargar().ObtenerAtributo("servidor")
    llamadas = []

    app.Ejecutar(ejecutar_servidor=lambda *a, **o: llamadas.append(o), entorno={})

    assert llamadas[0]["port"] == servidor["puerto_por_defecto"]


def TestConfiguracionDelServidorConUnSoloProceso():
    """El archivo de propiedades fija un único proceso de trabajo."""
    assert ConfiguracionApp.Cargar().ObtenerAtributo("servidor")["procesos_de_trabajo"] == 1


def TestManifiestoDeclaraLaSaludDelApi():
    """app.yaml apunta la verificación de salud a la operación de salud del API."""
    datos = _CargarManifiesto()

    health_check = datos.get("health_check")
    assert isinstance(health_check, dict), "app.yaml debe declarar 'health_check' con 'path'."
    assert health_check.get("path") == _RutaSaludDelApi(), (
        f"El health check debe usar la ruta de salud del API ({_RutaSaludDelApi()}); "
        f"se encontró: {health_check.get('path')!r}"
    )


def TestManifiestoSinVariablesDeStreamlit():
    """El manifiesto ya no declara variables de Streamlit."""
    nombres = [entrada.get("name", "") for entrada in (_CargarManifiesto().get("env") or [])]

    assert not [nombre for nombre in nombres if nombre.upper().startswith(PREFIJO_VARIABLES_STREAMLIT)]


def TestModoSimuladoDesactivadoParaElDespliegue():
    """El archivo distribuido nunca activa los servicios simulados (tarea 6.8)."""
    assert ConfiguracionApp.Cargar().ObtenerAtributo("modo_canales_simulados") is False


def TestManifiestoSoloVariablesNoSensibles():
    """Las variables de entorno del manifiesto deben ser no sensibles."""
    datos = _CargarManifiesto()
    entradas = datos.get("env", []) or []

    assert isinstance(entradas, list), (
        f"La clave 'env' del manifiesto debe ser una lista de entradas "
        f"nombre/valor; se encontró: {type(entradas).__name__}"
    )
    for entrada in entradas:
        assert isinstance(entrada, dict) and "name" in entrada, (
            f"Cada entrada de 'env' debe ser un mapeo con 'name'; se "
            f"encontró: {entrada!r}"
        )

    # Ningún valor del manifiesto puede parecer un secreto o un host: ni
    # prefijo de PAT (`dapi`), ni URLs absolutas.
    texto_crudo = _LeerTextoManifiesto().lower()
    lineas_sin_comentario = "\n".join(
        linea
        for linea in texto_crudo.splitlines()
        if not linea.strip().startswith("#")
    )
    for patron in PATRONES_SENSIBLES_PROHIBIDOS:
        assert patron not in lineas_sin_comentario, (
            f"{NOMBRE_ARCHIVO_MANIFIESTO} no debe incrustar secretos ni "
            f"hosts: se encontró el patrón prohibido '{patron}' fuera de "
            f"comentarios. El host llega por variable de entorno inyectada y "
            f"los secretos por los mecanismos de Databricks Apps "
            f"(design.md D4/D11)."
        )


def TestConfiguracionExponeAtributosDeLaUi():
    """config/app_properties.json declara los atributos de la UI (D11)."""
    configuracion = ConfiguracionApp.Cargar()

    # Valores de protocolo: aserción exacta (contratos de la plataforma).
    for nombre, esperado in ATRIBUTOS_CON_VALOR_DE_PROTOCOLO.items():
        obtenido = configuracion.ObtenerAtributo(nombre)
        assert obtenido == esperado, (
            f"El atributo '{nombre}' debe valer '{esperado}' (contrato de la "
            f"plataforma Databricks Apps); se encontró: {obtenido!r}"
        )

    # Cadenas no vacías: el identificador lógico del singleton USO_TOKEN.
    for nombre in ATRIBUTOS_CADENA_NO_VACIA:
        obtenido = configuracion.ObtenerAtributo(nombre)
        assert isinstance(obtenido, str) and obtenido.strip(), (
            f"El atributo '{nombre}' debe ser una cadena no vacía; se "
            f"encontró: {obtenido!r}"
        )

    # Enteros positivos: límites de descubrimiento y de lote.
    for nombre in ATRIBUTOS_ENTERO_POSITIVO:
        obtenido = configuracion.ObtenerAtributo(nombre)
        assert isinstance(obtenido, int) and obtenido > 0, (
            f"El atributo '{nombre}' debe ser un entero positivo; se "
            f"encontró: {obtenido!r}"
        )

    # Coherencia entre límites: la página de descubrimiento no puede superar
    # el límite total de opciones.
    limite_opciones = configuracion.ObtenerAtributo(
        NOMBRE_ATRIBUTO_LIMITE_OPCIONES
    )
    tamano_pagina = configuracion.ObtenerAtributo(
        NOMBRE_ATRIBUTO_TAMANO_PAGINA
    )
    assert tamano_pagina <= limite_opciones, (
        f"'{NOMBRE_ATRIBUTO_TAMANO_PAGINA}' ({tamano_pagina}) no puede "
        f"superar '{NOMBRE_ATRIBUTO_LIMITE_OPCIONES}' ({limite_opciones})."
    )


def TestConfiguracionDeclaraIdWarehouseDinamico():
    """IdWarehouse es una cadena dinámica por entorno (vacía por defecto)."""
    configuracion = ConfiguracionApp.Cargar()

    id_warehouse = configuracion.ObtenerAtributo(NOMBRE_ATRIBUTO_ID_WAREHOUSE)
    assert isinstance(id_warehouse, str), (
        f"'{NOMBRE_ATRIBUTO_ID_WAREHOUSE}' debe ser una cadena (vacía por "
        f"defecto; el valor real lo fija cada entorno Free/Azure); se "
        f"encontró: {id_warehouse!r}"
    )


def TestConfiguracionNoIncrustaSecretosNiHosts():
    """Ningún atributo de configuración incrusta secretos o hosts."""
    configuracion = ConfiguracionApp.Cargar()

    for nombre, valor in configuracion.atributos.items():
        if not isinstance(valor, str):
            continue
        valor_minusculas = valor.lower()
        for patron in PATRONES_SENSIBLES_PROHIBIDOS:
            assert patron not in valor_minusculas, (
                f"El atributo '{nombre}' contiene el patrón prohibido "
                f"'{patron}': la configuración declara nombres de variables "
                f"y límites, nunca valores sensibles ni hosts "
                f"(design.md D11)."
            )
