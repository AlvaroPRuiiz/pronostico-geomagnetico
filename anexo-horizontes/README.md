# Anexo exploratorio: horizontes de emisión y ajuste de hiperparámetros

Estado: anexo retrospectivo y exploratorio. No cambia el modelo en producción
(ni sus hiperparámetros, ni su punto de corte, ni su contrato temporal).
Los resultados 2019-2026 están afectados por decisiones adaptativas tomadas
tras observarlos (horizonte, variables y cortes se eligieron viendo esos años);
la búsqueda de hiperparámetros usa un periodo de selección separado
cronológicamente (2012-2018), que no es una evaluación independiente de
generalización. Este anexo sustituye a las versiones v4 y v5 del estudio.

## Qué se estudió

1. Horizontes de emisión L = 0, 3, 6, 9, 12 y 24 h (múltiplos de 3 h; L = 0 es
   un escenario idealizado de referencia, sin antelación). El constructor
   desplaza la matriz del repositorio L-3 h, de modo que las entradas de cada
   emisión (retardos de Kp y dos bloques de viento) cierran exactamente en el
   instante de emisión. A L = 3 la matriz es idéntica a la del repositorio
   (29 columnas, verificado en valores).
2. Un ajuste aleatorio de hiperparámetros (30 configuraciones, semilla fija)
   con validación temporal por ventana expansiva solo en 2012-2018. Ningún dato
   de 2019 en adelante entra en la selección. No es una búsqueda exhaustiva.

## Protocolo

- Partición anual expansiva por año de prueba Y = 2019..2026: ajuste con
  etiquetas cerradas a más tardar en la primera emisión de la validación
  (Y-2), validación en [Y-2, Y) con etiquetas cerradas a más tardar en la
  primera emisión de Y, prueba en el año Y. La emisión del bloque B es B-L.
- Fronteras verificadas desde los índices reales de cada fold
  (`tablas/v51_fronteras.csv`, 144 folds = 6 horizontes x 8 años x 3 modelos):
  la última etiqueta de ajuste y de validación (último índice + 3 h) cierra a
  más tardar en la primera emisión de la fase siguiente (primer índice - L),
  con margen mínimo 0 h y 24 h con la purga adicional. El CSV guarda
  `ultimo_ajuste`, `ultimo_val` reales y ambos márgenes por fold. La prueba
  garantiza CIERRE de etiqueta, no publicación real; la disponibilidad
  efectiva de Kp y OMNI al emitir sigue sin medirse (límite abierto).
- Cortes de decisión elegidos SOLO en validación: F1cut (maximiza F1) y
  REC70_con_respaldo (mayor umbral con recall >= 0,70 en validación; si ninguno
  lo alcanza, el umbral de respaldo 2,5, registrado por fold en
  `tablas/v51_folds_completo.csv`).
- Persistencia con el último bloque de Kp cerrado en la misma emisión y cortes
  elegidos en las mismas filas de validación.
- Modelo solo-Kp (respaldo del repositorio: 9 retardos + 4 derivadas +
  calendario) como referencia intermedia. NO es una ablación controlada:
  entrena y elige cortes con más filas que el mixto (no exige viento), así que
  la comparación mixto vs solo-Kp no aísla la contribución causal del viento.
- Escenario de purga adicional de etiquetas de 24 h (variable
  `PURGA_ETIQUETAS_H`, archivos `*_purga24h`): solo desplaza los límites de
  etiquetas de ajuste y validación; NO retrasa las entradas ni mide recepción.
  Los resultados apenas cambian (L=3 mixto, índice común: RMSE 0,920 frente a
  0,921; F1cut F1 0,366 frente a 0,378; REC70_con_respaldo F1 0,226 frente a
  0,225). No demuestra robustez frente a retrasos de recepción de las entradas.

## Métricas, máscaras y muestras (explícitas)

- Métricas principales por bloque: precisión, recall, F1 y fracción de bloques
  evaluados en alerta (fracción de bloques con alerta, no de todo el tiempo
  natural). La proporción de alertas falsas es 1 - precisión = FP/(TP+FP), no
  la tasa clásica FP/(FP+TN).
- Cada bloque tiene TRES estados: alerta, sin alerta, sin predicción (el mixto
  se abstiene sin viento: 660 bloques de 22.888, el 2,9 %, 16 de ellos
  positivos). Kp observado ausente: 0 bloques en la rejilla 2019-2026
  (comprobado); en cualquier caso un Kp ausente quedaría fuera de todo
  denominador, nunca contaría como no tormenta.
- Dos evaluaciones separadas, cada una con la misma máscara en numerador y
  denominador:
  - **A condicionada** (`tablas/v51_A_condicionada.csv`): solo los 21.298
    bloques del índice común (mixto, solo-Kp y persistencia tienen predicción
    en los 6 horizontes). 488 bloques Kp>=5; 199 de los 209 episodios son
    elegibles (inicio en el índice). `epis_inicio`: el bloque inicial del
    episodio está en alerta (antelación exacta L). `epis_algun_bloque`: alerta
    en bloques del episodio que están en el índice común; las alertas fuera
    del índice no cuentan.
  - **B política completa** (`tablas/v51_B_politica_completa.csv`): los 22.888
    bloques con Kp observado. Tres políticas: mixto solo (se abstiene sin
    viento), mixto+respaldo (solo-Kp con sus propios cortes cuando no hay
    viento) y persistencia (cobertura propia, 100 %). Dos recalls con
    denominadores explícitos:
    - `recall_con_abstencion` = TP / 528 (todos los bloques Kp>=5 de la
      rejilla; los bloques sin predicción cuentan como no detectados).
    - `recall_condicionado_a_prediccion` = TP / positivos con predicción
      disponible (512 en L=3 mixto).
- Métricas complementarias de episodios (definición fija: episodio = bloques
  Kp>=5 con inicios separados <= 9 h, 209 episodios en 2019-2026). A L=0 el
  inicio exacto es detección al comienzo, no aviso anticipado.
- Muestras por tabla: comparación multihorizonte (A) sobre el índice común
  (21.298); política completa (B) sobre 22.888; bootstrap mixto-persistencia
  sobre 21.298 y HPO frente a repositorio sobre las filas comunes de L=3
  (22.228) y, como sensibilidad, sobre 21.298; tabla anual sobre el índice
  común con bloques, bloques de tormenta y episodios elegibles explícitos por
  año (`tablas/v51_por_anio_L3.csv`).
- Bootstrap pareado por semanas naturales UTC (huecos conservados), 5.000
  réplicas; sensibilidad a bloques de 3, 7, 14 y 28 días sin cambios
  apreciables (`tablas/boot5_sensibilidad.csv`, generada por `an5.py`: dRMSE
  -0,167 en los cuatro tamaños; IC95 de dF1 con corte REC [0,038; 0,059] con
  bloques de 3 días, [0,037; 0,059] con 7 y [0,037; 0,060] con 14 y 28). Los
  intervalos no incluyen la incertidumbre de reajustar modelos ni de elegir
  cortes.

## Resultados (tablas v5.1, en `tablas/`)

Detección por bloque en L=3, evaluación A (índice común, 488 positivos,
199 episodios):

| Política | Corte | Precisión | Recall | F1 | Tiempo en alerta | Inicio exacto | Algún bloque |
| --- | --- | --- | --- | --- | --- | --- | --- |
| mixto | REC70_con_respaldo | 0,133 | 0,762 | 0,226 | 13,2 % | 106 | 144 |
| solo-Kp | REC70_con_respaldo | 0,108 | 0,732 | 0,189 | 15,5 % | 98 | 139 |
| persistencia | REC70_con_respaldo | 0,101 | 0,740 | 0,178 | 16,8 % | 98 | 144 |
| mixto | F1cut | 0,344 | 0,391 | 0,366 | 2,6 % | 22 | 74 |
| solo-Kp | F1cut | 0,336 | 0,355 | 0,345 | 2,4 % | 7 | 63 |
| persistencia | F1cut | 0,318 | 0,400 | 0,354 | 2,9 % | 9 | 65 |

Recall con abstención / condicionado a predicción (evaluación B, corte
REC70_con_respaldo) por horizonte:

| L | mixto | mixto+respaldo | persistencia |
| --- | --- | --- | --- |
| 0 | 0,699 / 0,721 | 0,722 / 0,722 | 0,771 / 0,771 |
| 3 | 0,739 / 0,762 | 0,761 / 0,761 | 0,742 / 0,742 |
| 6 | 0,695 / 0,713 | 0,716 / 0,716 | 0,710 / 0,710 |
| 9 | 0,636 / 0,652 | 0,661 / 0,661 | 0,678 / 0,678 |
| 12 | 0,546 / 0,559 | 0,564 / 0,564 | 0,617 / 0,617 |
| 24 | 0,311 / 0,319 | 0,312 / 0,312 | 0,489 / 0,489 |

(L=3 mixto con F1cut: 0,3864 con abstención y 0,3984 condicionado. En L=3,
mixto+respaldo: precisión 0,133, 13,2 % del tiempo en alerta, 108 de 209
episodios por inicio; persistencia: 0,102, 16,8 %, 101.)

Bootstrap pareado (diferencia mixto menos persistencia; IC95 entre corchetes):

| Comparación | L | Corte | n | dRMSE | dF1 |
| --- | --- | --- | --- | --- | --- |
| mixto-persistencia | 0 | REC | 21.298 | -0,128 [-0,134; -0,122] | +0,093 [0,071; 0,114] |
| mixto-persistencia | 3 | REC | 21.298 | -0,167 [-0,176; -0,158] | +0,048 [0,037; 0,059] |
| mixto-persistencia | 3 | F1cut | 21.298 | -0,167 [-0,176; -0,158] | +0,012 [-0,020; 0,047] |
| mixto-persistencia | 6 | REC | 21.298 | -0,199 [-0,209; -0,188] | +0,032 [0,024; 0,040] |
| mixto-persistencia | 9 | REC | 21.298 | -0,222 [-0,235; -0,209] | +0,035 [0,026; 0,043] |
| mixto-persistencia | 12 | REC | 21.298 | -0,239 [-0,254; -0,225] | +0,032 [0,023; 0,041] |
| mixto-persistencia | 24 | REC | 21.298 | -0,297 [-0,315; -0,277] | +0,026 [0,013; 0,040] |
| HPO-repo (filas comunes L=3) | 3 | REC | 22.228 | -0,002 [-0,0040; +0,0001] | +0,005 [-0,002; +0,011] |
| HPO-repo (índice común) | 3 | REC | 21.298 | -0,002 [-0,0040; -0,0000] | +0,004 [-0,003; +0,011] |

Por año (L=3, F1 con REC70_con_respaldo, índice común; bloques de tormenta y
episodios elegibles entre paréntesis):

| Año | Mixto | Persistencia | Bloques tormenta | Episodios |
| --- | --- | --- | --- | --- |
| 2019 | 0,242 | 0,138 | 21 | 12 |
| 2020 | 0,031 | 0,014 | 3 | 3 |
| 2021 | 0,106 | 0,100 | 25 | 15 |
| 2022 | 0,110 | 0,081 | 49 | 32 |
| 2023 | 0,181 | 0,122 | 64 | 30 |
| 2024 | 0,316 | 0,254 | 90 | 30 |
| 2025 | 0,309 | 0,308 | 155 | 45 |
| 2026 | 0,375 | 0,256 | 81 | 32 |

(2026 es un año parcial: los datos llegan hasta el 31 de octubre de 2026, con
último bloque de Kp 2026-10-31 21:00 UTC.)

Folds con corte de respaldo en REC70_con_respaldo (de 8 por modelo; ningún
umbral de validación alcanza recall 0,70):

| L | solo-Kp | mixto | persistencia |
| --- | --- | --- | --- |
| 0 | 0 | 0 | 0 |
| 3 | 2 | 0 | 0 |
| 6 | 5 | 5 | 5 |
| 9 | 8 | 7 | 7 |
| 12 | 8 | 8 | 7 |
| 24 | 8 | 8 | 8 |

Lectura:
- El mixto reduce el RMSE frente a persistencia en los seis horizontes
  (bootstrap IC95 siempre bajo 0; de -0,13 en L=0 a -0,30 en L=24).
- Con REC70_con_respaldo el mixto mejora el F1 por bloque frente a
  persistencia en todos los horizontes (L=3: +0,048 [0,037; 0,059]). Con F1cut
  la mejora solo tiene IC positivo en L=0; en L=6 el mixto queda por debajo
  (-0,031 [-0,060; -0,004]).
- El mixto no supera a persistencia todos los años: con F1cut pierde en 2024 y
  2025; con REC70_con_respaldo no pierde ninguno (2025 queda en empate
  práctico: 0,309 frente a 0,308). 2020 no
  tiene positivos útiles (3 bloques). Pocos bloques tormentosos por año:
  variabilidad alta.
- El mayor F1 del mixto frente al modelo solo-Kp en L=3 es compatible con un
  valor predictivo adicional del viento solar, sin aislar su contribución
  (no es ablación controlada y no hay bootstrap pareado mixto vs solo-Kp).
- REC70 es casi nunca alcanzable en validación desde L>=6 (a L=24 cae al
  respaldo en 8 de 8 folds en los tres modelos): leer esas filas como corte de
  respaldo, no como política REC70.
- A L=24 la persistencia detecta más con REC70_con_respaldo (0,489 frente a
  0,311 del mixto, con abstención), a costa del 26,4 % del tiempo en alerta
  (frente a 11,6 %): el compromiso detección-falsas alarmas empeora con L.
- Régimen sin viento (660 bloques, 16 positivos, L=3): respaldo MAE 0,724
  frente a persistencia 0,759; orientativo por pocos positivos.

## Candidato de hiperparámetros (separado del modelo actual)

La configuración actual del repositorio se mantiene. En el entorno canónico
(Python 3.12 con las dependencias de `requirements-lock.txt`), la
configuración 13 (800 iteraciones, tasa 0,04, 7 hojas, mínimo 100 por hoja,
l2 5, max_features 0,5, peso de tormenta 1) lidera la selección 2012-2018 con
RMSE 0,9014 frente a 0,9047 de la configuración del repositorio (mejora del
0,36 %), y también es primera con la purga adicional de 24 h (0,9013). En
prueba 2019-2026 la mejora de RMSE NO queda demostrada con el corte REC en
este entorno: dRMSE -0,002 con IC95 [-0,0040; +0,0001] en las filas comunes de
L=3 y [-0,0040; -0,0000] sobre el índice común (bootstrap pareado por semanas);
tampoco hay mejora de detección demostrada (los IC de F1 incluyen 0; no es
prueba de equivalencia). Queda como candidata experimental para regresión a
3 h, sin sustituir al modelo actual. Tablas completas:
`tablas/hpo5_L3_todas.csv` y `tablas/hpo5_L3_todas_purga24h.csv`.

## Límites abiertos (trabajo futuro, no bloquean)

- Disponibilidad real de Kp y OMNI al emitir (recepción y latencia) sin medir;
  el Kp definitivo y el OMNI histórico son sustitutos retrospectivos.
- Sin periodo posterior congelado con protocolo fijado.
- Sin calibración de probabilidad: solo frecuencia empírica por rango.
- Horizontes no múltiplos de 3 no evaluados.
- Referencia climatológica a L=12/24 no incluida.
- Requisitos de antelación por aplicación (redes, satélites, aviación, radio)
  sin definir.
- Comparación mixto vs solo-Kp sin bootstrap pareado; ablación controlada
  pendiente.

## Reproducción

Scripts en `scripts/`. Requieren los datos crudos de la sección Datos del
README principal (GFZ `Kp_def2000.wdc`...`Kp_def2026.wdc` y OMNI
`omni2_2000.dat`...`omni2_2026.dat`), por defecto en `data/raw` (variable
`KP_RAW_DIR` para otra ruta), y se ejecutan desde un directorio de trabajo
donde escriben sus salidas. Versiones y semillas fijadas en el contrato de
reproducción del README principal.

- `horizonte5.py L [hpo]`: regenera las predicciones y folds de un horizonte
  (`hor4_L<L>.csv`, unos 2,3 MB, NO incluidos en el repo; ~2-3 min por
  horizonte). Con `PURGA_ETIQUETAS_H=24` genera la variante `*_purga24h`.
- `an5.py`: índice común, tabla principal por bloque y bootstrap con
  sensibilidad al tamaño de bloque (`indice_comun_21298.csv`, `boot5.csv`,
  `boot5_sensibilidad.csv`).
- `an7.py`: las dos evaluaciones con máscaras explícitas
  (`v51_A_condicionada.csv`, `v51_B_politica_completa.csv`).
- `anio51.py`: tabla anual sobre el índice común (`v51_por_anio_L3.csv`).
- `fronteras2.py [24]`: verificación de fronteras desde los índices reales y
  folds completos con REC70_con_respaldo (`v51_fronteras*.csv`,
  `v51_folds_completo*.csv`); con argumento `24` aplica la purga adicional.
  Falla con aserción si algún cierre de etiqueta supera la primera emisión de
  la fase siguiente.
- `hpo5.py L N A B`: búsqueda de hiperparámetros por trozos (2012-2018);
  `PURGA_ETIQUETAS_H=24` para la variante.
