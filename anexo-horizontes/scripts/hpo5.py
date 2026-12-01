"""Busqueda aleatoria de hiperparametros, validacion temporal (ventana expansiva), SOLO periodo de seleccion 2012-2018.
Uso: python3 hpo2.py L N_CONFIG DESDE HASTA (trozos para caber en el tiempo)  -> hpo_L<L>.csv. Semilla de la busqueda 0. Ningun dato 2019+ entra aqui. v4 (purga por cierre de etiqueta, nucleo comun): features exactas del repo, solo filas con Kp y viento completos (politica del repo), L fijo."""
import sys; L=int(sys.argv[1]); N=int(sys.argv[2]); A=int(sys.argv[3]); B=int(sys.argv[4]); sys.argv=["x"]
from pathlib import Path
exec(open(Path(__file__).resolve().parent / "nucleo.py").read())
import os
EX=pd.Timedelta(hours=int(os.environ.get("PURGA_ETIQUETAS_H","0")))
SUF=("_purga"+os.environ["PURGA_ETIQUETAS_H"]+"h") if os.environ.get("PURGA_ETIQUETAS_H","0")!="0" else ""
from sklearn.ensemble import HistGradientBoostingRegressor as HR
import warnings; warnings.filterwarnings("ignore")
from sklearn.metrics import average_precision_score
from joblib import Parallel, delayed
X=matriz(L); ok=kp.notna()&X.notna().all(axis=1)
rng=np.random.default_rng(0)
space=dict(max_iter=[100,200,400,800],learning_rate=[.02,.04,.08,.15],max_leaf_nodes=[7,15,31,63],min_samples_leaf=[20,50,100,200],l2_regularization=[0,1,5,20],max_features=[.5,.8,1.0],peso_tormenta=[1,3,10])
cfgs=[{k:v[rng.integers(len(v))] for k,v in space.items()} for _ in range(N)]
cfgs[0]=dict(max_iter=200,learning_rate=.08,max_leaf_nodes=31,min_samples_leaf=20,l2_regularization=0,max_features=1.0,peso_tormenta=1)  # repo
def run(c):
    rm=[];ap=[]
    for Y in range(2012,2019):
        tr=ok&(X.index<=pd.Timestamp(f"{Y}-01-01",tz="UTC")-pd.Timedelta(hours=L+3)-EX); va=ok&(X.index>=pd.Timestamp(f"{Y}-01-01",tz="UTC"))&(X.index<=pd.Timestamp(f"{Y+1}-01-01",tz="UTC")-pd.Timedelta(hours=L+3)-EX)
        kw={k:v for k,v in c.items() if k!="peso_tormenta"}
        w=np.where(kp[tr]>=5,c["peso_tormenta"],1.0)
        m=HR(early_stopping=False,random_state=42,**kw).fit(X[tr],kp[tr],sample_weight=w)
        p=m.predict(X[va]); y=kp[va]
        rm.append(np.sqrt(((y-p)**2).mean())); ap.append(average_precision_score(y>=5,p))
    return dict(c,RMSE=np.mean(rm),AP=np.mean(ap),RMSE_peor_anio=max(rm))
res=Parallel(n_jobs=-1)(delayed(run)(c) for c in cfgs[A:B])
pd.DataFrame(res).to_csv(f"hpo5_L{L}_{A}_{B}{SUF}.csv",index=False); print("ok",len(res))
