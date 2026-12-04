"""Selección por nombres de principals y objetos (change `fronted-mejorado-seleccion`).

Paquete de la lógica que decide sobre los nombres escritos o pegados en el
selector inteligente (design.md D1: Python decide, el navegador presenta):

- `reglas`: reglas de separación y máximos, leídas de la configuración;
- `separacion`: separación de un texto en elementos y normalización de cada
  nombre (barra inclinada, acentos graves, clave sin mayúsculas);
- `formato`: formato de nombre exigido por grupo de tipos de objeto;
- resolución de nombres contra el workspace (principals y objetos).
"""
