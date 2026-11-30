"""Las pruebas corren con los datos ficticios en memoria (sin MariaDB).

El modo demo solo existe para esto: en el flujo normal la API exige DB_HOST.
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.pop("DB_HOST", None)
os.environ["PRONOSTICO_MODO_DEMO"] = "1"
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def datos_limpios():
    """Cada prueba empieza con los datos demo originales y la caché vacía."""
    import datos
    import servicio
    datos.reiniciar_demo()
    servicio.limpiar_cache()
    yield
    datos.reiniciar_demo()
    servicio.limpiar_cache()
