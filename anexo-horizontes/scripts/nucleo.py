"""Constructor comun v4: usa las funciones del repo (rama ccf3738) para leer Kp/OMNI, agregar horas y construir
la matriz de entradas, desplazada L-3 horas. Solo horizontes L multiplo de 3. Politica de ausentes del repo."""
import sys, glob, os, numpy as np, pandas as pd
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[2]  # raiz del repositorio
sys.path.insert(0, str(RAIZ))
from src.pronostico_geomagnetico.loader import load_omni
from src.pronostico_geomagnetico.preprocessor import preprocess_omni
from src.pronostico_geomagnetico.evaluacion import leer_wdc
from src.pronostico_geomagnetico.tormentas import matriz_tormentas, agregar_horas, COLUMNAS_TORMENTAS
P = Path(os.environ.get("KP_RAW_DIR", RAIZ / "data" / "raw"))
kp=pd.concat([leer_wdc((P/f"Kp_def{y}.wdc").read_text(),y) for y in range(2000,2027)]).sort_index().asfreq("3h")
fr=[]
for y in range(2000,2027):
    d=preprocess_omni(load_omni(P/f"omni2_{y}.dat"))
    t=pd.to_datetime(d.year.astype(str),format="%Y",utc=True)+pd.to_timedelta(d.day_of_year-1,unit="D")+pd.to_timedelta(d.hour,unit="h")
    fr.append(pd.DataFrame({"bz":d.bz_gsm_nt.to_numpy(),"densidad":d.proton_density_cm3.to_numpy(),"velocidad":d.solar_wind_speed_kms.to_numpy()},index=t))
o=pd.concat(fr).sort_index(); o.loc[o.densidad<=0,"densidad"]=np.nan; o.loc[o.velocidad<=0,"velocidad"]=np.nan
W=agregar_horas(o)
IDX=kp.index
def matriz(L):
    """entradas para emitir L horas antes del inicio del bloque objetivo B (L multiplo de 3)."""
    assert L%3==0
    X=matriz_tormentas(kp,W,IDX-pd.Timedelta(hours=L-3))      # lags y bloques de viento medidos desde B-(L-3)
    X.index=IDX
    X["hora"]=IDX.hour; X["dia_anio"]=IDX.dayofyear
    return X
NKP=15   # columnas Kp (9 retardos + 6 derivadas) = respaldo "kp_ampliado" del repo
