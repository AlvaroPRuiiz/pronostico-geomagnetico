"""Registro mínimo de los dos modelos disponibles en la aplicación."""

from .operativo import COLUMNAS_KP, METODO_KP
from .tormentas import COLUMNAS_TORMENTAS, METODO_TORMENTAS

MODELO_CLASE = "gradient_boosting"
MODELO_DEFECTO = "kp_viento_solar"
MODELOS = {
    MODELO_CLASE: {
        "nombre": "Gradient boosting (clase)",
        "archivo": "modelo_operativo.joblib",
        "entradas": COLUMNAS_KP,
        "tipo": METODO_KP,
        "experimental": False,
    },
    MODELO_DEFECTO: {
        "nombre": "Kp + viento solar (mixto experimental)",
        "archivo": "modelo_tormentas.joblib",
        "entradas": COLUMNAS_TORMENTAS,
        "tipo": METODO_TORMENTAS,
        "experimental": True,
    },
}
