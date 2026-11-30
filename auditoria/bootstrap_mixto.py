import numpy as np, pandas as pd, json
from pathlib import Path

D = pd.read_csv(
    "data/processed/experimento/predicciones_mixto.csv", index_col=0, parse_dates=True
)


def f1(a):
    return 2 * a[0] / max(2 * a[0] + a[1] + a[2], 1)


def c(y, p):
    return [(y & p).sum(), (~y & p).sum(), (y & ~p).sum()]


out = []
for nombre, d in [("2019-2026", D), ("2026", D[D.index.year == 2026])]:
    z = []
    for _, g in d.groupby(
        (d.index.floor("D") - pd.Timestamp("2000-01-01", tz="UTC")).days // 7
    ):
        y = (g.observado >= 5).to_numpy()
        z.append(
            c(y, g.mixto_decision.to_numpy())
            + c(y, (g.persistencia >= 5).to_numpy())
            + [
                float(
                    (
                        abs(g.observado - g.mixto) - abs(g.observado - g.persistencia)
                    ).sum()
                ),
                len(g),
            ]
        )
    z = np.array(z)
    s = z.sum(0)
    rng = np.random.default_rng(20261130)
    b = []
    for _ in range(3000):
        a = z[rng.integers(0, len(z), len(z))].sum(0)
        b.append([f1(a[:3]) - f1(a[3:6]), a[6] / a[7]])
    q = np.quantile(b, [0.025, 0.975], axis=0)
    out.append(
        {
            "periodo": nombre,
            "bloques_dias": 7,
            "grupos": len(z),
            "delta_f1": f1(s[:3]) - f1(s[3:6]),
            "ic95_f1": q[:, 0].tolist(),
            "delta_mae": s[6] / s[7],
            "ic95_mae": q[:, 1].tolist(),
        }
    )
print(json.dumps(out, indent=2))
Path("data/processed/experimento/bootstrap_mixto.json").write_text(
    json.dumps(out, indent=2)
)
