# Arquitectura de datos de Monitor Kp

Este documento describe el sistema que está desplegado, con las tres vistas que se pide separar en un diseño de datos: flujo de datos, flujo de control y flujo de negocio. Cada afirmación remite a un módulo del repositorio. Lo que no existe se dice en la última sección.

## 1. Problema y decisión de negocio

Las perturbaciones geomagnéticas (índice Kp de 0 a 9) degradan comunicaciones HF, navegación GNSS y operaciones espaciales. Quien opera esos servicios necesita saber con antelación si el próximo bloque de tres horas UTC entra en zona de riesgo. Monitor Kp emite de forma autónoma, tras cada cierre de bloque, una previsión del Kp del bloque siguiente, la registra y la compara después con el valor observado.

Decisión que apoya: vigilar o no el siguiente bloque. Con una previsión de Kp 4 o más, la web muestra una línea de zona de riesgo con el rango real de Kp que se observó en validación (2024-2025) en casos parecidos.

KPIs con los que se mide el sistema (todos salen del propio repositorio):

| KPI | Dónde se mide |
| --- | --- |
| Error absoluto medio (MAE) frente a la persistencia | `evaluacion.py`, pestaña Evaluación, `/api/seguimiento` |
| Detección de tormentas (Kp ≥ 5): recall y precisión | `evaluacion.py` (modelo de clase) y `comparar_modelos.py` (sistema mixto; tabla en el README) |
| Anticipación de cada emisión (objetivo menos emisión) | registro de emisión, `anticipacion_segundos` |
| Cobertura operativa: bloques emitidos frente a esperados | `seguimiento()` en `registros.py` |

## 2. Flujo de datos

```mermaid
flowchart LR
    subgraph Fuentes
      GFZ["GFZ: archivo WDC y API Kp"]
      OMNI["NASA OMNI2: archivos anuales"]
      NOAA["NOAA SWPC: viento solar en L1"]
    end
    GFZ -->|"descarga"| Raw["data/raw: copia fiel, hash en manifiesto.json"]
    OMNI -->|"descarga"| Raw
    Carga["Lectura y validación"]
    Raw -->|"lectura y validación"| Carga
    Carga -.->|"rechazado, con motivo"| Rech["Respuesta sin pronóstico y motivo"]
    Carga -->|"válido"| Feat["Variables: retardos Kp, viento, calendario"]
    Feat --> Entr["Entrenamiento y evaluación temporal"]
    Entr --> Art["data/processed: modelos Joblib con sha256, métricas JSON y CSV"]
    GFZ --> Vivo["Bloques cerrados en vivo"]
    NOAA --> Vivo
    Vivo --> Inf["Inferencia: sistema mixto o respaldo solo Kp"]
    Art --> Inf
    Inf --> Reg["Registro de emisiones y observaciones: JSON atómicos"]
    Reg --> Seg["Seguimiento: modelo frente a persistencia"]
    Art --> API["API FastAPI"]
    Reg --> API
    Seg --> API
    API --> Web["Web Monitor Kp: directo, observado y evaluación"]
    Reg -.->|"evidencia para decidir reentrenar, a mano"| Entr
    Web --> Usuario["Operador de comunicaciones, GNSS o espacio"]
```

Zonas de datos. Son carpetas con una función y una política distintas, no una arquitectura medallion completa: no hay almacenamiento duradero externo ni reproceso automático del histórico. Lo que sí garantiza la reproducción es que el raw se puede volver a descargar y se verifica por hash.

| Zona | Contenido | Dónde | Política |
| --- | --- | --- | --- |
| Raw | Archivos GFZ y OMNI tal como se descargan | `data/raw/` | No se modifican. `manifiesto.json` guarda el sha256 de las 54 fuentes y `scripts/manifiesto.py verificar` falla si alguna difiere. |
| Procesada | Variables, modelos, métricas y evaluación | `data/processed/` | Se regenera con `train.py` y `evaluacion.py`. El modelo lleva su sha256 y un hash distinto invalida el artefacto antes de cargarlo. |
| Servicio | Una emisión por archivo JSON y una observación por bloque | `data/processed/predicciones/` | Escritura atómica (archivo temporal y reemplazo), retención de 90 días (`KP_RETENCION_DIAS`). En Render Free el disco es efímero: el registro se pierde al reiniciar (ver sección 6). |

En el lote el enfoque es ELT: los datos se guardan primero tal cual y se transforman después, de modo que los modelos y la evaluación se pueden regenerar desde el raw.

Batch y streaming:

| Componente | Modo | Motivo |
| --- | --- | --- |
| Descarga, entrenamiento y evaluación | Batch bajo demanda | El histórico cambia poco (GFZ revisa su archivo) y el modelo no se reentrena en producción. |
| Emisión del pronóstico | Micro-batch cada tres horas | El Kp se publica por bloques de tres horas, así que un flujo continuo no aporta información nueva. |
| Observación del Kp real | Tras cerrar cada bloque | Solo existe cuando el bloque termina. Se revisa cuando GFZ pasa de provisional a definitivo. |
| Viento solar NOAA | Consulta de series de un minuto en cada emisión | Se agrega a la ventana [B−9 h, B−3 h). |

## 3. Modelo de datos del registro

Es un modelo simple y suficiente para evaluar el sistema: un hecho de emisión y un hecho de observación por bloque, con la versión del modelo en cada emisión para poder comparar versiones.

```mermaid
erDiagram
    MODELO ||--o{ EMISION : "genera"
    BLOQUE ||--o{ EMISION : "objetivo"
    BLOQUE ||--o{ OBSERVACION : "se observa"
    EMISION }o--o{ OBSERVACION : "se compara"

    MODELO {
        string sha256
        string modo "mixto o respaldo"
        float corte_tormenta
    }
    BLOQUE {
        timestamp objetivo_inicio
        timestamp objetivo_fin
    }
    EMISION {
        string auditoria_id
        timestamp emision
        timestamp recepcion
        float kp_previsto
        float kp_persistencia "solo si estado es emitido"
        float anticipacion_segundos
        string estado "emitido o sin_pronostico"
        string motivo
        json entradas
        json mediciones "inicio, fin, kp, calidad"
    }
    OBSERVACION {
        float kp_observado
        string calidad "pre o def"
        timestamp recepcion
        float error_absoluto
        float error_persistencia
    }
```

Granularidad: una fila por emisión y una por revisión de observación. Si hay varias emisiones para el mismo bloque se conservan todas y el seguimiento cuenta la primera de cada versión de modelo. El valor definitivo (`def`) prevalece sobre el provisional (`pre`).

### Proyección analítica en estrella

Si el registro pasara a una base de datos, el modelo de arriba se leería así: una tabla de hechos de emisión con sus métricas de error, rodeada de las dimensiones bloque, modelo y fuente.

| Tabla | Tipo | Contenido |
| --- | --- | --- |
| `FACT_EMISION` | Hecho | Una fila por emisión: Kp previsto, persistencia, Kp observado, error absoluto y del baseline, anticipación, estado y motivo. |
| `DIM_BLOQUE` | Dimensión | Inicio y fin UTC del bloque objetivo. |
| `DIM_MODELO` | Dimensión | sha256, modo (mixto o respaldo) y corte de decisión. |
| `DIM_FUENTE` | Dimensión | GFZ, NOAA o OMNI, con calidad (`pre` o `def`) y recepción. |

La versión del modelo viaja en cada emisión para poder comparar versiones y explicar una falsa alarma a posteriori. Hoy esa información está en los JSON del registro, no en tablas.

## 4. Flujo de control

| Función | Cómo se resuelve | Módulo |
| --- | --- | --- |
| Planificación | Tarea de fondo de FastAPI (`KP_EMISION_AUTO=1`) que espera al cierre de cada bloque UTC y suma 90 s para dar margen a GFZ. | `web.py` |
| Reintentos | Hasta 5 reintentos con 2 min entre ellos. Después espera al siguiente cierre; un fallo no detiene el ciclo. | `web.py` |
| Dependencias | La inferencia solo corre si hay tres bloques cerrados válidos, el modelo está cargado y el reloj es coherente. | `operativo.py` (Kp de GFZ) y `operativo_tormentas.py` (sistema mixto) |
| Calidad y rechazo | Marcas UTC de tres horas, valores finitos entre 0 y 9, una fila por bloque. NOAA: calidad válida, `active=true`, mismo satélite, sin duplicados ni futuro. Ante datos malos no se emite: la API devuelve `sin_pronostico` con motivo (`fuente_no_disponible`, `datos_caducados`, `datos_incompletos`, `modelo_no_disponible`, `reloj_inconsistente`, `inferencia_invalida`, `cambio_bloque`). | `fuentes.py`, `operativo.py` |
| Degradación controlada | Si el viento en vivo llega incompleto, emite con el modelo de respaldo solo Kp y lo declara en el registro. | `operativo_tormentas.py` |
| Idempotencia | Escritura atómica, identificador único por emisión y modelo verificado por hash. Repetir una emisión no corrompe el registro ni duplica el resultado: el seguimiento cuenta solo la primera emisión de cada bloque y versión. Tras un reinicio con disco efímero el servidor puede volver a emitir el bloque en curso y el historial previo se pierde. | `registros.py` |
| Recuperación | Los datos raw y los hashes permiten regenerar los artefactos con `scripts/entrenar_artefactos_mixtos.py`, que verifica el manifiesto y termina con error si algo difiere. | `scripts/` |
| Monitorización | `GET /health` con el estado de los dos modelos. Una línea de log por petición con `request_id`, ruta, código y duración. UptimeRobot (5 min) y cron-job.org (10 min) hacen ping a `/health`; su configuración está en sus paneles, fuera del repositorio. | `web.py` |
| Integración continua | GitHub Actions ejecuta las pruebas offline con cobertura mínima del 60 %. | `.github/workflows/ci.yml` |

## 5. Flujo de negocio

```mermaid
flowchart LR
    A["Bloque UTC cerrado"] --> B["Kp previsto del siguiente bloque"]
    B --> C{"Previsión ≥ 4"}
    C -->|"no"| D["Estado normal en la web"]
    C -->|"sí"| E["Zona de riesgo con rango real de validación"]
    E --> F["El operador decide vigilar su enlace, receptor o vehículo"]
    B --> G["Registro y observación posterior"]
    G --> H["Error frente a persistencia: seguimiento"]
    H --> I["Evidencia para mantener o cambiar el modelo"]
```

Dos umbrales distintos. La línea de zona de riesgo de la web está fijada en Kp previsto 4 (`RANGOS_RIESGO` en `monitor.js`) y muestra el rango real de Kp observado en validación 2024-2025 para cada tramo. El corte de detección de tormentas del modelo (4,1 con viento y 3,9 sin viento en el artefacto canónico) se eligió maximizando el F1 en validación 2024-2025, no en 2026 (README, corte de decisión). Con el artefacto medido en la evaluación publicada (corte 4,3), en 2026 hay 30 tormentas detectadas, 26 falsas alarmas y 60 omitidas: precisión del 54 % y recall del 33 %. No se ha cuantificado el coste real de una falsa alarma frente a una omisión para un operador concreto, porque depende de su servicio. Con ese dato el corte se movería hacia más recall o más precisión; hoy es un equilibrio neutro.

Límite que se declara: el modelo reduce el MAE frente a la persistencia (0,732 frente a 0,854, enero a octubre de 2026) pero detecta una parte de las tormentas, no todas (enero a octubre de 2026: 30 de 90 bloques de tormenta, con 26 falsas alarmas). Por eso la web habla de zona de riesgo y no de alerta de tormenta. El año 2026 ya se había consultado en estudios previos, así que no es un test intacto.

## 6. Qué no existe, por qué y cuándo haría falta

El volumen es una emisión cada tres horas (ocho al día) de una sola variable. A esa escala un orquestador, un bus de eventos o un lakehouse añadirían coste operativo sin mejorar el resultado, y el proyecto debía funcionar en capa gratuita. Por eso se eligió un servicio único con tarea de fondo. Pasarían a ser necesarios con varias fuentes con dependencias entre sí, varios modelos en producción o más de un consumidor del resultado.

Se indica para que el diseño no se confunda con lo implementado.

- No hay tabla de cuarentena ni reproceso de registros rechazados: un dato inválido deja la emisión sin pronóstico y con motivo, y el siguiente cierre vuelve a intentarlo.
- No hay orquestador (Airflow, Dagster): la planificación es una tarea del propio servidor, adecuada para una sola fuente con un ciclo de tres horas. Con varias fuentes y dependencias se pasaría a un orquestador con reintentos y backfill.
- El registro son archivos JSON en disco efímero (Render Free). Si el proceso se reinicia, el registro se pierde y no se recuperan emisiones omitidas. En producción iría a una base de datos con una tabla de hechos de emisiones y otra de observaciones, como en el modelo de la sección 3.
- No hay alertas externas (correo o mensajería) cuando fallan varias emisiones seguidas. Hoy la señal es `/health`, los logs y el seguimiento.
- La equivalencia entre el viento de OMNI (entrenamiento) y el de NOAA en tiempo real no está validada. Se declara como pendiente.
