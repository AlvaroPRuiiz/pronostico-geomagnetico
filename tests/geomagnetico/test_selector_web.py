"""Contrato del selector de modelos: disponibilidad, parámetros, seguimiento y ciclo."""

import asyncio
import json
from hashlib import sha256

import joblib
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingRegressor

from src.pronostico_geomagnetico.fuentes import MAG, VIENTO
from src.pronostico_geomagnetico.modelos import MODELO_CLASE, MODELO_DEFECTO
from src.pronostico_geomagnetico.operativo import COLUMNAS_KP
from src.pronostico_geomagnetico.tormentas import COLUMNAS_TORMENTAS
from src.pronostico_geomagnetico.web import crear_app

B = pd.Timestamp("2026-01-10T12:00:00Z")
RELOJ = lambda: B - pd.Timedelta(hours=2)  # noqa: E731


def artefacto(ruta, columnas, corte):
    X = pd.DataFrame([[1.] * len(columnas)] * 3, columns=columnas)
    modelo = HistGradientBoostingRegressor(early_stopping=False, random_state=42).fit(X, [2., 3., 4.])
    joblib.dump(modelo, ruta)
    if corte is not None:
        ruta.with_suffix(".json").write_text(json.dumps({
            "sha256_modelo": sha256(ruta.read_bytes()).hexdigest(), "corte_tormenta": corte}))
    return ruta


@pytest.fixture
def artefactos(tmp_path):
    return {
        "operativo": artefacto(tmp_path / "modelo_operativo.joblib", COLUMNAS_KP, None),
        "tormentas": artefacto(tmp_path / "modelo_tormentas.joblib", COLUMNAS_TORMENTAS, 4.3),
        "respaldo": artefacto(tmp_path / "modelo_kp_ampliado.joblib", COLUMNAS_TORMENTAS[:15], 3.9),
        "carpeta": tmp_path,
    }


def fuentes_completas(url):
    if "kp.gfz" in url:
        fechas = pd.date_range(B - pd.Timedelta(days=10), B - pd.Timedelta(hours=6), freq="3h")
        return {"datetime": [f.isoformat() for f in fechas],
                "Kp": [3.0] * len(fechas), "status": ["pre"] * len(fechas)}
    indice = pd.date_range(B - pd.Timedelta(hours=9), B - pd.Timedelta(hours=3),
                           freq="min", inclusive="left")
    comun = [{"time_tag": f.isoformat(), "active": True, "source": "ACE",
              "overall_quality": 0} for f in indice]
    if url == MAG:
        return [m | {"bz_gsm": -2.0, "sample_size": 60} for m in comun]
    if url == VIENTO:
        return [m | {"proton_density": 5.0, "proton_speed": 400.0,
                     "proton_sample_size": 60} for m in comun]
    raise OSError("URL inesperada: " + url)


def app_completa(artefactos):
    return crear_app(ruta_modelo=artefactos["carpeta"] / "sin-historico",
                     carpeta_auditoria=artefactos["carpeta"] / "auditoria",
                     ruta_operativo=artefactos["operativo"],
                     ruta_tormentas=artefactos["tormentas"],
                     descargar=fuentes_completas, reloj=RELOJ)


def test_api_modelos_refleja_artefactos_cargados(artefactos):
    with TestClient(app_completa(artefactos)) as cliente:
        r = cliente.get("/api/modelos").json()
        assert r["defecto"] == MODELO_DEFECTO
        estados = {m["id"]: m["estado"] for m in r["modelos"]}
        assert estados == {MODELO_CLASE: "cargado", MODELO_DEFECTO: "cargado"}


def test_health_ok_solo_con_sistema_mixto_cargado(artefactos):
    with TestClient(app_completa(artefactos)) as cliente:
        salud = cliente.get("/health").json()
        assert salud["estado"] == "ok"
        assert salud["checks"]["modelo_mixto"] == "cargado"
        assert salud["checks"]["modelo_historico"] == "no disponible"
        assert salud["modelo_mixto"]["componentes"] == {"viento": "cargado", "respaldo": "cargado"}


def test_health_degradado_sin_sistema_mixto(tmp_path):
    operativo = artefacto(tmp_path / "modelo_operativo.joblib", COLUMNAS_KP, None)
    app = crear_app(ruta_modelo=tmp_path / "sin-historico", ruta_operativo=operativo,
                    ruta_tormentas=tmp_path / "no-existe",
                    carpeta_auditoria=tmp_path / "auditoria",
                    descargar=fuentes_completas, reloj=RELOJ)
    with TestClient(app) as cliente:
        salud = cliente.get("/health").json()
        assert salud["estado"] == "degradado"
        assert salud["checks"]["modelo_operativo"] == "ok"
        assert salud["checks"]["modelo_mixto"] == "no_disponible"


def test_arranque_sin_artefactos_mixtos_deja_opcion_no_disponible(tmp_path):
    operativo = artefacto(tmp_path / "modelo_operativo.joblib", COLUMNAS_KP, None)
    app = crear_app(ruta_modelo=tmp_path / "sin-historico", ruta_operativo=operativo,
                    ruta_tormentas=tmp_path / "no-existe",
                    carpeta_auditoria=tmp_path / "auditoria",
                    descargar=fuentes_completas, reloj=RELOJ)
    with TestClient(app) as cliente:
        estados = {m["id"]: m["estado"] for m in cliente.get("/api/modelos").json()["modelos"]}
        assert estados["kp_viento_solar"] == "no_disponible"
        assert estados[MODELO_CLASE] == "cargado"
        r = cliente.post("/api/pronostico?modelo=kp_viento_solar").json()
        assert r["estado"] == "sin_pronostico" and r["modelo_id"] == "kp_viento_solar"
        assert cliente.post("/api/pronostico?modelo=gradient_boosting").json()["estado"] == "emitido"


@pytest.mark.parametrize("metadatos", [
    {"sha256_modelo": "0" * 64, "corte_tormenta": 4.3},   # hash no corresponde
    {"sha256_modelo": None, "corte_tormenta": 99},        # corte fuera de rango
])
def test_metadatos_invalidos_descartan_artefacto(tmp_path, metadatos):
    operativo = artefacto(tmp_path / "modelo_operativo.joblib", COLUMNAS_KP, None)
    tormentas = tmp_path / "modelo_tormentas.joblib"
    artefacto(tormentas, COLUMNAS_TORMENTAS, None)
    if metadatos["sha256_modelo"] is None:
        metadatos["sha256_modelo"] = sha256(tormentas.read_bytes()).hexdigest()
    tormentas.with_suffix(".json").write_text(json.dumps(metadatos))
    app = crear_app(ruta_modelo=tmp_path / "sin-historico", ruta_operativo=operativo,
                    ruta_tormentas=tormentas, carpeta_auditoria=tmp_path / "auditoria",
                    descargar=fuentes_completas, reloj=RELOJ)
    with TestClient(app) as cliente:
        modelos = {m["id"]: m for m in cliente.get("/api/modelos").json()["modelos"]}
        assert modelos["kp_viento_solar"]["estado"] == "no_disponible"
        assert modelos[MODELO_CLASE]["estado"] == "cargado"


def test_modelo_desconocido_es_422(artefactos):
    with TestClient(app_completa(artefactos)) as cliente:
        assert cliente.post("/api/pronostico?modelo=inexistente").status_code == 422
        assert cliente.get("/api/seguimiento?modelo=inexistente").status_code == 422


def test_alias_model_heredado_sigue_funcionando(artefactos):
    with TestClient(app_completa(artefactos)) as cliente:
        r = cliente.post("/api/pronostico?model=gradient_boosting").json()
        assert r["estado"] == "emitido" and r["modelo_id"] == MODELO_CLASE


def test_seguimiento_separado_por_modelo_con_recuento_de_modos(artefactos):
    with TestClient(app_completa(artefactos)) as cliente:
        mixto = cliente.post("/api/pronostico?modelo=kp_viento_solar").json()
        assert mixto["estado"] == "emitido" and mixto["modo_modelo"] == "kp_viento_solar"
        assert cliente.post("/api/pronostico?modelo=gradient_boosting").json()["estado"] == "emitido"
        base = cliente.get("/api/seguimiento?modelo=gradient_boosting&dias=30").json()
        assert base["emisiones"] == 1 and base["modos"] == {}
        sel = cliente.get("/api/seguimiento?modelo=kp_viento_solar&dias=30").json()
        assert sel["emisiones"] == 1
        assert sel["modos"] == {"kp_viento_solar": 1}
        assert sel["serie"][0]["nombre_modelo_usado"] == "Kp + viento solar (experimental)"


def test_emision_automatica_usa_el_modelo_por_defecto(artefactos, monkeypatch):
    from src.pronostico_geomagnetico import web

    def inesperado(*args, **kwargs):
        pytest.fail("El ciclo automático no debe usar el modelo de clase.")

    monkeypatch.setattr(web, "emitir_kp", inesperado)
    with TestClient(app_completa(artefactos)) as cliente:
        assert cliente.get("/api/modelos").json()["modelos"][1]["estado"] == "cargado"
        r = asyncio.run(cliente.app.state.emision_automatica())
        assert r["estado"] == "emitido" and r["modelo_id"] == MODELO_DEFECTO
        assert r["modo_modelo"] == "kp_viento_solar"


def test_assets_sin_selector_ni_parametro_de_modelo(tmp_path):
    """La interfaz no ofrece elegir modelo: todo va al defecto del servidor."""
    with TestClient(crear_app(ruta_modelo=tmp_path / "no-existe")) as cliente:
        js = cliente.get("/assets/monitor.js").text
        pagina = cliente.get("/").text
        assert "/api/pronostico" in js
        assert "modelo-elegido" not in js and "modelo-elegido" not in pagina
        assert "nota-modelo" not in js and "nota-modelo" not in pagina
        assert "modelo=" not in js
        assert "/api/modelos" not in js


def test_estado_degradado_sin_respaldo(artefactos):
    """Con el componente con viento cargado pero sin respaldo: degradado, no cargado."""
    artefactos["respaldo"].unlink()
    artefactos["respaldo"].with_suffix(".json").unlink()
    with TestClient(app_completa(artefactos)) as cliente:
        estados = {m["id"]: m["estado"] for m in cliente.get("/api/modelos").json()["modelos"]}
        assert estados["kp_viento_solar"] == "degradado"
        assert estados[MODELO_CLASE] == "cargado"


def test_estado_degradado_sin_viento_se_abstiene(artefactos):
    """Solo con el respaldo: degradado y la emisión mixta se abstiene declarándolo."""
    artefactos["tormentas"].unlink()
    artefactos["tormentas"].with_suffix(".json").unlink()
    with TestClient(app_completa(artefactos)) as cliente:
        estados = {m["id"]: m["estado"] for m in cliente.get("/api/modelos").json()["modelos"]}
        assert estados["kp_viento_solar"] == "degradado"
        r = cliente.post("/api/pronostico?modelo=kp_viento_solar").json()
        assert r["estado"] == "sin_pronostico"
        assert r["motivo"] == "modelo_no_disponible"


def test_api_modelos_expone_sha256_y_cortes(artefactos):
    with TestClient(app_completa(artefactos)) as cliente:
        modelos = {m["id"]: m for m in cliente.get("/api/modelos").json()["modelos"]}
        assert modelos[MODELO_CLASE]["sha256"] == sha256(
            artefactos["operativo"].read_bytes()).hexdigest()
        mixto = modelos["kp_viento_solar"]
        assert mixto["sha256_viento"] == sha256(artefactos["tormentas"].read_bytes()).hexdigest()
        assert mixto["sha256_respaldo"] == sha256(artefactos["respaldo"].read_bytes()).hexdigest()
        assert mixto["corte_tormenta"] == 4.3 and mixto["corte_respaldo"] == 3.9


def test_limite_post_devuelve_429(artefactos, monkeypatch):
    from src.pronostico_geomagnetico import web
    monkeypatch.setenv("KP_LIMITE_POST", "2")
    monkeypatch.setenv("KP_VENTANA_POST_S", "600")
    web._peticiones_post.clear()
    with TestClient(app_completa(artefactos)) as cliente:
        assert cliente.post("/api/pronostico").status_code == 200
        assert cliente.post("/api/pronostico").status_code == 200
        respuesta = cliente.post("/api/pronostico")
        assert respuesta.status_code == 429
        assert "Retry-After" in respuesta.headers
    web._peticiones_post.clear()


def test_metadatos_invalidos_no_deserializan(tmp_path, monkeypatch):
    contenidos_cargados = []
    original = joblib.load

    def espia(buffer, *args, **kwargs):
        contenidos_cargados.append(buffer.getvalue() if hasattr(buffer, "getvalue") else buffer)
        return original(buffer, *args, **kwargs)

    monkeypatch.setattr(joblib, "load", espia)
    operativo = artefacto(tmp_path / "modelo_operativo.joblib", COLUMNAS_KP, None)
    tormentas = tmp_path / "modelo_tormentas.joblib"
    artefacto(tormentas, COLUMNAS_TORMENTAS, None)
    tormentas.with_suffix(".json").write_text(
        json.dumps({"sha256_modelo": "0" * 64, "corte_tormenta": 4.3}))
    app = crear_app(ruta_modelo=tmp_path / "sin-historico", ruta_operativo=operativo,
                    ruta_tormentas=tormentas, carpeta_auditoria=tmp_path / "auditoria",
                    descargar=fuentes_completas, reloj=RELOJ)
    with TestClient(app):
        pass
    assert tormentas.read_bytes() not in contenidos_cargados


def test_retencion_poda_registros_antiguos(tmp_path, monkeypatch):
    import os
    import time

    from src.pronostico_geomagnetico.registros import guardar_auditoria
    monkeypatch.setenv("KP_RETENCION_DIAS", "30")
    carpeta = tmp_path / "auditoria"
    viejo = carpeta / "directo" / "viejo.json"
    viejo.parent.mkdir(parents=True)
    viejo.write_text("{}")
    hace_60d = time.time() - 60 * 86400
    os.utime(viejo, (hace_60d, hace_60d))
    guardar_auditoria(carpeta / "directo", {"nuevo": True})
    assert not viejo.exists()
    assert len(list((carpeta / "directo").glob("*.json"))) == 1


def test_retencion_observacion_tambien_poda_directo(tmp_path, monkeypatch):
    import os
    import time

    from src.pronostico_geomagnetico.registros import carpeta_bloque, guardar_auditoria
    monkeypatch.setenv("KP_RETENCION_DIAS", "30")
    carpeta = tmp_path / "auditoria"
    viejo = carpeta / "directo" / "viejo.json"
    viejo.parent.mkdir(parents=True)
    viejo.write_text("{}")
    hace_60d = time.time() - 60 * 86400
    os.utime(viejo, (hace_60d, hace_60d))
    bloque = pd.Timestamp("2025-01-02 21:00", tz="UTC")
    guardar_auditoria(carpeta_bloque(carpeta, bloque), {"observacion": True})
    assert not viejo.exists()


def test_seguimiento_separa_cobertura_de_emision_y_de_observacion(artefactos):
    # Reloj 2 h antes de B: se pide una ventana de 1 día. Sin emisiones previas,
    # la cobertura de emisión es 0 sobre los bloques programados, no 100 %.
    with TestClient(app_completa(artefactos)) as cliente:
        r = cliente.get("/api/seguimiento?dias=1").json()
        ce = r["cobertura_emision"]
        assert ce["programados"] >= 7 and ce["emitidos"] == 0 and ce["cobertura"] == 0
        assert r["comparacion"]["cobertura"] is None


def test_emision_automatica_marca_origen_y_manual_no(artefactos):
    with TestClient(app_completa(artefactos)) as cliente:
        auto = asyncio.run(cliente.app.state.emision_automatica())
        manual = cliente.post("/api/pronostico").json()
        assert auto["origen"] == "automatica" and manual["origen"] == "manual"
        salud = cliente.get("/health").json()
        assert set(salud["ciclo_automatico"]) == {"activo", "ultimo_intento", "ultimo_estado", "ultima_emision"}
        frescura = cliente.get("/api/seguimiento?dias=1").json()["frescura"]
        assert frescura["ultima_emision_automatica"] is not None


def test_emision_automatica_idempotente_por_bloque_y_version(artefactos):
    from pathlib import Path

    with TestClient(app_completa(artefactos)) as cliente:
        primera = asyncio.run(cliente.app.state.emision_automatica())
        segunda = asyncio.run(cliente.app.state.emision_automatica())
        assert primera["estado"] == "emitido"
        assert segunda["estado"] == "ya_emitido" and segunda["motivo"] == "emision_automatica_existente"
        # Una emisión manual del mismo bloque sigue guardándose (evidencia de la pestaña).
        manual = cliente.post("/api/pronostico").json()
        assert manual["estado"] == "emitido" and manual["origen"] == "manual"
        r = cliente.get("/api/seguimiento?dias=1").json()
        assert r["emisiones"] == 2 and len(r["serie"]) == 1


def informe_servido(ruta, tormentas, respaldo):
    ruta.write_text(json.dumps({
        "artefactos": {"modelo_tormentas": {"sha256": sha256(tormentas.read_bytes()).hexdigest(), "corte": 4.3},
                       "modelo_kp_ampliado": {"sha256": sha256(respaldo.read_bytes()).hexdigest(), "corte": 3.9}},
        "periodos": {"Ene-oct 2026 (posterior a ajuste y validación)": {
            "mixto": {"bloques": 10, "tormentas": 2, "mae": 0.5, "f1": 0.5, "aciertos": 1, "falsas_alarmas": 1, "omitidas": 1},
            "persistencia": {"bloques": 10, "tormentas": 2, "mae": 0.6, "f1": 0.4, "aciertos": 1, "falsas_alarmas": 2, "omitidas": 1}}},
    }), encoding="utf-8")
    return ruta


def test_evaluacion_servido_valida_hashes_de_los_modelos_cargados(artefactos, tmp_path):
    informe = informe_servido(tmp_path / "informe.json", artefactos["tormentas"], artefactos["respaldo"])
    app = crear_app(ruta_modelo=tmp_path / "sin-historico", carpeta_auditoria=tmp_path / "auditoria",
                    ruta_operativo=artefactos["operativo"], ruta_tormentas=artefactos["tormentas"],
                    descargar=fuentes_completas, reloj=RELOJ, ruta_informe_servido=informe)
    with TestClient(app) as cliente:
        r = cliente.get("/api/evaluacion-servido").json()
        assert r["estado"] == "disponible" and r["corresponde_modelo_cargado"] is True
        assert r["periodos"]
    # Un informe de otros artefactos se sirve, pero marcado como no correspondiente.
    otro = json.loads(informe.read_text(encoding="utf-8"))
    otro["artefactos"]["modelo_tormentas"]["sha256"] = "0" * 64
    informe.write_text(json.dumps(otro), encoding="utf-8")
    with TestClient(app) as cliente:
        assert cliente.get("/api/evaluacion-servido").json()["corresponde_modelo_cargado"] is False
    # Mismos hashes pero otro corte de decisión: tampoco corresponde.
    otro = json.loads(informe.read_text(encoding="utf-8"))
    otro["artefactos"]["modelo_tormentas"]["sha256"] = sha256(artefactos["tormentas"].read_bytes()).hexdigest()
    otro["artefactos"]["modelo_tormentas"]["corte"] = 4.8
    informe.write_text(json.dumps(otro), encoding="utf-8")
    with TestClient(app) as cliente:
        assert cliente.get("/api/evaluacion-servido").json()["corresponde_modelo_cargado"] is False


def test_evaluacion_servido_informe_ausente_o_roto(artefactos, tmp_path):
    for contenido in (None, "no es json", "[1]", '{"artefactos": {}}'):
        ruta = tmp_path / "informe.json"
        ruta.unlink(missing_ok=True)
        if contenido is not None:
            ruta.write_text(contenido, encoding="utf-8")
        app = crear_app(ruta_modelo=tmp_path / "sin-historico", carpeta_auditoria=tmp_path / "auditoria",
                        ruta_operativo=artefactos["operativo"], ruta_tormentas=artefactos["tormentas"],
                        descargar=fuentes_completas, reloj=RELOJ, ruta_informe_servido=ruta)
        with TestClient(app) as cliente:
            assert cliente.get("/api/evaluacion-servido").json() == {"estado": "informe_no_disponible", "periodos": {}}


def test_informe_servido_del_repositorio_tiene_la_forma_esperada():
    from pathlib import Path
    ruta = Path(__file__).parents[2] / "src" / "pronostico_geomagnetico" / "informes" / "evaluacion_servido.json"
    informe = json.loads(ruta.read_text(encoding="utf-8"))
    manifiesto = json.loads((Path(__file__).parents[2] / "manifiesto.json").read_text(encoding="utf-8"))
    hashes = {n: a["sha256"] for n, a in informe["artefactos"].items()}
    assert set(hashes) == {"modelo_tormentas", "modelo_kp_ampliado"}
    assert set(hashes.values()) <= set(str(v) for v in json.dumps(manifiesto).replace('"', " ").split())
    p = next(v for k, v in informe["periodos"].items() if k.startswith("Ene-oct 2026"))
    assert (p["mixto"]["mae"], p["persistencia"]["mae"]) == (0.728, 0.854)
    assert (p["mixto"]["f1"], p["persistencia"]["f1"]) == (0.427, 0.346)
