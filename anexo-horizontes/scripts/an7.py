"""v5.1. Dos evaluaciones con mascaras DISTINTAS y explicitas, tres estados por bloque (alerta / sin alerta / sin prediccion),
Kp observado ausente = fuera de todos los denominadores (nunca 'no tormenta').
 A) CONDICIONADA: solo bloques del indice comun (21.298, los tres modelos con prediccion en los 6 horizontes). Episodios elegibles: t0 en el indice comun.
    'inicio' = el bloque t0 del episodio esta en alerta (antelacion exacta L). 'algun_bloque' = alguna alerta en bloques del episodio que SON del indice comun.
    Las alertas fuera del indice comun NO cuentan.
 B) POLITICA COMPLETA con abstencion: todos los bloques con Kp observado de 2019-2026; hueco = sin prediccion = sin alerta para recall, pero se cuenta aparte.
    politicas: mixto_solo (se abstiene sin viento), mixto+respaldo (kp_solo con sus cortes cuando no hay viento), persistencia (cobertura propia).
"""
import sys, os, numpy as np, pandas as pd
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[2]  # raiz del repositorio
sys.path.insert(0, str(RAIZ))
from src.pronostico_geomagnetico.evaluacion import leer_wdc
if len(sys.argv) > 1 and sys.argv[1] == "selftest":
    # Caso sintetico con hueco: un bloque de tormenta sin prediccion cuenta como
    # 'sin prediccion' en B (nunca como no tormenta ni como sin alerta) y queda fuera de A.
    idx = pd.date_range("2024-01-01", periods=4, freq="3h", tz="UTC")
    p = pd.Series([6.0, np.nan, 1.0, 7.0], index=idx)  # 2.0 bloque: tormenta sin prediccion
    a = (p >= pd.Series(5.0, index=idx)).astype(float).where(p.notna())
    pos = pd.Series([True, True, False, True], index=idx)
    tp = int(((a == 1) & pos).sum()); fn_pred = int(((a == 0) & pos).sum()); fn_abst = int((a.isna() & pos).sum())
    assert (tp, fn_pred, fn_abst) == (2, 0, 1), (tp, fn_pred, fn_abst)
    assert tp / pos.sum() < tp / (tp + fn_pred)  # abstencion < condicionado
    assert len(idx[a.notna()]) == 3  # A excluye el hueco
    print("selftest an7 OK: hueco = sin prediccion en B, excluido de A, denominadores explicitos")
    raise SystemExit(0)

Ls = [0, 3, 6, 9, 12, 24]
D = {L: pd.read_csv(f"hor4_L{L}.csv", index_col=0, parse_dates=True) for L in Ls}
# Interseccion explicita: observacion presente, predicciones y cortes validos de las tres
# politicas en los 6 horizontes (un corte ausente nunca cuenta como 'sin alerta').
COLS_OK = ["obs", "mixto", "fallback", "pers", "c_f1_m", "c_rec_m", "c_f1_k", "c_rec_k", "c_f1_p", "c_rec_p"]
com = None
for d in D.values():
    s = d.index[d[COLS_OK].notna().all(axis=1)]; com = s if com is None else com.intersection(s)
assert len(com) == 21298, f"indice comun inesperado: {len(com)}" 
kp = pd.concat([leer_wdc((Path(os.environ.get("KP_RAW_DIR", RAIZ / "data" / "raw"))/f"Kp_def{y}.wdc").read_text(), y) for y in range(2018, 2027)]).sort_index().asfreq("3h")
kp = kp[kp.index >= pd.Timestamp("2019-01-01", tz="UTC")]
obs_ok = kp.notna(); nan_kp = int((~obs_ok).sum())
storm = (kp >= 5) & obs_ok
st = list(kp.index[storm.values]); eps = []
for t in st:
    if eps and (t - eps[-1][-1]) <= pd.Timedelta(hours=9): eps[-1].append(t)
    else: eps.append([t])
comset = set(com)
eps_c = [e for e in eps if e[0] in comset]
print("rejilla", len(kp), "Kp observado", int(obs_ok.sum()), "Kp ausente", nan_kp, "bloques Kp>=5", int(storm.sum()), "episodios", len(eps), "elegibles condicionada", len(eps_c))
def prf(tp, fp, fn):
    p = tp / max(tp + fp, 1); r = tp / max(tp + fn, 1); return p, r, (2 * p * r / (p + r) if p + r else 0.0)
def alerta(d, pol, cn):
    """devuelve Serie con tres estados sobre rejilla: 1 alerta, 0 sin alerta, NaN sin prediccion"""
    cf, cr = ("c_f1_", "c_rec_")
    cu = cf if cn == "F1cut" else cr
    if pol == "mixto":
        p, c = d.mixto, d[cu + "m"]
    elif pol == "kp_solo":
        p, c = d.fallback, d[cu + "k"]
    elif pol == "persistencia":
        p, c = d.pers, d[cu + "p"]
    elif pol == "mixto+respaldo":
        p = d.mixto.where(d.mixto.notna(), d.fallback); c = d[cu + "m"].where(d.mixto.notna(), d[cu + "k"])
    a = (p >= c).astype(float).where(p.notna())
    return a.reindex(kp.index)
A = []; Bt = []
for L, d in D.items():
    for pol in ("mixto", "kp_solo", "persistencia"):
        for cn in ("F1cut", "REC"):
            a = alerta(d, pol, cn)
            # A condicionada
            ac = a.reindex(com); assert ac.notna().all(), (L, pol)
            y = storm.reindex(com); tp = int(((ac == 1) & y).sum()); fp = int(((ac == 1) & ~y).sum()); fn = int(((ac == 0) & y).sum())
            p, r, f = prf(tp, fp, fn)
            ini = sum(a[e[0]] == 1 for e in eps_c)
            alg = sum(any(a[b] == 1 for b in e if b in comset) for e in eps_c)
            A.append(dict(evaluacion="A_condicionada", L=L, politica=pol, corte=cn, bloques=len(com), bloques_tormenta=int(y.sum()), alerta=int((ac == 1).sum()), sin_alerta=int((ac == 0).sum()), sin_prediccion=0,
                          precision=p, recall=r, F1=f, frac_tiempo_alerta=float((ac == 1).mean()), episodios_elegibles=len(eps_c), epis_inicio=int(ini), epis_algun_bloque=int(alg)))
    for pol in ("mixto", "mixto+respaldo", "persistencia"):
        for cn in ("F1cut", "REC"):
            a = alerta(d, pol, cn)[obs_ok]; y = storm[obs_ok]
            tp = int(((a == 1) & y).sum()); fp = int(((a == 1) & ~y).sum()); fn_pred = int(((a == 0) & y).sum()); fn_abst = int((a.isna() & y).sum())
            prec = tp / max(tp + fp, 1); rec_abst = tp / max(int(y.sum()), 1); rec_cond = tp / max(tp + fn_pred, 1)
            ini = sum(alerta(d, pol, cn)[e[0]] == 1 for e in eps); ini_nopred = sum(np.isnan(alerta(d, pol, cn)[e[0]]) for e in eps)
            Bt.append(dict(evaluacion="B_politica_completa", L=L, politica=pol, corte=cn, bloques_Kp_observado=len(a), alerta=int((a == 1).sum()), sin_alerta=int((a == 0).sum()), sin_prediccion=int(a.isna().sum()),
                           bloques_tormenta=int(y.sum()), tormenta_sin_prediccion=fn_abst, precision=prec, recall_con_abstencion=rec_abst, recall_condicionado_a_prediccion=rec_cond,
                           frac_tiempo_alerta_sobre_todo=float((a == 1).mean()), frac_cobertura=float(a.notna().mean()), episodios=len(eps), epis_inicio=int(ini), epis_inicio_sin_prediccion=int(ini_nopred)))
A = pd.DataFrame(A).round(4); Bt = pd.DataFrame(Bt).round(4)
A.to_csv("v51_A_condicionada.csv", index=False); Bt.to_csv("v51_B_politica_completa.csv", index=False)
pd.set_option("display.width", 250)
print(A[(A.L.isin([3, 6, 24]))].to_string()); print(Bt[(Bt.L.isin([3, 6, 24]))].to_string())

