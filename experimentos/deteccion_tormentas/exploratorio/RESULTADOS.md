# Resultados

**Exploratorio, no generalización. 2026 ya fue consultado y estas cifras no pueden reutilizarse para tomar decisiones.**

El CSV v5.1 de política completa se reprodujo sin diferencias. Las filas siguientes son un protocolo nuevo con un solo ajuste.

## validar

Configuración SHA-256: `d9f2db2a59d9b71f1a5ccc2993896ac09b5b901079055d7659eb1b255dbb6f99`

### Kp ≥ 4 · 5840 bloques

| Modelo | Política | Recall | Precisión | Tiempo en alerta | F2 | FP | Inicio episodios |
|---|---|---:|---:|---:|---:|---:|---:|
| mixto | REC70 | 70.1% | 47.2% | 18.7% | 0.639 | 576 | 41.2% |
| mixto | F2 | 77.6% | 42.6% | 22.9% | 0.667 | 766 | 53.2% |
| persistencia | REC70 | 77.9% | 33.2% | 29.4% | 0.614 | 1147 | 54.3% |
| persistencia | F2 | 77.9% | 33.2% | 29.4% | 0.614 | 1147 | 54.3% |
| logistica | REC70 | 70.1% | 45.9% | 19.2% | 0.634 | 606 | 41.2% |
| logistica | F2 | 75.6% | 41.8% | 22.7% | 0.651 | 771 | 49.8% |
| boosting_kp | REC70 | 70.4% | 42.0% | 21.1% | 0.620 | 714 | 43.8% |
| boosting_kp | F2 | 74.4% | 38.3% | 24.4% | 0.626 | 878 | 49.8% |
| boosting_peso_1 | REC70 | 70.1% | 46.2% | 19.1% | 0.635 | 599 | 42.3% |
| boosting_peso_1 | F2 | 80.1% | 38.4% | 26.2% | 0.658 | 941 | 58.1% |
| boosting_peso_3 | REC70 | 70.3% | 45.7% | 19.3% | 0.634 | 612 | 42.7% |
| boosting_peso_3 | F2 | 85.3% | 34.3% | 31.2% | 0.657 | 1199 | 67.4% |
| boosting_peso_8 | REC70 | 70.3% | 46.0% | 19.2% | 0.636 | 604 | 43.1% |
| boosting_peso_8 | F2 | 76.4% | 43.1% | 22.3% | 0.662 | 740 | 51.3% |

Candidatos congelados: {'REC70': 'boosting_peso_1', 'F2': 'boosting_peso_8'}.

- boosting_peso_1, precisión descriptiva al menos al 70 % de recall: mixto 47.16%, persistencia 33.24%, logistica 45.89%, boosting_kp 41.95%, boosting_peso_1 46.18%, boosting_peso_3 45.70%, boosting_peso_8 46.02%. IC95 % de la diferencia frente a persistencia: [5.39%, 16.23%].
- boosting_peso_8, precisión descriptiva al menos al 70 % de recall: mixto 47.16%, persistencia 33.24%, logistica 45.89%, boosting_kp 41.95%, boosting_peso_1 46.18%, boosting_peso_3 45.70%, boosting_peso_8 46.02%. IC95 % de la diferencia frente a persistencia: [5.44%, 16.28%].

### Kp ≥ 5 · 5840 bloques

| Modelo | Política | Recall | Precisión | Tiempo en alerta | F2 | FP | Inicio episodios |
|---|---|---:|---:|---:|---:|---:|---:|
| mixto | REC70 | 70.4% | 25.7% | 11.8% | 0.522 | 514 | 51.5% |
| mixto | F2 | 65.2% | 29.8% | 9.5% | 0.527 | 388 | 42.7% |
| persistencia | REC70 | 76.7% | 19.8% | 16.8% | 0.486 | 788 | 56.3% |
| persistencia | F2 | 56.1% | 39.3% | 6.2% | 0.517 | 219 | 31.1% |
| logistica | REC70 | 70.4% | 28.3% | 10.8% | 0.542 | 452 | 52.4% |
| logistica | F2 | 68.4% | 31.2% | 9.5% | 0.552 | 382 | 48.5% |
| boosting_kp | REC70 | 71.1% | 21.5% | 14.3% | 0.487 | 656 | 52.4% |
| boosting_kp | F2 | 58.9% | 33.6% | 7.6% | 0.512 | 294 | 38.8% |
| boosting_peso_1 | REC70 | 71.1% | 28.3% | 10.9% | 0.546 | 455 | 50.5% |
| boosting_peso_1 | F2 | 71.1% | 28.3% | 10.9% | 0.546 | 455 | 50.5% |
| boosting_peso_3 | REC70 | 70.8% | 27.5% | 11.2% | 0.538 | 473 | 48.5% |
| boosting_peso_3 | F2 | 69.2% | 29.5% | 10.2% | 0.545 | 418 | 45.6% |
| boosting_peso_8 | REC70 | 70.4% | 28.9% | 10.5% | 0.547 | 437 | 52.4% |
| boosting_peso_8 | F2 | 70.0% | 30.3% | 10.0% | 0.555 | 407 | 51.5% |
| produccion_F1 | fijo | 47.0% | 43.4% | 4.7% | 0.463 | 155 | 18.4% |

Candidatos congelados: {'REC70': 'boosting_peso_8', 'F2': 'boosting_peso_8'}.

- boosting_peso_8, precisión descriptiva al menos al 70 % de recall: mixto 25.72%, persistencia 19.76%, logistica 28.25%, boosting_kp 21.53%, boosting_peso_1 28.35%, boosting_peso_3 27.45%, boosting_peso_8 28.94%. IC95 % de la diferencia frente a persistencia: [2.11%, 15.25%].

## test

Configuración SHA-256: `d9f2db2a59d9b71f1a5ccc2993896ac09b5b901079055d7659eb1b255dbb6f99`

### Kp ≥ 4 · 2432 bloques

| Modelo | Política | Recall | Precisión | Tiempo en alerta | F2 | FP | Inicio episodios |
|---|---|---:|---:|---:|---:|---:|---:|
| mixto | REC70 | 61.9% | 40.9% | 14.9% | 0.561 | 214 | 36.8% |
| mixto | F2 | 74.1% | 36.3% | 20.1% | 0.613 | 311 | 51.9% |
| persistencia | REC70 | 71.5% | 27.0% | 26.0% | 0.538 | 462 | 53.8% |
| persistencia | F2 | 71.5% | 27.0% | 26.0% | 0.538 | 462 | 53.8% |
| boosting_peso_1 | REC70 | 61.1% | 39.9% | 15.0% | 0.552 | 220 | 40.6% |
| boosting_peso_1 | F2 | 75.7% | 33.4% | 22.3% | 0.604 | 361 | 55.7% |
| boosting_peso_8 | REC70 | 61.5% | 40.7% | 14.8% | 0.558 | 214 | 40.6% |
| boosting_peso_8 | F2 | 67.4% | 36.6% | 18.1% | 0.577 | 279 | 44.3% |

Candidatos congelados: {'REC70': 'boosting_peso_1', 'F2': 'boosting_peso_8'}.

- boosting_peso_8, precisión descriptiva al menos al 70 % de recall: mixto 37.92%, persistencia 27.01%, boosting_peso_1 35.74%, boosting_peso_8 35.28%. IC95 % de la diferencia frente a persistencia: [4.93%, 14.67%].
- boosting_peso_1, precisión descriptiva al menos al 70 % de recall: mixto 37.92%, persistencia 27.01%, boosting_peso_1 35.74%, boosting_peso_8 35.28%. IC95 % de la diferencia frente a persistencia: [4.13%, 15.28%].

### Kp ≥ 5 · 2432 bloques

| Modelo | Política | Recall | Precisión | Tiempo en alerta | F2 | FP | Inicio episodios |
|---|---|---:|---:|---:|---:|---:|---:|
| mixto | REC70 | 58.9% | 27.3% | 8.0% | 0.478 | 141 | 39.1% |
| mixto | F2 | 53.3% | 31.8% | 6.2% | 0.470 | 103 | 30.4% |
| persistencia | REC70 | 60.0% | 16.0% | 13.9% | 0.387 | 283 | 43.5% |
| persistencia | F2 | 44.4% | 34.2% | 4.8% | 0.419 | 77 | 21.7% |
| boosting_peso_8 | REC70 | 51.1% | 28.6% | 6.6% | 0.441 | 115 | 23.9% |
| boosting_peso_8 | F2 | 50.0% | 30.8% | 6.0% | 0.445 | 101 | 23.9% |
| produccion_F1 | fijo | 38.9% | 47.3% | 3.0% | 0.403 | 39 | 15.2% |

Candidatos congelados: {'REC70': 'boosting_peso_8', 'F2': 'boosting_peso_8'}.

- boosting_peso_8, precisión descriptiva al menos al 70 % de recall: mixto 25.10%, persistencia 13.68%, boosting_peso_8 20.06%. IC95 % de la diferencia frente a persistencia: [2.02%, 12.90%].

Los candidatos no congelados perdieron frente al ganador en precisión REC70 y F2 de validación. Los JSON incluyen cobertura por episodios, TSS, HSS, AP, Brier y cortes. El Brier de las referencias no se informa porque sus puntuaciones son Kp y no probabilidades.
