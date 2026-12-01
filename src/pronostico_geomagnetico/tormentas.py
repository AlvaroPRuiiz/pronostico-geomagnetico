"""Entradas compartidas del modelo experimental Kp y viento solar."""

import pandas as pd
from concurrent.futures import ThreadPoolExecutor

from .features import BLOQUE
from .fuentes import MAG, VIENTO, _minutos

RETARDOS_HORAS = (6, 9, 12, 15, 18, 21, 24, 36, 168)
COLUMNAS_RETARDOS = [f"kp_hace_{h}h" for h in RETARDOS_HORAS]
COLUMNAS_VIENTO = [
    "bz_media",
    "bz_min",
    "velocidad_media",
    "velocidad_max",
    "densidad_media",
    "bs_v_media",
    "bs_v_max",
]
COLUMNAS_TORMENTAS = (
    COLUMNAS_RETARDOS
    + ["max_6_12", "tendencia", "media_6_24", "max_6_24", "hora", "dia_anio"]
    + [f"{c}_{h}h" for h in (6, 9) for c in COLUMNAS_VIENTO]
)
METODO_TORMENTAS = "Kp-viento-causal-v1-experimental"


def agregar_horas(horas):
    """Exige tres horas completas: mínimos y máximos de medias horarias, no minutales."""
    horas = horas[["bz", "densidad", "velocidad"]].asfreq("h")
    horas = horas.copy()
    horas["bs_v"] = (-horas.bz).clip(lower=0) * horas.velocidad / 1000
    g = horas.resample("3h")
    salida = pd.DataFrame(
        {
            "bz_media": g.bz.mean(),
            "bz_min": g.bz.min(),
            "velocidad_media": g.velocidad.mean(),
            "velocidad_max": g.velocidad.max(),
            "densidad_media": g.densidad.mean(),
            "bs_v_media": g.bs_v.mean(),
            "bs_v_max": g.bs_v.max(),
        }
    )
    completa = g[["bz", "densidad", "velocidad"]].count().eq(3).all(axis=1)
    salida.loc[~completa, :] = float("nan")
    return salida


def matriz_tormentas(kp, viento, objetivos):
    """B es objetivo: solo bloques B−6 h y B−9 h, cerrados antes de emitir."""
    x = pd.DataFrame(
        {
            c: kp.reindex(objetivos - pd.Timedelta(hours=h)).to_numpy()
            for h, c in zip(RETARDOS_HORAS, COLUMNAS_RETARDOS, strict=True)
        },
        index=objetivos,
    )
    x["max_6_12"] = x[COLUMNAS_RETARDOS[:3]].max(axis=1, skipna=False)
    x["tendencia"] = x.iloc[:, 0] - x.iloc[:, 2]
    x["media_6_24"] = x[COLUMNAS_RETARDOS[:7]].mean(axis=1, skipna=False)
    x["max_6_24"] = x[COLUMNAS_RETARDOS[:7]].max(axis=1, skipna=False)
    x["hora"] = objetivos.hour
    x["dia_anio"] = objetivos.day_of_year
    for h in (6, 9):
        valores = viento.reindex(objetivos - pd.Timedelta(hours=h))
        for c in COLUMNAS_VIENTO:
            x[f"{c}_{h}h"] = valores[c].to_numpy()
    return x[COLUMNAS_TORMENTAS]


def viento_recibido(descargar, reloj, objetivo):
    """Filtra calidad y satélite activo, empareja minuto a minuto y no rellena huecos."""
    recibos, valores, fuentes = {}, {}, {}
    definiciones = (
        ("mag", MAG, ("bz_gsm",), "sample_size"),
        ("plasma", VIENTO, ("proton_density", "proton_speed"), "proton_sample_size"),
    )
    # Las dos descargas son independientes: en paralelo la espera es la de la más lenta.
    with ThreadPoolExecutor(max_workers=2) as pool:
        crudos = list(pool.map(lambda d: descargar(d[1]), definiciones))
    for (nombre, url, campos, muestras), filas in zip(definiciones, crudos):
        recibida = reloj()
        recibos[nombre] = recibida
        validos = _minutos(filas, recibida, campos, muestras)
        # Parseo vectorizado: fecha a fecha dominaba el coste de la emisión.
        fechas = pd.to_datetime(
            [fila["time_tag"] if isinstance(fila["time_tag"], str) else None for fila in filas],
            utc=True, errors="coerce",
        )
        valores[nombre] = {}
        for fila, fecha in zip(filas, fechas):
            clave = (fecha.floor("min"), fila["source"]) if pd.notna(fecha) else None
            if clave in validos and fila["active"] is True:
                valores[nombre][clave] = tuple(fila[c] for c in campos)
    pares = valores["mag"].keys() & valores["plasma"].keys()
    inicio, fin = objetivo - 3 * BLOQUE, objetivo - BLOQUE
    filas = {}
    for fecha, fuente in pares:
        if inicio <= fecha < fin:
            (bz,) = valores["mag"][(fecha, fuente)]
            densidad, velocidad = valores["plasma"][(fecha, fuente)]
            filas[fecha] = (bz, densidad, velocidad)
            fuentes.setdefault(fecha.floor("3h").isoformat(), set()).add(fuente)
    indice = pd.date_range(inicio, fin, freq="min", inclusive="left")
    minutos = pd.DataFrame.from_dict(
        filas, orient="index", columns=["bz", "densidad", "velocidad"]
    ).reindex(indice)
    # Una sola ausencia invalida la hora; no se presenta la media parcial como completa.
    horas = minutos.resample("h").mean()
    horas.loc[~minutos.resample("h").count().eq(60).all(axis=1), :] = float("nan")
    bloques = agregar_horas(horas)
    detalle = {
        "urls_viento": [MAG, VIENTO],
        "recepciones_viento": {k: v.isoformat() for k, v in recibos.items()},
        "minutos_viento_validos": int(minutos.notna().all(axis=1).sum()),
        "minutos_viento_esperados": 360,
        "fuentes_viento": {k: sorted(v) for k, v in fuentes.items()},
        "ventana_viento_inicio": inicio.isoformat(),
        "ventana_viento_fin": fin.isoformat(),
    }
    return bloques, detalle
