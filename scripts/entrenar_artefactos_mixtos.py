"""Entrena los dos artefactos del sistema mixto Kp + viento (build de Render o local).

Descarga los datos públicos que falten (GFZ Kp definitivo y NASA OMNI,
2000-2026, unos 75 MB), construye las entradas causales compartidas y entrena
`modelo_tormentas.joblib` (con viento) y `modelo_kp_ampliado.joblib` (respaldo
sin viento) con el mismo ajuste y los mismos cortes que el experimento
documentado en el README: ajuste anterior a 2024, corte por F1 en validación
2024-2025. Medido en local: unos 4 s y 0,25 GB de pico con 2 hilos, así que
cabe en el build del plan gratuito de Render (512 MB).

Uso: python scripts/entrenar_artefactos_mixtos.py [--datos data/raw]
     [--salida data/processed] [--reusar-descargas]

La salida por defecto coincide con la ruta que espera web.py
(KP_EVAL_DIR/modelo_tormentas.joblib), así que no hace falta definir
KP_STORM_MODEL_PATH. Sin --reusar-descargas los datos se descargan de nuevo
aunque ya existan, para no entrenar con archivos viejos sin avisar.
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import urllib.request

os.environ.setdefault("OMP_NUM_THREADS", "2")
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import f1_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.pronostico_geomagnetico.loader import load_omni
from src.pronostico_geomagnetico.preprocessor import preprocess_omni
from src.pronostico_geomagnetico.evaluacion import leer_wdc
from src.pronostico_geomagnetico.tormentas import matriz_tormentas, agregar_horas

GFZ_URL = "https://datapub.gfz.de/download/10.5880.Kp.0001/Kp_definitive/Kp_def{anio}.wdc"
OMNI_URL = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2_{anio}.dat"
ANIOS = range(2000, 2027)
AJUSTE_FIN = pd.Timestamp("2023-12-31", tz="UTC")
VAL_INICIO = pd.Timestamp("2024-01-01", tz="UTC")
VAL_FIN = pd.Timestamp("2025-12-31", tz="UTC")  # excluye el último día por precaución
PARAMETROS = {"early_stopping": False, "random_state": 42, "max_iter": 200, "learning_rate": 0.08}


def descargar(ruta, url, reusar):
    if ruta.is_file():
        if reusar:
            print("Reutilizando (--reusar-descargas):", ruta, flush=True)
            return
        print("Ya existe y no se pidió reutilizar; se descarga de nuevo:", ruta, flush=True)
    print("Descargando", url, flush=True)
    temporal = ruta.with_suffix(ruta.suffix + ".parcial")
    try:
        with urllib.request.urlopen(url, timeout=180) as respuesta, open(temporal, "wb") as salida:
            shutil.copyfileobj(respuesta, salida)
        temporal.replace(ruta)
    except Exception as error:
        temporal.unlink(missing_ok=True)
        raise SystemExit(f"Descarga fallida ({url}): {error}. Reintenta el build; sin este dato no se entrena.")


def corte_f1(etiquetas, previstos):
    return max(
        np.round(np.arange(2.5, 5.01, 0.1), 2),
        key=lambda c: f1_score(etiquetas >= 5, previstos >= c, zero_division=0),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", type=Path, default=Path("data/raw"))
    parser.add_argument("--salida", type=Path, default=Path("data/processed"))
    parser.add_argument("--reusar-descargas", action="store_true",
                        help="Reutiliza los datos ya descargados en vez de bajarlos de nuevo")
    parser.add_argument("--sin-verificar", action="store_true",
                        help="No verifica los artefactos generados contra manifiesto.json "
                             "(solo para experimentos; el build documentado sí verifica)")
    args = parser.parse_args()
    args.datos.mkdir(parents=True, exist_ok=True)
    args.salida.mkdir(parents=True, exist_ok=True)
    for anio in ANIOS:
        descargar(args.datos / f"Kp_def{anio}.wdc", GFZ_URL.format(anio=anio), args.reusar_descargas)
        descargar(args.datos / f"omni2_{anio}.dat", OMNI_URL.format(anio=anio), args.reusar_descargas)

    kp = (
        pd.concat([leer_wdc((args.datos / f"Kp_def{y}.wdc").read_text(), y) for y in ANIOS])
        .sort_index()
        .asfreq("3h")
    )
    frames = []
    for y in ANIOS:
        d = preprocess_omni(load_omni(args.datos / f"omni2_{y}.dat"))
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
    ajuste = x.index < AJUSTE_FIN
    modelo = HistGradientBoostingRegressor(**PARAMETROS).fit(x.loc[ajuste], y[ajuste])
    validacion = (x.index >= VAL_INICIO) & (x.index < VAL_FIN)
    corte_viento = corte_f1(y[validacion], modelo.predict(x.loc[validacion]))
    ruta_modelo = args.salida / "modelo_tormentas.joblib"
    joblib.dump(modelo, ruta_modelo)
    ruta_modelo.with_suffix(".json").write_text(
        json.dumps(
            {
                "corte_tormenta": float(corte_viento),
                "sha256_modelo": hashlib.sha256(ruta_modelo.read_bytes()).hexdigest(),
                "entradas": list(x.columns),
                "ajuste_fin_exclusivo": AJUSTE_FIN.isoformat(),
                "validacion": [VAL_INICIO.date().isoformat(), VAL_FIN.date().isoformat()],
                "experimental": True,
                "tipo": "regresion",
                "seleccion": "F1 en validación, no en test",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Respaldo declarado: se ajusta sobre todas las filas Kp, no solo donde hay viento.
    solo_kp = matriz_tormentas(kp, w, kp.index).iloc[:, :15].dropna()
    etiquetas = kp.reindex(solo_kp.index)
    solo_kp = solo_kp.loc[etiquetas.notna()]
    etiquetas = etiquetas.reindex(solo_kp.index)
    ajuste_kp = solo_kp.index < AJUSTE_FIN
    validacion_kp = (solo_kp.index >= VAL_INICIO) & (solo_kp.index < VAL_FIN)
    fallback = HistGradientBoostingRegressor(**PARAMETROS).fit(
        solo_kp.loc[ajuste_kp], etiquetas[ajuste_kp]
    )
    corte_kp = corte_f1(etiquetas[validacion_kp], fallback.predict(solo_kp.loc[validacion_kp]))
    ruta_fallback = args.salida / "modelo_kp_ampliado.joblib"
    joblib.dump(fallback, ruta_fallback)
    ruta_fallback.with_suffix(".json").write_text(
        json.dumps(
            {
                "corte_tormenta": float(corte_kp),
                "sha256_modelo": hashlib.sha256(ruta_fallback.read_bytes()).hexdigest(),
                "experimental": True,
                "ajuste_fin_exclusivo": AJUSTE_FIN.date().isoformat(),
                "validacion": [VAL_INICIO.date().isoformat(), VAL_FIN.date().isoformat()],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("Corte con viento:", corte_viento, "· corte sin viento:", corte_kp, flush=True)
    print("Artefactos en", args.salida, flush=True)
    manifiesto = Path(__file__).resolve().parents[1] / "manifiesto.json"
    if args.sin_verificar:
        print("Verificación contra manifiesto.json omitida (--sin-verificar).", flush=True)
    elif not manifiesto.is_file():
        print("BUILD FALLIDO: falta manifiesto.json; la verificación es obligatoria.",
              flush=True)
        raise SystemExit(1)
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import manifiesto as verificador
        if verificador.verificar(directorio_artefactos=args.salida, directorio_datos=args.datos) != 0:
            print("BUILD FALLIDO: los artefactos generados no coinciden con el manifiesto.",
                  flush=True)
            raise SystemExit(1)


if __name__ == "__main__":
    main()
