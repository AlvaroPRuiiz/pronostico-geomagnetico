"""Auditoría temporal del experimento, sin usar el test para elegir modelos."""

import os

os.environ["OMP_NUM_THREADS"] = "2"
import json
import hashlib
import argparse
import logging

import joblib
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    HistGradientBoostingRegressor,
    HistGradientBoostingClassifier,
)
from sklearn.metrics import (
    mean_absolute_error,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
)
from .loader import load_omni
from .preprocessor import preprocess_omni
from .evaluacion import leer_wdc
from .tormentas import matriz_tormentas, agregar_horas


# El Kp numérico no se sustituye por la decisión de tormenta.
def metricas(y, p, c=5, numerico=True):
    s = y.to_numpy() >= 5
    q = np.asarray(p) >= c
    r = {
        "bloques": len(y),
        "tormentas": int(s.sum()),
        "vp": int((s & q).sum()),
        "fp": int((~s & q).sum()),
        "fn": int((s & ~q).sum()),
        "precision": precision_score(s, q, zero_division=0),
        "recall": recall_score(s, q, zero_division=0),
        "f1": f1_score(s, q, zero_division=0),
        "corte": float(c),
    }
    if numerico:
        r |= {
            "mae": mean_absolute_error(y, p),
            "mae_tormentas": mean_absolute_error(y.to_numpy()[s], np.asarray(p)[s]),
        }
    return r


def ejecutar(anio, x, y, kp, salida):
    inicio = pd.Timestamp(f"{anio}-01-01", tz="UTC")
    val = pd.Timestamp(f"{anio-2}-01-01", tz="UTC")
    fin = pd.Timestamp(f"{anio+1}-01-01", tz="UTC")
    a = x.index < val - pd.Timedelta(days=1)
    v = (x.index >= val) & (x.index < inicio - pd.Timedelta(days=1))
    t = (x.index >= inicio) & (x.index < fin)
    r = {
        "periodos": {
            "ajuste_fin_exclusivo": str(val - pd.Timedelta(days=1)),
            "validacion_fin_exclusivo": str(inicio - pd.Timedelta(days=1)),
            "test_fin_exclusivo": str(fin),
        },
        "persistencia": metricas(y[t], x.loc[t, "kp_hace_6h"]),
    }
    scores = {}
    predicciones = {}
    curvas = {}
    for nombre in (
        "persistencia_ajustada",
        "kp_regresion",
        "kp_ampliado",
        "viento_regresion",
        "viento_cuantil",
        "viento_clasificador",
    ):
        if nombre == "persistencia_ajustada":
            pv = x.loc[v, "kp_hace_6h"].to_numpy()
            pt = x.loc[t, "kp_hace_6h"].to_numpy()
            m = None
        else:
            cols = (
                list(x.columns[:3])
                if nombre == "kp_regresion"
                else (
                    list(x.columns[:15]) if nombre == "kp_ampliado" else list(x.columns)
                )
            )
            opciones = {
                "early_stopping": False,
                "random_state": 42,
                "max_iter": 200,
                "learning_rate": 0.08,
            }
            if nombre == "viento_clasificador":
                m = HistGradientBoostingClassifier(**opciones).fit(
                    x.loc[a, cols], y[a] >= 5
                )
                pv = m.predict_proba(x.loc[v, cols])[:, 1]
                pt = m.predict_proba(x.loc[t, cols])[:, 1]
            else:
                if nombre == "viento_cuantil":
                    opciones |= {"loss": "quantile", "quantile": 0.8}
                m = HistGradientBoostingRegressor(**opciones).fit(x.loc[a, cols], y[a])
                pv = m.predict(x.loc[v, cols])
                pt = m.predict(x.loc[t, cols])
        grid = (
            np.round(np.arange(0.05, 0.901, 0.025), 3)
            if nombre == "viento_clasificador"
            else np.round(np.arange(2.5, 5.01, 0.1), 2)
        )
        # En empate se elige el primer corte de la lista ascendente.
        corte = max(grid, key=lambda c: f1_score(y[v] >= 5, pv >= c, zero_division=0))
        score = f1_score(y[v] >= 5, pv >= corte, zero_division=0)
        curvas[nombre] = [
            {
                "corte": float(c),
                "f1": float(f1_score(y[v] >= 5, pv >= c, zero_division=0)),
            }
            for c in grid
        ]
        scores[nombre] = score
        predicciones[nombre] = (pt, corte)
        r[nombre] = {
            "validacion_f1": score,
            "test": metricas(y[t], pt, corte, nombre != "viento_clasificador"),
        }
        if nombre == "viento_clasificador":
            r[nombre]["test"]["auc"] = roc_auc_score(y[t] >= 5, pt)
    # La persistencia sin ajustar también participa en la selección.
    scores["persistencia"] = f1_score(
        y[v] >= 5, x.loc[v, "kp_hace_6h"] >= 5, zero_division=0
    )
    predicciones["persistencia"] = (x.loc[t, "kp_hace_6h"].to_numpy(), 5)
    elegido = max(scores, key=scores.get)
    r["elegido_validacion"] = elegido
    r["f1_validacion_elegido"] = scores[elegido]
    p, c = predicciones[elegido]
    r["seleccion_anidada"] = metricas(y[t], p, c, elegido != "viento_clasificador")
    r["test_primera_fecha"] = str(x[t].index.min())
    r["test_ultima_fecha"] = str(x[t].index.max())
    r["cobertura"] = len(y[t]) / len(
        pd.date_range(
            inicio,
            min(fin, kp.index.max() + pd.Timedelta(hours=3)),
            freq="3h",
            inclusive="left",
        )
    )
    r["curvas_validacion"] = curvas
    tabla = pd.DataFrame({"observado": y[t], "persistencia": x.loc[t, "kp_hace_6h"]})
    for nombre, (pt, c) in predicciones.items():
        tabla[nombre] = pt
        tabla[nombre + "_decision"] = np.asarray(pt) >= c
    tabla.to_csv(salida / f"predicciones_{anio}.csv")
    return r


logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", type=Path, default=Path("data/raw"))
    parser.add_argument(
        "--salida", type=Path, default=Path("data/processed/comparacion_modelos")
    )
    args = parser.parse_args()
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(levelname)s: %(message)s")
    P = args.datos
    args.salida.mkdir(parents=True, exist_ok=True)
    kp = (
        pd.concat(
            [leer_wdc((P / f"Kp_def{y}.wdc").read_text(), y) for y in range(2000, 2027)]
        )
        .sort_index()
        .asfreq("3h")
    )
    frames = []
    for y in range(2000, 2027):
        d = preprocess_omni(load_omni(P / f"omni2_{y}.dat"))
        t = (
            pd.to_datetime(d.year.astype(str), format="%Y", utc=True)
            + pd.to_timedelta(d.day_of_year - 1, unit="D")
            + pd.to_timedelta(d.hour, unit="h")
        )
        frames.append(
            pd.DataFrame(
                {
                    "bz": d.bz_gsm_nt.to_numpy(),
                    "densidad": d.proton_density_cm3.to_numpy(),
                    "velocidad": d.solar_wind_speed_kms.to_numpy(),
                },
                index=t,
            )
        )
    o = pd.concat(frames).sort_index()
    o.loc[o.densidad <= 0, "densidad"] = np.nan
    o.loc[o.velocidad <= 0, "velocidad"] = np.nan
    w = agregar_horas(o)
    x = matriz_tormentas(kp, w, kp.index).dropna()
    y = kp.reindex(x.index)
    x = x.loc[y.notna()]
    y = y.reindex(x.index)
    # Artefacto congelado: reproduce el ajuste usado para el año 2026, sin reentrenar tras verlo.
    ajuste = x.index < pd.Timestamp("2023-12-31", tz="UTC")
    modelo = HistGradientBoostingRegressor(
        early_stopping=False, random_state=42, max_iter=200, learning_rate=0.08
    ).fit(x.loc[ajuste], y[ajuste])
    ruta_modelo = args.salida / "modelo_tormentas.joblib"
    joblib.dump(modelo, ruta_modelo)
    # Fallback declarado: se ajusta sobre todas las filas Kp, no solo donde existe viento.
    solo_kp = matriz_tormentas(kp, w, kp.index).iloc[:, :15].dropna()
    etiquetas = kp.reindex(solo_kp.index)
    solo_kp = solo_kp.loc[etiquetas.notna()]
    etiquetas = etiquetas.reindex(solo_kp.index)
    ajuste_kp = solo_kp.index < pd.Timestamp("2023-12-31", tz="UTC")
    validacion_kp = (solo_kp.index >= pd.Timestamp("2024-01-01", tz="UTC")) & (
        solo_kp.index < pd.Timestamp("2025-12-31", tz="UTC")
    )
    fallback = HistGradientBoostingRegressor(
        early_stopping=False, random_state=42, max_iter=200, learning_rate=0.08
    ).fit(solo_kp.loc[ajuste_kp], etiquetas[ajuste_kp])
    previstos_kp = fallback.predict(solo_kp.loc[validacion_kp])
    corte_kp = max(
        np.round(np.arange(2.5, 5.01, 0.1), 2),
        key=lambda c: f1_score(
            etiquetas[validacion_kp] >= 5, previstos_kp >= c, zero_division=0
        ),
    )
    ruta_fallback = args.salida / "modelo_kp_ampliado.joblib"
    joblib.dump(fallback, ruta_fallback)
    ruta_fallback.with_suffix(".json").write_text(
        json.dumps(
            {
                "sha256_modelo": hashlib.sha256(ruta_fallback.read_bytes()).hexdigest(),
                "corte_tormenta": float(corte_kp),
                "experimental": True,
                "ajuste_fin_exclusivo": "2023-12-31",
                "validacion": ["2024-01-01", "2025-12-31"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    resultado = {}
    for anio in range(2019, 2027):
        resultado[str(anio)] = ejecutar(anio, x, y, kp, args.salida)
        logger.info("%s %s", anio, resultado[str(anio)]["elegido_validacion"])
    metadatos = {
        "corte_tormenta": resultado["2026"]["viento_regresion"]["test"]["corte"],
        "sha256_modelo": hashlib.sha256(ruta_modelo.read_bytes()).hexdigest(),
        "entradas": list(x.columns),
        "ajuste_fin_exclusivo": "2023-12-31T00:00:00+00:00",
        "validacion": ["2024-01-01", "2025-12-31"],
        "experimental": True,
        "tipo": "regresion",
        "seleccion": "F1 en validación, no en test",
    }
    ruta_modelo.with_suffix(".json").write_text(
        json.dumps(metadatos, indent=2), encoding="utf-8"
    )
    huellas = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(P.glob("*"))
        if p.suffix in (".wdc", ".dat")
    }
    informe = {
        "resultados": resultado,
        "sha256_datos": huellas,
        "advertencia": "Análisis retrospectivo exploratorio; no valida NOAA L1 en vivo.",
        "purga_horas": 24,
        "purga_motivo": "Precaución en bordes temporales, no prueba de ausencia de fuga.",
    }
    (args.salida / "auditoria.json").write_text(
        json.dumps(informe, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
