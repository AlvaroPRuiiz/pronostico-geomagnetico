import pandas as pd

from src.pronostico_geomagnetico.registros import frescura

T = pd.Timestamp


def _e(emision, objetivo, origen="automatica"):
    return (T(emision), T(objetivo), origen)


def test_sin_emisiones_es_sin_datos():
    assert frescura([], T("2026-11-30T12:30Z"))["estado"] == "sin_datos"


def test_al_dia_cuando_el_bloque_esperado_ya_tiene_emision():
    # A las 12:30 el bloque esperado es el de las 15:00, emitido a las 12:01:30.
    r = frescura([_e("2026-11-30T12:01:30Z", "2026-11-30T15:00Z")], T("2026-11-30T12:30Z"))
    assert r["estado"] == "al_dia"
    assert r["bloque_esperado"] == "2026-11-30T15:00:00+00:00"
    assert r["ultima_emision_automatica"] == "2026-11-30T12:01:30+00:00"
    assert r["proxima_emision_esperada"] == "2026-11-30T15:01:30+00:00"


def test_en_ventana_justo_tras_el_cierre_y_retrasada_pasada_la_ventana():
    previa = [_e("2026-11-30T09:01:30Z", "2026-11-30T12:00Z")]
    assert frescura(previa, T("2026-11-30T12:05Z"))["estado"] == "en_ventana"
    assert frescura(previa, T("2026-11-30T12:30Z"))["estado"] == "retrasada"


def test_antes_de_los_90_s_el_bloque_esperado_sigue_siendo_el_anterior():
    previa = [_e("2026-11-30T09:01:30Z", "2026-11-30T12:00Z")]
    r = frescura(previa, T("2026-11-30T12:00:30Z"))
    assert r["estado"] == "al_dia" and r["bloque_esperado"] == "2026-11-30T12:00:00+00:00"


def test_emision_manual_no_cuenta_como_automatica_pero_deja_al_dia():
    r = frescura([_e("2026-11-30T12:10:00Z", "2026-11-30T15:00Z", "manual")], T("2026-11-30T12:30Z"))
    assert r["estado"] == "al_dia" and r["ultima_emision_automatica"] is None
    assert r["ultima_emision"] == "2026-11-30T12:10:00+00:00"


def test_seguimiento_incluye_frescura_y_origen(tmp_path):
    from src.pronostico_geomagnetico.registros import guardar_auditoria, seguimiento

    guardar_auditoria(tmp_path / "directo", {
        "modelo": {"version": "v"}, "objetivo_inicio": "2026-11-30T15:00:00+00:00",
        "objetivo_fin": "2026-11-30T18:00:00+00:00", "emision": "2026-11-30T12:01:30+00:00",
        "kp_previsto": 3.0, "kp_persistencia": 2.0, "origen": "automatica"})
    r = seguimiento(tmp_path, "v", T("2026-11-30T00:00Z"), T("2026-11-30T12:30Z"))
    assert r["frescura"]["estado"] == "al_dia"
    assert r["frescura"]["ultima_emision_automatica_objetivo"] == "2026-11-30T15:00:00+00:00"


def test_existe_emision_distingue_bloque_version_y_origen(tmp_path):
    from src.pronostico_geomagnetico.registros import existe_emision, guardar_auditoria

    base = {"modelo": {"version": "v"}, "objetivo_inicio": "2026-11-30T15:00:00+00:00",
            "emision": "2026-11-30T12:01:30+00:00", "origen": "automatica"}
    guardar_auditoria(tmp_path / "directo", base)
    (tmp_path / "directo" / "roto.json").write_text("{", encoding="utf-8")
    objetivo = T("2026-11-30T15:00Z")
    assert existe_emision(tmp_path, "v", objetivo, "automatica")
    assert not existe_emision(tmp_path, "otra", objetivo, "automatica")
    assert not existe_emision(tmp_path, "v", T("2026-11-30T18:00Z"), "automatica")
    assert not existe_emision(tmp_path, "v", objetivo, "manual")
    assert not existe_emision(tmp_path / "vacia", "v", objetivo, "automatica")


def test_existe_emision_ignora_auditorias_que_no_son_objeto(tmp_path):
    from src.pronostico_geomagnetico.registros import existe_emision
    (tmp_path / "directo").mkdir()
    (tmp_path / "directo" / "lista.json").write_text("[1, 2]", encoding="utf-8")
    (tmp_path / "directo" / "numero.json").write_text("3", encoding="utf-8")
    assert not existe_emision(tmp_path, "v", T("2026-11-30T15:00Z"), "automatica")
