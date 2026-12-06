import pytest
from fastapi.testclient import TestClient

from src.pronostico_geomagnetico.ai_client import AIResponse
from src.pronostico_geomagnetico.exceptions import AIClientError
from src.pronostico_geomagnetico.resumen import Resumidor, plantilla_local, texto_fiel
from tests.geomagnetico.test_selector_web import app_completa, artefactos  # noqa: F401

R = {"objetivo_inicio": "2026-01-10T12:00:00+00:00", "objetivo_fin": "2026-01-10T15:00:00+00:00",
     "kp_previsto": 4.32, "kp_persistencia": 3.0, "modo_modelo": "kp_viento_solar",
     "nombre_modelo_usado": "Kp + viento solar (experimental)", "modelo": {"version": "v"}}


def test_resumen_usa_groq_si_el_texto_es_fiel():
    llamadas = []

    def falso(proveedor, prompt, **kw):
        llamadas.append((proveedor, kw))
        return AIResponse("groq", "Se prevé Kp 4,32 entre las 12:00 y las 15:00 UTC.")

    r = Resumidor(falso).resumen(R)
    assert r["origen"] == "groq" and r["generado_con_ia"] is True
    assert llamadas[0][1] == {"intentos": 1, "timeout_s": 8}


def test_resumen_descarta_cifras_inventadas():
    falso = lambda p, q, **kw: AIResponse("groq", "Kp 7,80 con tormenta severa a las 14:00.")  # noqa: E731
    r = Resumidor(falso).resumen(R)
    assert r["origen"] == "plantilla_local" and "4,32" in r["texto"]


def test_resumen_cae_a_plantilla_si_groq_falla():
    def falla(p, q, **kw):
        raise AIClientError("sin respuesta")

    r = Resumidor(falla).resumen(R)
    assert r["origen"] == "plantilla_local" and r["generado_con_ia"] is False


def test_resumen_una_llamada_por_pronostico():
    n = []
    falso = lambda p, q, **kw: (n.append(1), AIResponse("groq", "Kp 4,32."))[1]  # noqa: E731
    res = Resumidor(falso)
    res.resumen(R)
    res.resumen(dict(R))
    assert len(n) == 1


def test_texto_fiel_y_plantilla():
    assert texto_fiel(plantilla_local(R), R)
    assert not texto_fiel("Kp 8,1", R)


def test_endpoint_resumen_no_cambia_el_kp(artefactos):  # noqa: F811
    def falla(p, q, **kw):
        raise AIClientError("sin clave")

    from src.pronostico_geomagnetico.web import crear_app
    from tests.geomagnetico.test_selector_web import RELOJ, fuentes_completas
    app = crear_app(ruta_modelo=artefactos["carpeta"] / "sin-historico",
                    carpeta_auditoria=artefactos["carpeta"] / "auditoria",
                    ruta_operativo=artefactos["operativo"], ruta_tormentas=artefactos["tormentas"],
                    descargar=fuentes_completas, reloj=RELOJ, completar=falla)
    with TestClient(app) as cliente:
        emitido = cliente.post("/api/pronostico").json()
        assert emitido["estado"] == "emitido"
        r = cliente.get(f"/api/pronosticos/{emitido['auditoria_id']}/resumen").json()
        assert r["origen"] == "plantilla_local"
        assert f"{emitido['kp_previsto']:.2f}".replace(".", ",") in r["texto"]
        assert cliente.get("/api/pronosticos/" + "0" * 32 + "/resumen").status_code == 404
