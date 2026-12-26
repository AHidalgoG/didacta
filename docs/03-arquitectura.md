# 03 · Arquitectura

```
┌─────────────────────── Computador del docente (sin Internet) ───────────────────────┐
│                                                                                      │
│   Docente ──► Interfaz web ──► Servidor local (FastAPI) ──► Ollama: Qwen3-4B (CPU)   │
│               (frontend/)        (backend/)                 base o adaptado          │
│                                      │                                               │
│                                      ▼                                               │
│                         Recuperador E5 + FAISS ◄── 6 programas MINEDUC indexados     │
│                                                                                      │
└──────────────────────────────────────────────────────────────────────────────────────┘
        ▲
        │ modelo adaptado (GGUF), una sola vez
  Ajuste QLoRA en Google Colab (entrenamiento/)
```

## Componentes

| Componente | Tecnología | Función |
|---|---|---|
| Interfaz | React + TypeScript | Conversaciones, biblioteca de PDF y recursos guardados |
| Servidor | FastAPI + SQLite | Orquesta RAG y generación; transmite la respuesta en NDJSON |
| Recuperación | `multilingual-e5-small` + FAISS `IndexFlatIP` | Fragmentos de 192 tokens (solapamiento 32), búsqueda exacta, k = 5 |
| Generación | Ollama + Qwen3-4B `Q4_K_M` | Contexto 4096, salida máx. 768 tokens, 6 hilos, 0 capas en GPU |
| Experimentador | Python + Textual | Ejecuta E01–E04 y guarda texto, fuentes y métricas |

## Flujo de una consulta

1. El docente escribe una solicitud (curso y asignatura opcionales).
2. Con RAG, el servidor convierte la consulta en vector con E5 y recupera los 5 fragmentos más similares.
3. Arma la instrucción con los pasajes (presupuesto: 4096 − 768 − 256 = 3072 tokens de entrada).
4. Ollama genera la respuesta y el servidor la transmite a la interfaz con las fuentes citadas.

## Por qué estas decisiones

- **R01 (fragmentación fija + E5):** fue la mejor de cuatro configuraciones (Recall@5 = 0,72) y la más rápida (44 ms por búsqueda).
- **Qwen3-4B:** 4.000 millones de parámetros, licencia Apache 2.0, GGUF oficial y ajustable en Colab.
- **Temperatura 0 y semilla 42:** el texto se repite dentro de un mismo equipo. Entre equipos distintos el texto puede variar.

El detalle técnico de cada componente está en el README y el archivo `*_SPEC.md` de su carpeta.
