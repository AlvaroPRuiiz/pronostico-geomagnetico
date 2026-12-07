"""Tests del verificador del manifiesto de identidad (scripts/manifiesto.py)."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


@pytest.fixture()
def manifiesto_mod():
    ruta = Path(__file__).resolve().parents[2] / "scripts" / "manifiesto.py"
    spec = importlib.util.spec_from_file_location("manifiesto", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _prepara(tmp_path, monkeypatch, modulo):
    raiz = tmp_path / "repo"
    (raiz / "data" / "raw").mkdir(parents=True)
    salida = tmp_path / "salida"
    salida.mkdir()
    (salida / "modelo_x.joblib").write_bytes(b"artefacto")
    huella = hashlib.sha256(b"artefacto").hexdigest()
    (salida / "modelo_x.json").write_text(
        json.dumps({"corte_tormenta": 4.1, "sha256_modelo": huella}), encoding="utf-8")
    (raiz / "manifiesto.json").write_text(json.dumps({
        "datos": {},
        "artefactos": {"data/processed/modelo_x.joblib": {"sha256": huella, "corte_tormenta": 4.1}},
    }), encoding="utf-8")
    monkeypatch.setattr(modulo, "RAIZ", raiz)
    monkeypatch.setattr(modulo, "DATOS", raiz / "data" / "raw")
    return salida


def test_verificar_resuelve_contra_directorio_salida(tmp_path, monkeypatch, manifiesto_mod):
    salida = _prepara(tmp_path, monkeypatch, manifiesto_mod)
    assert manifiesto_mod.verificar(directorio_artefactos=salida) == 0


def test_verificar_detecta_corte_lateral_distinto(tmp_path, monkeypatch, manifiesto_mod):
    salida = _prepara(tmp_path, monkeypatch, manifiesto_mod)
    meta = json.loads((salida / "modelo_x.json").read_text(encoding="utf-8"))
    meta["corte_tormenta"] = 4.3
    (salida / "modelo_x.json").write_text(json.dumps(meta), encoding="utf-8")
    assert manifiesto_mod.verificar(directorio_artefactos=salida) == 1


def test_verificar_exige_sha256_modelo_en_el_json_lateral(tmp_path, monkeypatch, manifiesto_mod):
    salida = _prepara(tmp_path, monkeypatch, manifiesto_mod)
    meta = json.loads((salida / "modelo_x.json").read_text(encoding="utf-8"))
    del meta["sha256_modelo"]
    (salida / "modelo_x.json").write_text(json.dumps(meta), encoding="utf-8")
    assert manifiesto_mod.verificar(directorio_artefactos=salida) == 1


def test_verificar_comprueba_los_datos_en_la_carpeta_indicada(tmp_path, monkeypatch, manifiesto_mod):
    salida = _prepara(tmp_path, monkeypatch, manifiesto_mod)
    huella = hashlib.sha256(b"dato").hexdigest()
    ruta_manifiesto = manifiesto_mod.RAIZ / "manifiesto.json"
    manifiesto = json.loads(ruta_manifiesto.read_text(encoding="utf-8"))
    manifiesto["datos"] = {"omni2_2000.dat": huella}
    ruta_manifiesto.write_text(json.dumps(manifiesto), encoding="utf-8")
    otra = tmp_path / "otra_carpeta"
    otra.mkdir()
    (otra / "omni2_2000.dat").write_bytes(b"dato")
    # En data/raw no está el archivo; en la carpeta indicada sí.
    assert manifiesto_mod.verificar(directorio_artefactos=salida) == 1
    assert manifiesto_mod.verificar(directorio_artefactos=salida, directorio_datos=otra) == 0
