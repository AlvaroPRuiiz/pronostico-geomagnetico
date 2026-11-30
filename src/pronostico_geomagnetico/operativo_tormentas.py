"""Emisión experimental con Kp pasado y viento de dos bloques ya cerrados."""

import math

import pandas as pd

from .features import BLOQUE
from .fuentes import FUENTE_GFZ, LOG, leer_kp_gfz, url_gfz
from .operativo import proximo_bloque
from .tormentas import RETARDOS_HORAS, matriz_tormentas, viento_recibido


def emitir_tormentas(
    modelo, descargar, reloj, corte=None, fallback=None, corte_fallback=None
):
    objetivo = proximo_bloque(reloj())
    marcas = [objetivo - pd.Timedelta(hours=h) for h in RETARDOS_HORAS]
    url = url_gfz(marcas[-1], marcas[0])
    base = {
        "modo": "directo",
        "fuente": FUENTE_GFZ + " y NOAA SWPC RTSW · L1",
        "url": url,
        "referencia": "Modelo experimental: OMNI retrospectivo no equivale a NOAA L1",
        "estado": "sin_pronostico",
        "kp_previsto": None,
        "emision": None,
        "objetivo_inicio": objetivo.isoformat(),
        "objetivo_fin": (objetivo + BLOQUE).isoformat(),
        "ventana_inicio": marcas[-1].isoformat(),
        "ventana_fin": (marcas[0] + BLOQUE).isoformat(),
        "bloques_validos": 0,
        "bloques_esperados": len(marcas),
        "corte_tormenta": corte,
        "indicio_tormenta": None,
        "experimental": True,
    }
    try:
        datos = descargar(url)
        recibida = reloj()
        registros = {
            f: r
            for f, r in leer_kp_gfz(datos).items()
            if f <= marcas[0] and f + BLOQUE <= recibida
        }
        kp = pd.Series({f: r[0] for f, r in registros.items()}, dtype=float)
        try:
            viento, detalle = viento_recibido(descargar, reloj, objetivo)
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            from .tormentas import COLUMNAS_VIENTO

            viento = pd.DataFrame(columns=COLUMNAS_VIENTO, dtype=float)
            detalle = {
                "minutos_viento_validos": 0,
                "minutos_viento_esperados": 360,
                "recepciones_viento": {},
                "motivo_sin_viento": "fuente_no_disponible",
            }
        x = matriz_tormentas(kp, viento, pd.DatetimeIndex([objetivo]))
        base |= detalle | {
            "recepcion": recibida.isoformat(),
            "bloques_validos": sum(f in registros for f in marcas),
        }
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as error:
        LOG.warning("Modelo experimental: %s", error)
        return base | {
            "motivo": "fuente_no_disponible",
            "decision": reloj().isoformat(),
        }
    decision = reloj()
    base["decision"] = decision.isoformat()
    if decision >= objetivo:
        return base | {"motivo": "cambio_bloque"}
    sin_viento = x.iloc[:, 15:].isna().any(axis=None)
    if sin_viento:
        base |= {
            # fuente_no_disponible (descarga fallida) ya viene de arriba; si no, es cobertura parcial
            "motivo_sin_viento": base.get("motivo_sin_viento", "cobertura_parcial"),
            "modo_modelo": "kp_ampliado",
            "nombre_modelo_usado": "Kp ampliado (sin viento)",
            "corte_tormenta": corte_fallback,
            "aviso_modelo": "Modo sin viento: se usa Kp ampliado; no es una emisión con viento solar.",
        }
        x = x.iloc[:, :15]
        modelo, corte = fallback, corte_fallback
    else:
        base |= {
            "modo_modelo": "kp_viento_solar",
            "nombre_modelo_usado": "Kp + viento solar (experimental)",
        }
    if x.isna().any(axis=None):
        return base | {"motivo": "datos_incompletos"}
    if modelo is None:
        return base | {"motivo": "modelo_no_disponible"}
    previsto = float(modelo.predict(x)[0])
    emision = reloj()
    if emision < max(
        [recibida] + [pd.Timestamp(v) for v in detalle["recepciones_viento"].values()]
    ):
        return base | {"motivo": "reloj_inconsistente"}
    if not math.isfinite(previsto) or not 0 <= previsto <= 9:
        return base | {"motivo": "inferencia_invalida"}
    if emision >= objetivo:
        return base | {"motivo": "cambio_bloque"}
    return base | {
        "estado": "emitido",
        "emision": emision.isoformat(),
        "kp_previsto": previsto,
        "anticipacion_segundos": (objetivo - emision).total_seconds(),
        "entradas": x.iloc[0].to_dict(),
        "kp_persistencia": registros[marcas[0]][0],
        "indicio_tormenta": previsto >= corte if corte is not None else None,
        "mediciones": [
            {
                "inicio": f.isoformat(),
                "fin": (f + BLOQUE).isoformat(),
                "kp": registros[f][0],
                "calidad": registros[f][1],
            }
            for f in marcas
        ],
    }
