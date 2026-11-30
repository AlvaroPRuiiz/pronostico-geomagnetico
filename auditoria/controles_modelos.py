import argparse
from pathlib import Path
import json, sys
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.pronostico_geomagnetico.evaluacion import leer_wdc

RAIZ = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description="Controles estadísticos del sistema mixto Kp+viento.")
parser.add_argument("--datos", type=Path, default=RAIZ / "data/processed/experimento",
                    help="Carpeta con auditoria.json y predicciones_<año>.csv")
parser.add_argument("--raw", type=Path, default=RAIZ / "data/raw",
                    help="Carpeta con Kp_def<año>.wdc")
args = parser.parse_args()

r = json.load(open(args.datos / "auditoria.json"))["resultados"]
allrows = []
for anio, v in r.items():
    d = pd.read_csv(
        args.datos / f"predicciones_{anio}.csv",
        index_col=0,
        parse_dates=True,
    )
    d["anio"] = int(anio)
    allrows.append(d)
d = pd.concat(allrows)
rng = np.random.default_rng(20261130)


def conf(y, p):
    y = np.asarray(y, dtype=bool)
    p = np.asarray(p, dtype=bool)
    return np.array([(y & p).sum(), (~y & p).sum(), (y & ~p).sum()])


def f1(a):
    return 2 * a[0] / max(2 * a[0] + a[1] + a[2], 1)


for nombre in ("viento_regresion", "kp_ampliado"):
    for tag, datos in [("2019-2026", d), ("2026", d[d.anio == 2026])]:
        dias = []
        for _, g in datos.groupby(datos.index.floor("D")):
            dias.append(
                np.r_[
                    conf(g.observado >= 5, g[nombre + "_decision"]),
                    conf(g.observado >= 5, g.persistencia >= 5),
                ]
            )
        z = np.array(dias)
        a = z.sum(0)
        delta = f1(a[:3]) - f1(a[3:])
        sim = []
        for _ in range(3000):
            a = z[rng.integers(0, len(z), len(z))].sum(0)
            sim.append(f1(a[:3]) - f1(a[3:]))
        print(
            "BOOTSTRAP",
            nombre,
            tag,
            "dias",
            len(z),
            "delta",
            delta,
            "IC95",
            np.quantile(sim, [0.025, 0.975]).tolist(),
        )
print("ANUAL: año elegido, F1 pers / kp ampliado / viento, MAE kp ampliado/viento")
for anio, v in r.items():
    print(
        anio,
        v["elegido_validacion"],
        *[
            (
                round(v[n]["test"]["f1"], 3)
                if n != "persistencia"
                else round(v[n]["f1"], 3)
            )
            for n in ("persistencia", "kp_ampliado", "viento_regresion")
        ],
        round(v["kp_ampliado"]["test"]["mae"], 3),
        round(v["viento_regresion"]["test"]["mae"], 3),
    )
for n in ("viento_regresion", "kp_ampliado"):
    print(
        "CURVA2026",
        n,
        [
            (c["corte"], round(c["f1"], 4))
            for c in r["2026"]["curvas_validacion"][n]
            if 3.8 <= c["corte"] <= 4.6
        ],
    )
print("COBERTURA completa vs disponibleKp mismo periodo hasta oct26")
for anio in range(2019, 2027):
    kp = leer_wdc((args.raw / f"Kp_def{anio}.wdc").read_text(), anio)
    if anio == 2026:
        kp = kp.loc[:"2026-10-31"]
    # Inputs Kp need previous year's lag week too.
    previo = leer_wdc((args.raw / f"Kp_def{anio-1}.wdc").read_text(), anio - 1)
    total = pd.concat([previo, kp])
    lags = [6, 9, 12, 15, 18, 21, 24, 36, 168]
    valido = kp.notna()
    for h in lags:
        valido &= pd.Series(
            total.reindex(kp.index - pd.Timedelta(hours=h)).notna().to_numpy(),
            index=kp.index,
        )
    cubiertas = d[d.anio == anio].index
    excl = kp.index[valido & ~kp.index.isin(cubiertas)]
    print(
        anio,
        "Kpvalidos",
        int(valido.sum()),
        "viento completos",
        len(cubiertas),
        "excluidos",
        len(excl),
        "tormentas excluidas",
        int((kp.loc[excl] >= 5).sum()),
    )
print("CABECERA2026")
print(
    "\n".join((args.raw / "Kp_def2026.wdc").read_text().splitlines()[:20])
)
