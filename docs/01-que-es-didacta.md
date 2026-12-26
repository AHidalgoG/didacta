# 01 · Qué es Didacta

## El problema

Los docentes preparan guías, actividades y evaluaciones alineadas con los programas de estudio del MINEDUC. Los asistentes de IA actuales suelen funcionar en la nube: requieren Internet estable y envían los datos a servicios externos. Muchas escuelas tienen conectividad limitada y computadores sin tarjeta gráfica.

## La propuesta

Didacta ejecuta todo en el computador del docente:

- **Modelo de lenguaje:** Qwen3-4B cuantizado a 4 bits (`Q4_K_M`), ejecutado con Ollama solo en CPU.
- **RAG:** antes de responder, busca los 5 pasajes más relevantes de los programas de estudio y se los entrega al modelo, que cita la página de origen.
- **QLoRA:** una versión del modelo ajustada con ejemplos de tareas docentes. El ajuste se hace una sola vez en Google Colab; después se usa localmente.

## La pregunta de investigación

¿En qué medida RAG y QLoRA, en un modelo liviano ejecutado sin GPU, permiten generar contenido docente con precisión curricular, comparado con el mismo modelo sin estas técnicas, y con qué costo en tiempo y memoria?

**Hipótesis:** el sistema completo (RAG + QLoRA), sin GPU, sin Internet y con menos de 8 GB de memoria, alcanza una precisión curricular de al menos 80 % y supera al modelo sin estas técnicas.

**Dictamen:** se rechaza (de forma preliminar). La mejor condición fue el modelo base con RAG (67 %); el sistema completo obtuvo 40 %, igual que la línea base.

## Las cuatro condiciones

| Condición | Modelo | RAG | Qué permite medir |
|---|---|---|---|
| E01 | Base | No | Línea base |
| E02 | Base | Sí | Efecto de RAG (E02 − E01) |
| E03 | Adaptado | No | Efecto de QLoRA (E03 − E01) |
| E04 | Adaptado | Sí | Sistema completo (E04 − E01) |

## Alcance

- Cursos: 3.° y 4.° básico.
- Asignaturas: Lenguaje y Comunicación, Matemática y Ciencias Naturales.
- Corpus: 6 programas de estudio del MINEDUC (ver [`datos/corpus`](../datos/corpus/)).
- Equipos: 4 computadores con Windows 11, sin GPU habilitada ni Internet.
