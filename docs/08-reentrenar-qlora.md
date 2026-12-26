# 08 · Reentrenar QLoRA

Es la principal línea de trabajo futuro: el ajuste de la tesis empeoró la calidad, probablemente porque las respuestas de referencia se generaron con ChatGPT.

## Cómo se hizo en la tesis

| Aspecto | Valor |
|---|---|
| Entorno | Google Colab, GPU A100; Transformers 4.57.1, PEFT 0.17.1, bitsandbytes 0.48.2 |
| Base | Qwen3-4B en NF4 (4 bits, doble cuantización, cálculo en BF16) |
| LoRA | r = 16, α = 32, dropout 0,05, en las capas lineales (~0,81 % de los parámetros) |
| Entrenamiento | `paged_adamw_8bit`, tasa 2×10⁻⁴ constante, lote 1 con acumulación de 8, 5 épocas, semilla 42 |
| Datos | 216 solicitudes de entrenamiento y 54 de validación (432 y 108 registros, con y sin pasajes) |
| Selección | Menor pérdida de validación: época 2 (1,569); después hubo sobreajuste |
| Conversión | Fusión en FP16 → GGUF con llama.cpp → cuantización `Q4_K_M` |

Ver [`entrenamiento/`](../entrenamiento/) para los archivos.

## Qué cambiar

1. **Datos del docente:** usar como respuestas de referencia las correcciones escritas por docentes en el formulario ([06](06-evaluacion-docente.md)), o respuestas revisadas por ellos.
2. **Completitud:** el ajuste anterior acortó las respuestas (de 612 a 189 tokens en mediana). Incluir ejemplos completos para actividades y evaluaciones.
3. **Conversión equivalente:** convertir también el modelo base con el mismo procedimiento y plantilla, para que la comparación aísle solo el efecto del ajuste.
4. **Evaluar igual:** repetir las 4 condiciones con el mismo banco de 15 solicitudes y la misma rúbrica, para comparar con los resultados de la tesis.

## Registrar el nuevo modelo

```powershell
ollama create didacta-qwen3-4b:qlora-v3 -f ollama/Modelfile.qlora-v3
```

Y actualizar `llm.modelo_adaptado` en `backend/config.yaml`. Registra siempre el hash SHA-256 del GGUF.
