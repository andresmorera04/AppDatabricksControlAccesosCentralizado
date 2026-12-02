"""Entrada de la Databricks App `SecurityManager` (change `fronted-mejorado-base`).

Design.md D1, D5 y D10. La App se sirve con FastAPI, que entrega el API y el
frontend compilado (`frontend/dist`). La plataforma arranca este archivo con
`python app.py` (app.yaml); aquí se lanza uvicorn:

- en el puerto que inyecta la plataforma (variable configurada en
  `servidor.variable_entorno_puerto`) o, en local, en el puerto por defecto;
- con UN SOLO proceso de trabajo (`servidor.procesos_de_trabajo`): el almacén
  de previsualizaciones vive en memoria y una confirmación debe llegar al
  mismo proceso que la previsualizó;
- con la fábrica `CrearAplicacionDesdeConfiguracion`, que compone los
  servicios según el archivo de propiedades.

Importar este módulo no arranca nada: el servidor solo corre al ejecutarlo.
"""

import os

from control_accesos.configuracion import ConfiguracionApp

# Atributo del archivo de propiedades con los parámetros del servidor.
ATRIBUTO_SERVIDOR = "servidor"

# Fábrica de la aplicación que uvicorn invoca al arrancar.
FABRICA_APLICACION = "control_accesos.api.aplicacion:CrearAplicacionDesdeConfiguracion"


def Ejecutar(ejecutar_servidor=None, entorno=None):
    """Arranca el servidor de la App.

    Args:
        ejecutar_servidor (callable | None): función que arranca el servidor
            (por defecto `uvicorn.run`; inyectable en las pruebas).
        entorno (Mapping | None): variables de entorno; None usa las del proceso.
    """
    if ejecutar_servidor is None:
        import uvicorn

        ejecutar_servidor = uvicorn.run
    entorno = os.environ if entorno is None else entorno
    servidor = ConfiguracionApp.Cargar().ObtenerAtributo(ATRIBUTO_SERVIDOR)
    puerto = int(entorno.get(servidor["variable_entorno_puerto"]) or servidor["puerto_por_defecto"])
    ejecutar_servidor(
        FABRICA_APLICACION,
        factory=True,
        host=servidor["anfitrion"],
        port=puerto,
        workers=int(servidor["procesos_de_trabajo"]),
    )


if __name__ == "__main__":
    Ejecutar()
