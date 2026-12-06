# Uso de IA

Uso herramientas de IA en este proyecto de dos formas distintas: para desarrollarlo y dentro de la aplicación.

## Para desarrollar

| Herramienta | Para qué la usé |
| --- | --- |
| ChatGPT | Diseñar el flujo de predicción de Kp, comparar modelos, revisar la arquitectura y el uso de IA, y preparar código y pruebas. |
| Codex | Contrastar la documentación de NASA, NOAA y GFZ, diseñar el contrato causal con bloques GFZ cerrados, implementar entrenamiento, evaluación y registro, y rediseñar la web. |
| Gemini | Revisar el repositorio y la arquitectura frente a los requisitos de la asignatura. |
| Instinct (asistente personal con agentes de IA) | Redactar y corregir la documentación, revisar el repositorio en busca de errores e incoherencias, y escribir y probar código: el comprobante de salud, la separación de cobertura de emisión y de observación, el cliente de IA y el resumen en vivo. |

En el Proyecto III la IA escribió una parte importante del código, de las pruebas y de la documentación. Yo decidí qué se hacía y qué se presentaba, y revisé el resultado.

## Cómo lo verifiqué

- Ejecuto las pruebas de Python y de JavaScript, y la integración continua las repite en cada push a `main` y en cada pull request (no en cada push a la rama de trabajo).
- Las métricas, los cortes y las cifras del README salen de ejecutar el código sobre los archivos oficiales, con hashes de datos y de modelos en `manifiesto.json`.
- Cuando una herramienta de IA afirma algo sobre el código, lo compruebo contra el código antes de aceptarlo. Algunas revisiones de IA fueron incorrectas y las descarté.
- Los errores que corregí están descritos en el README: la columna Bz, el uso de un bloque de viento aún abierto y el error medio calculado tras convertir una decisión a Kp 5.
- Mantengo las limitaciones y los resultados negativos en la documentación, por ejemplo que el modelo detecta una parte de las tormentas.

## Dentro de la aplicación

- El Kp lo calcula siempre el modelo local de scikit-learn. La IA no lo modifica.
- El resumen en lenguaje natural del pronóstico lo redacta Groq (modelo `openai/gpt-oss-120b`, plan gratuito) a partir de un contexto cerrado con los datos ya validados. El Kp, el bloque y el nivel de riesgo salen siempre de una plantilla determinista; Groq solo añade una explicación sin cifras, y se descarta si trae números o afirma una alerta confirmada. Esa comprobación es parcial: no garantiza que el texto sea correcto. Si Groq falla o tarda, la web muestra solo la plantilla local. La web etiqueta el origen de cada resumen.
- Hugging Face (`openai/gpt-oss-20b`) sigue disponible en el cliente, pero con un token gratuito devolvió `402 Payment Required`, así que no se usa.
- El modo `mock` es el proveedor por defecto de `predict.py` y el de las pruebas; rotula la respuesta como simulada.
