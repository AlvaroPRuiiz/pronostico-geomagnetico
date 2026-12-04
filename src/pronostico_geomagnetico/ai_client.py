import logging
import os
import time
from dataclasses import dataclass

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


def _llamar_hf(client, modelo: str, prompt: str) -> str:
    """Llama a Hugging Face con reintentos y espera creciente entre ellos."""
    ultimo_error = None
    for intento in range(1, INTENTOS + 1):
        try:
            result = client.chat_completion(
                model=modelo,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=512,
            )
            texto = result.choices[0].message.content
            if not texto:
                raise AIClientError("Hugging Face devolvió un resumen vacío.")
            return texto
        except AIClientError:
            raise
        except Exception as error:
            ultimo_error = error
            logger.warning("Fallo de Hugging Face (intento %d de %d): %s", intento, INTENTOS, error)
            if intento < INTENTOS:
                time.sleep(ESPERA_S * intento)
    raise AIClientError(f"Hugging Face no respondió tras {INTENTOS} intentos.") from ultimo_error


def complete(provider: str, prompt: str, client=None) -> AIResponse:
    if provider == "mock":
        return AIResponse(provider="mock", text=f"[mock] Recibido: {prompt}")

    if provider == "hf":
        load_dotenv()
        if client is None:
            token = os.getenv("HF_TOKEN")
            if not token:
                raise AIClientError("Falta HF_TOKEN en el archivo .env o en el entorno.")
            client = InferenceClient(api_key=token, provider="auto", timeout=TIMEOUT_S)
        modelo = os.getenv("HF_MODEL", MODELO_POR_DEFECTO)
        return AIResponse(provider="hf", text=_llamar_hf(client, modelo, prompt))

    if provider == "groq":
        load_dotenv()
        if client is None:
            token = os.getenv("GROQ_API_KEY")
            if not token:
                raise AIClientError("Falta GROQ_API_KEY en el archivo .env o en el entorno.")
            client = InferenceClient(base_url=GROQ_URL, api_key=token, timeout=TIMEOUT_S)
        modelo = os.getenv("GROQ_MODEL", MODELO_GROQ_POR_DEFECTO)
        return AIResponse(provider="groq", text=_llamar_hf(client, modelo, prompt))

    raise ValueError(f"Proveedor no soportado: {provider}")
