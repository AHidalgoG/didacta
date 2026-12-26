# Entrenamiento QLoRA

Esta carpeta reúne lo necesario para reproducir el modelo adaptado `Qwen3-4B-Taller-QLoRA-v2-Q4_K_M.gguf`.

## Contenido esperado

| Archivo | Descripción |
|---|---|
| `qlora_didacta.ipynb` | Notebook de Google Colab: carga en NF4, entrenamiento LoRA, selección por validación, fusión y conversión a GGUF |
| `dataset/entrenamiento.jsonl` | 216 solicitudes con respuesta de referencia (432 registros, con y sin pasajes) |
| `dataset/validacion.jsonl` | 54 solicitudes (108 registros) |

> **Pendiente:** agregar aquí el notebook y el dataset usados en la tesis.

El Modelfile para registrar el modelo en Ollama está en [`backend/ollama/Modelfile.qlora-v2`](../backend/ollama/Modelfile.qlora-v2).

## Modelo resultante

- Archivo: `Qwen3-4B-Taller-QLoRA-v2-Q4_K_M.gguf` (no se sube a GitHub por su tamaño).
- SHA-256: `9b0da1e54fe9bfaae2697451d8f36e662c18096182b946e8c09db59a3fa643b4`
- Enlace de descarga: *agregar (Hugging Face o Google Drive)*.

Los parámetros y las mejoras propuestas están en [docs/08-reentrenar-qlora.md](../docs/08-reentrenar-qlora.md).
