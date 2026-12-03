"""Selección hasta 2025 y una evaluación bloqueada por commit y hashes."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .estudio import cortes, metricas
from src.pronostico_geomagnetico.evaluacion import leer_wdc
from src.pronostico_geomagnetico.loader import load_omni
from src.pronostico_geomagnetico.preprocessor import preprocess_omni
from src.pronostico_geomagnetico.tormentas import agregar_horas, matriz_tormentas

LOCK = Path(__file__).with_name("congelacion.json")
OUT = Path("data/protocolo-tormentas")
RAW = Path("data/control")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def datos(anios, hashes):
    etiquetas, viento = [], []
    for anio in anios:
        k, o = (RAW/f"Kp_def{anio}.wdc", RAW/f"omni2_{anio}.dat")
        for p in (k,o):
            if digest(p) != hashes[p.name]:
                raise ValueError(f"Hash distinto: {p}")
        etiquetas.append(leer_wdc(k.read_text(), anio))
        d = preprocess_omni(load_omni(o))
        t = (pd.to_datetime(d.year.astype(str), format="%Y", utc=True)
             + pd.to_timedelta(d.day_of_year-1, unit="D")
             + pd.to_timedelta(d.hour, unit="h"))
        viento.append(pd.DataFrame(dict(bz=d.bz_gsm_nt.to_numpy(),
                                       densidad=d.proton_density_cm3.to_numpy(),
                                       velocidad=d.solar_wind_speed_kms.to_numpy()),index=t))
    k = pd.concat(etiquetas).sort_index().asfreq("3h")
    w = pd.concat(viento).sort_index()
    for col in ("densidad","velocidad"):
        w.loc[w[col]<=0,col] = float("nan")
    y = k.dropna()
    x = matriz_tormentas(k,agregar_horas(w),y.index)
    x["hora"], x["dia_anio"] = x.index.hour, x.index.dayofyear
    return x, y.ge(5)


def guardar(p, datos):
    p.write_text(json.dumps(datos, indent=2, allow_nan=False)+"\n")


def seleccionar():
    if LOCK.exists():
        raise SystemExit("La selección ya está congelada.")
    hashes = json.loads(Path("manifiesto.json").read_text())["datos"]
    hashes = {n:h for n,h in hashes.items() if "2026" not in n}
    x,y = datos(range(2000,2026), hashes)
    tr = x.index < "2019-01-01"
    va = (x.index >= "2019-01-01") & (x.index < "2025-12-31")
    tr &= x.index < "2018-12-31"
    filas, candidatos = {}, {}
    for nombre,m in [
        ("logistica",make_pipeline(StandardScaler(), LogisticRegression(max_iter=400))),
        *[(f"boosting_{w}",HistGradientBoostingClassifier(max_iter=150,random_state=42,
          early_stopping=False,class_weight={0:1,1:w})) for w in (1,3,8)],
    ]:
        med = x.loc[tr].median()
        m.fit(x.loc[tr].fillna(med),y[tr])
        s = pd.Series(m.predict_proba(x.loc[va].fillna(med))[:,1],index=x.index[va])
        candidatos[nombre]=(med,m)
        filas[nombre]={p:dict(umbral=c,**metricas(y[va],s,c,True))
                       for p,c in cortes(y[va],s).items() if c is not None}
    n,p = max(((n,p) for n,pol in filas.items() for p,r in pol.items() if r["recall"]>=.70),
              key=lambda np_: (filas[np_[0]][np_[1]]["precision"], filas[np_[0]][np_[1]]["umbral"]))
    ruta=OUT/"modelo.joblib"
    joblib.dump(candidatos[n],ruta)
    guardar(LOCK,dict(objetivo="Kp>=5", horizonte_h=3, modelo=n, politica=p,
                      umbral=filas[n][p]["umbral"], ajuste=["2000-01-01","2018-12-31"],
                      validacion=["2019-01-01","2025-12-31"], modelo_sha256=digest(ruta),
                      fuentes=hashes, validacion_resultados=filas))


def test():
    rel = str(LOCK.relative_to(Path.cwd()))
    for p in (rel, str(Path(__file__).relative_to(Path.cwd()))):
        if subprocess.check_output(["git","show",f"HEAD:{p}"]) != Path(p).read_bytes():
            raise SystemExit("El protocolo y la congelación deben estar en el commit actual.")
    c=json.loads(LOCK.read_text())
    ruta=OUT/"modelo.joblib"
    if digest(ruta)!=c["modelo_sha256"]:
        raise ValueError("Modelo distinto al congelado.")
    with (OUT/"test.iniciado").open("x") as f:
        f.write(digest(LOCK))
    hashes=json.loads(Path("manifiesto.json").read_text())["datos"]
    x,y=datos((2025,2026),hashes)
    x=x.loc[x.index.year==2026]
    y=y.loc[x.index]
    med,m=joblib.load(ruta)
    s=pd.Series(m.predict_proba(x.fillna(med))[:,1],index=x.index)
    r=metricas(y,s,c["umbral"],True)
    guardar(OUT/"final.json",dict(config_sha256=digest(LOCK), bloques=len(y),
                                  recall=r["recall"],precision=r["precision"],alerta=r["alerta"]))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("fase",choices=["seleccionar","test"])
    OUT.mkdir(parents=True,exist_ok=True)
    {"seleccionar":seleccionar,"test":test}[p.parse_args().fase]()
