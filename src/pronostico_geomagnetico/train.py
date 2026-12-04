"""Entrena y guarda el modelo de pronóstico de Kp."""

import argparse
import json
import logging
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .evaluacion import metricas
from .features import ENTRADAS_MODELO, construir_dataset
from .loader import load_omni
from .preprocessor import preprocess_omni
from .validator import validate_omni


def entrenar_modelo(carpeta_datos: Path) -> HistGradientBoostingRegressor:
    """Entrena el modelo final con los archivos OMNI de 2000 a 2023."""
    archivos = []

    for anio in range(2000, 2024):
        ruta = carpeta_datos / f"omni2_{anio}.dat"
        archivos.append(load_omni(ruta))

    datos = pd.concat(archivos, ignore_index=True)
    validate_omni(datos)
    datos_limpios = preprocess_omni(datos)
    dataset = construir_dataset(datos_limpios)

    X = dataset.drop(columns="kp_objetivo")
    y = dataset["kp_objetivo"]

    logging.info("Entrenando con %d emisiones de 2000–2023.", len(dataset))
    modelo = HistGradientBoostingRegressor(early_stopping=False, random_state=42)
    modelo.fit(X, y)
    return modelo


def evaluar_modelo(modelo, carpeta_datos: Path, anios=(2024, 2025)) -> dict:
    """Mide el modelo en años posteriores al entrenamiento y lo compara con persistencia."""
    archivos = [load_omni(carpeta_datos / f"omni2_{anio}.dat") for anio in anios]
    datos = pd.concat(archivos, ignore_index=True)
    validate_omni(datos)
    dataset = construir_dataset(preprocess_omni(datos), exigir_objetivo=False)

    # Persistencia: el Kp del bloque anterior, solo si es el bloque inmediato.
    anterior = dataset["kp_objetivo"].shift(1)
    consecutivo = dataset.index.to_series().diff().eq(pd.Timedelta(hours=3))
    dataset = dataset.assign(persistencia=anterior.where(consecutivo)).dropna()

    X = dataset[ENTRADAS_MODELO]
    return {
        "anios_evaluacion": list(anios),
        "emisiones": len(dataset),
        "modelo": metricas(dataset["kp_objetivo"], modelo.predict(X)),
        "persistencia": metricas(dataset["kp_objetivo"], dataset["persistencia"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/raw"))
    parser.add_argument(
        "--output", type=Path, default=Path("data/processed/modelo_kp.joblib")
    )
    parser.add_argument(
        "--metricas", type=Path, default=Path("data/processed/metricas_entrenamiento.json")
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    modelo = entrenar_modelo(args.input_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(modelo, args.output)
    logging.info("Modelo guardado en %s", args.output)

    resultado = evaluar_modelo(modelo, args.input_dir)
    args.metricas.write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logging.info("Métricas guardadas en %s", args.metricas)


if __name__ == "__main__":
    main()