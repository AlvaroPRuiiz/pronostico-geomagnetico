"""Registro mínimo de los dos modelos disponibles en la aplicación."""

from .operativo import COLUMNAS_KP, METODO_KP
from .tormentas import COLUMNAS_TORMENTAS, METODO_TORMENTAS

MODELO_DEFECTO = "gradient_boosting"
MODELOS = {
    MODELO_DEFECTO: {
        "nombre": "Gradient boosting (clase)",
        "archivo": "modelo_operativo.joblib",
        "entradas": COLUMNAS_KP,
        "tipo": METODO_KP,
        "experimental": False,
    },
    "kp_viento_solar": {
        "nombre": "Kp + viento solar (mixto experimental)",
        "archivo": "modelo_tormentas.joblib",
        "entradas": COLUMNAS_TORMENTAS,
        "tipo": METODO_TORMENTAS,
        "experimental": True,
    },
}
