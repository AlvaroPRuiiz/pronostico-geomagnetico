import logging
import os
import time
from dataclasses import dataclass

import httpx
from dotenv import load_dotenv
from huggingface_hub import InferenceClient

from .exceptions import AIClientError

logger = logging.getLogger(__name__)

MODELO_POR_DEFECTO = "openai/gpt-oss-20b"
GROQ_URL = "https://api.groq.com/openai/v1"
MODELO_GROQ_POR_DEFECTO = "openai/gpt-oss-120b"
TIMEOUT_S = 30
INTENTOS = 3  # una llamada y hasta dos reintentos
ESPERA_S = 2


@dataclass
class AIResponse:
    provider: str
    text: str


def _transitorio(error: Exception) -> bool:
    """Solo se reintentan fallos de red, tiempo agotado, límite de peticiones y errores 5xx.
    Una clave inválida, un pago requerido o una petición mal formada no mejoran al repetir."""
    if isinstance(error, (TimeoutError, ConnectionError, httpx.TimeoutException, httpx.TransportError)):
        return True
    estado = getattr(error, "status_code", None)
    if estado is None:
        estado = getattr(getattr(error, "response", None), "status_code", None)
    if isinstance(estado, int):
        return estado in (408, 429) or estado >= 500
    return isinstance(error, OSError)


def _llamar_llm(client, modelo: str, prompt: str, proveedor: str, intentos: int = INTENTOS) -> str:
    """Llama a un proveedor de LLM con reintentos solo ante errores transitorios."""
    ultimo_error = None
    for intento in range(1, intentos + 1):
        try:
            result = client.chat_completion(
                model=modelo,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=512,
            )
            texto = (result.choices[0].message.content or "").strip()
            if not texto:
                raise AIClientError(f"{proveedor} devolvió un resumen vacío.")
            return texto
        except AIClientError:
            raise
        except Exception as error:
            ultimo_error = error
            if not _transitorio(error):
                logger.warning("Fallo de %s sin reintento: %s", proveedor, error)
                raise AIClientError(f"{proveedor} rechazó la petición: {error}") from error
            logger.warning("Fallo de %s (intento %d de %d): %s", proveedor, intento, intentos, error)
            if intento < intentos:
                time.sleep(ESPERA_S * intento)
    raise AIClientError(f"{proveedor} no respondió tras {intentos} intentos.") from ultimo_error


def _crear_cliente(base_url: str | None, token: str, timeout_s: float, **extra):
    try:
        return InferenceClient(base_url=base_url, api_key=token, timeout=timeout_s, **extra)
    except Exception as error:
        raise AIClientError(f"No se pudo crear el cliente de IA: {error}") from error


def complete(provider: str, prompt: str, client=None, *, intentos: int = INTENTOS,
             timeout_s: float = TIMEOUT_S) -> AIResponse:
    if provider == "mock":
        return AIResponse(provider="mock", text=f"[mock] Recibido: {prompt}")

    if provider == "hf":
        load_dotenv()
        if client is None:
            token = os.getenv("HF_TOKEN")
            if not token:
                raise AIClientError("Falta HF_TOKEN en el archivo .env o en el entorno.")
            client = _crear_cliente(None, token, timeout_s, provider="auto")
        modelo = os.getenv("HF_MODEL", MODELO_POR_DEFECTO)
        return AIResponse(provider="hf", text=_llamar_llm(client, modelo, prompt, "Hugging Face", intentos))

    if provider == "groq":
        load_dotenv()
        if client is None:
            token = os.getenv("GROQ_API_KEY")
            if not token:
                raise AIClientError("Falta GROQ_API_KEY en el archivo .env o en el entorno.")
            client = _crear_cliente(GROQ_URL, token, timeout_s)
        modelo = os.getenv("GROQ_MODEL", MODELO_GROQ_POR_DEFECTO)
        return AIResponse(provider="groq", text=_llamar_llm(client, modelo, prompt, "Groq", intentos))

    raise ValueError(f"Proveedor no soportado: {provider}")
