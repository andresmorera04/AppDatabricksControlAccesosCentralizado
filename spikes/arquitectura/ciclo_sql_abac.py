"""Ciclo ABAC solo con Databricks SQL (change `spikes-extension-capacidades`).

Decisión del humano del 2026-12-14: los changes ABAC usan solo SQL, siempre
que se pruebe antes que SQL basta. Este módulo recorre todo lo que necesitan
`abac-politicas-consulta` y `abac-politicas-gestion` sin usar el SDK de
políticas ni el de governed tags:

- consulta: políticas propias y efectivas, detalle completo, funciones
  candidatas y sus parámetros, etiquetas de las columnas y definiciones de
  governed tags;
- gestión: comprobar la existencia antes de crear; crear un filtro (con
  `EXCEPT`, `WHEN`, `MATCH COLUMNS` y `USING COLUMNS`) y una máscara;
  reconstruir la política desde `DESCRIBE POLICY` y volver a crearla igual;
  modificar con `CREATE OR REPLACE`; detectar el conflicto con una política
  heredada; eliminar; y los errores de nombre repetido y de política
  inexistente.

Se usa igual en local (credencial del perfil) y en la App de spike (token OBO):
recibe una función `ejecutar(sentencia) -> (columnas, filas)` y no sabe por
qué vía llega.
"""

import re

ESTADO_OK = "ok"
ESTADO_FALLO = "fallo"

# Propiedades de DESCRIBE POLICY que no forman parte de la definición.
PROPIEDADES_DE_AUDITORIA = ("Created By", "Created At", "Updated By", "Updated At")

PATRON_CODIGO_ERROR = re.compile(r"\[([A-Z][A-Z_]+(?:\.[A-Z_]+)?)\]|ErrorClass=([A-Z_.]+)")


def CodigoDeError(texto):
    """Primer código de error de Databricks del texto (`POLICY_NOT_FOUND`, ...)."""
    coincidencia = PATRON_CODIGO_ERROR.search(texto or "")
    if not coincidencia:
        return None
    return coincidencia.group(1) or coincidencia.group(2)


def LeerDescribe(filas):
    """Convierte las filas `[propiedad, valor]` de DESCRIBE POLICY en un diccionario.

    Algunas propiedades vienen con espacios iniciales (`  Function Name`): se
    normalizan para no depender del formato ni del orden.
    """
    return {str(clave).strip(): valor for clave, valor in filas}


def Definicion(propiedades):
    """La definición sin los datos de auditoría (para comparar dos lecturas)."""
    return {clave: valor for clave, valor in propiedades.items() if clave not in PROPIEDADES_DE_AUDITORIA}


def _Principales(texto):
    return ", ".join(f"`{p.strip()}`" for p in str(texto).split(",") if p.strip())


def ReconstruirSentencia(propiedades, prefijo="CREATE OR REPLACE POLICY"):
    """Sentencia que vuelve a crear la política leída con DESCRIBE POLICY."""
    tipo = propiedades["Policy Type"]
    partes = [
        f"{prefijo} {propiedades['Name']} ON {propiedades['On Securable Type']} {propiedades['On Securable']}",
    ]
    if propiedades.get("Comment"):
        partes.append("COMMENT '" + str(propiedades["Comment"]).replace("'", "''") + "'")
    clausula = "ROW FILTER" if tipo == "ROW_FILTER" else "COLUMN MASK"
    partes.append(f"{clausula} {propiedades['Function Name']}")
    partes.append(f"TO {_Principales(propiedades['To Principals'])}")
    if propiedades.get("Except Principals"):
        partes.append(f"EXCEPT {_Principales(propiedades['Except Principals'])}")
    partes.append(f"FOR {propiedades.get('For Securable Type', 'TABLE')}S")
    if propiedades.get("When Condition"):
        partes.append(f"WHEN {propiedades['When Condition']}")
    if propiedades.get("Match Columns"):
        partes.append(f"MATCH COLUMNS {propiedades['Match Columns']}")
    if tipo == "COLUMN_MASK" and propiedades.get("On Column"):
        partes.append(f"ON COLUMN {propiedades['On Column']}")
    if propiedades.get("Using Columns"):
        partes.append(f"USING COLUMNS ({propiedades['Using Columns']})")
    return " ".join(partes)


class _Registro:
    """Ejecuta sentencias y guarda cada paso con su resultado o su error."""

    def __init__(self, ejecutar):
        self._ejecutar = ejecutar
        self.pasos = {}

    def Paso(self, clave, sentencia):
        try:
            columnas, filas = self._ejecutar(sentencia)
            self.pasos[clave] = {"estado": ESTADO_OK, "sentencia": sentencia, "columnas": columnas, "filas": filas}
            return filas
        except Exception as excepcion:  # noqa: BLE001 - el error es el dato
            texto = str(excepcion)
            self.pasos[clave] = {"estado": ESTADO_FALLO, "sentencia": sentencia, "error": texto[:600], "codigo": CodigoDeError(texto)}
            return None

    def Comprobar(self, clave, condicion, detalle=None):
        self.pasos[clave] = {"estado": ESTADO_OK if condicion else ESTADO_FALLO, "detalle": detalle}
        return condicion


def EjecutarCiclo(ejecutar, p):
    """Recorre el ciclo completo. `p` trae los objetos de prueba ya creados.

    Claves de `p`: esquema, tabla, funcion_filtro (un argumento), funcion_mascara,
    principal, excepto, clave_etiqueta, valor_etiqueta, prefijo.
    """
    r = _Registro(ejecutar)
    tabla, esquema = p["tabla"], p["esquema"]
    catalogo, esquema_corto = esquema.split(".")
    tabla_corta = tabla.split(".")[-1]
    condicion = f"has_tag_value('{p['clave_etiqueta']}', '{p['valor_etiqueta']}')"
    filtro = f"{p['prefijo']}_filtro"
    mascara = f"{p['prefijo']}_mascara"
    heredada = f"{p['prefijo']}_heredada"

    # --- Consulta: lo necesario para armar una política. ---
    r.Paso(
        "funciones_candidatas",
        "SELECT routine_catalog, routine_schema, routine_name, data_type FROM system.information_schema.routines "
        f"WHERE routine_catalog = '{catalogo}' AND routine_schema = '{esquema_corto}' ORDER BY routine_name",
    )
    r.Paso(
        "parametros_de_funciones",
        "SELECT specific_name, ordinal_position, parameter_name, data_type FROM system.information_schema.parameters "
        f"WHERE specific_catalog = '{catalogo}' AND specific_schema = '{esquema_corto}' ORDER BY specific_name, ordinal_position",
    )
    r.Paso(
        "etiquetas_de_columnas",
        f"SELECT column_name, tag_name, tag_value FROM {catalogo}.information_schema.column_tags "
        f"WHERE schema_name = '{esquema_corto}' AND table_name = '{tabla_corta}'",
    )
    r.Paso(
        "etiquetas_de_la_tabla",
        f"SELECT tag_name, tag_value FROM {catalogo}.information_schema.table_tags "
        f"WHERE schema_name = '{esquema_corto}' AND table_name = '{tabla_corta}'",
    )
    r.Paso("definiciones_governed_tags", "SELECT * FROM system.tags.governed_tags LIMIT 50")

    # --- Gestión: crear tras comprobar que el nombre no existe. ---
    antes = r.Paso("existencia_previa", f"SHOW POLICIES ON TABLE {tabla}") or []
    r.Comprobar("nombre_libre", all(fila[0] != filtro for fila in antes))
    sentencia_filtro = (
        f"CREATE POLICY {filtro} ON TABLE {tabla} COMMENT 'ciclo sql' ROW FILTER {p['funcion_filtro']} "
        f"TO `{p['principal']}` EXCEPT `{p['excepto']}` FOR TABLES WHEN has_tag_value('{p['clave_etiqueta']}', '{p['valor_etiqueta']}') "
        f"MATCH COLUMNS {condicion} AS c USING COLUMNS (c)"
    )
    r.Paso("crear_filtro", sentencia_filtro)
    r.Paso(
        "crear_mascara",
        f"CREATE POLICY {mascara} ON TABLE {tabla} COMMENT 'ciclo sql' COLUMN MASK {p['funcion_mascara']} "
        f"TO `{p['principal']}` EXCEPT `{p['excepto']}` FOR TABLES MATCH COLUMNS {condicion} AS c ON COLUMN c",
    )
    r.Paso("crear_duplicado", sentencia_filtro)

    # --- Consulta: detalle completo y reconstrucción exacta. ---
    reconstrucciones = {}
    for nombre in (filtro, mascara):
        filas = r.Paso(f"describe_{nombre}", f"DESCRIBE POLICY {nombre} ON TABLE {tabla}")
        if filas is None:
            continue
        leida = LeerDescribe(filas)
        sentencia = ReconstruirSentencia(leida)
        r.Paso(f"recrear_{nombre}", sentencia)
        releida = r.Paso(f"describe_tras_recrear_{nombre}", f"DESCRIBE POLICY {nombre} ON TABLE {tabla}")
        iguales = releida is not None and Definicion(LeerDescribe(releida)) == Definicion(leida)
        reconstrucciones[nombre] = r.Comprobar(
            f"reconstruccion_identica_{nombre}", iguales, {"sentencia_reconstruida": sentencia}
        )

    # --- Gestión: modificar con CREATE OR REPLACE y ver qué cambió. ---
    antes_de_modificar = LeerDescribe(r.Paso("describe_antes_de_modificar", f"DESCRIBE POLICY {filtro} ON TABLE {tabla}") or [])
    if antes_de_modificar:
        modificada = dict(antes_de_modificar, Comment="ciclo sql modificada")
        modificada.pop("Except Principals", None)
        r.Paso("modificar", ReconstruirSentencia(modificada))
        despues = LeerDescribe(r.Paso("describe_tras_modificar", f"DESCRIBE POLICY {filtro} ON TABLE {tabla}") or [])
        cambios = {
            clave: [antes_de_modificar.get(clave), despues.get(clave)]
            for clave in set(Definicion(antes_de_modificar)) | set(Definicion(despues))
            if antes_de_modificar.get(clave) != despues.get(clave)
        }
        r.Comprobar(
            "diferencia_detectada",
            set(cambios) == {"Comment", "Except Principals"},
            {"cambios": cambios},
        )

    # --- Gestión: conflicto con una política heredada del esquema. ---
    r.Paso(
        "crear_heredada",
        f"CREATE POLICY {heredada} ON SCHEMA {esquema} COMMENT 'ciclo sql' ROW FILTER {p['funcion_filtro']} "
        f"TO `{p['principal']}` FOR TABLES MATCH COLUMNS {condicion} AS c USING COLUMNS (c)",
    )
    efectivas = r.Paso("efectivas", f"SHOW EFFECTIVE POLICIES ON TABLE {tabla}") or []
    filtros_efectivos = [fila for fila in efectivas if fila[1] == "ROW_FILTER"]
    r.Comprobar(
        "conflicto_detectable",
        {fila[0] for fila in filtros_efectivos} >= {filtro, heredada},
        {"filtros_efectivos": [[fila[0], fila[6] if len(fila) > 6 else None] for fila in filtros_efectivos]},
    )
    propias = r.Paso("propias", f"SHOW POLICIES ON TABLE {tabla}") or []
    r.Comprobar("propias_sin_heredadas", heredada not in {fila[0] for fila in propias})

    # --- Gestión: eliminar y errores de idempotencia. ---
    for nombre, objeto in ((filtro, f"TABLE {tabla}"), (mascara, f"TABLE {tabla}"), (heredada, f"SCHEMA {esquema}")):
        r.Paso(f"eliminar_{nombre}", f"DROP POLICY {nombre} ON {objeto}")
    r.Paso("eliminar_inexistente", f"DROP POLICY {filtro} ON TABLE {tabla}")
    restantes = r.Paso("restantes", f"SHOW EFFECTIVE POLICIES ON TABLE {tabla}") or []
    r.Comprobar(
        "sin_residuos",
        not {fila[0] for fila in restantes} & {filtro, mascara, heredada},
        {"restantes": [fila[0] for fila in restantes]},
    )
    return r.pasos


# Pasos que deben fallar, con el código esperado.
FALLOS_ESPERADOS = {
    "crear_duplicado": "POLICY_ALREADY_EXISTS",
    "eliminar_inexistente": "POLICY_NOT_FOUND",
}
# Pasos que dependen de la edición del workspace: su fallo es un dato, no un error del ciclo.
PASOS_INFORMATIVOS = ("definiciones_governed_tags",)


def Evaluar(pasos):
    """Resumen del ciclo: qué pasos fallaron sin esperarlo."""
    inesperados = {}
    for clave, paso in pasos.items():
        if clave in PASOS_INFORMATIVOS:
            continue
        esperado = FALLOS_ESPERADOS.get(clave)
        if esperado:
            if paso["estado"] != ESTADO_FALLO or paso.get("codigo") != esperado:
                inesperados[clave] = paso
        elif paso["estado"] != ESTADO_OK:
            inesperados[clave] = paso
    return inesperados
