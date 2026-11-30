from pathlib import Path
# Uses the exact shared data-loading code from audited script, no cached features.
import os, sys, json

os.environ["OMP_NUM_THREADS"] = "2"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor as HR
from sklearn.metrics import f1_score, mean_absolute_error
from src.pronostico_geomagnetico.evaluacion import leer_wdc
from src.pronostico_geomagnetico.tormentas import matriz_tormentas, COLUMNAS_VIENTO

P = Path("data/raw")
kp = pd.concat(
    [leer_wdc((P / f"Kp_def{a}.wdc").read_text(), a) for a in range(2000, 2027)]
).asfreq("3h")
# Wind not required for these 15 nonwind columns. NaNs in wind are intentionally ignored.
w = pd.DataFrame(index=kp.index, columns=COLUMNAS_VIENTO, dtype=float)
x = matriz_tormentas(kp, w, kp.index).iloc[:, :15].dropna()
y = kp.reindex(x.index)
x = x[y.notna()]
y = y.reindex(x.index)
out = {}
series = []
for a in range(2019, 2027):
    start = pd.Timestamp(f"{a}-01-01", tz="UTC")
    val = pd.Timestamp(f"{a-2}-01-01", tz="UTC")
    end = pd.Timestamp(f"{a+1}-01-01", tz="UTC")
    if a == 2026:
        end = pd.Timestamp("2026-11-01", tz="UTC")
    tr = x.index < val - pd.Timedelta(days=1)
    v = (x.index >= val) & (x.index < start - pd.Timedelta(days=1))
    t = (x.index >= start) & (x.index < end)
    model = HR(
        early_stopping=False, random_state=42, max_iter=200, learning_rate=0.08
    ).fit(x[tr], y[tr])
    pv = model.predict(x[v])
    p = model.predict(x[t])
    cut = max(
        np.round(np.arange(2.5, 5.01, 0.1), 2),
        key=lambda c: f1_score(y[v] >= 5, pv >= c, zero_division=0),
    )
    tabla = pd.DataFrame(
        {
            "observado": y[t],
            "kp_ampliado": p,
            "persistencia": x.loc[t, "kp_hace_6h"],
            "fallback_decision": p >= cut,
        }
    )
    wind = pd.read_csv(
        f"data/processed/experimento/predicciones_{a}.csv",
        index_col=0,
        parse_dates=True,
    )
    tabla["mixto"] = wind.viento_regresion.reindex(tabla.index).fillna(
        tabla.kp_ampliado
    )
    tabla["mixto_decision"] = (
        wind.viento_regresion_decision.reindex(tabla.index)
        .fillna(tabla.fallback_decision)
        .astype(bool)
    )
    missing = ~tabla.index.isin(wind.index)

    def m(p, dec):
        yy = (tabla.observado >= 5).to_numpy()
        dd = np.asarray(dec)
        return {
            "bloques": len(tabla),
            "tormentas": int(yy.sum()),
            "mae": mean_absolute_error(tabla.observado, p),
            "f1": f1_score(yy, dd, zero_division=0),
            "vp": int((yy & dd).sum()),
            "fp": int((~yy & dd).sum()),
            "fn": int((yy & ~dd).sum()),
        }

    out[a] = {
        "mixto": m(tabla.mixto, tabla.mixto_decision),
        "persistencia": m(tabla.persistencia, tabla.persistencia >= 5),
        "fallback_bloques": int(missing.sum()),
        "fallback_tormentas": int((tabla.observado[missing] >= 5).sum()),
        "corte_fallback": float(cut),
    }
    series.append(tabla)
    print(a, out[a], flush=True)
pd.concat(series).to_csv("data/processed/experimento/predicciones_mixto.csv")
Path("data/processed/experimento/fallback.json").write_text(json.dumps(out, indent=2))
for k in ("mixto", "persistencia"):
    z = {
        m: sum(v[k][m] for v in out.values())
        for m in ("bloques", "tormentas", "vp", "fp", "fn")
    }
    z["f1"] = 2 * z["vp"] / (2 * z["vp"] + z["fp"] + z["fn"])
    print("AGREGADO", k, z)
