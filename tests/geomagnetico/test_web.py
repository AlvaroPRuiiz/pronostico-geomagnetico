import json
from hashlib import sha256

import joblib
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingRegressor

from src.pronostico_geomagnetico.features import COLUMNAS_VIENTO, ENTRADAS_MODELO, construir_dataset
from src.pronostico_geomagnetico.loader import COLUMN_NAMES
from src.pronostico_geomagnetico.web import crear_app


DIA = "2025-01-02"
INICIO = pd.Timestamp(DIA, tz="UTC")
AHORA = INICIO + pd.Timedelta(days=1)


def datos_omni():
    return pd.DataFrame({
        "year": [2025] * 9,
        "day_of_year": [2] * 9,
        "hour": range(9),
        "bz_gsm_nt": [-1., -2., -3., -12., -12., -12., 0., 0., 0.],
        "proton_density_cm3": [4.] * 9,
        "solar_wind_speed_kms": [400.] * 9,
        "kp_x10": [10] * 3 + [43] * 3 + [99] * 3,
    })


def test_ventana_omni_no_usa_viento_del_bloque_objetivo():
    datos = datos_omni()
    objetivo = INICIO + pd.Timedelta(hours=3)
    original = construir_dataset(datos).loc[objetivo]
    datos.loc[datos.hour >= 3, COLUMNAS_VIENTO] = 9000.0
    resultado = construir_dataset(datos).loc[objetivo]

    assert resultado.equals(original)
    assert resultado["kp_objetivo"] == 4.3
    assert resultado[ENTRADAS_MODELO].tolist() == [-2, 4, 400]


def test_hora_duplicada_no_sustituye_hora_ausente():
    datos = datos_omni()
    datos.loc[2, "hour"] = 1
    entradas = construir_dataset(datos, incluir_objetivo=False)
    assert INICIO + pd.Timedelta(hours=3) not in entradas.index


@pytest.fixture
def historico(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    datos = datos_omni().reindex(columns=COLUMN_NAMES, fill_value=0)
    datos.to_csv(raw / "omni2_2025.dat", index=False, header=False, sep=" ")
    modelo = HistGradientBoostingRegressor(
        early_stopping=False, min_samples_leaf=1, random_state=42
    )
    X = pd.DataFrame([[-12., 4., 400.], [-2., 4., 400.], [2., 4., 400.]], columns=ENTRADAS_MODELO)
    modelo.fit(X, [6., 3., 1.])
    ruta = tmp_path / "modelo.joblib"
    joblib.dump(modelo, ruta)
    auditoria = tmp_path / "predicciones"
    return ruta, raw, auditoria, modelo, X


def test_web_historico_modelo_real_y_auditoria(historico):
    ruta, raw, auditoria, modelo, X = historico
    app = crear_app(ruta, raw, auditoria, reloj=lambda: AHORA)
    with TestClient(app) as cliente:
        pagina = cliente.get("/").text
        for seccion in ('id="directo"', 'id="observado"', 'id="evaluacion"'):
            assert seccion in pagina
        assert 'id="historico' not in pagina and "Reproducción del Proyecto II" not in pagina
        assert "/api/historico" not in cliente.get("/assets/monitor.js").text
        salud = cliente.get("/health").json()
        assert salud["estado"] == "degradado"
        assert salud["checks"]["modelo_historico"] == "ok"
        assert salud["checks"]["modelo_mixto"] == "no_disponible"
        respuesta = cliente.post(f"/api/historico?dia={DIA}")
        assert respuesta.status_code == 200

    resultado = respuesta.json()
    assert resultado["estado"] == "reproducido"
    assert resultado["modelo"]["version"] == sha256(ruta.read_bytes()).hexdigest()
    primera, segunda, tercera = resultado["serie"][:3]
    assert primera["kp_previsto"] is None
    assert primera["kp_observado"] == 1
    assert segunda["kp_previsto"] == pytest.approx(modelo.predict(X.iloc[[1]])[0])
    assert segunda["kp_observado"] == 4.3
    assert segunda["emision"] is None
    assert segunda["recepcion_original"] is None
    assert segunda["ventana_fin"] == segunda["objetivo_inicio"]
    assert tercera["kp_previsto"] is not None and tercera["kp_observado"] is None
    assert resultado["ia"]["proveedor"] == "mock"
    assert resultado["ia"]["simulada"] is True
    assert resultado["ia"]["texto"].startswith("[mock]")
    archivo = auditoria / (resultado["auditoria_id"] + ".json")
    guardado = json.loads(archivo.read_text(encoding="utf-8"))
    assert guardado["serie"][1]["entradas"] == dict(zip(ENTRADAS_MODELO, [-2, 4, 400]))
    assert guardado["serie"][1]["kp_previsto"] == segunda["kp_previsto"]


def test_modelo_invalido_salud_degradada(tmp_path):
    ruta = tmp_path / "modelo.joblib"
    ruta.write_bytes(b"corrupto")
    with TestClient(crear_app(ruta_modelo=ruta, ruta_operativo=tmp_path / "no-existe")) as cliente:
        assert cliente.get("/health").json()["estado"] == "degradado"
        assert cliente.post(f"/api/historico?dia={DIA}").json()["motivo"] == "modelo_no_disponible"


def test_observacion_endpoint_no_consulta_bloque_abierto(tmp_path):
    def inesperado(url):
        pytest.fail(f"Consulta externa inesperada: {url}")

    app = crear_app(ruta_modelo=tmp_path / "no-existe", descargar=inesperado, reloj=lambda: INICIO)
    with TestClient(app) as cliente:
        assert cliente.get(f"/api/observacion?bloque={DIA}T00:00Z").json()["estado"] == "bloque_abierto"
        assert cliente.get(f"/api/observacion?bloque={DIA}T01:00Z").status_code == 422


def test_directo_api_fuente_caida_sin_modelo(tmp_path):
    def sin_red(url):
        raise TimeoutError("NOAA")

    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe",
                    descargar=sin_red, reloj=lambda: AHORA)
    with TestClient(app) as cliente:
        resultado = cliente.post("/api/pronostico?modelo=gradient_boosting").json()
        assert resultado["motivo"] == "fuente_no_disponible"
        assert resultado["kp_previsto"] is None
        assert resultado["modelo"]["estado"] == "no_disponible"


def test_kp_observado_endpoint(tmp_path):
    def descargar(url):
        return {"datetime": ["2026-11-22T00:00:00Z"], "Kp": [2.333], "status": ["def"]}

    app = crear_app(ruta_modelo=tmp_path / "no-existe", descargar=descargar,
                    reloj=lambda: pd.Timestamp("2026-11-23T10:30Z"))
    with TestClient(app) as cliente:
        r = cliente.get("/api/kp-observado?desde=2026-11-22&dias=1").json()
        assert r["estado"] == "disponible" and r["con_valor"] == 1 and r["bloques"] == 8
        assert cliente.get("/api/kp-observado?desde=2026-11-22&dias=99").status_code == 422
        assert cliente.get("/api/kp-observado?desde=1900-01-01").status_code == 422
        assert cliente.get("/api/kp-observado").status_code == 422


def test_emision_automatica_tras_cada_cierre_de_bloque(tmp_path, monkeypatch):
    import asyncio
    import time

    from src.pronostico_geomagnetico import web

    reloj = {"ahora": pd.Timestamp("2026-11-30T11:59:00Z")}
    esperas, estados = [], ["sin_pronostico", "emitido", "emitido"]
    dormir_real = asyncio.sleep

    async def dormir(segundos):
        esperas.append(segundos)
        reloj["ahora"] += pd.Timedelta(seconds=segundos)
        await dormir_real(0.01)

    def falso_emitir(modelo, descargar, ahora):
        estado = estados.pop(0) if estados else "emitido"
        return {"estado": estado, "objetivo_inicio": "2026-11-30T15:00:00Z"}

    monkeypatch.setattr(web.asyncio, "sleep", dormir)
    monkeypatch.setattr(web, "emitir_kp", falso_emitir)
    monkeypatch.setattr(web, "MODELO_DEFECTO", "gradient_boosting")
    monkeypatch.setattr(web, "guardar_auditoria", lambda carpeta, datos: "id")
    monkeypatch.setenv("KP_EMISION_AUTO", "1")
    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe",
                    carpeta_auditoria=tmp_path / "auditoria", reloj=lambda: reloj["ahora"])
    with TestClient(app):
        for _ in range(100):
            if len(esperas) >= 3:
                break
            time.sleep(0.05)
    assert esperas[0] == 150  # 11:59:00 -> 12:01:30, 90 s después del cierre de las 12:00
    assert esperas[1] == 120  # primer intento sin datos de GFZ: reintento a los 2 min
    assert esperas[2] == 10680  # emite a las 12:03:30 y espera al cierre de las 15:00 más 90 s


def test_seguimiento_cuenta_solo_la_primera_emision_de_cada_bloque(tmp_path):
    from src.pronostico_geomagnetico.registros import guardar_auditoria, seguimiento

    def emision(hora, kp):
        return {"modelo": {"version": "v"}, "objetivo_inicio": "2026-11-30T15:00:00+00:00",
                "objetivo_fin": "2026-11-30T18:00:00+00:00", "emision": f"2026-11-30T{hora}+00:00",
                "kp_previsto": kp, "kp_persistencia": 2.0}

    guardar_auditoria(tmp_path / "directo", emision("14:00:00", 3.0))  # servidor
    guardar_auditoria(tmp_path / "directo", emision("14:05:00", 5.0))  # pestaña abierta
    r = seguimiento(tmp_path, "v", pd.Timestamp("2026-11-30T00:00Z"), pd.Timestamp("2026-11-30T14:10Z"))
    assert r["emisiones"] == 2 and len(r["serie"]) == 1
    assert r["serie"][0]["kp_previsto"] == 3.0


def test_peticion_deja_request_id_en_cabecera_y_log(tmp_path, caplog):
    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe")
    with caplog.at_level("INFO", logger="uvicorn.error"):
        with TestClient(app) as cliente:
            respuesta = cliente.get("/health?clave=dato-secreto")
    identificador = respuesta.headers["X-Request-ID"]
    lineas = [r.getMessage() for r in caplog.records if "peticion request_id=" in r.getMessage()]
    assert any(identificador in linea and "ruta=/health" in linea and "estado=200" in linea
               for linea in lineas)
    assert "dato-secreto" not in caplog.text


def test_error_inesperado_devuelve_500_limpio_con_request_id(tmp_path, caplog):
    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe")

    @app.get("/fallo-de-prueba")
    def fallo():
        raise RuntimeError("detalle-interno")

    with caplog.at_level("INFO", logger="uvicorn.error"):
        with TestClient(app, raise_server_exceptions=False) as cliente:
            respuesta = cliente.get("/fallo-de-prueba")
    cuerpo = respuesta.json()["error"]
    assert respuesta.status_code == 500
    assert cuerpo["code"] == "internal_error" and cuerpo["request_id"] == respuesta.headers["X-Request-ID"]
    assert "detalle-interno" not in respuesta.text and "Traceback" not in respuesta.text
    assert cuerpo["request_id"] in caplog.text and "detalle-interno" in caplog.text


def test_salud_incluye_checks_por_modelo(tmp_path):
    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe")
    with TestClient(app) as cliente:
        salud = cliente.get("/health").json()
    assert salud["estado"] == "degradado"
    assert salud["checks"] == {"modelo_historico": "no disponible", "modelo_operativo": "no disponible",
                               "modelo_mixto": "no_disponible"}


def test_seguimiento_cobertura_solo_con_bloques_cerrados_y_tolera_json_corrupto(tmp_path):
    from src.pronostico_geomagnetico.registros import seguimiento
    (tmp_path / "directo").mkdir()
    (tmp_path / "directo" / "roto.json").write_text("{no es json", encoding="utf-8")
    r = seguimiento(tmp_path, "v", pd.Timestamp("2026-11-30T00:00Z"), pd.Timestamp("2026-11-30T14:10Z"))
    assert r["emisiones"] == 0 and r["comparacion"]["esperados"] == 0


def test_seguimiento_ignora_observacion_corrupta_y_cuenta_solo_bloques_cerrados(tmp_path):
    import json

    from src.pronostico_geomagnetico.registros import guardar_auditoria, seguimiento

    def emision(inicio, fin, kp):
        return {"modelo": {"version": "v"}, "objetivo_inicio": f"2026-11-30T{inicio}:00+00:00",
                "objetivo_fin": f"2026-11-30T{fin}:00+00:00", "emision": f"2026-11-30T{inicio}:00+00:00",
                "kp_previsto": kp, "kp_persistencia": 2.0, "estado": "emitido"}

    guardar_auditoria(tmp_path / "directo", emision("06:00", "09:00", 3.0))   # cerrado
    guardar_auditoria(tmp_path / "directo", emision("12:00", "15:00", 3.0))   # abierto
    carpeta = tmp_path / "observaciones" / "2026113006"
    carpeta.mkdir(parents=True)
    (carpeta / "roto.json").write_text("{no es json", encoding="utf-8")
    (carpeta / "bueno.json").write_text(json.dumps(
        {"calidad": "def", "recepcion": "2026-11-30T09:30:00+00:00", "kp_observado": 2.0}), encoding="utf-8")
    r = seguimiento(tmp_path, "v", pd.Timestamp("2026-11-30T00:00Z"), pd.Timestamp("2026-11-30T13:00Z"))
    assert r["cerrados"] == 1 and r["comparacion"]["esperados"] == 1 and r["comparacion"]["bloques"] == 1
    assert r["comparacion"]["cobertura"] == 1.0


def test_resumen_y_observacion_toleran_auditoria_corrupta(tmp_path):
    directo = tmp_path / "directo"
    directo.mkdir()
    identificador = "0" * 32
    (directo / f"{identificador}.json").write_text("{no es json", encoding="utf-8")
    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe",
                    carpeta_auditoria=tmp_path)
    with TestClient(app) as cliente:
        assert cliente.get(f"/api/pronosticos/{identificador}/resumen").status_code == 404
        assert cliente.post(f"/api/pronosticos/{identificador}/observacion").status_code == 404


def test_limite_post_usa_x_forwarded_for(tmp_path, monkeypatch):
    monkeypatch.setenv("KP_LIMITE_POST", "2")
    monkeypatch.setenv("KP_VENTANA_POST_S", "600")
    from src.pronostico_geomagnetico import web as web_mod
    web_mod._peticiones_post.clear()
    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe",
                    carpeta_auditoria=tmp_path)
    cabecera = {"x-forwarded-for": "203.0.113.7, 10.0.0.1"}
    with TestClient(app) as cliente:
        for _ in range(2):
            cliente.post("/api/pronostico", headers=cabecera)
        assert cliente.post("/api/pronostico", headers=cabecera).status_code == 429
        # Una IP distinta (la del proxy interno, sin cabecera) no comparte el cubo.
        assert cliente.post("/api/pronostico").status_code != 429


def test_seguimiento_ignora_registro_sin_emision(tmp_path):
    import json

    from src.pronostico_geomagnetico.registros import seguimiento
    (tmp_path / "directo").mkdir()
    (tmp_path / "directo" / "incompleto.json").write_text(json.dumps({
        "modelo": {"version": "v"}, "objetivo_inicio": "2026-11-30T06:00:00+00:00"}), encoding="utf-8")
    r = seguimiento(tmp_path, "v", pd.Timestamp("2026-11-30T00:00Z"), pd.Timestamp("2026-11-30T14:10Z"))
    assert r["emisiones"] == 0


def test_abstencion_se_guarda_aparte_con_motivo_y_no_cambia_el_seguimiento(tmp_path):
    from src.pronostico_geomagnetico.registros import guardar_abstencion, seguimiento

    ahora = pd.Timestamp("2026-11-30T14:10Z")
    base = {"estado": "sin_pronostico", "motivo": "kp_incompleto", "modelo_id": "m",
            "objetivo_inicio": pd.Timestamp("2026-11-30T15:00Z"), "objetivo_fin": "2026-11-30T18:00:00+00:00"}
    assert guardar_abstencion(tmp_path, base | {"origen": "automatica"}, ahora)
    assert guardar_abstencion(tmp_path, base | {"origen": "automatica"}, ahora)  # cada intento automático
    assert guardar_abstencion(tmp_path, base | {"origen": "manual"}, ahora)
    assert guardar_abstencion(tmp_path, base | {"origen": "manual"}, ahora) is None  # repetida: no se duplica
    (tmp_path / "abstenciones" / "ajeno.json").write_text("[1, 2]", encoding="utf-8")  # JSON válido pero no objeto
    assert guardar_abstencion(tmp_path, base | {"origen": "manual", "motivo": "otro"}, ahora)  # no rompe la emisión
    r = seguimiento(tmp_path, "v", pd.Timestamp("2026-11-30T00:00Z"), ahora)
    ab = r["abstenciones"]
    assert ab["total"] == 4 and ab["por_motivo"] == {"kp_incompleto": 3, "otro": 1}
    assert ab["recientes"][0]["objetivo_inicio"] == "2026-11-30 15:00:00+00:00"
    assert r["emisiones"] == 0 and r["serie"] == [] and r["cobertura_emision"]["emitidos"] == 0
    assert not (tmp_path / "directo").exists()


def test_abstencion_tolera_registro_ilegible_y_fallo_de_escritura(tmp_path):
    from src.pronostico_geomagnetico.registros import guardar_abstencion, resumen_abstenciones

    ahora = pd.Timestamp("2026-11-30T14:10Z")
    (tmp_path / "abstenciones").mkdir()
    (tmp_path / "abstenciones" / "roto.json").write_text("no es json", encoding="utf-8")
    assert resumen_abstenciones(tmp_path, pd.Timestamp("2026-11-30T00:00Z"))["total"] == 0
    archivo = tmp_path / "ocupado"
    archivo.write_text("x", encoding="utf-8")  # una carpeta que es un archivo: la escritura falla
    assert guardar_abstencion(archivo, {"estado": "sin_pronostico", "motivo": "x", "origen": "automatica"}, ahora) is None


def test_emitir_sin_pronostico_registra_la_abstencion(tmp_path, monkeypatch):
    from src.pronostico_geomagnetico import web
    from src.pronostico_geomagnetico.registros import resumen_abstenciones

    monkeypatch.setattr(web, "emitir_kp", lambda modelo, descargar, ahora: {
        "estado": "sin_pronostico", "motivo": "kp_incompleto", "objetivo_inicio": "2026-11-30T15:00:00+00:00"})
    monkeypatch.setattr(web, "MODELO_DEFECTO", "gradient_boosting")
    app = crear_app(ruta_modelo=tmp_path / "no-existe", ruta_operativo=tmp_path / "no-existe",
                    carpeta_auditoria=tmp_path / "auditoria",
                    reloj=lambda: pd.Timestamp("2026-11-30T14:10Z"))
    with TestClient(app) as cliente:
        respuesta = cliente.post("/api/pronostico?modelo=gradient_boosting")
        assert respuesta.status_code == 200 and respuesta.json()["estado"] == "sin_pronostico"
    ab = resumen_abstenciones(tmp_path / "auditoria", pd.Timestamp("2026-11-30T00:00Z"))
    assert ab["total"] == 1 and ab["recientes"][0]["motivo"] == "kp_incompleto"
