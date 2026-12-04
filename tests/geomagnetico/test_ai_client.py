import pytest

from src.pronostico_geomagnetico.exceptions import AIClientError
from src.pronostico_geomagnetico.ai_client import complete


def test_complete_mock_devuelve_el_prompt():
    prompt = "Resume el pronóstico de Kp para el bloque 00:00–03:00 UTC."

    respuesta = complete("mock", prompt)

    assert respuesta.provider == "mock"
    assert respuesta.text == f"[mock] Recibido: {prompt}"

class _Mensaje:
    def __init__(self, content):
        self.message = type("M", (), {"content": content})()


class _ClienteFalso:
    """Sustituye a InferenceClient: falla `fallos` veces y luego responde."""

    def __init__(self, fallos=0, texto="Kp tranquilo."):
        self.fallos = fallos
        self.texto = texto
        self.llamadas = []

    def chat_completion(self, **kwargs):
        self.llamadas.append(kwargs)
        if len(self.llamadas) <= self.fallos:
            raise TimeoutError("sin respuesta")
        return type("R", (), {"choices": [_Mensaje(self.texto)]})()


def test_hf_responde_con_cliente_simulado(monkeypatch):
    monkeypatch.setenv("HF_MODEL", "modelo/de-prueba")
    cliente = _ClienteFalso()

    respuesta = complete("hf", "hola", client=cliente)

    assert respuesta.provider == "hf"
    assert respuesta.text == "Kp tranquilo."
    assert cliente.llamadas[0]["model"] == "modelo/de-prueba"


def test_hf_reintenta_y_termina_bien(monkeypatch):
    monkeypatch.setattr("src.pronostico_geomagnetico.ai_client.time.sleep", lambda s: None)
    cliente = _ClienteFalso(fallos=1)

    assert complete("hf", "hola", client=cliente).text == "Kp tranquilo."
    assert len(cliente.llamadas) == 2


def test_hf_lanza_error_propio_tras_los_reintentos(monkeypatch):
    monkeypatch.setattr("src.pronostico_geomagnetico.ai_client.time.sleep", lambda s: None)
    cliente = _ClienteFalso(fallos=10)

    with pytest.raises(AIClientError):
        complete("hf", "hola", client=cliente)
    assert len(cliente.llamadas) == 3


def test_hf_sin_token_lanza_error_propio(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr("src.pronostico_geomagnetico.ai_client.load_dotenv", lambda: None)

    with pytest.raises(AIClientError):
        complete("hf", "hola")


def test_groq_usa_el_modelo_del_entorno_con_cliente_simulado(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "modelo/de-prueba")
    cliente = _ClienteFalso()

    respuesta = complete("groq", "hola", client=cliente)

    assert respuesta.provider == "groq"
    assert cliente.llamadas[0]["model"] == "modelo/de-prueba"


def test_groq_sin_clave_lanza_error_propio(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("src.pronostico_geomagnetico.ai_client.load_dotenv", lambda: None)

    with pytest.raises(AIClientError):
        complete("groq", "hola")


@pytest.mark.groq_real
def test_groq_llamada_real():
    """Una llamada real. Se salta sin GROQ_API_KEY, así el CI sigue siendo offline."""
    import os

    from dotenv import load_dotenv

    load_dotenv()
    if not os.getenv("GROQ_API_KEY"):
        pytest.skip("Sin GROQ_API_KEY: no se hace la llamada real.")

    respuesta = complete("groq", "Resume en una frase: Kp 2.00 es una actividad geomagnética tranquila.")

    assert respuesta.provider == "groq"
    assert respuesta.text.strip()
