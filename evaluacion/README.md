# Evaluación docente

Herramientas para que uno o más docentes evalúen las respuestas sin conocer la condición. Instrucciones en [docs/06-evaluacion-docente.md](../docs/06-evaluacion-docente.md).

| Archivo | Descripción |
|---|---|
| `generar_evaluacion.py` | Genera correspondencia, cuadernillo y script del formulario a partir del CSV del experimentador |
| `plantilla_formulario.gs` | Plantilla de Google Apps Script que usa el generador |
| `crear_formulario.gs` | Script generado para las 60 respuestas de la tesis |
| `cuadernillo_evaluacion.pdf` | Cuadernillo entregado al docente |
| `correspondencia_privada.csv` | Código → solicitud y condición (en la tesis se mantuvo oculto hasta terminar la evaluación) |
| `puntajes_docente_1.csv` | Puntajes anonimizados del docente de la tesis, sin comentarios |

Para recalcular las métricas, une `puntajes_docente_1.csv` y `correspondencia_privada.csv` por la columna `codigo`.
