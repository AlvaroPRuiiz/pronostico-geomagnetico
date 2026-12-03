"""Comparación retrospectiva a L=3 h; el test se habilita después de congelar."""
import argparse
import hashlib
import json
import runpy
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]


def cortes(y, s):
    p, r, t = precision_recall_curve(y, s)
    p, r = p[:-1], r[:-1]
    elegibles = np.flatnonzero(r >= .70)
    f2 = 5*p*r / np.maximum(4*p+r, 1e-12)
    return {
        "REC70": float(t[max(elegibles, key=lambda i: (p[i], t[i]))]) if len(elegibles) else None,
        "F2": float(t[np.argmax(f2)]),
    }


def episodios(banderas):
    return [g for _, g in banderas[banderas].groupby(
        banderas.index[banderas].to_series().diff().ne(pd.Timedelta(hours=3)).cumsum()
    )]


def metricas(y, s, corte, prob=False):
    a = s.ge(corte)
    tp, fp, fn, tn = map(int, [(a & y).sum(), (a & ~y).sum(), (~a & y).sum(), (~a & ~y).sum()])
    div = lambda x, d: x/d if d else None
    ep, avisos = episodios(y), episodios(a)
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=div(tp,tp+fp),
                recall=div(tp,tp+fn), alerta=a.mean(), f2=div(5*tp,5*tp+4*fn+fp),
                tss=tp/(tp+fn)-fp/(fp+tn),
                hss=div(2*(tp*tn-fp*fn),(tp+fn)*(fn+tn)+(tp+fp)*(fp+tn)),
                ap=average_precision_score(y,s), brier=((s-y)**2).mean() if prob else None,
                episodios=len(ep), avisos=len(avisos),
                recall_episodios=div(sum(a.loc[g.index].any() for g in ep),len(ep)),
                recall_inicio=div(sum(a.loc[g.index[0]] for g in ep),len(ep)),
                precision_episodios=div(sum(y.loc[g.index].any() for g in avisos),len(avisos)),
                avisos_falsos=sum(not y.loc[g.index].any() for g in avisos))


def precision_a_recall(y, s, recall):
    p, r, _ = precision_recall_curve(y, s)
    return float(p[:-1][r[:-1] >= recall].max())


def ic_pareado(y, a, b, recall):
    grupos = list(pd.Series(np.arange(len(y)), index=y.index).groupby(pd.Grouper(freq="7D")))
    bloques = [g.to_numpy() for _, g in grupos if len(g)]
    rng = np.random.default_rng(42)
    yy, aa, bb = map(np.asarray, (y, a, b))
    muestras = []
    for _ in range(1000):
        i = np.concatenate([bloques[j] for j in rng.integers(len(bloques), size=len(bloques))])
        if yy[i].any():
            muestras.append(precision_a_recall(yy[i], aa[i], recall) -
                            precision_a_recall(yy[i], bb[i], recall))
    return np.quantile(muestras, [.025,.975]).tolist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fase", choices=["validar","test"])
    parser.add_argument("--salida", type=Path, default=Path("data/estudio-tormentas"))
    args = parser.parse_args()
    out = args.salida
    out.mkdir(parents=True, exist_ok=True)
    nucleo = runpy.run_path(str(ROOT/"anexo-horizontes/scripts/nucleo.py"))
    kp = nucleo["kp"].dropna()
    X = nucleo["matriz"](3).loc[kp.index]
    fechas = X.index
    train = fechas < "2023-12-31"
    val = (fechas >= "2024-01-01") & (fechas < "2025-12-31")
    eval_mask = val if args.fase == "validar" else fechas.year == 2026
    Z = X.loc[eval_mask]
    mixto = joblib.load("data/control-modelos/modelo_tormentas.joblib")
    respaldo = joblib.load("data/control-modelos/modelo_kp_ampliado.joblib")
    def score(m):
        z = Z[list(m.feature_names_in_)]
        z = z.dropna()
        return pd.Series(m.predict(z),index=z.index)
    m, k = score(mixto), score(respaldo)
    base = m.reindex(Z.index).combine_first(k)
    pers = Z.iloc[:,0]
    if base.isna().any() or pers.isna().any():
        raise ValueError("Rejilla con abstenciones inesperadas; revisar cobertura")
    ruta = out/"congelado.joblib"
    if args.fase == "test":
        config = joblib.load(ruta)
        if (out/"test.json").exists():
            raise SystemExit("El test ya se ejecutó.")
    else:
        config = {}
    resultados = {}
    for nivel in (4,5):
        y = kp.loc[Z.index].ge(nivel)
        scores = {"mixto":base, "persistencia":pers}
        if args.fase == "validar":
            candidatos = {}
            for nombre, cols, estimador in [
                ("logistica",X.columns,make_pipeline(StandardScaler(), LogisticRegression(max_iter=400))),
                ("boosting_kp",X.columns[:15],HistGradientBoostingClassifier(max_iter=150,random_state=42,early_stopping=False)),
                *[(f"boosting_peso_{w}",X.columns,HistGradientBoostingClassifier(max_iter=150,
                    random_state=42, early_stopping=False, class_weight={0:1,1:w})) for w in (1,3,8)],
            ]:
                cols = list(cols)
                # Faltantes explícitos; el valor de imputación nunca usa validación ni test.
                med = X.loc[train,cols].median()
                estimador.fit(X.loc[train,cols].fillna(med), kp.loc[train].ge(nivel))
                candidatos[nombre] = (cols,med,estimador)
        else:
            candidatos = config[nivel]["modelos"]
        for nombre,(cols,med,estimador) in candidatos.items():
            scores[nombre] = pd.Series(estimador.predict_proba(Z[cols].fillna(med))[:,1],index=Z.index)
        umbrales = {n:cortes(y,s) for n,s in scores.items()} if args.fase == "validar" else config[nivel]["cortes"]
        filas = {}
        for nombre,s in scores.items():
            filas[nombre] = {p:metricas(y,s,c,nombre in candidatos)
                             for p,c in umbrales[nombre].items() if c is not None}
        # Diagnóstico de producción: corte distinto cuando entra el respaldo.
        if nivel == 5:
            prod = m.reindex(Z.index).sub(4.1).combine_first(k.sub(3.9))
            filas["produccion_F1"] = {"fijo":metricas(y,prod,0)}
        if args.fase == "validar":
            ganan = {p:max(candidatos,key=lambda n: filas[n][p][m])
                     for p,m in [("REC70","precision"),("F2","f2")]}
            config[nivel] = dict(modelos={n:candidatos[n] for n in set(ganan.values())},
                                 cortes=umbrales, ganan=ganan)
        else:
            ganan = config[nivel]["ganan"]
        iguales = {}
        for n in set(ganan.values()):
            iguales[n] = dict(precision={j:precision_a_recall(y,s,.70) for j,s in scores.items()},
                              ic_vs_persistencia=ic_pareado(y,scores[n],pers,.70))
        resultados[nivel] = dict(bloques=len(y), ganan=ganan, filas=filas, a_recall_70=iguales,
                                 umbrales=umbrales)
    if args.fase == "validar":
        joblib.dump(config,ruta)
    resultados["sha256_configuracion"] = hashlib.sha256(ruta.read_bytes()).hexdigest()
    (out/f"{args.fase}.json").write_text(json.dumps(resultados,indent=2,allow_nan=False))


if __name__ == "__main__":
    raise SystemExit("Estudio exploratorio retirado. Usa el módulo protocolo.")
