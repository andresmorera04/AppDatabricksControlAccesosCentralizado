"""Entrada delgada de la Databricks App `SecurityManager` (design.md D1/D2).

Carga la configuración y delega TODA la lógica en el controlador de la vertical
(`CrearVerticalUi`); aquí solo se renderizan las pantallas en español con
Streamlit. Sin contexto OBO (fuera de la App), la composición falla de forma
controlada y se muestra el motivo sin desplegar credenciales.

Streamlit reejecuta este archivo en cada interacción y la vertical se recompone
cada vez con la credencial del llamante. Lo único que persiste entre
interacciones es el estado de confirmación (huella, llamante y clasificación),
sin credenciales (change `ui-uso-real`, design.md D12).

No se ejecuta al importarse (el smoke test hace `import app`): `main()` corre
solo bajo `streamlit run app.py`, que ejecuta el archivo como `__main__`.
"""

from dataclasses import asdict

import streamlit as st

from control_accesos.configuracion.configuracion_app import ConfiguracionApp
from control_accesos.dominio.enumeraciones import TipoObjeto, TipoPrincipal
from control_accesos.ui.composicion import CrearVerticalUi
from control_accesos.ui.estado_sesion import EstadoSesionGrantsUi
from control_accesos.ui.redaccion import RedactorSecretos

# Título y descripción de la aplicación (interfaz en español, spec).
TITULO_APP = "SecurityManager — Control centralizado de accesos"
DESCRIPCION_APP = (
    "Otorga privilegios sobre objetos del plano de datos (Unity Catalog) "
    "y del plano de control (workspace) actuando, en cada escritura, con la "
    "autorización del usuario llamante."
)

# Indicador mientras se listan contenedores y objetos.
MENSAJE_LISTANDO = "Listando opciones…"

# Clave del estado de confirmación en la sesión de Streamlit.
CLAVE_ESTADO_CONFIRMACION = "estado_confirmacion"


def main():
    """Componer la vertical y renderizar selección → previsualización → reporte."""
    st.set_page_config(page_title="SecurityManager", layout="wide")
    st.title(TITULO_APP)
    st.caption(DESCRIPCION_APP)

    configuracion = ConfiguracionApp.Cargar()
    estado = st.session_state.setdefault(
        CLAVE_ESTADO_CONFIRMACION, EstadoSesionGrantsUi()
    )
    try:
        vertical = CrearVerticalUi(configuracion, estado_sesion=estado)
    except Exception as excepcion:  # noqa: BLE001 - error controlado sin secretos
        st.error(
            "No se pudo iniciar la aplicación con su sesión de usuario. Motivo: "
            f"{RedactorSecretos().MensajeDeErrorControlado(excepcion)}"
        )
        return

    controlador = vertical.controlador
    identidad = vertical.identidad

    usuario = controlador.IdentidadVisible(identidad)
    st.caption(f"Identidad: {usuario or 'sin identidad OBO disponible'}")

    hay_fallo_de_descubrimiento = _PantallaSeleccion(controlador, identidad)
    _PantallaPrevisualizacionYEjecucion(
        controlador, identidad, hay_fallo_de_descubrimiento
    )


def _AvisarFalloDeDescubrimiento(controlador):
    """Muestra el fallo del listado recién hecho. Devuelve True si lo hubo."""
    error = controlador.ErrorDescubrimiento()
    if error:
        st.error(f"No se pudieron descubrir las opciones: {error}")
    return error is not None


def _PantallaSeleccion(controlador, identidad):
    """Pantalla 1: principals, tipo de objeto, contenedores, objetos y privilegios.

    Returns:
        bool: True si algún listado falló.
    """
    st.subheader("Selección")

    # --- Principals: filtrados por tipo y usados tal como se eligen. ---
    tipo_principal = TipoPrincipal(
        st.selectbox(
            "Tipo de principal",
            [tipo.value for tipo in TipoPrincipal],
            key="tipo_principal",
        )
    )
    controlador.SeleccionarTipoPrincipal(tipo_principal)
    principales = {
        principal.identificador: principal
        for principal in controlador.ListarPrincipales(tipo_principal)
    }
    fallo = _AvisarFalloDeDescubrimiento(controlador)
    elegidos = []
    if principales:
        elegidos = st.multiselect(
            "Principal(es)",
            list(principales),
            key=f"principales::{tipo_principal.value}",
        )
    elif not fallo:
        st.info("No hay principals del tipo elegido en el workspace.")
    controlador.SeleccionarPrincipales([principales[i] for i in elegidos])

    # --- Objeto: contenedores en cascada y objetos finales. ---
    tipo_objeto = TipoObjeto(
        st.selectbox(
            "Tipo de objeto",
            [tipo.value for tipo in TipoObjeto],
            key="tipo_objeto",
        )
    )
    controlador.SeleccionarTipo(tipo_objeto)
    # Cada bloque tiene su zona: los privilegios se pintan antes de listar, así
    # nunca quedan a la vista los del tipo anterior (design.md D13).
    zona_objetos = st.container()
    zona_privilegios = st.container()
    with zona_privilegios:
        privilegios = st.multiselect(
            "Privilegios",
            controlador.ListarPrivilegios(tipo_objeto),
            key=f"privilegios::{tipo_objeto.value}",
        )
    controlador.SeleccionarPrivilegios(privilegios)
    with zona_objetos, st.spinner(MENSAJE_LISTANDO):
        fallo_objetos = _SeleccionarObjetos(controlador, tipo_objeto)

    hay_fallo = fallo or fallo_objetos
    if st.button("Previsualizar autorización", key="previsualizar",
                 disabled=hay_fallo):
        try:
            controlador.Previsualizar(identidad)
        except Exception as excepcion:  # noqa: BLE001 - motivo en español
            st.warning(
                "No se puede previsualizar: "
                f"{controlador.MensajeDeError(excepcion)}"
            )
    return hay_fallo


def _SeleccionarObjetos(controlador, tipo_objeto):
    """Elige contenedores en cascada y los objetos finales.

    Returns:
        bool: True si algún listado falló.
    """
    contenedores = controlador.ContenedoresRequeridos(tipo_objeto)
    catalogo = esquema = None

    if "catalogo" in contenedores:
        catalogos = controlador.ListarCatalogos()
        if _AvisarFalloDeDescubrimiento(controlador):
            return True
        if not catalogos:
            st.info("No hay catálogos visibles para su usuario.")
            return False
        catalogo = st.selectbox(
            "Catálogo", catalogos, index=None, key="catalogo",
            placeholder="Seleccione un catálogo",
        )
        controlador.SeleccionarCatalogo(catalogo)
        if catalogo is None:
            return False

    if "esquema" in contenedores:
        esquemas = controlador.ListarEsquemas(catalogo)
        if _AvisarFalloDeDescubrimiento(controlador):
            return True
        if not esquemas:
            st.info(f"No hay esquemas en el catálogo '{catalogo}'.")
            return False
        esquema = st.selectbox(
            "Esquema", esquemas, index=None, key=f"esquema::{catalogo}",
            placeholder="Seleccione un esquema",
        )
        controlador.SeleccionarEsquema(esquema)
        if esquema is None:
            return False

    objetos = {
        objeto.identificador: objeto
        for objeto in controlador.ListarObjetos(tipo_objeto)
    }
    if _AvisarFalloDeDescubrimiento(controlador):
        return True
    if not objetos:
        st.info("No hay objetos del tipo elegido para esta selección.")
        return False
    elegidos = st.multiselect(
        "Objeto(s)",
        list(objetos),
        format_func=lambda i: controlador.EtiquetaDe(objetos[i]),
        key=f"objetos::{tipo_objeto.value}::{catalogo}::{esquema}",
    )
    controlador.SeleccionarObjetos([objetos[i] for i in elegidos])
    return False


def _PantallaPrevisualizacionYEjecucion(controlador, identidad, hay_fallo):
    """Pantallas 2 y 3: previsualización del split y confirmación/reporte."""
    st.subheader("Previsualización y ejecución")

    aviso = controlador.AvisoDeObjetosNoDisponibles()
    if aviso:
        st.warning(aviso)

    filas = controlador.PrevisualizacionVigente(identidad)
    if filas is None:
        st.info("Seleccione principal, objeto y privilegios, y previsualice la autorización.")
        return

    st.dataframe([asdict(fila) for fila in filas])

    sin_ejecutables = not any(fila.estado == "ejecutable" for fila in filas)
    if st.button("Confirmar y ejecutar", key="confirmar",
                 disabled=hay_fallo or sin_ejecutables):
        try:
            reporte = controlador.ConfirmarYEejecutar(identidad)
        except Exception as excepcion:  # noqa: BLE001 - motivo en español
            st.error(
                "No se pudo ejecutar la solicitud: "
                f"{controlador.MensajeDeError(excepcion)}"
            )
            return
        if reporte is None:
            st.warning("Sin confirmación vigente: previsualice de nuevo.")
            return
        st.subheader("Reporte por ítem")
        st.dataframe([asdict(fila) for fila in reporte])
        totales = controlador.TotalesDelUltimoReporte()
        if totales is not None:
            st.caption(
                f"Total de ítems: {totales['total_items']} — "
                f"{totales['totales_por_estado']}"
            )


if __name__ == "__main__":
    main()
