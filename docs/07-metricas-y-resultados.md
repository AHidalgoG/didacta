# 07 · Métricas y resultados

## Métricas de calidad

Con los puntajes del docente (0 a 4 en cada dimensión), por condición:

| Métrica | Cálculo | Uso |
|---|---|---|
| **Precisión curricular** | Respuestas con 3 o 4 en exactitud ÷ 15 | Métrica de la hipótesis |
| Calificación (0–100) | Suma de las 4 dimensiones ÷ 16 × 100, promediada | Calidad global |
| Promedio por dimensión | Media de los 15 puntajes de una dimensión | Diagnóstico |

Las condiciones se comparan solicitud por solicitud: Wilcoxon para la calificación, McNemar exacto para la precisión e intervalo de Wilson al 95 % para la incertidumbre.

## Métricas de desempeño

Registradas automáticamente por el experimentador: tiempo hasta el primer texto, tiempo total, tokens por segundo, pico de memoria RAM y motivo de término.

## Resultados de calidad (PC-01, un docente)

| Condición | Precisión (IC 95 %) | Calificación | Exactitud | Cumplimiento | Claridad | Utilidad |
|---|---|---|---|---|---|---|
| E01 | 40 % (20–64) | 60,0 | 2,13 | 2,73 | 2,67 | 2,07 |
| E02 | 67 % (42–85) | 70,4 | 2,80 | 3,13 | 2,87 | 2,47 |
| E03 | 27 % (11–52) | 52,9 | 2,00 | 2,33 | 2,40 | 1,73 |
| E04 | 40 % (20–64) | 55,8 | 2,13 | 2,40 | 2,60 | 1,80 |

La única diferencia significativa es E04 − E02 (−14,6 puntos, p = 0,005): agregar QLoRA sobre RAG empeora la calidad.

## Resultados de desempeño (medianas, repetición 1)

| Equipo | CPU | RAM | Primer texto E01 / E04 (s) | Pico RAM máx. | Fallas |
|---|---|---|---|---|---|
| PC-01 | Ryzen 5 2600 | 16 GB | 8,6 / 44,9 | 4,41 GiB | 0/60 |
| PC-02 | Core i5-12400F | 16 GB | 5,4 / 16,2 | 5,01 GiB | 0/60 |
| PC-03 | Ryzen 7 7730U | 16 GB | 12,3 / 38,2 | 8,04 GiB | 0/60 |
| PC-04 | Core i5-1135G7 | 8 GB | 11,7 / 66,2 | 3,54 GiB | 31/60 |

## Archivos

- `datos/resultados/`: CSV completos de los 4 equipos (PC-01 con 3 repeticiones).
- `evaluacion/puntajes_docente_1.csv` + `evaluacion/correspondencia_privada.csv`: unidos por `codigo`, permiten recalcular todas las métricas de calidad.

El análisis completo está en los capítulos V y VI de la tesis.
