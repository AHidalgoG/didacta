# Didacta

**Asistente docente que funciona completo en el computador del profesor, sin GPU y sin Internet.**

Didacta genera material para clases de 3.° y 4.° básico (orientaciones curriculares, actividades y evaluaciones) con un modelo de lenguaje liviano (Qwen3-4B) que consulta los programas de estudio del MINEDUC mediante RAG y que fue adaptado a tareas docentes con QLoRA.

Este repositorio reúne el prototipo, las herramientas del experimento y los datos de la tesis *"Revisión sistemática y prototipado de LLMs Local-First con RAG y QLoRA para apoyo docente en entornos con conectividad limitada"* (Ingeniería Civil en Computación e Informática, Universidad Arturo Prat, 2026).

## Qué se encontró

Se compararon cuatro condiciones sobre las mismas 15 solicitudes. Un docente evaluó las 60 respuestas sin saber de qué condición venía cada una.

| Condición | Modelo | RAG | Precisión curricular | Calificación (0–100) |
|---|---|---|---|---|
| E01 (línea base) | Base | No | 40 % | 60,0 |
| **E02** | Base | Sí | **67 %** | **70,4** |
| E03 | Adaptado (QLoRA) | No | 27 % | 52,9 |
| E04 (sistema completo) | Adaptado (QLoRA) | Sí | 40 % | 55,8 |

1. **RAG aporta:** con los programas de estudio, la precisión sube de 40 % a 67 %.
2. **El ajuste QLoRA de este trabajo resta:** produce respuestas más cortas y de menor calidad.
3. **Funcionar en local es viable, con límites:** funciona en CPU en equipos de 16 GB; con 8 GB no fue estable.

Los resultados son preliminares (un docente, 15 solicitudes). El detalle está en [docs/07-metricas-y-resultados.md](docs/07-metricas-y-resultados.md).

## Estructura

| Carpeta | Contenido |
|---|---|
| [`backend/`](backend/) | Servidor local (FastAPI): RAG con E5 + FAISS, conexión con Ollama y API del experimento |
| [`frontend/`](frontend/) | Interfaz web del docente (React) |
| [`experimentador/`](experimentador/) | Aplicación de terminal que ejecuta las condiciones E01–E04 y registra métricas |
| [`entrenamiento/`](entrenamiento/) | Cómo se entrenó y convirtió el modelo adaptado con QLoRA |
| [`evaluacion/`](evaluacion/) | Generador del formulario y cuadernillo para la evaluación docente ciega |
| [`datos/`](datos/) | Script para descargar el corpus y resultados anonimizados de los 4 equipos |
| [`tesis/`](tesis/) | Documento de la tesis y presentación de la defensa (LaTeX) |
| [`docs/`](docs/) | Documentación paso a paso |

## Por dónde empezar

| Quiero… | Leer |
|---|---|
| Entender el proyecto | [01 · Qué es Didacta](docs/01-que-es-didacta.md) y [03 · Arquitectura](docs/03-arquitectura.md) |
| Instalarlo y usarlo | [02 · Instalación en Windows](docs/02-instalacion-windows.md) y [04 · Indexar documentos](docs/04-indexar-documentos.md) |
| Repetir el experimento | [05 · Ejecutar el experimento](docs/05-ejecutar-experimento.md) y [06 · Evaluación docente](docs/06-evaluacion-docente.md) |
| Continuar la investigación | [08 · Reentrenar QLoRA](docs/08-reentrenar-qlora.md) y la sección *Trabajo futuro* |

## Inicio rápido (Windows)

Requisitos: Python 3.13 (64 bits), Node.js 24, [Ollama](https://ollama.com) y los modelos descritos en [docs/02](docs/02-instalacion-windows.md).

```powershell
# 1. Corpus curricular
python datos/corpus/descargar_programas.py

# 2. Interfaz
cd frontend; npm.cmd ci; npm.cmd run build; cd ..

# 3. Servidor
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app
```

Luego abre <http://127.0.0.1:8000/> y carga los PDF de `datos/corpus/pdf/` en **Biblioteca curricular**.

## Trabajo futuro

- **Aprender del docente:** reentrenar QLoRA con las correcciones que los docentes escriben en el formulario, en lugar de respuestas generadas con ChatGPT.
- **Hardware mínimo:** probar modelos más pequeños en equipos de 8 GB, donde se observaron fallas.
- **Más evidencia:** sumar docentes (para medir concordancia con kappa) y más solicitudes.

## Autores

Alonso Hidalgo y Francisco Meza. Profesor patrocinante: Mauricio Oyarzún Silva.
Facultad de Ingeniería y Arquitectura, Universidad Arturo Prat, Iquique, Chile.

Para citar este trabajo, consulta [`CITATION.cff`](CITATION.cff).
