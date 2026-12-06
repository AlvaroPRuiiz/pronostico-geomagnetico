"""Resumen en lenguaje natural de una emisión.

El Kp lo calcula siempre el modelo de scikit-learn. El LLM (Groq) solo redacta un texto
a partir de un contexto cerrado, sin acceso a nada más. Si Groq falla, no hay clave, tarda
más del presupuesto o su texto contiene cifras que no están en el contexto, se devuelve una
plantilla local determinista y se indica el origen."""

import logging
import re
import threading

from .ai_client import complete
from .exceptions import AIClientError

LOG = logging.getLogger(__name__)

INTENTOS_EN_VIVO = 1  # una llamada y un reintento
TIMEOUT_EN_VIVO_S = 8


def _num(valor) -> str:
    return f"{valor:.2f}".replace(".", ",")


def contexto(r: dict) -> dict:
    """Datos validados que el texto puede mencionar. Nada más llega al LLM."""
    kp = r["kp_previsto"]
    return {
        "kp_previsto": _num(kp),
        "kp_persistencia": _num(r["kp_persistencia"]) if r.get("kp_persistencia") is not None else None,
        "bloque_utc": f"{r['objetivo_inicio'][11:16]} a {r['objetivo_fin'][11:16]} UTC",
        "modelo": r.get("nombre_modelo_usado") or "Kp + viento solar",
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
        "Redacta en español, en 2 o 3 frases claras para un operador de comunicaciones o GNSS, "
        "un resumen de este pronóstico geomagnético. Usa SOLO los datos de abajo. No inventes cifras, "
        "horas, causas ni efectos concretos. No digas que es una alerta confirmada. Menciona el Kp "
        "previsto y el bloque. Sin títulos ni listas.\n\nDatos validados:\n" + datos
    )


def _numeros(texto: str) -> set[str]:
    return {n.replace(".", ",") for n in re.findall(r"\d+(?:[.,]\d+)?", texto)}


def _permitidos(r: dict) -> set[str]:
    c = contexto(r)
    base = {"4", "5", "3", "2", "9"}
    for clave in ("kp_previsto", "kp_persistencia"):
        if c[clave]:
            base |= {c[clave], c[clave].rstrip("0").rstrip(","), f"{float(c[clave].replace(',', '.')):.1f}".replace(".", ",")}
    base |= _numeros(c["bloque_utc"]) | {n.lstrip("0") or "0" for n in _numeros(c["bloque_utc"])}
    return base


def texto_fiel(texto: str, r: dict) -> bool:
    """Rechaza un texto con cifras que no salen del contexto (p. ej. un Kp inventado)."""
    return _numeros(texto) <= _permitidos(r)


class Resumidor:
    """Un resumen por pronóstico canónico de cada bloque, no por visitante."""

    def __init__(self, completar=complete):
        self.completar = completar
        self._cache: dict[tuple, dict] = {}
        self._cerrojo = threading.Lock()

    def resumen(self, r: dict) -> dict:
        clave = (r["objetivo_inicio"], r.get("modelo", {}).get("version"), r["kp_previsto"])
        with self._cerrojo:
            if clave not in self._cache:
                if len(self._cache) >= 16:
                    self._cache.clear()
                self._cache[clave] = self._generar(r)
            return self._cache[clave]

    def _generar(self, r: dict) -> dict:
        try:
            respuesta = self.completar("groq", construir_prompt(r), intentos=INTENTOS_EN_VIVO,
                                       timeout_s=TIMEOUT_EN_VIVO_S)
            if texto_fiel(respuesta.text, r):
                return {"texto": respuesta.text.strip(), "origen": "groq", "generado_con_ia": True}
            LOG.warning("Resumen de Groq descartado: contiene cifras fuera del contexto.")
        except AIClientError as error:
            LOG.warning("Resumen con IA no disponible, se usa la plantilla local: %s", error)
        return {"texto": plantilla_local(r), "origen": "plantilla_local", "generado_con_ia": False}
