"""Pruebas del contrato compartido de Kp y viento solar."""

import pandas as pd
import pytest

from src.pronostico_geomagnetico.tormentas import (
    COLUMNAS_TORMENTAS,
    agregar_horas,
    matriz_tormentas,
    viento_recibido,
)
from src.pronostico_geomagnetico.fuentes import MAG

B = pd.Timestamp("2026-01-10T12:00:00Z")


def test_features_lote_y_directo_identicas_sin_bloque_abierto():
    indice = pd.date_range(B - pd.Timedelta(days=8), B, freq="3h")
    kp = pd.Series(2.0, index=indice)
    horas = pd.DataFrame(
        {"bz": -2.0, "densidad": 5.0, "velocidad": 400.0},
        index=pd.date_range(indice[0], B, freq="h"),
    )
    viento = agregar_horas(horas)
    lote = matriz_tormentas(kp, viento, indice)
    directo = matriz_tormentas(kp, viento, pd.DatetimeIndex([B]))
    pd.testing.assert_frame_equal(lote.loc[[B]], directo)
    kp.loc[B - pd.Timedelta(hours=3) :] = 9
    viento.loc[B - pd.Timedelta(hours=3) :, :] = 10000
    pd.testing.assert_frame_equal(
        directo, matriz_tormentas(kp, viento, pd.DatetimeIndex([B]))
    )
    assert list(directo.columns) == COLUMNAS_TORMENTAS
    assert directo.iloc[0]["bs_v_media_6h"] == pytest.approx(0.8)


def test_no_promedia_una_hora_ausente_como_bloque_completo():
    indice = pd.date_range(B - pd.Timedelta(hours=6), periods=3, freq="h")
    horas = pd.DataFrame(
        {"bz": -2.0, "densidad": 5.0, "velocidad": 400.0}, index=indice
    )
    horas.loc[indice[1], "bz"] = float("nan")
    assert agregar_horas(horas).isna().all(axis=None)


def datos_minutos(hueco=False, conflicto=False):
    indice = pd.date_range(
        B - pd.Timedelta(hours=9),
        B - pd.Timedelta(hours=3),
        freq="min",
        inclusive="left",
    )
    mag, plasma = [], []
    for i, fecha in enumerate(indice):
        comun = {
            "time_tag": fecha.isoformat(),
            "active": True,
            "source": "ACE",
            "overall_quality": 0,
        }
        if not hueco or i != 50:
            mag.append(comun | {"bz_gsm": -2.0, "sample_size": 60})
        plasma.append(
            comun
            | {"proton_density": 5.0, "proton_speed": 400.0, "proton_sample_size": 60}
        )
        mag.append(
            comun
            | {"active": False, "source": "IMAP", "bz_gsm": 99.0, "sample_size": 60}
        )
        if conflicto and i == 50:
            mag.append(comun | {"source": "IMAP", "bz_gsm": -99.0, "sample_size": 60})
    return lambda url: mag if url == MAG else plasma


def test_viento_filtra_active_y_no_mezcla_fuentes():
    viento, detalle = viento_recibido(
        datos_minutos(), lambda: B - pd.Timedelta(hours=2, minutes=58), B
    )
    assert detalle["minutos_viento_validos"] == 360
    assert viento.bz_media.eq(-2).all()
    assert all(v == ["ACE"] for v in detalle["fuentes_viento"].values())


@pytest.mark.parametrize("hueco,conflicto", [(True, False), (False, True)])
def test_un_minuto_ausente_o_ambiguo_invalida_el_bloque(hueco, conflicto):
    viento, detalle = viento_recibido(
        datos_minutos(hueco, conflicto), lambda: B - pd.Timedelta(hours=2), B
    )
    assert detalle["minutos_viento_validos"] == 359
    assert viento.iloc[0].isna().all()


def test_emision_sin_viento_usa_fallback_declarado():
    from src.pronostico_geomagnetico.operativo_tormentas import emitir_tormentas
    from src.pronostico_geomagnetico.tormentas import RETARDOS_HORAS

    fechas = [B - pd.Timedelta(hours=h) for h in RETARDOS_HORAS]

    def descargar(url):
        if "kp.gfz" in url:
            return {
                "datetime": [f.isoformat() for f in fechas],
                "Kp": [3.0] * len(fechas),
                "status": ["pre"] * len(fechas),
            }
        raise OSError("NOAA no disponible")

    class Modelo:
        def predict(self, x):
            assert x.shape[1] == 15
            return [4.1]

    r = emitir_tormentas(
        None, descargar, lambda: B - pd.Timedelta(hours=2), 4.3, Modelo(), 3.9
    )
    assert r["estado"] == "emitido"
    assert r["modo_modelo"] == "kp_ampliado"
    assert r["nombre_modelo_usado"] == "Kp ampliado (sin viento)"
    assert r["corte_tormenta"] == 3.9 and r["indicio_tormenta"] is True
    assert r["minutos_viento_validos"] == 0


def test_fallback_no_rellena_kp_ausente():
    from src.pronostico_geomagnetico.operativo_tormentas import emitir_tormentas

    def descargar(url):
        if "kp.gfz" in url:
            return {"datetime": [], "Kp": [], "status": []}
        raise OSError("NOAA no disponible")

    r = emitir_tormentas(
        None, descargar, lambda: B - pd.Timedelta(hours=2), 4.3, object(), 3.9
    )
    assert r["estado"] == "sin_pronostico" and r["motivo"] == "datos_incompletos"
