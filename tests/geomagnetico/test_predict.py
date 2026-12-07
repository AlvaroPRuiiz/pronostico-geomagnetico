import joblib
import pandas as pd
import pytest
from sklearn.linear_model import LinearRegression

from src.pronostico_geomagnetico.predict import predecir_kp


@pytest.mark.integration
def test_predecir_kp_carga_modelo_sin_kp_observado(tmp_path):
    X = pd.DataFrame({
        "bz_gsm_nt_media_3h": [-6.0, -3.0, 0.0],
        "proton_density_cm3_media_3h": [5.0, 5.0, 5.0],
        "solar_wind_speed_kms_media_3h": [400.0, 400.0, 400.0],
    })
    modelo = LinearRegression().fit(X, [3.0, 2.0, 1.0])
    ruta_modelo = tmp_path / "modelo.joblib"
    joblib.dump(modelo, ruta_modelo)

    datos = pd.DataFrame({
        "year": [2024, 2024, 2024],
        "day_of_year": [1, 1, 1],
        "hour": [0, 1, 2],
        "bz_gsm_nt": [-4.0, -3.0, -2.0],
        "proton_density_cm3": [5.0, 5.0, 5.0],
        "solar_wind_speed_kms": [400.0, 400.0, 400.0],
    })
    emision = pd.Timestamp("2024-01-01 03:00", tz="UTC")

    assert predecir_kp(datos, emision, ruta_modelo) == pytest.approx(2.0)

def test_evaluar_modelo_compara_con_persistencia(tmp_path, monkeypatch):
    import json

    import numpy as np

    from src.pronostico_geomagnetico import train

    horas = pd.date_range("2024-01-01", periods=24 * 20, freq="h", tz="UTC")
    rng = np.random.default_rng(0)
    bz = rng.normal(0, 3, len(horas))
    kp_bloque = (4 + np.clip(-bz.reshape(-1, 3).mean(axis=1), -3, 3)).clip(0, 9)
    datos = pd.DataFrame({
        "year": horas.year, "day_of_year": horas.dayofyear, "hour": horas.hour,
        "bz_gsm_nt": bz, "proton_density_cm3": 5.0, "solar_wind_speed_kms": 400.0,
        "kp_x10": (np.repeat(kp_bloque, 3) * 10).round(),
    })

    class Modelo:
        def predict(self, X):
            return np.full(len(X), 4.0)

    monkeypatch.setattr(train, "load_omni", lambda ruta: datos)
    monkeypatch.setattr(train, "validate_omni", lambda d: None)
    monkeypatch.setattr(train, "preprocess_omni", lambda d: d)
    resultado = train.evaluar_modelo(Modelo(), tmp_path, anios=(2024,))

    assert resultado["emisiones"] > 100
    assert set(resultado["modelo"]) >= {"mae", "rmse", "mae_tormentas"}
    assert resultado["persistencia"]["mae"] >= 0
    json.dumps(resultado)


def test_predict_muestra_el_kp_aunque_falle_el_cliente_hf(monkeypatch, capsys):
    from src.pronostico_geomagnetico import predict
    from src.pronostico_geomagnetico.exceptions import AIClientError

    def cliente_roto(proveedor, prompt):
        raise AIClientError("sin respuesta")

    monkeypatch.setattr(predict, "load_omni", lambda ruta: None)
    monkeypatch.setattr(predict, "validate_omni", lambda d: None)
    monkeypatch.setattr(predict, "preprocess_omni", lambda d: d)
    monkeypatch.setattr(predict, "predecir_kp", lambda d, e, m: 2.5)
    monkeypatch.setattr(predict, "complete", cliente_roto)
    monkeypatch.setattr("sys.argv", [
        "predict", "--input", "x.csv", "--model", "m.joblib",
        "--emision", "2024-01-01 03:00", "--provider", "hf",
    ])

    predict.main()

    assert "Kp predicho: 2.50" in capsys.readouterr().out


def test_predict_informa_sin_traceback_si_falta_el_archivo_omni(monkeypatch, capsys, tmp_path):
    from src.pronostico_geomagnetico import predict

    monkeypatch.setattr("sys.argv", [
        "predict", "--input", str(tmp_path / "no-existe.dat"), "--model", "m.joblib",
        "--emision", "2024-01-01 03:00",
    ])
    with pytest.raises(SystemExit) as salida:
        predict.main()
    assert salida.value.code == 2
    err = capsys.readouterr().err
    assert "No existe el archivo" in err and "Traceback" not in err
