import pandas as pd

from experimentos.deteccion_tormentas.estudio import cortes, metricas


def test_rec70_respeta_empates():
    y = [True, False, True, True, False]
    s = [.9, .8, .7, .7, .1]
    assert cortes(y, s)["REC70"] == .7


def test_episodios_y_alertas():
    idx = pd.date_range("2025-01-01", periods=6, freq="3h", tz="UTC")
    y = pd.Series([False, True, True, False, True, False], index=idx)
    s = pd.Series([0., .1, .9, 0., 0., .9], index=idx)
    m = metricas(y,s,.6,prob=True)
    assert (m["tp"],m["fp"],m["fn"]) == (1,1,2)
    assert m["recall_episodios"] == .5
    assert m["recall_inicio"] == 0
    assert m["avisos_falsos"] == 1
