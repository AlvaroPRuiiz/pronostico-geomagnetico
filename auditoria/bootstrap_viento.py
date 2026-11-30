import numpy as np, pandas as pd, json
from pathlib import Path

r = json.load(open("data/processed/experimento/auditoria.json"))["resultados"]
d = pd.concat(
    [
        pd.read_csv(
            f"data/processed/experimento/predicciones_{a}.csv",
            index_col=0,
            parse_dates=True,
        )
        for a in r
    ]
)


def f1(z):
    return 2 * z[0] / max(2 * z[0] + z[1] + z[2], 1)


def conteos(g, n):
    y = (g.observado >= 5).to_numpy()
    p = g[n + "_decision"].to_numpy()
    return [(y & p).sum(), (~y & p).sum(), (y & ~p).sum()]


out = []
for etiqueta, datos in [("2019-2026", d), ("2026", d[d.index.year == 2026])]:
    for dias in (1, 3, 7):
        z = []
        # Non-overlapping consecutive calendar blocks preserve nearby dependence.
        grupos = (
            datos.index.floor("D") - pd.Timestamp("2000-01-01", tz="UTC")
        ).days // dias
        for _, g in datos.groupby(grupos):
            z.append(
                conteos(g, "viento_regresion")
                + conteos(g, "kp_ampliado")
                + [
                    float(
                        (
                            abs(g.observado - g.viento_regresion)
                            - abs(g.observado - g.kp_ampliado)
                        ).sum()
                    ),
                    len(g),
                ]
            )
        z = np.array(z)
        s = z.sum(0)
        rng = np.random.default_rng(20261130 + dias)
        deltas = []
        for _ in range(3000):
            a = z[rng.integers(0, len(z), len(z))].sum(0)
            deltas.append([f1(a[:3]) - f1(a[3:6]), a[6] / a[7]])
        q = np.quantile(deltas, [0.025, 0.975], axis=0)
        out.append(
            {
                "periodo": etiqueta,
                "dias_bloque": dias,
                "grupos": len(z),
                "delta_f1": f1(s[:3]) - f1(s[3:6]),
                "ic95_f1": q[:, 0].tolist(),
                "delta_mae": s[6] / s[7],
                "ic95_mae": q[:, 1].tolist(),
            }
        )
print(json.dumps(out, indent=2))
Path("data/processed/experimento/bootstrap_viento.json").write_text(
    json.dumps(out, indent=2)
)
