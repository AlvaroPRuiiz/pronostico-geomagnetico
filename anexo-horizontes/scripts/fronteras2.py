"""v5.1 Fronteras desde indices REALES: recalcula las mascaras de ajuste/validacion/test de horizonte4 y comprueba, por fold,
cierre(ultima etiqueta) = ultimo_indice + 3 h  <=  primera emision de la fase siguiente = primer_indice_siguiente - L.
Guarda ultimo_ajuste, ultimo_val reales, primera emision val/test y margenes. Tambien con purga adicional de etiquetas (24 h) si PURGA se pasa.
Modelos: mixto (m), respaldo kp (k), persistencia (p, usa la mascara del mixto). 6 horizontes x 8 anios x 3 modelos = 144 filas."""
import sys, os
from pathlib import Path
exec(open(Path(__file__).resolve().parent / "nucleo.py").read())
PURGA = pd.Timedelta(hours=int(sys.argv[1]) if len(sys.argv) > 1 else 0)
H3 = pd.Timedelta(hours=3); rows = []
for L in (0, 3, 6, 9, 12, 24):
    HL = pd.Timedelta(hours=L); X = matriz(L); xk = X.iloc[:, :NKP]
    okm = kp.notna() & X.notna().all(axis=1); okk = kp.notna() & xk.notna().all(axis=1); idx = X.index
    for Y in range(2019, 2027):
        t0 = pd.Timestamp(f"{Y}-01-01", tz="UTC"); t1 = pd.Timestamp(f"{Y+1}-01-01", tz="UTC"); v0 = pd.Timestamp(f"{Y-2}-01-01", tz="UTC")
        tr_lim = v0 - HL - H3 - PURGA; va_lim = t0 - HL - H3 - PURGA
        for nom, ok in (("mixto", okm), ("kp_solo", okk), ("persistencia", okm)):
            tr = ok & (idx <= tr_lim); va = ok & (idx >= v0) & (idx <= va_lim); te = ok & (idx >= t0) & (idx < t1)
            ua, uv = idx[tr].max(), idx[va].max()
            pe_val = idx[va].min() - HL; pe_test = idx[te].min() - HL
            cierre_a = ua + H3; cierre_v = uv + H3
            r = dict(L=L, anio=Y, modelo=nom, purga_adicional_etiquetas_h=PURGA / pd.Timedelta(hours=1), filas_ajuste=int(tr.sum()), ultimo_ajuste=str(ua), filas_val=int(va.sum()), primera_val=str(idx[va].min()), ultimo_val=str(uv),
                     filas_test=int(te.sum()), primera_test=str(idx[te].min()), primera_emision_val=str(pe_val), primera_emision_test=str(pe_test),
                     margen_ajuste_a_val_h=(pe_val - cierre_a) / pd.Timedelta(hours=1), margen_val_a_test_h=(pe_test - cierre_v) / pd.Timedelta(hours=1))
            assert r["margen_ajuste_a_val_h"] >= 0 and r["margen_val_a_test_h"] >= 0, r
            rows.append(r)
R = pd.DataFrame(rows); suf = f"_purga{int(PURGA/pd.Timedelta(hours=1))}h" if PURGA else ""
R.to_csv(f"v51_fronteras{suf}.csv", index=False)
print("folds verificados:", len(R), "(esperado 144)", "margen minimo ajuste->val", R.margen_ajuste_a_val_h.min(), "val->test", R.margen_val_a_test_h.min())
assert len(R) == 144
# unir con tabla de folds (cortes, positivos, REC70_con_respaldo) DE LA MISMA VARIANTE:
# en modo purga los CSV de folds llevan el sufijo _purga24h; usarlos, no los de la corrida base.
import glob as _glob
suf_glob = f"_purga{int(PURGA/pd.Timedelta(hours=1))}h" if PURGA else ""
pat = sorted(_glob.glob(f"hor4_folds_L?{suf_glob}.csv") + _glob.glob(f"hor4_folds_L??{suf_glob}.csv"))
pat = [p for p in pat if "hpo" not in p]
assert len(pat) == 6, f"se esperaban 6 CSV de folds de la variante '{suf_glob or 'base'}': {pat}"
f = pd.concat(pd.read_csv(p) for p in pat)
f["modelo"] = f.modelo.replace({"m": "mixto", "k": "kp_solo", "p": "persistencia"})
f["REC70_con_respaldo"] = ~f.rec70_alcanzable   # True = ningun corte alcanza recall 0,70 en validacion: se usa el corte de reserva 2,5
f = f[["L", "anio", "modelo", "positivos_val", "corte_f1", "corte_rec", "REC70_con_respaldo"]]
out = R.merge(f, on=["L", "anio", "modelo"], how="left", validate="1:1")
assert len(out) == 144 and out.REC70_con_respaldo.notna().all(), "union incompleta: faltan claves de folds"
out.to_csv(f"v51_folds_completo{suf}.csv", index=False)
print(out.groupby(["L", "modelo"]).REC70_con_respaldo.sum().unstack().to_string())
