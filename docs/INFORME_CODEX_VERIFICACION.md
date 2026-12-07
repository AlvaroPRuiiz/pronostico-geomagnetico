# Verificación local de mejora-final

## 1. Veredicto

Listo para entregar en las pruebas funcionales locales, con incumplimientos menores de presentación y navegación documentados abajo.

- Fecha de verificación: 7 de diciembre de 2026.
- Base verificada: `69d1f2e1de8f92e147deeff679188775928963aa` (`origin/mejora-final` tras `git fetch origin mejora-final`). `git log 69d1f2e..HEAD` y `git diff 69d1f2e..HEAD` sin salida.
- Probado en Windows con Docker Desktop (contenedores Linux), Chrome mediante Chrome DevTools Protocol y Python 3.12.10 con `requirements-lock.txt`. Los registros, el perfil de Chrome y la cobertura se escribieron fuera del repositorio en ubicaciones temporales. La entrega contiene el informe y capturas.

## 2. Comprobaciones

### Docker

Desde la raíz del checkout, ejecuté literalmente los dos comandos de `README.md:189-190`.

```bash
docker build --progress=plain -t pronostico-geomagnetico:prueba .
docker run -d --rm --pull=never --name pronostico-geomagnetico-prueba-local -p 127.0.0.1:8013:8013 -e PORT=8013 pronostico-geomagnetico:prueba
```

| Comprobación | Resultado | Evidencia |
| --- | --- | --- |
| Build literal del README | OK | Código 0 en **7 min 51,0 s**, con la capa de dependencias en caché. Descargó datos de GFZ y NASA y verificó 54 archivos y 2 artefactos. La etapa de preparación de datos y modelos duró 450,5 s. |
| Arranque literal del README | OK | Los dos arranques respondieron a `/health` en 4,54 s y 4,41 s desde la invocación. El log de Uvicorn mostró los cuatro modelos cargados y la aplicación lista. Los dos comandos del README bastaron con Docker Desktop activo, red para el build y el puerto 8013 disponible. |
| `curl GET /health` | OK | HTTP 200, `estado: ok`, modelo histórico y operativo `ok`, mixto `cargado` y ciclo automático desactivado. |
| `curl GET /` | OK | HTTP 200, HTML con título «Monitor Kp · Vigilancia geomagnética». |
| `curl GET /api/modelos` | OK | HTTP 200, `gradient_boosting` y `kp_viento_solar` cargados. El segundo es el predeterminado. |
| `curl GET /api/seguimiento` | OK | HTTP 200. Al arrancar, `abstenciones: {"total":0,"por_motivo":{},"recientes":[]}`. En la prueba sin red, reportó total 1, motivo `fuente_no_disponible` y la entrada reciente. |
| `curl GET /docs` | OK | HTTP 200, HTML con título de Swagger UI. |
| Arranque sin red y logs | OK | Una prueba adicional con `--network none` dio `/health: ok` con los cuatro modelos. La emisión local devolvió `sin_pronostico`, motivo `fuente_no_disponible`, y quedó registrada. El aviso de DNS en el log correspondió a este aislamiento intencional. El build y el arranque con red no registraron avisos ni errores de la aplicación. |
| Limpieza | OK | Los contenedores se detuvieron y `--rm` los eliminó. `docker image rm` eliminó la imagen `8b99a2b558ec`. Los listados posteriores no mostraron esos contenedores ni la etiqueta. |

### Web de escritorio y móvil

Chrome en modo headless con dominios Runtime, Network y Log de DevTools habilitados. Resoluciones de **1440 × 1000** y **390 × 844**. La inspección se hizo con render real, capturas, rectángulos del DOM y foco de teclado. Solo se usaron las consultas de la propia web, incluida la emisión local automática al abrir Directo y la consulta GET de Observado.

| Comprobación | Resultado | Evidencia |
| --- | --- | --- |
| Portada y Directo | OK | La emisión automática local dio Kp **1,36**, con 9/9 bloques de entrada. Sin desbordamiento horizontal global en 1440 ni 390 px. [Portada de escritorio](capturas_verificacion/portada_escritorio.jpg) · [Directo móvil](capturas_verificacion/directo_movil.jpg). |
| Observado | OK | El formulario GET devolvió **56/56** bloques con dato GFZ. Gráfica y tabla visibles. [Escritorio](capturas_verificacion/observado_datos_escritorio.jpg) · [Móvil](capturas_verificacion/observado_datos_movil.jpg). |
| Seguimiento y navegación | Fallo menor | La sección existe y muestra **0 abstenciones**, frescura al día y comparación pendiente. La cobertura de **0/55 bloques cerrados** es coherente con la única previsión para un bloque abierto. La tabla tiene desplazamiento propio y lo anuncia. La cabecera carece de enlace a esta sección. [Móvil](capturas_verificacion/seguimiento_movil.jpg) · [Línea de abstenciones](capturas_verificacion/abstenciones_movil.jpg). |
| Evaluación, ventana y métrica sin casos | OK | La petición `GET /api/evaluacion/gfz2026?inicio=2026-09-24&dias=7` dio HTTP 200 en ambos tamaños. La gráfica abarca el 24–30 de septiembre, sin «Ver pico». Se ve la nota sobre el modelo de clase y el script del sistema mixto. La tabla dice «Métricas en todo el periodo» y muestra «—» para precisión sin predicciones positivas. Recall y F1 tienen denominador y muestran 0,000. [Gráficas de escritorio](capturas_verificacion/graficas_escritorio.jpg) · [Métricas de escritorio](capturas_verificacion/metricas_escritorio.jpg). |
| Franja «Sistema servido» y gráficas | Fallo menor | Las cifras coinciden y la franja se lee en móvil. No hay solapamiento. Al alternar su visibilidad, el comienzo de las gráficas cambia **120,5 px** en escritorio y **140,5 px** en móvil, por el espacio que ocupa en el flujo. [Escritorio](capturas_verificacion/evaluacion_escritorio.jpg) · [Móvil](capturas_verificacion/evaluacion_movil.jpg). |
| Hashes del sistema mixto y aviso | OK | `/api/evaluacion-servido` dio HTTP 200, `estado: disponible` y `corresponde_modelo_cargado: true`. Cada hash del informe se comparó con su componente en `/health` y coincidió. La prueba `test_evaluacion_servido_valida_hashes_de_los_modelos_cargados` verifica la respuesta negativa. Al reproducir esa respuesta en Chrome, la franja mostró «Este informe no corresponde a los modelos cargados ahora». [Aviso simulado en móvil](capturas_verificacion/hash_distinto_movil.jpg). |
| Directo con Kp ≥ 4 | Fallo menor de texto | El umbral se probó con fixture Kp = 4 en Chrome y con JavaScript para 3,9 y 4. La línea apareció con el intervalo de 2,7 a 5,7 y mencionó la validación 2024-2025 y el «rango observado». El literal pedido aparece repartido entre dos frases del aviso. No se mostró «el 80 % de las veces». [Kp = 4 simulado](capturas_verificacion/riesgo_movil.jpg). |
| Consola, red y fuente no disponible | OK | En la pasada final, 26 respuestas observadas, sin errores ni avisos de consola ni peticiones fallidas. Sin red, el contenedor devolvió el motivo indicado arriba. Al reproducirlo en Chrome, se vio «Sin pronóstico» y «No se pudo consultar la fuente. Vuelve a intentarlo». [Abstención reproducida en móvil](capturas_verificacion/sin_red_movil.jpg). |
| Accesibilidad básica | OK en el muestreo | Foco con Tab en enlaces, botones, campos, tablas y gráficas. Los campos marcan el borde y los demás controles muestreados tienen contorno. Franja móvil de 13,76 px y contraste de texto de **5,03:1** (`#344f52` sobre `#b9c7c1`). No se observó texto solapado ni recorte horizontal de página. |

### Pruebas

| Comprobación | Resultado | Evidencia |
| --- | --- | --- |
| Python | OK | `python -m pytest -q -m "not datasets and not groq_real" --cov=src.ventas_app --cov=src.pronostico_geomagnetico --cov-fail-under=60` → `177 passed, 4 deselected, 1 warning in 25.85s`, **79,83 %** (mínimo 60 %). `Pandas4Warning` en `tests/geomagnetico/test_predict.py:44` por la deprecación de `DatetimeIndex.dayofyear`. |
| JavaScript | OK | `node tests/js/auto_actualizacion.test.js` → `ok`, `ok`, `ok métricas`, `ok franja servido`, `ok` (cada valor en su propia línea). |
| Comparación de fallos con `main` | OK | No hubo fallos de prueba que reproducir en `6a3884b`. |

### Coherencia

| Comprobación | Resultado | Evidencia |
| --- | --- | --- |
| Sistema mixto servido | OK | `README.md:551-552`, `docs/ARQUITECTURA.md:121,210`, JSON congelado en `src/pronostico_geomagnetico/informes/evaluacion_servido.json:55-74`, API y franja. Ene–oct 2026, 2.432 bloques y 90 tormentas. MAE **0,728 / 0,854**, F1 **0,427 / 0,346** y aciertos/falsas alarmas/omisiones **35/39/55 / 31/58/59**, sistema frente a persistencia. El diagrama indica el flujo de informe a API en la línea 47. |
| Modelo de clase del panel | OK para las cifras solicitadas | `README.md:308-309`, `docs/ARQUITECTURA.md:42,121`, `docs/diagramas/Pipeline_Proyecto_III.mmd:19`, `/api/evaluacion` y captura. Ene–sep 2026, 2.184 bloques, 83 tormentas, MAE **0,808 / 0,862**. El endpoint confirmó también el hash de este modelo. La precisión sin casos se representa de forma distinta en README y en la web. |
| Manifiesto | OK | `manifiesto.json:9,65`, `docs/ARQUITECTURA.md:34,106`, `docs/diagramas/Pipeline_Proyecto_III.mmd:11` y salida del build. **54** archivos de datos y **2** artefactos verificados. |
| Emisión automática | OK por código y pruebas | `README.md:372,374`, `docs/ARQUITECTURA.md:183`, `docs/diagramas/Pipeline_Proyecto_III.mmd:54`, `web.py:194` y `monitor.js:445`. La espera codificada es de **90 s** después del cierre. La API mostró una próxima emisión a las `18:01:30Z`. |
| Pruebas y cobertura | OK | `README.md:343` declara 177 y 79,8 %. Medido **177 y 79,83 %**. |

## 3. Problemas encontrados

1. **Menor · La franja desplaza las gráficas.** `src/pronostico_geomagnetico/web.html:192-202` y `src/pronostico_geomagnetico/web_assets/monitor.css:154`. En Evaluación, medir el inicio de la gráfica con y sin la franja visible. El desplazamiento es vertical y en flujo normal, sin solapamiento. Incumple el requisito literal de no desplazarlas.
2. **Menor · Seguimiento queda fuera de la navegación.** `src/pronostico_geomagnetico/web.html:26-28,144`. Abrir la portada y revisar la cabecera. La sección se alcanza desplazándose o con el ancla `#seguimiento`.
3. **Menor · La zona de riesgo no contiene la frase literal solicitada.** `src/pronostico_geomagnetico/web_assets/monitor.js:265-268`. Con un valor vigente de Kp ≥ 4, se lee «en la validación 2024-2025 el Kp real quedó entre … (rango observado, no una garantía)». Conserva el significado y evita la referencia al 80 %.
4. **Informativo · Precisión sin casos representada de dos formas.** `README.md:308` muestra `0,000` y el panel muestra `—` por la regla de `monitor.js:314-317`. En Evaluación GFZ 2026, comprobar la celda Precisión del modelo de clase. MAE, recall y F1 de esta comparación conservan las cifras publicadas.

## 4. Límites

- El caso Kp ≥ 4 y el aviso visual de hash distinto se reprodujeron con datos de prueba en Chrome. El pronóstico real durante la revisión quedó por debajo del umbral. La comparación de hashes reales sí se verificó contra la API.
- Se comprobó el contenedor sin red mediante su API y el mensaje de interfaz mediante reproducción en Chrome. Se inspeccionó el HTML que sirve `/docs`, sin ejercitar la interfaz Swagger ni sus recursos externos.
- No se esperó un cierre real de tres horas para observar el ciclo de servidor. Se verificaron la espera de 90 s en código, las pruebas y la próxima hora publicada por la API.
- La revisión de accesibilidad fue un muestreo de contraste, foco y legibilidad en Chrome emulado. No incluyó lector de pantalla, móvil físico ni otros navegadores.
- La preparación del navegador tuvo un intento descartado por reutilizar el archivo de puerto de un perfil temporal de Chrome. La pasada final usó un perfil nuevo y completó las capturas y la inspección de red.
