# Detección retrospectiva a tres horas

Ejecutar desde la raíz con Python 3.12 y `requirements-lock.txt`. Los datos
y modelos quedan en `data/`, fuera de Git.

```bash
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
python scripts/entrenar_artefactos_mixtos.py --datos data/control --salida data/control-modelos --reusar-descargas --sin-verificar
export KP_RAW_DIR="$PWD/data/control"
python experimentos/deteccion_tormentas/estudio.py validar
python experimentos/deteccion_tormentas/estudio.py test
```

Antes de validar, comparar los SHA-256 de las 54 fuentes y de los dos
Joblib con `manifiesto.json`. El build canónico usa 4,1/3,9; el 30/90
histórico del README corresponde a un artefacto anterior con 4,3/3,9.
Para reproducir el anexo, ejecutar `horizonte5.py` para 0, 3, 6, 9, 12 y
24 desde un directorio de salida aparte y después `an7.py` desde allí,
manteniendo `KP_RAW_DIR`. El anexo usa ventanas anuales y sus propias
reglas de cobertura y corte. No mezclar sus cifras con las de este estudio.

Se ajusta hasta el 30/12/2023 incluido y se usa 2024–2025 sin el último
día para elegir el modelo y los cortes. La configuración congelada se
guarda en Joblib (solo cargar el fichero local de confianza); los informes
JSON guardan su hash. 2026 ya fue examinado en estudios anteriores y no
es un test virgen. La hora de cierre no demuestra disponibilidad efectiva
de los registros retrospectivos en producción.

Se emplea la rejilla común con observación, mixto con respaldo y
persistencia. La imputación por mediana se ajusta solo en entrenamiento.
REC70 maximiza precisión entre cortes que alcanzan el objetivo en validación,
sin separar empates. La precisión a recall ≥70 % en test es una comparación
descriptiva de curvas, no una política operativa ajustada en test.
El IC pareado usa 1.000 réplicas de ventanas de siete días en UTC. El Brier
de los clasificadores ponderados se refiere a sus probabilidades crudas,
sin calibración. PR-AUC se resume como AP. Los episodios son rachas
contiguas de bloques por encima del umbral; precisión, cobertura e inicio
se informan por racha, y F2/TSS/HSS/AP/Brier por bloque.
