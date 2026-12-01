"""v5. Metricas principales por bloque (precision, recall, F1, fraccion de tiempo en alerta) sobre indice comun guardado.
Episodios (complementario, definicion fija y unica): episodio = bloques Kp>=5 con inicios a <=9 h, calculado en rejilla completa.
 - 'inicio': el primer bloque t0 del episodio esta en alerta emitida L horas antes (antelacion exacta = L). Emparejamiento unico.
 - 'algun bloque': algun bloque del episodio en alerta (cada alerta solo puede ser de un episodio, pues los episodios no se solapan).
Dos evaluaciones: condicionada (solo filas del indice comun) y con abstencion (todos los episodios; hueco = sin alerta).
Bootstrap pareado por semanas naturales UTC (huecos conservados), 5000 replicas, estadisticos suficientes."""
import sys, glob, os, numpy as np, pandas as pd
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[2]  # raiz del repositorio
sys.path.insert(0, str(RAIZ))
from src.pronostico_geomagnetico.evaluacion import leer_wdc
Ls = [0, 3, 6, 9, 12, 24]
D = {L: pd.read_csv(f"hor4_L{L}.csv", index_col=0, parse_dates=True) for L in Ls}
# Interseccion explicita: observacion presente, predicciones y cortes validos de las tres
# politicas en los 6 horizontes (un corte ausente nunca cuenta como 'sin alerta').
COLS_OK = ["obs", "mixto", "fallback", "pers", "c_f1_m", "c_rec_m", "c_f1_k", "c_rec_k", "c_f1_p", "c_rec_p"]
com = None
for d in D.values():
    s = d.index[d[COLS_OK].notna().all(axis=1)]; com = s if com is None else com.intersection(s)
assert len(com) == 21298, f"indice comun inesperado: {len(com)}" 
pd.Series(com).to_csv("indice_comun_21298.csv", index=False)
kp = pd.concat([leer_wdc((Path(os.environ.get("KP_RAW_DIR", RAIZ / "data" / "raw"))/f"Kp_def{y}.wdc").read_text(), y) for y in range(2018, 2027)]).sort_index().asfreq("3h")
kp = kp[kp.index >= pd.Timestamp("2019-01-01", tz="UTC")]
storm = (kp >= 5)
starts = list(kp.index[storm.fillna(False).values]); eps = []
for t in starts:
    if eps and (t - eps[-1][-1]) <= pd.Timedelta(hours=9): eps[-1].append(t)
    else: eps.append([t])
dias_tot = kp.notna().sum() * 3 / 24
comset = set(com)
eps_c = [e for e in eps if e[0] in comset]
# La tabla principal por bloque ya NO se genera aqui: la producen an7.py (evaluaciones
# A condicionada y B politica completa, con mascaras explicitas). Este script conserva
# el indice comun, el bootstrap pareado y la sensibilidad al tamano de bloque.
# bootstrap por semanas naturales
rng = np.random.default_rng(7)
def stats(d, col, cut, wk):
    y = (d.obs >= 5).values; a = (d[col] >= d[cut]).values; e = (d[col] - d.obs).values ** 2
    g = pd.DataFrame(dict(tp=(y & a), fp=(~y & a), fn=(y & ~a), se=e, n=1.0), index=d.index).groupby(wk).sum()
    return g
def f1s(g):
    tp, fp, fn = g.tp.sum(), g.fp.sum(), g.fn.sum(); return 2 * tp / max(2 * tp + fp + fn, 1)
def boot(da, ca, db, cb, wk, B=5000):
    ga = stats(da, "mixto", ca, wk); gb = stats(db, "mixto", cb, wk); assert (ga.index == gb.index).all()
    A = ga.to_numpy(); Bm = gb.to_numpy(); k = len(ga); out = []
    def m(M): 
        s = M.sum(0); return np.sqrt(s[3] / s[4]), 2 * s[0] / max(2 * s[0] + s[1] + s[2], 1)
    base = np.array(m(Bm)) - np.array(m(A))
    for _ in range(B):
        i = rng.integers(0, k, k); out.append(np.array(m(Bm[i])) - np.array(m(A[i])))
    out = np.array(out); return base, np.percentile(out, [2.5, 97.5], axis=0)
def semanas(idx): return ((idx.tz_convert("UTC").normalize() - pd.Timestamp("2018-12-31", tz="UTC")).days // 7)
res = []
# 1) mixto vs persistencia, por horizonte y corte, indice comun
for L, d in D.items():
    dc = d.loc[com]; wk = semanas(dc.index)
    for cn, cm, cp in (("F1cut", "c_f1_m", "c_f1_p"), ("REC", "c_rec_m", "c_rec_p")):
        dp = dc.copy(); dp["mixto"] = dc["pers"]; dp[cm] = dc[cp]
        b, ci = boot(dp, cm, dc, cm, wk)   # persistencia -> mixto (delta = mixto - persistencia)
        res.append(dict(comparacion="mixto-persistencia", L=L, corte=cn, n=len(dc), dRMSE=b[0], dRMSE_lo=ci[0, 0], dRMSE_hi=ci[1, 0], dF1=b[1], dF1_lo=ci[0, 1], dF1_hi=ci[1, 1]))
# 2) HPO - repo, L=3: indice comun de 21298 y filas comunes de L=3
h = pd.read_csv("hor4_L3_hpo.csv", index_col=0, parse_dates=True); a = D[3]
for nom, idx in (("filas_comunes_L3", a.index[a.mixto.notna() & h.mixto.notna()]), ("indice_21298", com)):
    ac = a.loc[idx]; hc = h.loc[idx]; wk = semanas(idx)
    for cn, cm in (("F1cut", "c_f1_m"), ("REC", "c_rec_m")):
        b, ci = boot(ac, cm, hc, cm, wk)
        res.append(dict(comparacion="HPO-repo " + nom, L=3, corte=cn, n=len(idx), dRMSE=b[0], dRMSE_lo=ci[0, 0], dRMSE_hi=ci[1, 0], dF1=b[1], dF1_lo=ci[0, 1], dF1_hi=ci[1, 1]))
B = pd.DataFrame(res).round(4); B.to_csv("boot5.csv", index=False); print(B.to_string())

# Sensibilidad al tamano de bloque del bootstrap (3/7/14/28 dias), L=3, mixto-persistencia.
rng_s = np.random.default_rng(11)
def boot_rng(da, ca, db, cb, wk, rng, B=5000):
    ga = stats(da, "mixto", ca, wk); gb = stats(db, "mixto", cb, wk); assert (ga.index == gb.index).all()
    A = ga.to_numpy(); Bm = gb.to_numpy(); k = len(ga); out = []
    def m(M):
        s2 = M.sum(0); return np.sqrt(s2[3] / s2[4]), 2 * s2[0] / max(2 * s2[0] + s2[1] + s2[2], 1)
    base = np.array(m(Bm)) - np.array(m(A))
    for _ in range(B):
        i = rng.integers(0, k, k); out.append(np.array(m(Bm[i])) - np.array(m(A[i])))
    out = np.array(out); return base, np.percentile(out, [2.5, 97.5], axis=0)
sens = []
d3 = D[3].loc[com]
for dias in (3, 7, 14, 28):
    wk = ((d3.index.tz_convert("UTC").normalize() - pd.Timestamp("2018-12-31", tz="UTC")).days // dias)
    for cn, cm, cp in (("F1cut", "c_f1_m", "c_f1_p"), ("REC", "c_rec_m", "c_rec_p")):
        dp = d3.copy(); dp["mixto"] = d3["pers"]; dp[cm] = d3[cp]
        b, ci = boot_rng(dp, cm, d3, cm, wk, rng_s)
        sens.append(dict(bloque_dias=dias, corte=cn, dRMSE=b[0], dRMSE_lo=ci[0, 0], dRMSE_hi=ci[1, 0], dF1=b[1], dF1_lo=ci[0, 1], dF1_hi=ci[1, 1]))
S = pd.DataFrame(sens).round(4); S.to_csv("boot5_sensibilidad.csv", index=False); print(S.to_string())
