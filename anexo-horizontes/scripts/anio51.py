"""v5.1 por anio, L=3, evaluacion A (indice comun 21.298): n, bloques tormenta, episodios elegibles del anio y metricas por politica/corte."""
from pathlib import Path
exec(open(Path(__file__).resolve().parent / "an7.py").read().split("A = []; Bt = []")[0])
rows=[]; d=D[3]
for Y in range(2019,2027):
    ix=com[(com.year==Y)]; y=storm.reindex(ix); ne=sum(1 for e in eps_c if e[0].year==Y)
    for pol in ("mixto","kp_solo","persistencia"):
        for cn in ("F1cut","REC"):
            a=alerta(d,pol,cn).reindex(ix); tp=int(((a==1)&y).sum()); fp=int(((a==1)&~y).sum()); fn=int(((a==0)&y).sum())
            p,r,f=prf(tp,fp,fn); rows.append(dict(anio=Y,politica=pol,corte=cn,bloques=len(ix),bloques_tormenta=int(y.sum()),episodios_elegibles=ne,alerta=int((a==1).sum()),precision=p,recall=r,F1=f))
R=pd.DataFrame(rows).round(3); R.to_csv("v51_por_anio_L3.csv",index=False)
print(R[R.corte=="REC"].pivot(index="anio",columns="politica",values="F1").to_string()); print(R[R.corte=="F1cut"].pivot(index="anio",columns="politica",values="F1").to_string()); print(R[(R.politica=="mixto")&(R.corte=="REC")][["anio","bloques","bloques_tormenta","episodios_elegibles"]].to_string())
