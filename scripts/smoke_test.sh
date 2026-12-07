#!/usr/bin/env bash
# Prueba de humo contra una instancia ya desplegada. Solo lecturas: no emite pronósticos.
# Uso: bash scripts/smoke_test.sh [URL]   (por defecto, la instancia local)
set -euo pipefail
BASE=${1:-http://127.0.0.1:8013}
BASE=${BASE%/}

# 90 s de margen: Render Free puede tardar cerca de un minuto en arrancar en frío.
salud=$(curl -sf --max-time 90 "$BASE/health")
echo "$salud" | grep -q '"estado":"ok"' || { echo "FALLO: /health no está ok: $salud" >&2; exit 1; }
curl -sf --max-time 30 "$BASE/api/seguimiento?dias=1" | grep -q '"' \
  || { echo "FALLO: /api/seguimiento no responde" >&2; exit 1; }
curl -sf --max-time 30 "$BASE/" | grep -qi '<html' \
  || { echo "FALLO: la página principal no responde" >&2; exit 1; }
echo OK
