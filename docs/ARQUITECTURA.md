# Arquitectura de datos de Monitor Kp

Este documento describe el sistema que está desplegado, con las tres vistas que se pide separar en un diseño de datos: flujo de datos, flujo de control y flujo de negocio. Cada afirmación remite a un módulo del repositorio. Lo que no existe se dice en la última sección.

## 1. Problema y decisión de negocio

Las perturbaciones geomagnéticas (índice Kp de 0 a 9) degradan comunicaciones HF, navegación GNSS y operaciones espaciales. Quien opera esos servicios necesita saber con antelación si el próximo bloque de tres horas UTC entra en zona de riesgo. Monitor Kp emite de forma autónoma, tras cada cierre de bloque, una previsión del Kp del bloque siguiente y la registra. La comparación con el valor observado no es automática: la observación se incorpora con una petición posterior que inicia el usuario desde la tabla de seguimiento operativo (botón «Incorporar Kp» o «Revisar provisional»), y solo entonces se calculan los errores.

Decisión que apoya: vigilar o no el siguiente bloque. Con una previsión de Kp 4 o más, la web muestra una línea de zona de riesgo con un rango fijo, calibrado a mano con la validación 2024-2025 (tabla `RANGOS_RIESGO` en `monitor.js`; ese cálculo de calibración no forma parte del repositorio).

KPIs con los que se mide el sistema (todos salen del propio repositorio):

| KPI | Dónde se mide |
| --- | --- |
| Error absoluto medio (MAE) frente a la persistencia | `evaluacion.py`, pestaña Evaluación, `/api/seguimiento` |
| Detección de tormentas (Kp ≥ 5): recall y precisión | `evaluacion.py` (modelo de clase) y `comparar_modelos.py` (sistema mixto; tabla en el README) |
| Anticipación de cada emisión (objetivo menos emisión) | registro de emisión, `anticipacion_segundos` |
| Cobertura de observación: bloques con par pronóstico-observación frente a bloques emitidos ya cerrados | `seguimiento()` en `registros.py` |
| Cobertura de emisión: bloques cerrados emitidos frente a programados | `cobertura_emision` en `seguimiento()` (`registros.py`), `/api/seguimiento` y la sección Seguimiento operativo |

## 2. Flujo de datos

```mermaid
flowchart TB
    subgraph FUENTES[1 · Fuentes]
        GFZ[GFZ Potsdam<br/>Kp: archivo WDC y API]
        NOAA[NOAA SWPC<br/>viento solar en L1]
        OMNI[NASA OMNI2<br/>archivos anuales]
    end
    subgraph INGESTA[2 · Ingesta]
        DL[download_data.py<br/>entrenar_artefactos_mixtos.py<br/>evaluacion.py<br/>lote]
        LIVE[fuentes.py<br/>sondeo en cada emisión]
    end
    RAW[(Bronze · raw<br/>data/raw + manifiesto.json en la raíz<br/>sha256 de 54 archivos de datos y 2 artefactos,<br/>verificado al terminar el entrenamiento mixto)]
    DQ{Validación<br/>y calidad}
    FALL[Sin cuarentena independiente<br/>descarte de entradas inválidas y abstención con motivo<br/>bloques abiertos, duplicados, satélites ambiguos,<br/>medidas futuras, viento incompleto]
    subgraph TRANSF[Silver · Transformación]
        FEAT[preprocessor, features, operativo, tormentas<br/>medias de viento de 3 h, retardos de Kp de bloques cerrados<br/>y calendario del bloque objetivo]
    end
    subgraph MODELO[Modelo y evaluación · lote]
        TRAIN[train.py, evaluacion.py,<br/>entrenar_artefactos_mixtos.py<br/>evaluar_artefacto_servido.py, solo evalúa<br/>corte del mixto elegido en 2024-2025]
        ART[(Gold · 4 artefactos .joblib<br/>mixto con viento y respaldo sin viento, con hash;<br/>modelo de clase GFZ e histórico OMNI2 del Proyecto II)]
    end
    subgraph MOTOR[Motor de decisión · sondeo]
        EMIT[operativo.py<br/>operativo_tormentas.py<br/>Kp del siguiente bloque<br/>y aviso experimental de tormenta]
    end
    subgraph SERV[Servicio · FastAPI en Render Free]
        API[web.py<br/>API REST]
        AUD[(Gold · registros.py<br/>auditoría local, efímera<br/>emisiones y abstenciones)]
        GROQ[resumen.py + Groq<br/>endpoint aparte: solo redacta;<br/>plantilla local de respaldo]
    end
    DASH[Monitor Kp web.html y monitor.js<br/>directo, observado,<br/>seguimiento y evaluación]
    USER([Usuario<br/>consulta el monitor y decide por su cuenta<br/>si vigila una posible tormenta])
    GFZ -- cada intento de emisión y consulta de observación --> LIVE
    NOAA -- cada intento del sistema mixto y diagnóstico bajo demanda --> LIVE
    GFZ -- lote, preparación o build --> DL
    OMNI -- lote, preparación o build --> DL
    DL --> RAW --> DQ
    LIVE --> DQ
    DQ -- OK --> FEAT
    DQ -. KO .-> FALL
    FALL -. respaldo sin viento o abstención .-> EMIT
    FEAT -- datos históricos --> TRAIN --> ART
    ART -- carga los 3 operativos --> EMIT
    FEAT -- entradas en vivo --> EMIT
    EMIT -- resultado o abstención --> API
    EMIT -- emisiones válidas, y abstenciones con motivo aparte --> AUD
    AUD --> API
    API -- observación incorporada --> AUD
    TRAIN -- informes de evaluación JSON y CSV, incluido evaluacion_servido.json --> API
    API -- consultas de viento y Kp observado --> LIVE
    API -- resumen por id --> GROQ
    GROQ -- texto --> API
    API -- JSON --> DASH -- información para decidir si vigilar --> USER
    DASH -- botón Incorporar Kp observado --> API
    DASH -- consulta al abrir, periódica, /health cada 5 min, y por botón --> API
    AUTO[Emisión automática asyncio, KP_EMISION_AUTO=1<br/>90 s tras cada cierre UTC de 3 h<br/>espera de 2 min entre intentos, hasta 6<br/>idempotente por bloque y versión] -.-> EMIT
    PING[UptimeRobot 5 min y cron-job.org 10 min<br/>pings a /health que reducen<br/>la suspensión por inactividad] -.-> API
    CI[GitHub Actions<br/>pytest y pruebas JS, cobertura mínima 60 %<br/>comprueba el código, no despliega] -.-> API
    REND[Despliegue manual en Render<br/>desde main] -.-> API
    MON[Monitorización<br/>logging, /health con ciclo automático,<br/>seguimiento con frescura y cobertura] -.-> DQ
    MON -.-> EMIT
    MON -.-> API
    classDef src fill:#FFFFFF,stroke:#3B5B8C,stroke-width:2px,color:#1B2A41
    classDef proc fill:#FFF4D6,stroke:#B7791F,color:#1B2A41
    classDef store fill:#E3F0FF,stroke:#3B5B8C,color:#1B2A41
    classDef qual fill:#FFE8D6,stroke:#C05621,color:#1B2A41
    classDef logic fill:#FDE2E4,stroke:#B83280,color:#1B2A41
    classDef use fill:#EADCF8,stroke:#6B46C1,color:#1B2A41
    classDef ctl fill:#E6F4EA,stroke:#2F855A,color:#1B2A41,stroke-dasharray:4 3
    class GFZ,NOAA,OMNI src
    class DL,LIVE,FEAT,TRAIN proc
    class RAW,ART,AUD store
    class DQ,FALL qual
    class EMIT,GROQ,API logic
    class DASH,USER use
    class AUTO,PING,CI,REND,MON ctl
```

Es el mismo diagrama que el del README y el de la presentación. Las etiquetas Bronze, Silver y Gold son conceptuales: la tabla siguiente dice qué carpeta corresponde a cada una.

Zonas de datos. Son carpetas con una función y una política distintas, no una arquitectura medallion completa: no hay almacenamiento duradero externo ni reproceso automático del histórico. Lo que sí permite la reproducción es que el raw se puede volver a descargar y se verifica por hash; si la fuente cambió, el manifiesto delata la diferencia, aunque no restaura el archivo anterior.

| Zona | Contenido | Dónde | Política |
| --- | --- | --- | --- |
| Raw (Bronze) | Archivos GFZ y OMNI tal como se descargan | `data/raw/` | Se vuelven a descargar en cada entrenamiento o build; `manifiesto.json` guarda el sha256 de las 54 fuentes y `scripts/manifiesto.py verificar` falla si alguna difiere. Si la fuente original cambia, se detecta la diferencia, pero no se recupera el archivo anterior. |
| Procesada (Gold) | Modelos, métricas y evaluación. Las variables (Silver) se calculan en memoria en cada entrenamiento y en cada emisión; no se guardan | `data/processed/` | Se regenera con `train.py`, `evaluacion.py` y `scripts/entrenar_artefactos_mixtos.py` (sistema mixto y respaldo). El mixto y su respaldo llevan su sha256 en metadatos y un hash distinto invalida el artefacto antes de deserializarlo; el histórico y el de clase se validan por tipo y entradas al cargar, y su sha256 queda registrado. |
| Servicio (Gold) | Una emisión por archivo JSON y una o varias revisiones de observación por bloque | `data/processed/predicciones/` | Escritura atómica (archivo temporal y reemplazo), retención de 90 días por defecto (`KP_RETENCION_DIAS`), poda al escribir. En Render Free el disco es efímero: el registro se pierde al reiniciar (ver sección 6). |

En el lote el enfoque es ELT: los datos se guardan primero tal cual y se transforman después, de modo que los modelos y la evaluación se pueden regenerar desde el raw.

Batch y streaming:

| Componente | Modo | Motivo |
| --- | --- | --- |
| Descarga, entrenamiento y evaluación | Batch bajo demanda | El histórico cambia poco (GFZ revisa su archivo) y el modelo no se reentrena en producción. |
| Emisión del pronóstico | Micro-batch cada tres horas | La decisión se toma una vez por bloque de tres horas; aunque NOAA publica cada minuto, la emisión solo consume la ventana ya cerrada [B−9 h, B−3 h). |
| Observación del Kp real | Tras cerrar cada bloque | Solo existe cuando el bloque termina. Se revisa cuando GFZ pasa de provisional a definitivo. |
| Viento solar NOAA | Consulta de series de un minuto en cada emisión | Se agrega a la ventana [B−9 h, B−3 h). |

La pestaña Evaluación incluye, bajo las métricas, una franja discreta «Sistema servido» con las métricas del sistema mixto del Directo (informe congelado `informes/evaluacion_servido.json`, servido por `/api/evaluacion-servido`, con aviso si sus hashes no coinciden con los artefactos cargados). Es una lectura del informe: no recalcula ni cambia el modelo.

## 3. Modelo de datos del registro

Es un modelo simple y suficiente para evaluar el sistema: un hecho de emisión y un hecho de observación por bloque (con posibles revisiones de observación), con la versión del modelo en cada emisión para poder comparar versiones.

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
        string estado "emitido (las abstenciones van a abstenciones/, aparte)"
        string motivo
        json entradas
        json mediciones "inicio, fin, kp, calidad"
    }
    OBSERVACION {
        float kp_observado
        string calidad "pre o def"
        timestamp recepcion
    }
```

`auditoria_id` no es un campo dentro del JSON: es el nombre del archivo y se recupera de ahí. Los errores absoluto y de persistencia tampoco se guardan: se calculan al cruzar emisión y observación (`con_observacion` en `registros.py`), así que pertenecen a la comparación, no a la observación almacenada.

Granularidad: una fila por emisión y una por revisión de observación. Si hay varias emisiones para el mismo bloque se conservan todas y el seguimiento cuenta la primera de cada versión de modelo. El valor definitivo (`def`) prevalece sobre el provisional (`pre`).

### Proyección analítica en estrella

Si el registro pasara a una base de datos, el modelo de arriba se leería así: una tabla de hechos de emisión con sus métricas de error, rodeada de las dimensiones bloque, modelo y fuente.

| Tabla | Tipo | Contenido |
| --- | --- | --- |
| `FACT_EMISION` | Hecho | Una fila por emisión: Kp previsto, persistencia, Kp observado, error absoluto y del baseline, anticipación, estado y motivo. |
| `DIM_BLOQUE` | Dimensión | Inicio y fin UTC del bloque objetivo. |
| `DIM_MODELO` | Dimensión | sha256, modo (mixto o respaldo) y corte de decisión. |
| `DIM_FUENTE` | Dimensión | GFZ, NOAA o OMNI, con recepción; la calidad `pre` o `def` es una distinción propia de GFZ. |

La versión del modelo viaja en cada emisión para poder comparar versiones y explicar una falsa alarma a posteriori. Hoy esa información está en los JSON del registro, no en tablas.

## 4. Flujo de control

| Función | Cómo se resuelve | Módulo |
| --- | --- | --- |
| Planificación | Tarea de fondo de FastAPI (`KP_EMISION_AUTO=1`) que espera al cierre de cada bloque UTC y suma 90 s para dar margen a GFZ. | `web.py` |
| Reintentos | Hasta 5 reintentos con 2 min entre ellos. Después espera al siguiente cierre; un fallo no detiene el ciclo. | `web.py` |
| Dependencias | El modelo de clase infiere con tres bloques cerrados válidos (retardos de 2, 3 y 4 bloques); el sistema mixto exige nueve retardos de Kp (de 6 h a 168 h) y su ventana de viento, y si esta falta degrada al respaldo solo Kp. | `operativo.py` (Kp de GFZ) y `operativo_tormentas.py` (sistema mixto) |
| Calidad y rechazo | Marcas UTC de tres horas, valores finitos entre 0 y 9, una fila por bloque. NOAA: calidad válida, `active=true`, un índice por minuto y satélite (los minutos ambiguos se descartan; pueden intervenir satélites distintos en minutos distintos), sin duplicados idénticos ni futuro. Si falla la descarga o la validación del Kp no se emite: la API devuelve `sin_pronostico` con motivo (`fuente_no_disponible`, `datos_caducados`, `datos_incompletos`, `modelo_no_disponible`, `reloj_inconsistente`, `inferencia_invalida`, `cambio_bloque`). Si solo falla el viento, se emite con el respaldo declarado (fila siguiente). | `fuentes.py`, `operativo.py` |
| Degradación controlada | Si el viento en vivo llega incompleto, emite con el modelo de respaldo solo Kp y lo declara en el registro. | `operativo_tormentas.py` |
| Registro y deduplicación | Escritura atómica, identificador único por emisión y modelo verificado por hash (mixto y respaldo, antes de deserializar). La emisión automática es idempotente por bloque y versión (`existe_emision`: no guarda otra si ya hay una automática). Las emisiones manuales sí registran cada una, y el seguimiento cuenta solo la primera emisión de cada bloque y versión. Las emisiones con estado `emitido` van a `directo/`. Las respuestas `sin_pronostico` se guardan aparte en `abstenciones/` con su motivo (`guardar_abstencion`: la automática guarda cada intento; la manual repetida con el mismo bloque y motivo no se duplica), no afectan al seguimiento ni a la cobertura, y `/api/seguimiento` devuelve su recuento por motivo y las más recientes (de todos los modelos, aunque se filtre `?modelo=`; el registro es de mejor esfuerzo: un fallo de escritura no rompe la emisión y no se informa). La idempotencia es secuencial: la comprobación de existencia y la escritura son pasos separados, así que dos instancias solapadas con almacenamiento compartido podrían guardar la misma emisión (no se ha observado). Tras un reinicio con disco efímero el servidor puede volver a emitir el bloque en curso y el historial previo se pierde. | `registros.py`, `web.py` |
| Recuperación | Los datos raw y los hashes permiten regenerar los artefactos con `scripts/entrenar_artefactos_mixtos.py`, que verifica el manifiesto y termina con error si algo difiere. | `scripts/` |
| Monitorización | `GET /health` comprueba el sistema mixto (el modelo principal de la aplicación): el estado solo es `ok` si está cargado con sus dos componentes; también informa por separado de los modelos histórico y de clase, y `/api/modelos` detalla la disponibilidad de cada uno. Una línea de log por petición con `request_id`, ruta, código y duración. UptimeRobot (5 min) y cron-job.org (10 min) hacen ping a `/health`; su configuración está en sus paneles, fuera del repositorio. | `web.py` |
| Resumen con IA | Tras cada emisión, `GET /api/pronosticos/{id}/resumen` pide a Groq (plan gratuito) un texto con contexto cerrado, 8 s de presupuesto y una sola llamada; cachea una generación por pronóstico y bloque. Si Groq falla, no hay clave o el texto trae cifras o afirma una alerta confirmada, se muestra la plantilla local y se etiqueta. El Kp nunca depende de este paso. | `resumen.py`, `ai_client.py` |
| Integración continua | GitHub Actions ejecuta las pruebas offline con cobertura mínima del 60 %. | `.github/workflows/ci.yml` |

## 5. Flujo de negocio

```mermaid
flowchart LR
    A["Bloque UTC cerrado"] --> B["Kp previsto del siguiente bloque"]
    B --> C{"Previsión ≥ 4"}
    C -->|"no"| D["Sin indicación de riesgo en la web"]
    C -->|"sí"| E["Zona de riesgo con rango real de validación"]
    E --> F["El operador decide vigilar su enlace, receptor o vehículo"]
    B --> G["Registro y observación posterior"]
    G --> H["Error frente a persistencia: seguimiento"]
    H --> I["Evidencia para mantener o cambiar el modelo"]
```

Tres umbrales distintos. La línea de zona de riesgo de la web está fijada en Kp previsto 4 (`RANGOS_RIESGO` en `monitor.js`, tabla fija calibrada a mano con la validación 2024-2025) y muestra el rango de Kp observado en esa validación para cada tramo. El corte de detección de tormentas del modelo (4,1 con viento y 3,9 sin viento en el artefacto canónico) se eligió maximizando el F1 en validación 2024-2025, no en 2026 (README, corte de decisión). El inicio físico de tormenta es Kp ≥ 5, independiente de los dos anteriores. Con el artefacto del entorno anterior (corte 4,3, ya sustituido) la evaluación de 2026 daba 30 tormentas detectadas, 26 falsas alarmas y 60 omitidas. Con el artefacto canónico servido (corte 4,1), enero a octubre de 2026 da 35 detectadas, 39 falsas alarmas y 55 omitidas: precisión del 47 % y recall del 39 %. No se ha cuantificado el coste real de una falsa alarma frente a una omisión para un operador concreto, porque depende de su servicio. Con ese dato el corte se movería hacia más recall o más precisión; hoy el corte es un criterio estadístico (F1 máximo en validación), no una optimización del coste operativo.

Límite que se declara: el modelo reduce el MAE frente a la persistencia (0,728 frente a 0,854, enero a octubre de 2026, con los artefactos servidos) pero detecta una parte de las tormentas, no todas (enero a octubre de 2026: 35 de 90 bloques de tormenta, con 39 falsas alarmas). Por eso la web habla de zona de riesgo y no de alerta de tormenta, y que la línea no aparezca no demuestra ausencia de tormenta. El año 2026 ya se había consultado en estudios previos, así que no es un test intacto.

## 6. Qué no existe, por qué y cuándo haría falta

El volumen es una emisión cada tres horas (ocho al día) de una sola variable, con un flujo de ejecución sencillo aunque intervengan varias fuentes. A esa escala un orquestador, un bus de eventos o un lakehouse añadirían coste operativo sin mejorar el resultado, y el proyecto debía funcionar en capa gratuita. Por eso se eligió un servicio único con tarea de fondo. Pasarían a ser necesarios con varias fuentes con dependencias entre sí, varios modelos en producción o más de un consumidor del resultado.

Se indica para que el diseño no se confunda con lo implementado.

- No hay tabla de cuarentena ni reproceso de registros rechazados: un dato inválido deja la emisión sin pronóstico y con motivo, y el siguiente cierre vuelve a intentarlo.
- No hay orquestador (Airflow, Dagster): la planificación es una tarea del propio servidor, adecuada para un flujo sencillo con varias fuentes y un ciclo de tres horas. Con fuentes con dependencias entre sí se pasaría a un orquestador con reintentos y backfill.
- El registro son archivos JSON en disco efímero (Render Free). Si el proceso se reinicia, el registro se pierde y no se recuperan emisiones omitidas. En producción iría a una base de datos con una tabla de hechos de emisiones y otra de observaciones, como en el modelo de la sección 3.
- No hay alertas externas (correo o mensajería) cuando fallan varias emisiones seguidas. Hoy la señal es `/health`, los logs y el seguimiento.
- La equivalencia entre el viento de OMNI (entrenamiento) y el de NOAA en tiempo real no está validada. Se declara como pendiente.
