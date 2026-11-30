"""Protocolo v4. Uso: python3 horizonte4.py L [TAG]. Salida hor4_L<L>[_TAG].csv y hor4_folds_L<L>[_TAG].csv
Por cada anio Y=2019..2026: ajuste = bloques cuya etiqueta cierra antes de la primera emision de la validacion; validacion = [Y-2, Y)
con etiqueta cerrada antes de la primera emision del test; test = anio Y. Cortes F1 y REC se eligen SOLO en validacion."""
import sys, os
from pathlib import Path
L=int(sys.argv[1]); TAG=sys.argv[2] if len(sys.argv)>2 else ""
exec(open(Path(__file__).resolve().parent / "nucleo.py").read())
EX=pd.Timedelta(hours=int(os.environ.get("PURGA_ETIQUETAS_H","0")))
SUF=("_purga"+os.environ["PURGA_ETIQUETAS_H"]+"h") if os.environ.get("PURGA_ETIQUETAS_H","0")!="0" else ""
import warnings; warnings.filterwarnings("ignore")
from sklearn.ensemble import HistGradientBoostingRegressor as HR
from sklearn.metrics import f1_score
HP=dict(max_iter=200,learning_rate=0.08)
if TAG=="hpo": HP=dict(max_iter=800,learning_rate=0.04,max_leaf_nodes=7,min_samples_leaf=100,l2_regularization=5,max_features=0.5)
X=matriz(L); xk=X.iloc[:,:NKP]; pers=X.iloc[:,0]
okm=kp.notna()&X.notna().all(axis=1); okk=kp.notna()&xk.notna().all(axis=1)
H3=pd.Timedelta(hours=3); HL=pd.Timedelta(hours=L)
cuts=np.round(np.arange(2.5,5.01,.1),2)
def pick(y,p):
    s=(y>=5).values; pos=int(s.sum())
    if pos==0: return 2.5,2.5,0,False,True
    f1=max(cuts,key=lambda c:f1_score(s,p>=c,zero_division=0))
    ok70=[c for c in cuts if ((s&(p>=c)).sum()/pos)>=0.70]
    return f1,(max(ok70) if ok70 else 2.5),pos,bool(ok70),False
res=[];folds=[]
for Y in range(2019,2027):
    t0=pd.Timestamp(f"{Y}-01-01",tz="UTC"); t1=pd.Timestamp(f"{Y+1}-01-01",tz="UTC"); v0=pd.Timestamp(f"{Y-2}-01-01",tz="UTC")
    # purga: etiqueta del bloque s cierra en s+3h; debe ser <= primera emision de la fase siguiente (inicio de fase - L)
    tr_lim=v0-HL-H3-EX; va_lim=t0-HL-H3-EX
    idx=X.index
    out={}
    pred_m=pd.Series(np.nan,index=idx); pred_k=pd.Series(np.nan,index=idx)
    te=(idx>=t0)&(idx<t1)
    for nom,ok,feat,pr in (("m",okm,X,pred_m),("k",okk,xk,pred_k)):
        tr=ok&(idx<=tr_lim); va=ok&(idx>tr_lim)&(idx>=v0)|False
        va=ok&(idx>=v0)&(idx<=va_lim); tt=ok&te
        m=HR(early_stopping=False,random_state=42,**HP).fit(feat[tr],kp[tr])
        pv=pd.Series(m.predict(feat[va]),idx[va]); pt=m.predict(feat[tt]); pr[tt]=pt
        f1,rec,pos,okr,sinpos=pick(kp[va],pv.values)
        out[nom]=(f1,rec)
        folds.append(dict(L=L,anio=Y,modelo=nom,filas_ajuste=int(tr.sum()),ultimo_ajuste=str(idx[tr].max()),filas_val=int(va.sum()),positivos_val=pos,corte_f1=f1,corte_rec=rec,rec70_alcanzable=okr,sin_positivos=sinpos,filas_test=int(tt.sum())))
    # persistencia: cortes en la misma validacion y filas (con viento)
    va=okm&(idx>=v0)&(idx<=va_lim); f1p,recp,pos,okr,_=pick(kp[va],pers[va].values)
    folds.append(dict(L=L,anio=Y,modelo="persistencia",filas_val=int(va.sum()),positivos_val=pos,corte_f1=f1p,corte_rec=recp,rec70_alcanzable=okr))
    d=pd.DataFrame({"obs":kp[te],"mixto":pred_m[te],"fallback":pred_k[te],"pers":pers[te],"c_f1_m":out["m"][0],"c_rec_m":out["m"][1],"c_f1_k":out["k"][0],"c_rec_k":out["k"][1],"c_f1_p":f1p,"c_rec_p":recp,"L":L})
    res.append(d)
pd.concat(res).to_csv(f"hor4_L{L}{('_'+TAG) if TAG else ''}{SUF}.csv"); pd.DataFrame(folds).to_csv(f"hor4_folds_L{L}{('_'+TAG) if TAG else ''}{SUF}.csv",index=False); print("ok",L,TAG)
