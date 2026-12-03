# Protocolo congelado para la alerta de tormenta

Objetivo único Kp ≥ 5, emisión tres horas antes del inicio del bloque.
Kp ≥ 4 queda fuera de esta prueba final. Fechas de inicio de bloques, UTC,
con límite final excluido: ajuste [2000-01-01, 2018-12-31) y validación
[2019-01-01, 2025-12-31). Se deja un día de margen en las fronteras.
Las entradas se construyen con el contrato retrospectivo del repositorio;
el cierre del bloque no garantiza la disponibilidad de los datos en directo.

La selección compara logística y boosting con pesos positivos 1, 3 y 8.
Entre las políticas REC70 y F2 que logran al menos el 70 % de recall en
validación, se elige la de mayor precisión. No se reajusta el modelo con
validación. La imputación por medianas se ajusta solo en entrenamiento.

## Resultados finales del experimento cerrado

Detección de bloques de tres horas con Kp ≥ 5, con tres horas de antelación.
La tabla recoge solo la [configuración congelada](congelacion.json) y su
[única evaluación final](evaluacion_congelada.json), cerrada en `2aeecf2`.

| Periodo | Recall | Precisión | Tiempo en alerta | Aciertos / bloques de tormenta | Falsas alarmas por acierto |
|---|---:|---:|---:|---:|---:|
| Validación 2019–2025 | 70,1 % | 19,7 % | 7,6 % | 307 / 438 | 4,08 (1.252 / 307) |
| Test 2026 | 61,1 % | 22,6 % | 10,0 % | 55 / 90 | 3,42 (188 / 55) |

Los recuentos se refieren a bloques, no a episodios completos. El resultado
de test abarca 2.432 bloques. Su cociente se obtiene de las cifras guardadas:
243 bloques en alerta, de los que 55 fueron aciertos.

### Metodología

Los intervalos de inicio de bloque, en UTC y con límite final excluido,
fueron `[2000-01-01 00:00, 2018-12-31 00:00)` para el ajuste y
`[2019-01-01 00:00, 2025-12-31 00:00)` para la validación. En validación
se eligieron el modelo, el peso de la clase positiva, la política y el corte,
buscando la mayor precisión entre las opciones con al menos un 70 % de
recall. Se fijó el boosting con peso positivo 8, política REC70 y umbral
`0.27804401751130553` en el commit
[`ec289ba`](https://github.com/AlvaroPRuiiz/pronostico-geomagnetico/commit/ec289ba910ef5dc37ba5307f6ea8c748ac387595),
antes de la única evaluación de 2026 con esa configuración. No hubo
reajuste posterior.

### Limitaciones

El estudio previo ya había examinado 2026, así que este test no es
independiente. Solo hay una ventana de test, con 90 bloques de tormenta,
y en la ejecución congelada no se calcularon intervalos de confianza.
Al aplicar la misma configuración al periodo posterior, el recall cayó
del 70,1 % al 61,1 %. No sabemos si esa caída se repetiría en otro periodo.

**Conclusión:** el 70 % de recall es alcanzable en validación con unas
cuatro falsas alarmas por acierto, pero no se mantiene en 2026.

### Comparaciones exploratorias

Las comparaciones previas con el mixto y la persistencia se conservan
aparte en [el archivo exploratorio](exploratorio/RESULTADOS.md). Son
exploratorias, no evidencia independiente de generalización, y quedan
fuera de la tabla y la conclusión del experimento congelado.

## Instrucciones de reproducción

Desde la raíz, con Python 3.12 y las dependencias de requirements-lock.txt,
colocar los archivos verificados en data/control y ejecutar:

    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 python -m experimentos.deteccion_tormentas.protocolo seleccionar

Esta fase abre únicamente fuentes 2000–2025. Se guardan los hashes de los
archivos usados, modelo y configuración. Tras commitear protocolo y
congelación, ejecutar el mismo comando con test en lugar de seleccionar.
La prueba crea un marcador exclusivo antes de leer 2026 y solo evalúa el
modelo y corte comprometidos. El modelo binario permanece local.
Los scripts y notebooks históricos fuera de esta carpeta no forman parte
del protocolo y no deben ejecutarse durante selección.

## Inventario del uso anterior de 2026

- Se consultó el README de producción y el agregado y desglose anual del
  anexo v5.1. El anexo se reprodujo para seis horizontes, con y sin
  abstención, respaldo y cortes F1/REC.
- Se descargaron y verificaron Kp_def2026.wdc y omni2_2026.dat. El build
  canónico anterior cargó esos archivos; entrenamiento y corte usaron
  fechas anteriores.
- El estudio previo cargó 2026 al construir la matriz, incluso en la fase
  de validación. En la fase de test calculó métricas para Kp ≥ 4 y Kp ≥ 5,
  candidatos congelados con REC70/F2, mixto, persistencia, corte de
  producción, métricas por episodio y curvas a recall comparable con IC.
  Se comunicaron dichos resultados y la recomendación de no sustituir el mixto.
- Los resultados anteriores se conservan en exploratorio/ exclusivamente
  para auditoría. Son cifras contaminadas: exploratorias, no generalización.
  Los archivos JSON de esa carpeta también se rigen por esta etiqueta.

La nueva selección no lee esos informes ni archivos de 2026. La exposición
previa no se puede deshacer: la prueba congelada sigue siendo retrospectiva
sobre un periodo conocido, no evidencia independiente de generalización.
