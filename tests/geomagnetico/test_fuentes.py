from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

from src.pronostico_geomagnetico.fuentes import MAG, observar_kp, observar_rango, revisar_viento


AHORA = pd.Timestamp("2026-11-23T23:58:18Z")


def filas_noaa(ahora=AHORA):
    fechas = pd.date_range(ahora.floor("min") - pd.Timedelta(hours=3), periods=180, freq="min")
    comun = [{"time_tag": fecha.strftime("%Y-%m-%dT%H:%M:%S"), "source": "SOLAR1",
              "active": True, "overall_quality": 0} for fecha in fechas]
    mag = [fila | {"bz_gsm": -3.0, "sample_size": 60} for fila in comun]
    plasma = [fila | {"proton_density": 4.2, "proton_speed": 430, "proton_sample_size": 1} for fila in comun]
    return mag, plasma


def revisar(mag, plasma, reloj=lambda: AHORA):
    return revisar_viento(lambda url: mag if url == MAG else plasma, reloj)


def test_datos_recientes_noaa_diagnostico_independiente():
    mag, plasma = filas_noaa()
    mag += [mag[0].copy(), mag[-1] | {"active": False, "source": "ACE"}]
    resultado = revisar(mag, plasma)

    assert resultado["estado"] == "datos_validos"
    assert resultado["motivo"] is None
    assert "kp_previsto" not in resultado
    assert resultado["minutos_validos"] == 180
    assert resultado["satelites"] == ["SOLAR1"]
    assert resultado["antiguedad_segundos"] == 78


def test_recepcion_antes_de_decision_y_exclusion_del_minuto_abierto():
    mag, plasma = filas_noaa()
    mag.append(mag[-1] | {"time_tag": "2026-11-23T23:58:00"})
    plasma.append(plasma[-1] | {"time_tag": "2026-11-23T23:58:00"})
    mag.append(mag[-1] | {"time_tag": "2026-11-24T00:01:00"})
    plasma.append(plasma[-1] | {"time_tag": "2026-11-24T00:01:00"})
    tiempos = iter([AHORA, AHORA + pd.Timedelta(seconds=1), AHORA + pd.Timedelta(minutes=2)])
    resultado = revisar(mag, plasma, lambda: next(tiempos))
    assert resultado["ultimo_dato"] == "2026-11-23T23:57:00+00:00"
    assert resultado["recepcion_mag"] < resultado["recepcion_plasma"] < resultado["consulta"]


@pytest.mark.parametrize("cambios", [
    {"source": "ACE"}, {"proton_density": None}, {"overall_quality": 2},
    {"max_data_flag": 1}, {"proton_speed": float("inf")},
])
def test_minutos_incompatibles_o_malos_reducen_cobertura(cambios):
    mag, plasma = filas_noaa()
    plasma[8].update(cambios)
    resultado = revisar(mag, plasma)
    assert resultado["motivo"] == "datos_incompletos"
    assert resultado["minutos_validos"] == 179


def test_conflictos_entre_duplicados_y_naves_activas():
    mag, plasma = filas_noaa()
    mag.append(mag[0] | {"bz_gsm": -4.0})
    mag.append(mag[1] | {"source": "ACE"})
    resultado = revisar(mag, plasma)
    assert resultado["minutos_validos"] == 178


def test_mediciones_caducadas():
    mag, plasma = filas_noaa(AHORA - pd.Timedelta(minutes=30))
    resultado = revisar(mag, plasma)
    assert resultado["motivo"] == "datos_caducados"
    assert resultado["antiguedad_segundos"] > 1800


def test_gfz_devuelve_solo_el_bloque_cerrado_y_su_calidad():
    inicio = pd.Timestamp("2026-11-23T18:00Z")

    def descargar(url):
        args = parse_qs(urlparse(url).query)
        assert args["start"] == args["end"] == ["2026-11-23T18:00:00Z"]
        return {"datetime": ["2026-11-23T15:00:00Z", "2026-11-23T18:00:00Z"],
                "Kp": [4.333, 1.667], "status": ["def", "pre"]}

    resultado = observar_kp(inicio, descargar, lambda: AHORA)
    assert resultado["kp_observado"] == 1.667
    assert resultado["calidad"] == "pre"


def test_gfz_sin_observacion_valida():
    inicio = pd.Timestamp("2026-11-23T18:00Z")
    resultado = observar_kp(inicio, lambda _: {"datetime": [], "Kp": [], "status": []}, lambda: AHORA)
    assert resultado["estado"] == "observacion_pendiente"
    assert "kp_observado" not in resultado


def test_rango_observado_solo_pide_bloques_cerrados_y_marca_huecos():
    desde = pd.Timestamp("2026-11-22T00:00Z")
    peticiones = []

    def descargar(url):
        peticiones.append(parse_qs(urlparse(url).query))
        return {"datetime": ["2026-11-22T00:00:00Z", "2026-11-22T06:00:00Z", "2026-11-22T09:00:00Z"],
                "Kp": [2.0, 3.667, 11.0], "status": ["def", "pre", "def"]}

    # AHORA es 2026-11-23 en los tests de esta sección: el día 22 está cerrado entero.
    resultado = observar_rango(desde, 1, descargar, lambda: pd.Timestamp("2026-11-23T10:30Z"))
    assert len(peticiones) == 1
    assert peticiones[0]["start"] == ["2026-11-22T00:00:00Z"]
    assert peticiones[0]["end"] == ["2026-11-22T21:00:00Z"]
    assert resultado["estado"] == "disponible" and resultado["bloques"] == 8
    valores = [f["kp_observado"] for f in resultado["serie"]]
    assert valores[0] == 2.0 and valores[1] is None and valores[2] == 3.667
    assert valores[3] is None  # Kp fuera de escala descartado


def test_rango_observado_recorta_el_bloque_abierto_y_el_futuro():
    ahora = pd.Timestamp("2026-11-23T10:30Z")
    nunca = lambda url: pytest.fail("No debe consultar GFZ")
    futuro = observar_rango(pd.Timestamp("2026-11-24T00:00Z"), 3, nunca, lambda: ahora)
    assert futuro["estado"] == "sin_bloques_cerrados"

    def descargar(url):
        assert parse_qs(urlparse(url).query)["end"] == ["2026-11-23T06:00:00Z"]
        return {"datetime": ["2026-11-23T06:00:00Z"], "Kp": [1.0], "status": ["pre"]}

    hoy = observar_rango(pd.Timestamp("2026-11-23T00:00Z"), 1, descargar, lambda: ahora)
    assert hoy["bloques"] == 3 and hoy["serie"][-1]["objetivo_inicio"] == "2026-11-23T06:00:00+00:00"


def test_rango_observado_fuente_caida():
    def caida(url):
        raise OSError("sin red")

    r = observar_rango(pd.Timestamp("2026-11-22T00:00Z"), 1, caida, lambda: pd.Timestamp("2026-11-23T10:30Z"))
    assert r["estado"] == "fuente_no_disponible" and r["serie"] == []
