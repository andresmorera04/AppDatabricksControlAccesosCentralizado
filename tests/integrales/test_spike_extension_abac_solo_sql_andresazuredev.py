"""Gemelo en `andresAzureDev` de `test_spike_extension_abac_solo_sql_andresfree.py` (tarea 6.3).

Ejecuta las mismas sondas con el perfil de Azure, su catálogo, su warehouse
autorizado y su service principal restringido (configuración del spike). Solo
se recoge con el marker `azure_approval`: el humano autorizó el 2026-12-14 las
sondas AZ-1 a AZ-7 (tabla de aprobaciones de `tasks.md`). La evidencia queda
en el mismo JSON, bajo `workspaces.andresAzureDev`.
"""

from pathlib import Path

import pytest

from soporte_spike_extension import CargarGemeloAzure

pytestmark = pytest.mark.azure_approval

MODULO_BASE = CargarGemeloAzure(Path(__file__).with_name("test_spike_extension_abac_solo_sql_andresfree.py"), globals())
