# Auditoría del sistema mixto Kp + viento

Scripts de los controles estadísticos citados en el README principal, sección
"Comparación de modelos". Son de auditoría: no forman parte de la aplicación ni
de su despliegue. Se ejecutan desde la raíz del repositorio, con los datos
descargados (`data/raw`) y los artefactos generados
(`data/processed/experimento`, ver "Reproducción y trazabilidad" del README).

- `controles_modelos.py`: bootstrap pareado por días de F1 (regresión con
  viento y Kp ampliado frente a persistencia), tabla anual de modelos elegidos,
  curvas de corte de validación 2026, cobertura de viento por año y cabecera
  del archivo GFZ 2026. Rutas configurables:
  `python auditoria/controles_modelos.py --datos data/processed/experimento --raw data/raw`
- `bootstrap_mixto.py`: bootstrap pareado por bloques de 7 días del sistema
  mixto (viento si está, si no Kp ampliado) frente a persistencia, F1 y MAE,
  en agregado y en 2026.
- `bootstrap_viento.py`: bootstrap de la regresión con viento frente al Kp
  ampliado, en las filas con viento completo.
- `evaluar_fallback.py`: evaluación del modo sin viento (Kp ampliado) con las
  mismas filas y ventanas causales, incluida su sensibilidad de corte.

Ninguno requiere servicios de pago. Todos leen los mismos artefactos que genera
`python -m src.pronostico_geomagnetico.comparar_modelos`.
