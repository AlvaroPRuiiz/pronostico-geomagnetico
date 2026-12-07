import importlib.util
from pathlib import Path

import pandas as pd

RUTA = Path(__file__).resolve().parents[1] / "scripts" / "evaluar_artefacto_servido.py"


def _cargar():
    spec = importlib.util.spec_from_file_location("evaluar_artefacto_servido", RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_metricas_cuenta_aciertos_falsas_alarmas_y_omitidas():
    modulo = _cargar()
    y = pd.Series([5.0, 6.0, 2.0, 1.0, 5.0])
    previsto = [5.0, 2.0, 5.0, 1.0, 5.0]
    r = modulo.metricas(y, previsto, 4.1)
    assert (r["aciertos"], r["falsas_alarmas"], r["omitidas"]) == (2, 1, 1)
    assert r["tormentas"] == 3
    assert r["mae"] == round((0 + 4 + 3 + 0 + 0) / 5, 3)
