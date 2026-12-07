# Monitor Kp: Proyecto I, II y III

- [Proyecto I: carga y calidad de datos](#proyecto-i-carga-y-calidad-de-datos)
- [Proyecto II: pronóstico geomagnético](#proyecto-ii-pron%C3%B3stico-geomagn%C3%A9tico)
- [Proyecto III: aplicación, arranque y demo](#proyecto-iii-aplicaci%C3%B3n-de-pron%C3%B3stico-geomagn%C3%A9tico)

El producto entregado es **Monitor Kp**, con el sistema mixto de Kp y viento solar y respaldo de Kp ampliado cuando falta viento. El modelo de clase se conserva como referencia accesible por API.

## Resumen de 2 minutos (Proyecto III)

**Monitor Kp** pronostica el índice geomagnético Kp del próximo bloque de tres horas UTC y lo muestra en una web con datos reales.

- **Aplicación en producción:** [pronostico-geomagnetico.onrender.com](https://pronostico-geomagnetico.onrender.com) ([salud](https://pronostico-geomagnetico.onrender.com/health)).
- **Versión entregada y evidencia:** rama `main`; su ejecución de [CI](https://github.com/AlvaroPRuiiz/pronostico-geomagnetico/actions) corre en cada push y pull request. La instancia en producción publica la versión y los hashes de los modelos que sirve en [`/api/modelos`](https://pronostico-geomagnetico.onrender.com/api/modelos), que coinciden con `manifiesto.json`. No se escribe aquí el SHA del último commit porque cambiaría al guardarlo.
- **Tres cifras que no se mezclan:** (1) modelo de clase, referencia: MAE 0,808 en GFZ enero–septiembre 2026 (83 tormentas); (2) sistema mixto servido, evaluación retrospectiva enero–octubre 2026: MAE 0,728 frente a 0,854 de la persistencia (el Kp del bloque que empieza 6 h antes del objetivo), con 35 de 90 bloques de tormenta detectados, 55 omitidos y 39 falsas alarmas, y 2026 no es una prueba independiente; (3) seguimiento en vivo de la web: registro local de emisiones y observaciones que se incorporan después, efímero en Render Free, que no se presenta como rendimiento medido.
- **Reproducción:** la ruta que reproduce los hashes de `manifiesto.json` es Docker o el entorno con `requirements-lock.txt` (Python 3.12); `requirements.txt` es el de desarrollo y el de la CI.
- **Arranque local:** [Arranque local](#arranque-local) (descargar datos, artefactos mixtos, `train`, evaluación y `uvicorn`).
- **Flujo:** datos GFZ, NASA OMNI y NOAA SWPC (viento en vivo) → validación y variables → modelo sklearn → API FastAPI → web de monitorización → Render.

| Requisito del enunciado | Dónde está |
| --- | --- |
| Arquitectura modular y README | `src/pronostico_geomagnetico/` y este documento |
| Datos reales | [Datos](#datos) y [Contrato temporal y fuentes](#contrato-temporal-y-fuentes) |
| Modelo sklearn e IA (resumen en vivo con Groq, plantilla local si falla) | [Proyecto II](#proyecto-ii-pronóstico-geomagnético), `ai_client.py` y `resumen.py` |
| Declaración de uso de IA | [AI_USAGE.md](AI_USAGE.md) |
| Tests y CI | [Tests y CI](#tests-y-ci) |
| Web y API sobre el backend real | [Arquitectura](#arquitectura) y [Verificación y evidencia](#verificación-y-evidencia) |
| Despliegue | [Operación y despliegue](#operación-y-despliegue) |
| Entrenar, inferir y arrancar | [Arranque local](#arranque-local) |

## Por qué vigilar el Kp

La magnetosfera es el entorno dominado por el campo magnético de la Tierra.
Actúa como un escudo frente a gran parte de las partículas del Sol, pero no es
una barrera perfecta. Las variaciones del viento solar pueden perturbarla y
alterar redes eléctricas, satélites, navegación y radio. Ese es el motivo del
proyecto: estimar cuánto se perturba el campo y comparar la estimación con lo
que realmente se observa. [NASA: la magnetosfera y su protección](https://science.nasa.gov/earth/earths-magnetosphere-protecting-our-planet-from-harmful-space-energy/).

Kp es un índice planetario de 0 a 9 calculado por bloques de tres horas, no una
medida de daño local. NOAA sitúa el inicio de tormenta en Kp 5. Sus efectos son
**posibles**, no consecuencias seguras para cada instalación o lugar.

| Kp de referencia | Escala NOAA | Red eléctrica | Satélites | Navegación, radio y auroras |
| --- | --- | --- | --- | --- |
| 0–4 | Sin nivel G de tormenta | Esta escala no asigna efectos de tormenta. | No implica ausencia de otros riesgos espaciales. | Kp por sí solo no garantiza condiciones locales ni visibilidad de auroras. |
| 5 | G1, menor | Fluctuaciones débiles. | Posible impacto menor en operaciones. | Auroras habituales en latitudes altas. NOAA no atribuye en G1 fallos generales de GPS o radio. |
| 6 | G2, moderada | Alarmas de voltaje en latitudes altas; tormentas prolongadas pueden dañar transformadores. | Pueden requerirse correcciones de orientación; cambios de rozamiento afectan a la predicción orbital. | La radio HF puede debilitarse en latitudes altas; auroras hasta unos 55° de latitud geomagnética. |
| 7 | G3, fuerte | Pueden requerirse correcciones de voltaje y producirse falsas alarmas en protecciones. | Carga superficial, mayor rozamiento en órbitas bajas y posibles correcciones de orientación. | Problemas intermitentes de navegación por satélite y radio de baja frecuencia, HF intermitente; auroras hasta unos 50° geomagnéticos. |
| 8, incluido 9− | G4, severa | Problemas extendidos de control de voltaje y desconexiones erróneas de protecciones. | Carga superficial y problemas de seguimiento u orientación. | Navegación por satélite degradada durante horas, HF esporádica y radio de baja frecuencia alterada; auroras hasta unos 45° geomagnéticos. |
| 9 | G5, extrema | Posible colapso de algunas redes, apagones y daños en transformadores. | Carga superficial extensa y problemas de orientación, enlace y seguimiento. | HF imposible en muchas zonas durante uno o dos días, navegación por satélite degradada durante días y radio de baja frecuencia interrumpida durante horas; auroras observadas hasta unos 40° geomagnéticos. |

Fuente: [NOAA SWPC, escalas de tormentas geomagnéticas G1–G5](https://www.swpc.noaa.gov/noaa-scales-explanation),
consultada el 30 de noviembre de 2026. La notación 9− equivale a 8⅔ y NOAA la
incluye en G4. No se deben redondear tercios de Kp para cambiar de categoría.
Las escalas de radiación solar S y apagones de radio R son diferentes; no se
deducen de este Kp. La aplicación es una estimación académica, no una alerta
operativa ni una recomendación para maniobrar satélites o redes eléctricas.

### Usuario, decisión y coste de equivocarse

**Usuario.** Un operador de comunicaciones HF, navegación por satélite (GNSS) u operaciones espaciales que quiere saber con antelación si el próximo bloque de tres horas UTC entra en zona de riesgo.

**Decisión.** Vigilar o no el siguiente bloque. La web muestra el Kp previsto y, desde Kp 4, una zona de riesgo con un rango fijo. El monitor no emite alertas ni da órdenes: la decisión es del usuario.

**Coste de cada error.** Omitir una tormenta (Kp ≥ 5) significa llegar sin preparación a un bloque con efectos posibles (ver tabla anterior). Una falsa alarma significa vigilar sin necesidad. Para quien opera estos servicios, lo primero suele costar más que lo segundo. Este proyecto no mide esos costes con datos reales: no sustituye a un análisis de coste del operador.

**Lo que hace hoy el sistema en esa balanza.** En enero-octubre 2026 (2.432 bloques, 90 tormentas), el sistema servido acertó 35 tormentas, dio 39 falsas alarmas y omitió 55 (cifras de la tabla de [Resultados y límites de la medida](#resultados-y-límites-de-la-medida)). Omite más de la mitad de las tormentas, por eso se presenta como apoyo a la vigilancia y no como detector fiable.

**Metas medibles del proyecto.** (1) Error medio (MAE) menor que el de persistencia: 0,728 frente a 0,854 en ese periodo. (2) Emitir tras cada cierre de bloque sin intervención y mostrar su cobertura en la sección Seguimiento. (3) Que cada previsión pueda compararse con el Kp observado cuando GFZ lo publica. No se fija una meta de recall: la detección frente a persistencia es no concluyente.

## Proyecto I: carga y calidad de datos

Este proyecto reúne el pipeline de ventas del curso y otro con datos de NASA OMNI. En ambos cargo y valido los datos, calculo métricas y guardo los resultados desde la terminal. Elegí OMNI por mi interés en una futura predicción de Kp; aquí trabajo con la calidad de los datos.

### Organización

El código está en `src/ventas_app/` y `src/pronostico_geomagnetico/`, y sus pruebas en `tests/ventas/` y `tests/geomagnetico/`. Los datasets se descargan en `data/` (excluida de Git) y los notebooks en `notebooks/`.

En ventas utilizo `SalesRepository` y `CsvSalesRepository`, siguiendo el ejemplo de clase. Los principios SOLID aplicados están explicados en [DESIGN.md](src/ventas_app/DESIGN.md).

### Ejecución

Desde la raíz del repositorio, con Python 3.12:

```bash
python -m pip install -r requirements.txt
python scripts/download_data.py
python -m src.ventas_app.cli --input data/ventas.csv --output data/processed/ventas_validas.csv
python -m src.pronostico_geomagnetico.cli --input data/raw/omni2_2000.dat --output data/processed/metrics_2000.json
```

Ventas genera el CSV limpio, `calidad_datos.json` con recuentos e importe total y `metricas_ventas.json` con importe por región, los tres productos con mayor importe y clientes recurrentes.

OMNI genera un JSON con total de filas, filas completas e incompletas y porcentaje de completas, considerando Bz, densidad de protones, velocidad del viento solar y Kp. Para abrir los notebooks hace falta Jupyter.

### Validación

- **Ventas:** unidades y precio numéricos y mayores que cero. Se separan las filas inválidas y se calcula el importe de las válidas. El CSV del curso tiene **140 válidas y 10 inválidas**.
- **OMNI:** 55 columnas, fecha y hora válidas, años bisiestos y ausencia de instantes duplicados. Los códigos de datos ausentes se convierten a `NaN` en las cuatro variables seleccionadas.

Ambas aplicaciones utilizan excepciones propias para los errores de carga y validación.

### Datos

Ventas procede de `3_automatizacion_e_ia/Datos/ventas.csv` del repositorio del curso.

OMNI procede de NASA/GSFC SPDF: [documentación](https://omniweb.gsfc.nasa.gov/html/ow_data.html), [archivo de 2000](https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2_2000.dat) y [condiciones de citación](https://omniweb.gsfc.nasa.gov/html/citing.html). Se pide reconocer OMNIWeb y citar *OMNI Hourly Data*, DOI `10.48322/1shr-ht18`, con fecha de acceso. La licencia del código no se aplica automáticamente al dataset.

Fecha de descarga original: aproximadamente entre el 5 y el 7 de octubre de 2026.

El script descarga el archivo completo `data/raw/omni2_2000.dat`: **8784 filas y 55 columnas**, con los registros horarios del año 2000. Ocupa unos 2,9 MB y cumple el tamaño indicado en clase. Todos los datasets y resultados generados quedan excluidos de Git. El script también descarga el CSV de ventas desde una versión fija del repositorio del curso.


## Proyecto II: pronóstico geomagnético

**Versión entregada:** tag `p-ii-entregado`. Lo descrito aquí sobre el cliente con reintentos, el modo `groq` y las métricas de `train.py` son mejoras posteriores, del Proyecto III.

El modelo estima el Kp del siguiente bloque de tres horas UTC. Usa las
medias de Bz, densidad de protones y velocidad del viento solar de las
tres horas previas a la emisión. El Kp del bloque pronosticado se usa
como etiqueta en entrenamiento y evaluación.

Desde la raíz del repositorio, con el entorno virtual activo:

```bash
python -m pip install -r requirements.txt
python scripts/download_data.py --omni-years 2000 2025
python -m src.pronostico_geomagnetico.train
python -m src.pronostico_geomagnetico.predict --input data/raw/omni2_2023.dat --model data/processed/modelo_kp.joblib --emision "2024-01-01 00:00" --provider mock
```

La configuración del modelo se eligió en validación (2022–2023).
El Boosting final se entrenó con 2000–2023 y se evaluó en 2024–2025.
El test comparó los tres métodos sobre 5.703 emisiones, de las cuales
249 tenían Kp observado ≥ 5.

| Método | MAE global | MAE con Kp ≥ 5 |
| --- | ---: | ---: |
| Persistencia | 0,863 | 1,551 |
| Regresión lineal | 0,745 | 1,780 |
| Gradient Boosting | 0,675 | 1,335 |

La persistencia de esta tabla usa el Kp del bloque que empieza 6 h antes del
objetivo (el Kp disponible con el margen de publicación de GFZ). La evaluación
es retrospectiva sobre OMNI. Atención: `metricas_entrenamiento.json` (`train.py`)
usa otra persistencia más favorable, el Kp del bloque inmediatamente anterior
(B−3 h), y da MAE 0,669 frente a 0,675 del Boosting. Son dos baselines distintos
sobre los mismos años: frente a B−6 h el Boosting gana (0,675 frente a 0,863);
frente a B−3 h no gana. No son la misma comparación.

Scikit-learn calcula el Kp. El cliente de IA recibe el resultado y el
intervalo para redactar un resumen. El modo `mock`, usado en los tests,
devuelve la instrucción recibida sin llamar a la API. El modo `hf` usa Hugging Face Inference Providers con `openai/gpt-oss-20b`, pero con un token gratuito devolvió `402 Payment Required`. El modo `groq` usa la capa gratuita de Groq y sí se probó con una llamada real (detalle en el párrafo siguiente).

El cliente (`ai_client.py`) llama al proveedor con timeout de 30 s y hasta 3 intentos con espera creciente, y solo reintenta fallos transitorios (red, tiempo agotado, HTTP 408, 429 y 5xx); un 401 o 402 falla a la primera. Los errores y los logs nombran al proveedor real (Hugging Face o Groq). Rechaza respuestas vacías o de solo espacios. Si falla, lanza `AIClientError`.

**Resumen en vivo (Groq).** La web pide `GET /api/pronosticos/{id}/resumen` tras mostrar el pronóstico. `resumen.py` pasa a Groq un contexto cerrado (Kp previsto, bloque UTC, modelo, modo sin viento, umbrales 4 y 5) con un presupuesto de 8 s y una sola llamada, sin reintento; el Kp lo calcula siempre scikit-learn. El encabezado (Kp, bloque, riesgo) es una plantilla determinista y Groq solo añade una explicación sin cifras; si su texto trae cifras o afirma una alerta confirmada, si Groq falla, tarda o falta `GROQ_API_KEY`, la web muestra una plantilla local determinista y lo indica. Hay una generación por pronóstico y bloque (caché), no por visitante. La web lo etiqueta como «generado con IA: Groq» o «texto de plantilla local, sin IA». Los tests usan un cliente simulado y no llaman a la red. `predict.py` registra el error y muestra el Kp igualmente, porque el valor lo calcula sklearn. El modelo se cambia con `HF_MODEL` (ver `.env.example`) y el nivel de registro con `LOG_LEVEL`. Los mensajes de estado y los errores van por `logging`; `print` queda solo para el resultado que la CLI muestra al usuario (el Kp de `predict.py` y el resumen de `evaluacion.py`). Los tests usan un cliente simulado. Proveedor `groq` (`--provider groq`): usa la capa gratuita de Groq con `GROQ_API_KEY` y el modelo de `GROQ_MODEL` (por defecto `openai/gpt-oss-120b`), ambos en `.env`. Llamada real: el 4 de diciembre de 2026 respondió con ese modelo. Hugging Face (`openai/gpt-oss-20b`) devolvió `402 Payment Required` en la misma fecha con un token gratuito, por eso la llamada real se hizo con Groq. `pytest -m groq_real` repite la llamada y se salta si no hay `GROQ_API_KEY`.

`train.py` es el único que escribe artefactos: guarda el Joblib y, tras entrenar con 2000–2023, evalúa en 2024–2025 frente a la persistencia de B−3 h (la del bloque inmediatamente anterior, más exigente que la B−6 h de la tabla anterior) y escribe `data/processed/metricas_entrenamiento.json`. `predict.py` solo lee el modelo. Ese JSON describe el modelo del Proyecto II; no sustituye a la evaluación operativa de Monitor Kp.

El cliente utiliza la tarea `chat_completion`. En GitHub Actions se ejecuta con el proveedor `mock`, sin credenciales ni llamadas externas.

Los datos horarios de NASA OMNI están identificados como CC0 1.0 en su
[ficha de metadatos](https://spase-metadata.org/NASA/NumericalData/OMNI/PT1H).

## Proyecto III: aplicación de pronóstico geomagnético

**Monitor Kp** estima el Kp del próximo bloque UTC completo con el sistema mixto descrito en [Comparación de modelos](#comparaci%C3%B3n-de-modelos). El modelo de clase usa tres índices Kp de GFZ y se conserva como referencia. Muestra una evaluación retrospectiva con sus referencias. Kp caracteriza la perturbación geomagnética a escala planetaria. Aporta contexto para vigilar comunicaciones HF, navegación GNSS y operaciones espaciales. Evaluar un enlace, receptor o vehículo concreto requiere información adicional. [Enunciado](https://github.com/dmartincc/dsia-26-27/blob/main/proyectos/proyecto_iii/README.md) · [Plantilla E2E de clase](https://github.com/dmartincc/dsia-26-27/tree/main/4_desarrollo_end_to_end/plantilla_proyecto) · [Escalas NOAA](https://www.swpc.noaa.gov/noaa-scales-explanation).

### Arranque local

Desde la raíz del checkout, con Python 3.12. PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe scripts/download_data.py --omni-years 2000 2025
$env:OMP_NUM_THREADS = '2'
.\.venv\Scripts\python.exe scripts/entrenar_artefactos_mixtos.py
.\.venv\Scripts\python.exe -m src.pronostico_geomagnetico.train
.\.venv\Scripts\python.exe -m src.pronostico_geomagnetico.evaluacion --descargar
.\.venv\Scripts\python.exe -m uvicorn src.pronostico_geomagnetico.web:crear_app --factory --host 127.0.0.1 --port 8013
```

Si GFZ actualiza el fichero definitivo de Kp de 2026 después de la fecha de `manifiesto.json`, el paso `entrenar_artefactos_mixtos.py` termina con `BUILD FALLIDO` porque los hashes ya no coinciden. Para reproducir sin esa comprobación, solo en experimentos, añade `--sin-verificar`; el artefacto entregado es el del manifiesto.

En Linux y macOS usa `.venv/bin/python` y `export OMP_NUM_THREADS=2`. Abre [Monitor Kp](http://127.0.0.1:8013), [API](http://127.0.0.1:8013/docs) o [salud](http://127.0.0.1:8013/health). Las rutas son configurables en `.env` a partir de `.env.example`. La instalación, las descargas y el entrenamiento se hacen explícitamente desde la CLI. `entrenar_artefactos_mixtos.py` descarga sus propios datos (unos 75 MB) y entrena el sistema mixto con viento y su respaldo, el modelo que sirve la web por defecto; sin ese paso la emisión mixta se abstiene. `train` genera el histórico OMNI2 y `evaluacion` el modelo de clase y el informe. El servidor carga los cuatro Joblib al arrancar. Usa artefactos generados localmente y de confianza. Los datos, modelos, informes y registros quedan en `data/`, fuera de Git. El arranque anterior sirve para desarrollo local; el despliegue gratuito se describe en [Operación y despliegue](#operación-y-despliegue).

### Docker (opcional)

Docker permite ejecutar Monitor Kp en local. El despliegue real sigue en Render.
La compilación descarga los datos públicos, genera los cuatro modelos y verifica los artefactos mixtos contra el manifiesto. Si falla la verificación o falta un modelo, la compilación se detiene.

```bash
docker build --progress=plain -t pronostico-geomagnetico:prueba .
docker run -d --rm --pull=never --name pronostico-geomagnetico-prueba-local -p 127.0.0.1:8013:8013 -e PORT=8013 pronostico-geomagnetico:prueba
```

Abre [Monitor Kp](http://127.0.0.1:8013). El contenedor usa un usuario sin privilegios y deja desactivada la emisión automática por defecto. Si necesitas claves, pásalas en tiempo de ejecución con `-e` o `--env-file`. Para detenerlo, ejecuta `docker stop pronostico-geomagnetico-prueba-local`.

Probado por Codex local en el equipo de Alvaro el 7 de diciembre de 2026: compilación, `/health`, `/api/modelos`, `POST /api/pronostico` y `scripts/smoke_test.sh` correctos. No se ha probado en Render ni en otro entorno. Si GFZ revisa los datos que fija `manifiesto.json`, la compilación se detiene en la verificación de hashes.

### Arquitectura

La vista completa por flujos (datos, control y negocio), el modelo de datos del registro, la separación batch y streaming y lo que no está implementado están en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md). El diagrama siguiente es el mismo en README, ARQUITECTURA, la presentación y el PDF: fuentes, ingesta, capas Bronze, Silver y Gold (etiquetas conceptuales, no una medallion completa), motor de decisión, servicio, frecuencias y vista de negocio.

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

Los botones consumen la API real, servida por la misma aplicación. Uvicorn registra accesos, fallos de proveedor y emisiones. El único mock generativo aparece etiquetado en el histórico. El cálculo numérico lo hace sklearn.

### Contrato temporal y fuentes

Sea **B** el inicio del siguiente múltiplo de tres horas UTC estrictamente posterior al comienzo de la consulta. El objetivo es `[B, B+3 h)`. En el modelo de clase, las tres entradas son los Kp de los bloques que empiezan a **B−6 h, B−9 h y B−12 h**, en ese orden. La ventana agregada de entrada es `[B−12 h, B−3 h)`. El bloque `[B−3 h, B)` sigue abierto durante la consulta y queda excluido. Por ejemplo, para el objetivo 21:00–00:00 UTC, se usan los bloques 15:00–18:00, 12:00–15:00 y 09:00–12:00 UTC. El modelo mixto que sirve la web usa nueve retardos de Kp (6, 9, 12, 15, 18, 21, 24, 36 y 168 h antes de B) y viento solar NOAA de las seis horas previas; el respaldo sin viento usa solo Kp pasado.

- **Medición y recepción.** La marca de GFZ indica el inicio de cada bloque de mediciones de observatorios terrestres. La aplicación registra su propia recepción del JSON, comprueba el cierre previo a esa recepción y conserva la calidad `pre` o `def`. Exige marcas UTC de tres horas, valores finitos entre 0 y 9 y una fila única por bloque. La edad se mide desde el cierre del último bloque válido recibido, con un máximo de tres horas para el diagnóstico de caducidad.
- **Emisión y anticipación.** La emisión se registra tras la inferencia y la anticipación es `B − emisión`. Si la consulta o el cálculo cruza el inicio, la respuesta pide actualizar para el siguiente bloque. Ante fuente inaccesible, datos incompatibles o caducados, huecos o artefacto ausente, la API devuelve un motivo y deja el Kp vacío.
- **Persistencia operativa.** Usa el Kp más reciente realmente disponible para esa emisión, del bloque cerrado que empieza en B−6 h. Queda guardado junto a las tres entradas, sus marcas, la fuente, la recepción, el objetivo, la emisión y el SHA-256 del modelo. El registro permite comparar ambos métodos con el mismo Kp observado. Si hay varias emisiones para un bloque, el seguimiento usa la primera de la versión del modelo cargada. Las observaciones se agregan tras el cierre y el sistema conserva sus revisiones con recepción y calidad. El valor definitivo prevalece.

| Fuente comprobada | Uso y motivo |
| --- | --- |
| API GFZ y archivo WDC con DOI | El mismo índice terrestre en operación y entrenamiento. WDC codifica tercios y se transforma a los tres decimales del JSON. GFZ fija el archivo nowcast tras revisiones y distribuye Kp definitivo. [API GFZ](https://kp.gfz.de/en/data) · [Archivo 10.5880/Kp.0001](https://doi.org/10.5880/Kp.0001) · [Metodología](https://doi.org/10.1029/2020SW002641). |
| NASA OMNI2 horario | Datos del modelo original, usados por la API de reproducción histórica, por la evaluación del Proyecto II y por el ajuste y la evaluación retrospectiva del sistema mixto experimental, sin pantalla propia en la web. Propaga y calibra viento de varias sondas antes de promediar en referencia terrestre. La última hora de su ventana retrospectiva cierra al inicio del objetivo. [NASA OMNI2, secciones 12–13](https://omniweb.gsfc.nasa.gov/omniweb/html/ow_data.html). |
| NOAA RTSW y Geospace | RTSW publica Bz GSM en nT, densidad de protones en cm⁻³ y velocidad en km/s en L1. Se usa para diagnóstico de calidad, satélites, edad y cobertura, y en vivo por la emisión automática y la manual del sistema mixto; se descartan duplicados conflictivos, medidas futuras y emparejamientos entre satélites distintos. Geospace estima la llegada a la frontera de su modelo y su equivalencia con OMNI2 no está validada. Los enlaces a doi.org y services.swpc.noaa.gov pueden responder 403 a clientes automáticos; en navegador funcionan. El 23 de noviembre a las 19:03 UTC, la última llegada estimada del producto largo era 20:04 UTC, antes del cierre requerido por OMNI2 a las 21:00 UTC. Los feeds RTSW actuales respondieron 200 y el antiguo `mag-1-day.json` devolvió 404. [Producto NOAA](https://www.spaceweather.gov/products/solar-wind) · [Aviso de migración](https://www.weather.gov/media/notification/pdf_2026/scn26-21_Data_Format_Changes_Impacting_SWPC_Products.pdf) · [Geospace](https://services.swpc.noaa.gov/products/geospace/). |

La API GFZ puede devolver un valor provisional que se recalcula con datos de estaciones recibidos más tarde. La aplicación consulta un Kp observado solo después de cerrar el bloque, muestra su calidad y conserva el Kp observado y el error cuando ya está disponible. [Descripción de publicación GFZ](https://datapub.gfz.de/download/10.5880.Kp.0001/kp_index_data_description_20210311.pdf).

### Entrenamiento y evaluación

Se conservó HistGradientBoostingRegressor con la configuración del Proyecto II. El nuevo estimador se ajustó con **5.840 bloques de 2021–2022**. Emplea nowcasts WDC revisados como entradas y Kp definitivo como etiqueta. Validación **2023** y evaluación separada **enero–septiembre de 2026**, con la configuración y el umbral fijos. El modelo operativo entregado es el artefacto evaluado. Los años **2024–2025** aparecen únicamente en el informe de la evaluación previa del Proyecto II. El último tramo de diciembre de 2025 aporta lags para los primeros bloques de 2026 y queda fuera del ajuste.

La persistencia retrospectiva usa B−6 h sobre el mismo conjunto de bloques que el modelo de cada periodo. Es una **aproximación de disponibilidad**: el archivo GFZ mensual guarda valores revisados, sin recibos históricos. La comparación con la persistencia efectivamente recibida empieza con el registro operativo. El Proyecto II usa su regla de tres horas tras el cierre y un modelo, fuentes y fechas diferentes.

**Modelo de clase (GFZ):** enero–septiembre de 2026, 83 bloques de tormenta. «—» en precisión: el modelo no predijo ninguna tormenta, así que no hay denominador (igual que en el panel).

| Periodo, cobertura y tormentas | Método | MAE | RMSE | R² | MAE Kp ≥ 5 | Precisión | Recall | F1 | VN / FP / FN / VP |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| GFZ 2023 · 2.920/2.920 (100 %) · 81 | Boosting | 0,816 | 1,057 | 0,331 | 2,590 | — | 0,000 | 0,000 | 2.839 / 0 / 81 / 0 |
| | Persistencia | 0,898 | 1,174 | 0,175 | 1,675 | 0,341 | 0,358 | 0,349 | 2.783 / 56 / 52 / 29 |
| GFZ ene–sep 2026 · 2.184/2.184 (100 %) · 83 | Boosting | 0,808 | 1,064 | 0,394 | 2,632 | — | 0,000 | 0,000 | 2.101 / 0 / 83 / 0 |
| | Persistencia | 0,862 | 1,131 | 0,315 | 1,723 | 0,341 | 0,349 | 0,345 | 2.045 / 56 / 54 / 29 |
| Proyecto II 2024–2025 · 5.703/5.848 (97,5 %) · 249 | Boosting OMNI | 0,675 | 0,891 | 0,588 | 1,335 | 0,763 | 0,349 | 0,479 | 5.427 / 27 / 162 / 87 |
| | Persistencia OMNI | 0,863 | 1,143 | 0,322 | 1,551 | 0,469 | 0,462 | 0,466 | 5.324 / 130 / 134 / 115 |

Tormenta observada y detectada equivalen a Kp ≥ 5 en sus respectivas series. VN, FP, FN y VP son verdaderos negativos, falsos positivos, falsos negativos y verdaderos positivos. La precisión se registra como 0 sin detecciones. El nuevo Boosting reduce el MAE global frente a la persistencia y falla las 83 tormentas de 2026 con ese umbral. La persistencia ofrece mejor desempeño en tormentas en las dos ventanas GFZ. El modelo de clase se presenta como estimación de Kp y seguimiento, sin alertas de tormenta.

`evaluacion.py` genera `data/processed/evaluacion.json` con métricas, bloques y hashes del modelo y de los archivos GFZ. También produce los CSV que alimentan la gráfica temporal y el diagrama observado–previsto con diagonal. La web incluye barras comparativas del MAE global y en tormentas, y la tabla de resultados completa. Puedes regenerar el informe con los archivos locales omitiendo `--descargar`. El histórico del Proyecto II requiere su Joblib y archivos NASA. Para provisionarlo desde cero: descargar los OMNI anuales en `data/raw/` y ejecutar `python -m src.pronostico_geomagnetico.train`, que escribe `data/processed/modelo_kp.joblib` con sus metadatos; el servidor lo carga al arrancar. La evaluación operativa informa emisiones, bloques únicos, pares y observaciones definitivas, y etiqueta como preliminar la comparación mientras haya menos de 30 pares.

### Verificación y evidencia

- **Emisión real del 23 de noviembre de 2026.** Edge solicitó el cálculo. GFZ llegó a las **19:26:31.776033 UTC** y el sistema emitió a las **19:26:31.844384 UTC** un **Kp 1,481598** para **21:00–00:00 UTC**, **1 h 33 min 28 s** antes del inicio. Entradas recibidas en orden del modelo **1,667 / 0,333 / 1,000**, todas provisionales. Persistencia registrada **1,667**. El bloque seguía abierto, por lo que había un bloque operativo único y cero pares con observación en esta verificación. Auditoría local `1710b1a9b66a45f1bde65d37144bf163`, modelo SHA-256 `3d8687cd71d2bec4266425261e591f8718ca100f3ec1323977d458f107b6e88d`.
- **Web con backend real.** Edge a **1440×960** y **390×844** comprobó la emisión, el selector de periodos, el detalle de la gráfica con cursor y teclado, la dispersión, la observación GFZ y los ocho bloques históricos del 2 de enero de 2025. No hubo desbordamiento horizontal de página en móvil. El primer valor histórico fue 3,54 frente a 3,30 en OMNI y 3,33 definitivo de GFZ.
- **Pruebas.** Consulta el recuento y los comandos vigentes en [Tests y CI](#tests-y-ci).

| API | Uso |
| --- | --- |
| `POST /api/pronostico` | Solicita, calcula y registra una emisión si las entradas son válidas. |
| `GET /api/seguimiento?dias=7` | Serie y métricas operativas según el registro local, más `abstenciones` (recuento por motivo y las más recientes, guardadas aparte en `abstenciones/`) y `frescura`: estado del servicio (`al_dia`, `en_ventana`, `retrasada` o `sin_datos`), bloque esperado, próxima emisión esperada, última emisión y última emisión automática. Cada emisión guarda su `origen` (`automatica` o `manual`). |
| `GET /api/pronosticos/{id}/resumen` | Resumen en lenguaje natural (Groq con plantilla local de respaldo, con etiqueta de origen). |
| `POST /api/pronosticos/{id}/observacion` | Incorpora o revisa el Kp GFZ del bloque cerrado. |
| `GET /api/observacion` | Consulta el último bloque cerrado, o uno concreto con `?bloque=…`. |
| `GET /api/kp-observado` | Serie de Kp observado de GFZ: `?desde=AAAA-MM-DD&dias=1..31` (7 por defecto); la usa el panel Observado. |
| `GET /api/evaluacion` y `GET /api/evaluacion/{periodo}?inicio=…&dias=7` | Métricas y serie retrospectiva. |
| `GET /api/evaluacion-servido` | Informe congelado del sistema mixto servido (ene–oct 2026) que alimenta la franja discreta «Sistema servido» del panel, con `estado` y `corresponde_modelo_cargado` (compara los hashes del informe con los artefactos cargados). Si el archivo falta o está roto devuelve `informe_no_disponible`. |
| `POST /api/historico?dia=2025-01-02` | Reproduce el modelo del Proyecto II (solo API, sin pantalla en la web). |
| `GET /api/viento` y `GET /health` | Diagnóstico NOAA y estado de los modelos. `/health` incluye `ciclo_automatico` (activo, último intento, último estado, última emisión; en memoria, se reinicia con el servicio). Responde 200 también en `degradado`: mira `estado`, no solo el código HTTP. |

### Tests y CI

```bash
node tests/js/auto_actualizacion.test.js
python -m pytest tests -m "not datasets and not groq_real" --cov=src.ventas_app --cov=src.pronostico_geomagnetico --cov-report=term-missing --cov-fail-under=60
```

Las pruebas usan datos en memoria, archivos temporales y los datasets descargados. Los tests no usan red, salvo `groq_real` (excluido de la CI y saltado sin clave); la descarga inicial sí la necesita. La orden offline de CI pasa **177 pruebas de Python** en local con Python 3.12 y excluye las marcadas como `datasets` y `groq_real`. También pasan las pruebas de JavaScript (refresco automático, texto de frescura y abstenciones, periodo reciente de evaluación y métricas sin casos). Las dependencias del modelo están fijadas en `requirements.txt` (desarrollo); para reproducir los hashes del manifiesto usa el entorno canónico completo de `requirements-lock.txt`. La cobertura de la batería offline es del 79,8 %.

El workflow `.github/workflows/ci.yml` comprueba ambas partes con Python 3.12 en pushes a `main` y pull requests, con cobertura mínima del 60 %.

[Ver Actions](https://github.com/AlvaroPRuiiz/pronostico-geomagnetico/actions) ·
![CI](https://github.com/AlvaroPRuiiz/pronostico-geomagnetico/actions/workflows/ci.yml/badge.svg)

### Guion de seis minutos

| Tiempo | Demo |
| --- | --- |
| 0:00–0:45 | Explicar Kp como índice planetario y su relevancia para telecomunicaciones, GNSS y operaciones espaciales. |
| 0:45–2:00 | La página calcula sola al abrirse y 90 s después de cada cierre de bloque UTC; el botón **Actualizar y pronosticar** fuerza una emisión. Leer recepción, ventana, emisión, objetivo y anticipación. Mostrar las entradas disponibles y el modo de emisión. Ante un hueco de publicación, mostrar el motivo y usar el registro de la última emisión, si existe. |
| 2:00–3:00 | Consultar el último Kp cerrado y mostrar la acción para incorporar observaciones de bloques emitidos, si ya cerraron. Explicar persistencia, revisiones y número real de pares. |
| 3:00–5:25 | Abrir **Evaluación GFZ 2026**, recorrer la serie y la dispersión, y comparar MAE global y detección de tormentas. Distinguir el archivo revisado de la evaluación operativa. |
| 5:25–6:00 | Mostrar `/health`, los checks de la PR y el empaquetado local. |


### Operación y despliegue

Configuración del 30 de noviembre de 2026. La web está en
[Monitor Kp en Render](https://pronostico-geomagnetico.onrender.com).
Se usan Render Free, UptimeRobot Free y cron-job.org, sin tarjeta ni planes de
pago. Es un despliegue académico, no un servicio con disponibilidad garantizada.

UptimeRobot y cron-job.org se configuran fuera del repositorio, en los paneles de esos servicios: el código no los crea ni los comprueba.

#### Emisión automática

| Componente | Decisión y motivo |
| --- | --- |
| Servidor (`web.py`) | `KP_EMISION_AUTO=1` inicia una tarea de fondo al arrancar FastAPI. Espera al siguiente cierre de bloque UTC de tres horas y añade 90 s para dar margen a la publicación de GFZ. Llama a la misma función `emitir()` que `POST /api/pronostico`, con las mismas validaciones y registro. No necesita una pestaña abierta. Es idempotente por bloque y versión: si ya existe una emisión automática para el bloque objetivo, no guarda otra (`ya_emitido`). Las emisiones manuales de la web no cuentan y se siguen guardando. Sin esa variable no arranca la tarea. |
| Reintentos del servidor | Ante datos aún no disponibles o un fallo puntual, espera 2 min entre intentos, con un máximo de 5 reintentos (6 intentos en total). Después vuelve al siguiente cierre. Un fallo no detiene el ciclo. Si el proceso se reinicia, espera al siguiente cierre; no recupera emisiones omitidas. |
| Navegador (`web_assets/monitor.js`) | Calcula al abrir la página y programa otra consulta 90 s después del siguiente cierre UTC. Si falla, reintenta cada 2 min hasta 5 veces y luego vuelve al ciclo normal. Al volver a una pestaña visible, comprueba si ya empezó el bloque mostrado y actualiza. Si hay una consulta en curso, una llamada automática se reprograma en lugar de cortar el ciclo. Los temporizadores del navegador pueden retrasarse en segundo plano; por eso la emisión sin pestaña depende del servidor. |
| Un solo proceso | Uvicorn se ejecuta sin `--workers`: cada proceso lanzaría su propia tarea automática. No se despliega un trabajador separado. |
| Emisiones repetidas | El servidor, una visita o el botón manual pueden emitir para el mismo objetivo. Se guardan registros separados; el seguimiento cuenta la primera emisión de cada bloque para la versión del modelo cargada. El ping no provoca inferencia. |

Los cierres son 00:00, 03:00, 06:00, 09:00, 12:00, 15:00, 18:00 y 21:00 UTC.
Por ejemplo, tras el cierre de las 21:00 UTC, el primer intento es a las
21:01:30 UTC y pronostica 00:00–03:00 UTC del día siguiente, de acuerdo con el
contrato temporal: se elige el siguiente bloque completo, no el que ya empezó.
No se garantiza emitir exactamente a esa hora si GFZ o el servicio fallan.

#### Ping de mantenimiento

Render Free duerme la aplicación tras 15 min sin tráfico entrante. Una tarea
interna no basta para evitarlo. Los dos servicios externos hacen peticiones
HTTP GET a `/health`, no al endpoint que calcula pronósticos.

| Servicio | Configuración y motivo |
| --- | --- |
| UptimeRobot Free | Monitor HTTP/S cada 5 min. Es el intervalo del plan gratuito y deja margen respecto a los 15 min de inactividad. |
| cron-job.org | Respaldo cada 10 min (`*/10 * * * *`, zona `Europe/Madrid`), habilitado y sin caducidad. Queda por debajo de los 15 min sin repetir la frecuencia del monitor principal. Timeout de 30 s. |

Un intervalo de 12 min también sería menor que 15, pero dejaría solo 3 min de
margen ante retrasos. Se mantienen 5 y 10 min para disponer de más margen y de
un segundo proveedor. Esto reduce el riesgo de sueño por inactividad; no evita
reinicios de Render ni garantiza disponibilidad si los monitores se retrasan o
fallan. Un arranque en frío puede tardar cerca de un minuto, más que el timeout
de cron-job.org. Este puede deshabilitar trabajos tras más de 25 fallos seguidos.

`/health` informa de la carga del modelo histórico, del operativo de clase y del sistema mixto, pero no consulta GFZ ni demuestra
que se haya emitido un pronóstico nuevo. Para comprobar el ciclo automático hay
que consultar `GET /api/seguimiento?dias=1` después del cierre y revisar la hora
de emisión, sin abrir la página ni llamar a `POST /api/pronostico` durante la prueba.

#### Prueba de humo, logs y reversión

Tras cada despliegue, la prueba de humo comprueba, solo con lecturas, que `/health` está en `ok`, que `/api/seguimiento` responde y que la página carga. No emite pronósticos. Termina con `OK` (código 0) o con un mensaje y código distinto de 0:

```bash
bash scripts/smoke_test.sh https://pronostico-geomagnetico.onrender.com
```

Cada petición deja una línea de log con `request_id`, método, ruta, código y milisegundos, sin cuerpo ni parámetros, y la respuesta lleva la cabecera `X-Request-ID`. Un fallo no previsto devuelve `500` con un mensaje genérico y ese `request_id`; la traza queda solo en el log. En Render los logs salen por la salida estándar y se buscan por `request_id`.

`/health` devuelve `estado` (`ok` o `degradado`) y `checks` con el estado de cada modelo. Responde siempre `200`, también cuando está degradado, para que el ping no cuente un modelo ausente como caída del proceso.

Si la prueba falla después de un despliegue:

1. En Render, abrir **Events**, elegir el despliegue anterior que funcionaba y pulsar **Rollback**.
2. Después, `git revert <commit>` y push, para que la rama desplegada vuelva a estar sana.
3. Repetir la prueba de humo y anotar aquí la versión activa.

Demo lista en tres comandos, con los datos ya descargados y los modelos entrenados (ver [Arranque local](#arranque-local)): `uvicorn src.pronostico_geomagnetico.web:crear_app --factory --port 8013`, luego `bash scripts/smoke_test.sh` y abrir `http://127.0.0.1:8013`.

#### Límites y mantenimiento

| Decisión | Consecuencia |
| --- | --- |
| Render Free, un servicio | El workspace comparte 750 h gratis por mes natural. Un servicio activo los 31 días consume 744 h, por lo que cabe si no hay otros servicios consumiendo ese cupo. Si se agota, se suspenden los servicios gratuitos hasta el mes siguiente. |
| Sin tarjeta | No se añade método de pago ni se contratan planes o extras. Al agotar el ancho de banda incluido, Render suspende los servicios gratuitos; al agotar minutos de compilación, bloquea nuevos builds y conserva la versión activa. Las condiciones y cuotas deben revisarse si cambia la configuración. |
| Disco efímero | El registro de emisiones y observaciones en `data/processed/predicciones` se pierde en cada reinicio, despliegue o apagado. Los pings no lo hacen persistente. No se ha añadido una base de datos externa ni un disco de pago. |
| Endpoints sin autenticación | Cualquiera con la URL puede solicitar inferencia y registrar una emisión mediante `POST /api/pronostico`, o incorporar una observación mediante `POST /api/pronosticos/{id}/observacion`. No hay control de acceso ni garantía frente a abuso; es una limitación aceptada para esta demo, no un diseño para producción. |
| Despliegue manual | La instancia actual usa la rama `main`. Si un push no inicia un despliegue, usar **Manual Deploy > Deploy latest commit** y comprobar el commit que queda activo. No se debe suponer que un push actualiza la web sin verificarlo en Render. En Render el ajuste Auto-Deploy figura «On Commit»: que el despliegue final sea manual es una práctica del autor, no una restricción del servicio. |

El comando de arranque de Render es:

```bash
uvicorn src.pronostico_geomagnetico.web:crear_app --factory --host 0.0.0.0 --port $PORT
```

Los artefactos del sistema mixto pueden entrenarse en el propio build de Render
con `python scripts/entrenar_artefactos_mixtos.py`, que descarga los datos
públicos (unos 75 MB, con tiempo límite de 180 s por archivo y fallo claro si
una descarga no se completa; los archivos viejos solo se reutilizan con el flag
explícito `--reusar-descargas`) y entrena ambos Joblib con sus metadatos. La
salida por defecto es `data/processed/`, la misma ruta que espera `web.py`, así
que no hace falta definir `KP_STORM_MODEL_PATH`. Medido en local con dos hilos:
unos 4 s y 0,25 GB de pico de entrenamiento, dentro del plan gratuito. Al
terminar, el propio script verifica hashes y cortes contra `manifiesto.json` y
falla si no coinciden. Si falta el artefacto con viento, la emisión mixta se abstiene; la API informa de la disponibilidad de los componentes.

El mismo build genera los otros dos artefactos que sirve la aplicación:
`python -m src.pronostico_geomagnetico.train` produce `modelo_kp.joblib`
(histórico OMNI2) a partir de los OMNI ya descargados, y
`python -m src.pronostico_geomagnetico.evaluacion --descargar --gfz-dir data/raw`
produce `modelo_operativo.joblib` (modelo de clase), `evaluacion.json` y los
CSV de la sección Evaluación, reutilizando los definitivos GFZ ya descargados.
Sin estos dos pasos el modelo de clase (solo disponible por API, la web ya no ofrece selector) figura como «no disponible en este servidor» y la sección Evaluación queda sin informe. El comando de
compilación completo es:

```bash
pip install -r requirements-lock.txt && OMP_NUM_THREADS=2 python scripts/entrenar_artefactos_mixtos.py && OMP_NUM_THREADS=2 python -m src.pronostico_geomagnetico.train && OMP_NUM_THREADS=2 python -m src.pronostico_geomagnetico.evaluacion --descargar --gfz-dir data/raw
```

El pipeline de tests de [Tests y CI](#tests-y-ci) es independiente del despliegue:
corre en pushes a `main` y en pull requests, no en cada push a la rama de la
instancia. Antes de desplegar se ejecutan las pruebas Python y
`node tests/js/auto_actualizacion.test.js` (también se ejecuta en Actions).
Después del despliegue se comprueban `/health`, Directo, Observado, Evaluación
y una emisión del servidor tras el siguiente cierre, sin pestaña abierta.
Para un cambio solo de documentación no hace falta reiniciar la aplicación ni
borrar su registro efímero.

#### Interfaz y alcance

- **Reloj:** la cabecera de escritorio muestra Madrid y UTC. Madrid usa
  `Intl.DateTimeFormat` con `Europe/Madrid`, por lo que aplica el cambio de hora
  sin fijar un desfase. En móvil el reloj permanece oculto por espacio. Los
  objetivos, entradas y cierres del modelo siguen en UTC; el reloj no cambia
  el contrato temporal.
- **Proyecto II:** se retiró la pantalla de reproducción histórica para centrar
  la web en Directo, Observado y Evaluación. No se eliminaron el modelo OMNI2,
  sus datos, sus pruebas ni `POST /api/historico`. La evaluación anterior y la
  explicación del proyecto se conservan. El diagrama de arquitectura distingue
  esa API de la interfaz actual.

Fuentes de condiciones, consultadas el 30 de noviembre de 2026:
[Render Free](https://render.com/docs/free),
[UptimeRobot Free](https://uptimerobot.com/pricing/) y
[cron-job.org FAQ](https://cron-job.org/en/faq/).
Las cuentas y los paneles privados no forman parte del repositorio.

### Comparación de modelos

El modelo por defecto es **Kp + viento solar (mixto experimental)**: una
regresión HGB con Kp pasado, calendario y viento cuando está completo. Si
falta viento o falla NOAA, cambia a **Kp ampliado (sin viento)**, con aviso
visible y nombre registrado. No sustituye datos ausentes ni presenta ese
resultado como una emisión con viento. Si también falta Kp, se abstiene. La
referencia **Gradient boosting (clase)**, con sus tres retardos GFZ de 6, 9 y 12 h
y el artefacto ya evaluado, solo se solicita por API. La emisión
automática del servidor y de la pestaña usa el modelo por defecto.

| Decisión | Motivo y control |
| --- | --- |
| Mismo horizonte | Para el objetivo B se usan Kp desde B−6 h y viento de [B−9 h, B−6 h) y [B−6 h, B−3 h). El bloque abierto [B−3 h, B) queda excluido. |
| Variables compartidas | Kp con retardos 6, 9, 12, 15, 18, 21, 24, 36 y 168 h; máximo de 6–12 h, tendencia, media y máximo de 6–24 h, hora y día del año. Por cada bloque de viento: Bz GSM medio y mínimo, velocidad media y máxima, densidad media y media/máximo de Bs·V, con Bs=max(−Bz,0). |
| Resolución comparable | OMNI es horario. En vivo, NOAA minuto a minuto se convierte primero en medias horarias y luego en bloques de tres horas. Los mínimos/máximos son de esas medias horarias, no de minutos. Se exige cada hora completa y cada minuto emparejado del mismo satélite activo, con calidad válida. No se rellenan huecos. |
| Modelo B | `HistGradientBoostingRegressor(early_stopping=False, random_state=42, max_iter=200, learning_rate=0.08)`. Los dos artefactos del sistema mixto se ajustan con datos anteriores al 31 de diciembre de 2023. La semilla es un parámetro reproducible, no un control de incertidumbre. |
| Corte de decisión | Se maximiza F1 sin redondeo solo en validación 2024–2025, excluyendo su último día por precaución. Artefacto canónico (Python 3.12 + `requirements-lock.txt`, hashes del manifiesto): corte con viento 4,1; sin viento 3,9. El artefacto medido en el entorno anterior (el de la evaluación publicada) usa 4,3/3,9: sobre sus predicciones de validación el argmax era 4,3 sin empate (0,4786; el siguiente 4,2 con 0,4622) y su curva cae de 0,479 en 4,3 a 0,455 en 4,4 y 0,412 en 4,5. El paso 4,3 → 4,1 es la sensibilidad del ajuste a la versión de scikit-learn/pandas (en el artefacto canónico 4,1 da F1 0,4535 frente a 0,4525 con 4,3): el umbral de alerta del sistema con viento queda algo más bajo, ligeramente más sensible. El Kp numérico se conserva: el corte produce un indicio experimental separado y no cambia el inicio físico de tormenta, Kp≥5. El anexo de horizontes v5.1 ya evalúa modelos entrenados en el entorno canónico. La instancia en vivo (verificada el 7 dic 2026) sirve el sistema mixto como modelo por defecto, y carga también el modelo de clase y el histórico OMNI2 al arranque. El entregable es el artefacto fijado con verificación de hash, y los scripts fijan `OMP_NUM_THREADS=2` para reproducirlo. |
| Comparación temporal | Ventanas anuales 2019–octubre 2026: ajuste con años anteriores a los dos años de validación; corte elegido en esos dos años. Se retiran 24 h al final de ajuste y validación por precaución. No es una prueba por sí misma de ausencia de fuga. Se comparan las mismas filas dentro de cada experimento. Frontera de etiquetas verificada: a 3 h de antelación, la última etiqueta de validación cierra 21 h antes de la primera emisión de prueba de cada año, así que ninguna etiqueta usada estaba pendiente al emitir (el margen es sobre el cierre de la etiqueta, no sobre la publicación efectiva del dato). Para horizontes de 24 h o más esa frontera quedaría justa (margen cero antes del retraso de publicación) y habría que purgar al menos el último día de validación; el análisis exploratorio de horizontes lo tendrá en cuenta si se integra. |
| Controles | Persistencia, Kp de tres retardos, Kp ampliado de las mismas 15 columnas sin viento, regresión con viento, cuantil 0,8 y clasificador. El agregado de selección anual mezcla familias y no se atribuye a una sola regresión. El modelo elegido para 2026 es regresión por F1 de validación, no por su resultado de 2026. |

Búsqueda histórica del corte sobre las predicciones de validación 2024–2025 del
entorno anterior (`OMP_NUM_THREADS=2`, 5.643 bloques con
viento completo y 5.840 del respaldo). F1 con tormenta = Kp ≥ 5:

| Corte | F1 mixto (con viento) | F1 respaldo (Kp ampliado) |
| ---: | ---: | ---: |
| 3,5 | 0,3836 | 0,4081 |
| 3,6 | 0,4079 | 0,4368 |
| 3,7 | 0,4211 | 0,4377 |
| 3,8 | 0,4286 | 0,4468 |
| 3,9 | 0,4494 | 0,4537 **máximo histórico** |
| 4,0 | 0,4557 | 0,4481 |
| 4,1 | 0,4580 | 0,4440 |
| 4,2 | 0,4622 | 0,4397 |
| 4,3 | 0,4786 **máximo histórico** | 0,4242 |
| 4,4 | 0,4545 | 0,4271 |
| 4,5 | 0,4124 | 0,4108 |
| 4,6 | 0,3890 | 0,3853 |
| 4,7 | 0,3381 | 0,3557 |
| 4,8 | 0,3202 | 0,3273 |
| 4,9 | 0,3119 | 0,2875 |
| 5,0 | 0,2965 | 0,2692 |

#### Resultados y límites de la medida

Sistema mixto experimental: viento si está completo, si no Kp ampliado declarado.
En 2019–octubre 2026 hay **22.888 bloques y 528 tormentas observadas (Kp≥5)**.
El error medio es menor que persistencia en los ocho años. La detección es
**no concluyente, con ventaja pequeña e inestable**: pierde en 2024–2025.
Subestima la magnitud en tormentas. No es un detector fiable de tormentas.

**Sistema mixto servido, medido con los artefactos canónicos** (`modelo_tormentas` con corte 4,1 y `modelo_kp_ampliado` con corte 3,9, hashes de `manifiesto.json`, política: viento si la fila lo tiene completo, si no Kp ampliado). Se mide con `python scripts/evaluar_artefacto_servido.py`, que solo lee los artefactos y escribe `data/processed/evaluacion_servido.json`. El informe que sirve la web está en `src/pronostico_geomagnetico/informes/evaluacion_servido.json` (se regenera con `--salida` apuntando ahí); en Render el disco se reinicia, por eso va dentro del código. Ajuste anterior a 2024, el corte se elige con 2024–2025 y **enero–octubre de 2026 es posterior al ajuste y a la validación**, así que es la medida fuera de muestra.

| Periodo y política | MAE | F1 | Aciertos / falsas alarmas / tormentas omitidas |
| --- | ---: | ---: | --- |
| Ene–oct 2026, servido (2.432 bloques, 90 tormentas) | 0,728 | 0,427 | 35 / 39 / 55 |
| Mismas filas, persistencia | 0,854 | 0,346 | 31 / 58 / 59 |
| 2024–2025, servido (validación, elige el corte; 5.848 bloques, 253 tormentas) | 0,742 | 0,452 | 119 / 155 / 134 |
| Mismas filas, persistencia | 0,860 | 0,466 | 118 / 135 / 135 |

En 2024–2025 el F1 del servido no supera a la persistencia (0,452 frente a 0,466) y el corte se eligió en ese mismo periodo. Medido sobre 2019–oct 2026 (22.888 bloques, 528 tormentas) el servido da MAE 0,677 y F1 0,443, pero 2019–2023 es periodo de ajuste, por lo que esa fila no es una medida fuera de muestra y no se usa como evidencia.

**Experimento retrospectivo con reajuste anual** (`comparar_modelos.py`, un modelo por año, no son los artefactos servidos):

| Periodo y política | MAE | F1 | Aciertos / falsas alarmas / tormentas omitidas |
| --- | ---: | ---: | --- |
| 2019–oct 2026, sistema mixto | 0,706 | 0,381 | 235 / 472 / 293 |
| Mismas filas, persistencia | 0,818 | 0,366 | 193 / 334 / 335 |

Bootstrap pareado por bloques de **7 días, 3.000 réplicas**, del experimento con reajuste anual (no de los artefactos servidos), sistema mixto menos
persistencia: diferencia F1 agregada +0,0147, IC95% [−0,0177, +0,0474]; en 2026
+0,0646, IC [−0,0137, +0,1206]. Incluyen cero. Diferencia MAE agregada −0,1119,
IC [−0,1193, −0,1045]; en 2026 −0,1219, IC [−0,1456, −0,0992]. Son intervalos
retrospectivos, no garantías de rendimiento futuro.

En las filas con viento completo, añadir viento al Kp ampliado reduce MAE unos
0,035 en agregado (0,041 en 2026). Frente a ese control con las mismas variables
Kp/calendario, mejora MAE y F1; frente a persistencia, la diferencia de F1 no es
concluyente. El bootstrap de esta comparación usa la **regresión con su corte
propio**, no la selección anual de familias. Los bloques de 1, 3 y 7 días dan un
resultado coherente para MAE; el IC de F1 de 2026 incluye cero en los tres casos.

Métricas completas del sistema mixto frente a persistencia, calculadas sobre
las predicciones congeladas de `data/processed/experimento/predicciones_mixto.csv`
(las 22.888 filas de 2019–octubre 2026, sin huecos). El sesgo es previsto menos
observado y la correlación es la de Pearson; el skill de RMSE es
1 − RMSE(mixto)/RMSE(persistencia):

**Sistema mixto entregado, predicciones del entorno anterior:** la fila de 2026 cubre enero–octubre, con 90 bloques de tormenta.

| Periodo | RMSE persistencia | RMSE mixto | R² persistencia | R² mixto | Sesgo persistencia | Sesgo mixto | Correlación persistencia | Correlación mixto | Skill RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019–oct 2026 | 1,087 | 0,922 | 0,301 | 0,497 | −0,000 | 0,002 | 0,650 | 0,706 | +0,152 |
| 2019 | 0,964 | 0,803 | 0,168 | 0,424 | −0,000 | 0,099 | 0,584 | 0,663 | +0,168 |
| 2020 | 0,921 | 0,767 | 0,115 | 0,386 | 0,001 | 0,088 | 0,557 | 0,632 | +0,167 |
| 2021 | 1,048 | 0,889 | 0,172 | 0,404 | −0,000 | 0,069 | 0,586 | 0,646 | +0,152 |
| 2022 | 1,160 | 0,971 | 0,131 | 0,391 | −0,002 | −0,033 | 0,565 | 0,632 | +0,163 |
| 2023 | 1,169 | 1,003 | 0,181 | 0,398 | 0,002 | −0,058 | 0,591 | 0,639 | +0,142 |
| 2024 | 1,149 | 0,994 | 0,276 | 0,458 | −0,002 | −0,044 | 0,638 | 0,680 | +0,135 |
| 2025 | 1,132 | 0,967 | 0,302 | 0,491 | 0,002 | −0,072 | 0,651 | 0,703 | +0,146 |
| 2026 | 1,129 | 0,956 | 0,314 | 0,508 | −0,003 | −0,044 | 0,657 | 0,714 | +0,153 |

El skill es positivo en los ocho años. El sesgo negativo del mixto en los años
con más tormentas refleja la subestimación de magnitud ya señalada. Una segunda
revisión, con descarga propia, evaluó 22.228 bloques y obtuvo MAE 0,705 frente
a 0,819, RMSE 0,921 frente a 1,088 y R² 0,498 frente a 0,299. La diferencia de
660 bloques queda explicada con evidencia interna: son exactamente las filas sin
viento completo (34+10+127+31+105+133+64+156 por año, las de la tabla de
disponibilidad de más abajo), que el sistema mixto sirve con el respaldo
declarado. Sobre el subconjunto con viento completo de estas mismas
predicciones congeladas salen 22.228 bloques, 512 tormentas y MAE 0,705 frente
a 0,819: idéntico a la revisión. No hay imputación: las filas sin viento se
excluyen de la matriz del modelo con viento y se sirven con el respaldo Kp, con
entradas causales en ambos casos.

Dos mejoras se probaron y se descartaron por no dar una mejora fiable fuera de
la ventana de ajuste: una mezcla convexa con la persistencia y una corrección
de la subestimación en los bloques de tormenta. El sistema queda como se midió.

**Sistema mixto con respaldo:** enero–octubre de 2026 tuvo 90 bloques de tormenta en total; esta tabla solo cuenta los bloques sin viento completo.

| Año | Bloques sin viento completo | Tormentas en esos bloques |
| --- | ---: | ---: |
| 2019 | 34 | 0 |
| 2020 | 10 | 0 |
| 2021 | 127 | 0 |
| 2022 | 31 | 1 |
| 2023 | 105 | 7 |
| 2024 | 133 | 3 |
| 2025 | 64 | 0 |
| Ene–oct 2026 | 156 | 5 |

Las 16 tormentas de esta tabla **sí están incluidas** en las cifras del sistema
mixto mediante el modo sin viento. La disponibilidad real de NOAA será menor
que la cobertura del archivo OMNI revisado: la prueba no mide esa disponibilidad.

Los Kp provienen del [archivo definitivo GFZ](https://datapub.gfz.de/download/10.5880.Kp.0001/Kp_definitive/),
incluido `Kp_def2026.wdc`, que terminaba el 31 de octubre y figuraba actualizado
el 9 de noviembre de 2026. GFZ distingue ese producto del nowcast. Las entradas
Kp definitivas se usan como sustituto retrospectivo de lo disponible: no hay
recibos originales y sus revisiones pueden favorecer la medida. OMNI contiene
viento limpio y propagado a referencia terrestre, mientras NOAA observa en L1.
**La evaluación no valida la equivalencia OMNI–NOAA ni el rendimiento en vivo.**

Se corrigieron antes de fijar esta tabla tres errores del prototipo: columna
Bz (es campo 17 de OMNI, no 18), uso del bloque de viento todavía abierto y MAE
calculado tras convertir una decisión a Kp 5. Las cifras anteriores no son válidas.
Los años ya explorados no se presentan como test intacto. Repetir en proceso
limpio dio el mismo JSON, pero no equivale a reproducción por un tercero.
El artefacto no se reentrena después de conocer los resultados de 2026; una versión futura exigiría ajuste, validación y corte nuevos, documentados aparte.

#### Zona de riesgo y prueba con viento solar de alta cadencia (L1)

La web muestra una línea discreta de **zona de riesgo** cuando el Kp previsto
es al menos 4 (regla «prev≥4»). Es una tabla fija calibrada en validación
2024-2025: previsto 4-4,5 → Kp observado habitual 2,7-5,7; 4,5-5 → 3,3-6,7;
5-6 → 3,0-7,0; 6 o más → 4,3-8,7. No es un modelo nuevo.

Se probó si el viento solar de 5 minutos (OMNI HRO2, NASA SPDF) añadía aviso a
esa regla. Protocolo: patrones solo en entrenamiento (2000-2023), umbral solo
en validación (2024-2025), test 2026 evaluado **una sola vez**. El test 2026
**no es virgen**: ya se usó para elegir la regla de aviso vigente. Episodio =
bloques de 3 h con Kp ≥ 5 fusionando huecos de hasta 12 h; falso aviso = aviso
sin Kp ≥ 5 entre su inicio y 3 h después de su fin. Regla congelada en
validación: prev≥4 O Bs·V máximo de 30 min (ventana B-3..B-1) ≥ 4,28.

**Regla de riesgo experimental, separada del mixto entregado y del modelo de clase.** El recuento de 2026 en esta tabla es de episodios y usa el subconjunto L1 descrito arriba; no equivale a los recuentos por bloque de las otras tablas.

| Periodo (episodios) | Regla | Cubiertos | Anticipados | Falsos/mes |
|---|---|---|---|---|
| Entrenamiento (619) | prev≥4 | 51,4 % | 16,3 % | 0,79 |
| Entrenamiento (619) | prev≥4 + L1 | 59,3 % | 21,0 % | 1,08 |
| Validación (72) | prev≥4 | 58,3 % | 13,9 % | 2,54 |
| Validación (72) | prev≥4 + L1 | 63,9 % | 20,8 % | 2,62 |
| Test 2026 (35) | prev≥4 | 42,9 % | 2,9 % | 1,3 |
| Test 2026 (35) | prev≥4 + L1 | 42,9 % | 5,7 % | 1,3 |
| Test 2026 (35) | prev≥3,5 | 57,1 % | 22,9 % | 3,0 |

Conclusión: añadir la señal de 5 minutos subió los cubiertos 7,9 puntos en
entrenamiento y 5,6 en validación (con algo más de falsos avisos), pero en el
test 2026 no cambia los cubiertos y suma un anticipado de 35. No mejora de forma operativa y **no se despliega**. Con
35 episodios la diferencia entre reglas es ruido. Bajar el umbral a 3,5 gana
recall a cambio de más del doble de falsos avisos.

#### Anexo exploratorio: horizontes y ajuste de hiperparámetros

El anexo [`anexo-horizontes/`](anexo-horizontes/README.md) estudia de forma
retrospectiva y exploratoria seis horizontes de emisión (de 0 a 24 h) y un
ajuste aleatorio de hiperparámetros con selección 2012-2018. No cambia el
modelo en producción: la configuración, el punto de corte y el contrato
temporal actuales se mantienen, y el candidato de hiperparámetros queda
separado como experimental. Incluye el protocolo con máscaras explícitas
(evaluación condicionada y política completa con abstención, cada una con la
misma máscara en numerador y denominador), las tablas de resultados, la
verificación de fronteras de etiquetas de los 144 folds y los scripts de
regeneración.

#### Experimento: detector de tormentas (control negativo)

En la [rama experimental](https://github.com/AlvaroPRuiiz/pronostico-geomagnetico/tree/experimento/deteccion-tormentas), la validación obtuvo 70,1 % de recall y 19,7 % de precisión.
La única evaluación congelada de 2026 obtuvo 61,1 % de recall y 22,6 % de precisión.
2026 no es independiente porque ya se había consultado en estudios previos.

#### Reproducción y trazabilidad

Los datos y artefactos permanecen en `data/`, fuera de Git. Las entradas se
construyen en `tormentas.py` tanto en lote como en directo. NOAA usa
`json/rtsw/rtsw_mag_1m.json` y `json/rtsw/rtsw_wind_1m.json`, con `active=true`,
calidad válida y pares del mismo satélite. Las rutas antiguas no se usan.
Los metadatos JSON guardan los cortes y el hash de cada Joblib; un hash distinto
invalida el artefacto. El registro de una emisión guarda el modelo realmente
usado, su versión, corte, fuentes, cobertura y recepción. El seguimiento por
API no mezcla el modelo de clase con el sistema mixto.

```bash
# Con GFZ Kp_def2000.wdc...Kp_def2026.wdc y OMNI omni2_2000.dat...omni2_2026.dat en data/raw:
OMP_NUM_THREADS=2 python -m src.pronostico_geomagnetico.comparar_modelos --salida data/processed/experimento
# Apuntar KP_STORM_MODEL_PATH a data/processed/experimento/modelo_tormentas.joblib.
# modelo_kp_ampliado.joblib y ambos JSON deben estar en esa misma carpeta.
```

El módulo genera modelos, curvas, predicciones por año y `auditoria.json` con
huellas de archivos. El modelo de clase se genera con `evaluacion.py`, no se
sobrescribe. Los scripts de controles estadísticos se conservan en
[`auditoria/`](auditoria/README.md), fuera de la aplicación. No requieren
servicios de pago.

#### Justificación de las decisiones de diseño

Cada decisión indica su tipo: **empírica** (apoyada en una medida de este
repositorio) o **práctica** (una elección por restricciones del entorno). Las
limitaciones abiertas se listan al final como pendientes, no como aceptadas.

| Decisión | Tipo | Justificación y evidencia |
| --- | --- | --- |
| Gradient boosting (HGB) como familia | práctica + empírica | Heredada del Proyecto II ya evaluado, admite NaN de forma nativa en datos tabulares y entrena en segundos en CPU gratuita (medido: unos 4 s y 0,25 GB con 2 hilos), condición del despliegue sin coste. El cuantil 0,8 y el clasificador se probaron como controles sin mejora. El candidato de la búsqueda de hiperparámetros quedó como experimental y no se incorporó al modelo entregado. |
| Variables Kp: retardos de 6 h a 7 días, agregados y calendario | empírica | El índice es muy persistente y tiene ciclo diario; los retardos y agregados lo capturan sin mirar el futuro. Ablación: el modelo con solo estas 15 variables ya supera a la persistencia (MAE 0,740 frente a 0,819 en la revisión independiente). |
| Variables de viento: Bz, velocidad, densidad y Bs·V en [B−9 h, B−3 h) | empírica + física | Reflejan el acoplamiento viento-magnetosfera (Bs·V) y la ventana excluye el bloque aún abierto. Ablación: añadir viento al mismo Kp/calendario reduce MAE unos 0,035 en agregado. Equivalencia OMNI–NOAA en vivo: pendiente. |
| Ventanas de ajuste y validación temporales | práctica + empírica | Nada de futuro en el ajuste; el corte se elige en validación, no en test. Clase: ajuste 2021–2022, validación 2023. Mixto: ajuste anterior a 2024, validación 2024–2025. Los años ya explorados no se presentan como test intacto (contaminación adaptativa declarada). |
| Corte por F1 en validación | empírica | La fila «Corte de decisión» distingue el artefacto vigente del histórico. F1 equilibra detecciones y falsas alarmas. |
| Respaldo sin viento declarado | práctica (honestidad operativa) | NOAA en vivo llega con retraso y exige 60/60 minutos por hora. Ante la duda se declara el modo y se registra con su propio nombre, nunca se presenta como emisión con viento. Retrospectivamente fueron 660 de 22.888 bloques. |
| Emisión automática con el modelo mixto | decisión del autor (1 dic 2026) | El mixto es el modelo por defecto y el de la emisión automática; si el viento en vivo llega incompleto emite el respaldo solo-Kp declarándolo. El modelo de clase se solicita por API. |
| Despliegue en capa gratuita con pings externos | práctica (coste cero) | Requisito del proyecto. A cambio: disco efímero (el registro se pierde al reiniciar), arranque en frío y despliegue manual. |
| Hash de artefactos verificado antes de deserializar | práctica (integridad) | Un hash distinto invalida el artefacto antes de cargarlo, y el corte viaja en metadatos cotejados con ese hash. |

Pendientes (límites abiertos, no riesgos aceptados): validación de la
equivalencia OMNI–NOAA en vivo; disponibilidad real de NOAA frente a la
cobertura del archivo revisado; evaluación de horizontes más cortos para ganar
antelación útil; y un periodo de prueba futuro que no haya intervenido en
ninguna selección.

#### Contrato de reproducción en el despliegue

El artefacto medido y el desplegado deben ser el mismo, y eso hay que
demostrarlo, no suponerlo. Fijar `OMP_NUM_THREADS=2` no garantiza por sí solo
igualdad bit a bit entre entornos distintos.

- **Versiones.** Las librerías del modelo van fijadas en `requirements.txt`
  (pandas 3.1.1, scikit-learn 1.9.1, joblib 1.6.0) y los scripts fijan
  `OMP_NUM_THREADS=2`. `.python-version` fija Python 3.12 y
  `requirements-lock.txt` fija las 44 dependencias, directas y transitivas,
  del entorno canónico en el que se generaron las tablas del anexo: dos
  entornos con versiones distintas de scikit-learn o pandas no garantizan
  igualdad numérica, así que el entorno forma parte del resultado.
- **Datos fuente.** GFZ `Kp_def2000.wdc`–`Kp_def2026.wdc` y OMNI
  `omni2_2000.dat`–`omni2_2026.dat`, con sus sha256 en
  `data/processed/experimento/auditoria.json` y en `evaluacion.json`. GFZ
  revisa su archivo: una descarga posterior puede diferir y el artefacto
  regenerado ya no sería el medido.
- **Manifiesto de identidad.** `manifiesto.json` (raíz del repo) fija el
  sha256 de las 54 fuentes (WDC y OMNI 2000-2026), de los artefactos mixtos
  locales y de sus cortes canónicos. `python scripts/manifiesto.py verificar`
  comprueba los archivos locales contra el manifiesto y falla si alguno
  difiere; `generar` lo reescribe. Los artefactos y datos no están en Git: el
  manifiesto es la referencia de qué insumos se evaluaron.
- **Verificación del build.** El build documentado
  (`scripts/entrenar_artefactos_mixtos.py`) invoca al terminar
  `scripts/manifiesto.py verificar`, que comprueba los hashes Y los cortes
  laterales, y termina con error (exit 1) si algo no coincide con el
  manifiesto; `--sin-verificar` lo omite solo para experimentos. Si el build
  regenera artefactos distintos de los del manifiesto, ese despliegue no es el
  artefacto medido: toca repetir la evaluación de validación y publicar la
  nueva medida antes de presentarlo como tal.
- **Política de artefactos.** Los artefactos entrenados no se suben al repo
  (restricción vigente del proyecto): el build los regenera desde los datos
  fuente con hash conocido y se aplica la verificación anterior. La igualdad
  bit a bit se comprobó en el mismo entorno (mismo Python y librerías); entre
  entornos distintos no se asume, se verifica.

Criterio de la auditoría final: el sha256 que expone `/api/modelos` del
despliegue debe coincidir con el de los artefactos medidos, o documentarse la
nueva medición.

#### Operación de la API de modelos

La web ya no ofrece elegir modelo: toda consulta va sin parámetro y el servidor
usa su modelo por defecto (el mixto, con respaldo Kp ampliado declarado en la respuesta cuando el viento llega incompleto). `/api/modelos` informa de
cada modelo cuyo artefacto no esté cargado en ese despliegue, como «no disponible en este servidor». Si el
sistema mixto carga solo uno de sus dos componentes, `/api/modelos` lo informa
como «degradado», y la emisión mixta se abstiene
cuando falta el componente con viento. Los
endpoints `/api/pronostico` y `/api/seguimiento` aceptan el parámetro `modelo`
(`model` se mantiene como alias heredado) y rechazan modelos desconocidos con
422. La emisión automática del servidor y de la pestaña usa el modelo por
defecto (el mixto, con su respaldo declarado); el modelo de clase emite a
petición (petición a la API con el parámetro `modelo`). Como todo el registro, el seguimiento
desaparece con el disco efímero del plan gratuito. Estos endpoints no llevan
autenticación: son de solo estimación y consulta pública, sin datos personales.
Como protección proporcionada para un despliegue gratuito, los POST llevan un
límite de tasa por IP (20 peticiones por 10 minutos, configurable con
`KP_LIMITE_POST` y `KP_VENTANA_POST_S`, respuesta 429 con `Retry-After`) y el
registro poda las entradas de auditoría con más de 90 días
(`KP_RETENCION_DIAS`): cortapisas de abuso casual y de volumen, no seguridad
frente a un atacante decidido. Nota de despliegue: la instancia en vivo (verificada el 7 dic 2026) ya sirve esta
sección: `/api/modelos` responde con el mixto como `defecto`, sus hashes y sus
cortes canónicos, y `/health` confirma el modelo de clase y el histórico OMNI2
cargados.

El modo sin viento es habitual justo tras cada cierre de bloque. La ventana de
viento exige los 60/60 minutos de NOAA RTSW de cada hora (una sola ausencia
invalida la hora entera) y el dato en vivo llega con retraso, así que a los
pocos minutos del cierre suele faltar algún minuto de la última hora. Medido en
la emisión de las 21:10 UTC del 30 de noviembre de 2026: 359 de 360 minutos
válidos; ese único minuto ausente bastó para declarar el modo sin viento. El
modo se anuncia en la web y se registra con su propio nombre de modelo.

El pipeline final editable y su imagen se guardan en
`src/imagenes/pipeline-final.drawio` y `src/imagenes/pipeline-final.png`.
Los originales `diagrama.drawio`, `diagrama.svg` y `diagrama.png` se conservan.
