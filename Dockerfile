FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=2 \
    KP_EMISION_AUTO=0 \
    PORT=8013

WORKDIR /app

COPY requirements-lock.txt ./
RUN python -m pip install --no-cache-dir -r requirements-lock.txt

COPY src/ src/
COPY scripts/entrenar_artefactos_mixtos.py scripts/manifiesto.py scripts/evaluar_artefacto_servido.py scripts/
COPY manifiesto.json ./

RUN python scripts/entrenar_artefactos_mixtos.py \
    && python -m src.pronostico_geomagnetico.train \
    && python -m src.pronostico_geomagnetico.evaluacion --descargar --gfz-dir data/raw \
    && for modelo in modelo_tormentas modelo_kp_ampliado modelo_kp modelo_operativo; do \
        test -s "data/processed/$modelo.joblib" || { echo "Falta data/processed/$modelo.joblib" >&2; exit 1; }; \
    done \
    && groupadd --system app \
    && useradd --system --gid app --no-create-home app \
    && mkdir -p data/processed/predicciones \
    && chown app:app data/processed/predicciones

USER app
EXPOSE 8013

CMD ["sh", "-c", "exec uvicorn src.pronostico_geomagnetico.web:crear_app --factory --host 0.0.0.0 --port \"${PORT:-8013}\""]
