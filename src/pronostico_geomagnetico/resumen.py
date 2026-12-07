"""Resumen en lenguaje natural de una emisión.

El Kp lo calcula siempre el modelo de scikit-learn. El LLM (Groq) solo redacta un texto
a partir de un contexto cerrado, sin acceso a nada más. Si Groq falla, no hay clave, tarda
más del presupuesto o su texto trae cifras o afirma una alerta confirmada, se devuelve la
plantilla local determinista y se indica el origen. Con Groq, el encabezado (Kp, bloque, riesgo)
es siempre la plantilla determinista y Groq solo añade una explicación sin cifras."""

import logging
import math
import re
import threading

from .ai_client import complete
from .exceptions import AIClientError

LOG = logging.getLogger(__name__)

INTENTOS_EN_VIVO = 1  # una sola llamada: el presupuesto total es TIMEOUT_EN_VIVO_S
TIMEOUT_EN_VIVO_S = 8


def _num(valor) -> str:
    """Dos decimales; cerca de un umbral (4 o 5) no se redondea hacia arriba para que el
    número mostrado no contradiga la clasificación, que usa el valor sin redondear."""
    texto = f"{valor:.2f}"
    for umbral in (4, 5):
        if valor < umbral <= float(texto):
            texto = f"{math.floor(valor * 100) / 100:.2f}"
    return texto.replace(".", ",")


def contexto(r: dict) -> dict:
    """Datos validados que el texto puede mencionar. Nada más llega al LLM."""
    kp = r["kp_previsto"]
    return {
        "kp_previsto": _num(kp),
        "kp_persistencia": _num(r["kp_persistencia"]) if r.get("kp_persistencia") is not None else None,
        "bloque_utc": f"{r['objetivo_inicio'][11:16]} a {r['objetivo_fin'][11:16]} UTC",
        "modelo": r.get("nombre_modelo_usado") or r.get("modelo_id") or "modelo no identificado",
        "sin_viento": r.get("modo_modelo") == "kp_ampliado",
        "zona_de_riesgo": kp >= 4,
        "nivel_tormenta_noaa": kp >= 5,
    }


def plantilla_local(r: dict) -> str:
    c = contexto(r)
    partes = [f"Kp previsto {c['kp_previsto']} para el bloque {c['bloque_utc']}."]
    if c["nivel_tormenta_noaa"]:
        partes.append("Alcanza el umbral de tormenta geomagnética de NOAA (Kp 5).")
    elif c["zona_de_riesgo"]:
        partes.append("Entra en zona de riesgo (Kp previsto de 4 o más), sin llegar al umbral de tormenta (Kp 5).")
    else:
        partes.append("Queda por debajo de la zona de riesgo (Kp 4).")
    if c["sin_viento"]:
        partes.append("El viento solar no llegó completo: se usó el modelo de respaldo con Kp pasado.")
    partes.append("Es una previsión estadística, no una alerta confirmada.")
    return " ".join(partes)


def construir_prompt(r: dict) -> str:
    c = contexto(r)
    datos = "\n".join(f"- {k}: {v}" for k, v in c.items() if v is not None)
    return (
        "Redacta en español, en 1 o 2 frases claras para un operador de comunicaciones o GNSS, "
        "una explicación cualitativa de este pronóstico geomagnético. Usa SOLO los datos de abajo. "
        "NO escribas ninguna cifra ni hora (ya van en un encabezado aparte). No inventes causas ni "
        "efectos concretos. No digas que es una alerta confirmada. Sin títulos ni listas.\n\n"
        "Datos validados:\n" + datos
    )


AFIRMACIONES_DE_TORMENTA = ("en curso", "está ocurriendo", "esta ocurriendo", "inminente",
                            "se ha producido", "ha comenzado", "tormenta severa")


def _numeros(texto: str) -> set[str]:
    return {n.replace(".", ",") for n in re.findall(r"\d+(?:[.,]\d+)?", texto)}


def texto_fiel(texto: str, r: dict) -> bool:
    """El texto de la IA es solo explicación cualitativa: no puede traer ninguna cifra, porque
    el Kp, el bloque y el nivel de riesgo los fija el encabezado determinista, ni afirmar
    una alerta o tormenta confirmada. Es una comprobación parcial, no una garantía factual."""
    minusculas = texto.lower()
    if _numeros(texto) or "confirmad" in minusculas:
        return False
    if any(frase in minusculas for frase in AFIRMACIONES_DE_TORMENTA):
        return False
    return bool(texto.strip())


class Resumidor:
    """Un resumen por pronóstico canónico de cada bloque, no por visitante."""

    def __init__(self, completar=complete):
        self.completar = completar
        self._cache: dict[tuple, dict] = {}
        self._cerrojo = threading.Lock()
        self._por_clave: dict[tuple, threading.Lock] = {}

    @staticmethod
    def _clave(r: dict) -> tuple:
        # Todo lo que cambia el texto: bloque, modelo y versión, modo, Kp y persistencia.
        return (r["objetivo_inicio"], r.get("modelo", {}).get("version"), r.get("modelo_id"),
                r.get("nombre_modelo_usado"), r.get("modo_modelo"), r["kp_previsto"],
                r.get("kp_persistencia"))

    def resumen(self, r: dict) -> dict:
        clave = self._clave(r)
        with self._cerrojo:
            if clave in self._cache:
                return self._cache[clave]
            cerrojo = self._por_clave.setdefault(clave, threading.Lock())
        # La llamada a Groq no retiene el cerrojo global: otro pronóstico no espera.
        with cerrojo:
            with self._cerrojo:
                if clave in self._cache:
                    return self._cache[clave]
            resultado = self._generar(r)
            with self._cerrojo:
                if len(self._cache) >= 16:
                    self._cache.clear()
                self._cache[clave] = resultado
                self._por_clave.pop(clave, None)
            return resultado

    def _generar(self, r: dict) -> dict:
        try:
            respuesta = self.completar("groq", construir_prompt(r), intentos=INTENTOS_EN_VIVO,
                                       timeout_s=TIMEOUT_EN_VIVO_S)
            if texto_fiel(respuesta.text, r):
                texto = plantilla_local(r) + " " + respuesta.text.strip()
                return {"texto": texto, "origen": "groq", "generado_con_ia": True}
            LOG.warning("Resumen de Groq descartado: trae cifras o afirma una alerta confirmada.")
        except AIClientError as error:
            LOG.warning("Resumen con IA no disponible, se usa la plantilla local: %s", error)
        return {"texto": plantilla_local(r), "origen": "plantilla_local", "generado_con_ia": False}
