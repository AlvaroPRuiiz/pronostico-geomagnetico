"""Mide los artefactos mixtos canónicos (los que sirve Render) sin reentrenar.

Carga modelo_tormentas.joblib (con viento) y modelo_kp_ampliado.joblib (respaldo)
con sus cortes de los .json, construye las mismas entradas causales que el
entrenamiento y compara con persistencia (Kp de hace 6 h, corte 5) por periodo.
Política mixta: viento si la fila lo tiene completo, si no Kp ampliado.
Solo lectura: no escribe artefactos ni cambia el manifiesto.

Uso: python scripts/evaluar_artefacto_servido.py [--datos data/raw]
     [--artefactos data/processed] [--salida data/processed/evaluacion_servido.json]
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, mean_absolute_error

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.pronostico_geomagnetico.evaluacion import leer_wdc
from src.pronostico_geomagnetico.loader import load_omni
from src.pronostico_geomagnetico.preprocessor import preprocess_omni
from src.pronostico_geomagnetico.tormentas import agregar_horas, matriz_tormentas

ANIOS = range(2000, 2027)
PERIODOS = {
    "2019-oct 2026 (incluye ajuste y validación)": ("2019-01-01", "2026-11-01"),
    "2024-2025 (validación, elige el corte)": ("2024-01-01", "2026-01-01"),
    "Ene-oct 2026 (posterior a ajuste y validación)": ("2026-01-01", "2026-11-01"),
}


def construir(datos):
    kp = (pd.concat([leer_wdc((datos / f"Kp_def{y}.wdc").read_text(), y) for y in ANIOS])
          .sort_index().asfreq("3h"))
    frames = []
    for y in ANIOS:
        d = preprocess_omni(load_omni(datos / f"omni2_{y}.dat"))
        t = (pd.to_datetime(d.year.astype(str), format="%Y", utc=True)
             + pd.to_timedelta(d.day_of_year - 1, unit="D") + pd.to_timedelta(d.hour, unit="h"))
        frames.append(pd.DataFrame({"bz": d.bz_gsm_nt.to_numpy(), "densidad": d.proton_density_cm3.to_numpy(),
                                    "velocidad": d.solar_wind_speed_kms.to_numpy()}, index=t))
    o = pd.concat(frames).sort_index()
    o.loc[o.densidad <= 0, "densidad"] = np.nan
    o.loc[o.velocidad <= 0, "velocidad"] = np.nan
    return kp, matriz_tormentas(kp, agregar_horas(o), kp.index)


def metricas(y, p, corte):
    s = (y >= 5).to_numpy()
    q = np.asarray(p) >= corte
    return {"bloques": int(len(y)), "tormentas": int(s.sum()),
            "mae": round(float(mean_absolute_error(y, p)), 3),
            "f1": round(float(f1_score(s, q, zero_division=0)), 3),
            "aciertos": int((s & q).sum()), "falsas_alarmas": int((~s & q).sum()),
            "omitidas": int((s & ~q).sum())}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--datos", type=Path, default=Path("data/raw"))
    ap.add_argument("--artefactos", type=Path, default=Path("data/processed"))
    ap.add_argument("--salida", type=Path, default=Path("data/processed/evaluacion_servido.json"))
    a = ap.parse_args()
    cargas = {}
    for nombre in ("modelo_tormentas", "modelo_kp_ampliado"):
        ruta = a.artefactos / f"{nombre}.joblib"
        meta = json.loads(ruta.with_suffix(".json").read_text(encoding="utf-8"))
        cargas[nombre] = (joblib.load(ruta), float(meta["corte_tormenta"]),
                          hashlib.sha256(ruta.read_bytes()).hexdigest())
    kp, x = construir(a.datos)
    xk = x.iloc[:, :15].dropna()
    y_all = kp.reindex(xk.index)
    xk = xk.loc[y_all.notna()]
    y = y_all.loc[xk.index]
    completo = x.dropna().index.intersection(xk.index)
    mv, cv, _ = cargas["modelo_tormentas"]
    mk, ck, _ = cargas["modelo_kp_ampliado"]
    pred = pd.Series(mk.predict(xk), index=xk.index)
    corte = pd.Series(ck, index=xk.index)
    if len(completo):
        pred.loc[completo] = mv.predict(x.loc[completo])
        corte.loc[completo] = cv
    pers = xk["kp_hace_6h"] if "kp_hace_6h" in xk else xk.iloc[:, 0]
    res = {"artefactos": {n: {"sha256": c[2], "corte": c[1]} for n, c in cargas.items()}, "periodos": {}}
    for nombre, (ini, fin) in PERIODOS.items():
        m = (xk.index >= pd.Timestamp(ini, tz="UTC")) & (xk.index < pd.Timestamp(fin, tz="UTC"))
        s = (y[m] >= 5).to_numpy()
        q = (pred[m] >= corte[m]).to_numpy()
        mixto = metricas(y[m], pred[m].to_numpy(), 0)
        mixto |= {"f1": round(float(f1_score(s, q, zero_division=0)), 3),
                  "aciertos": int((s & q).sum()), "falsas_alarmas": int((~s & q).sum()), "omitidas": int((s & ~q).sum())}
        res["periodos"][nombre] = {"mixto": mixto, "persistencia": metricas(y[m], pers[m].to_numpy(), 5),
                                   "filas_con_viento": int(len(completo.intersection(y[m].index)))}
    a.salida.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
