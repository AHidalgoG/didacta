# 02 · Instalación en Windows

La instalación necesita Internet una sola vez, para descargar dependencias y modelos. Después, Didacta funciona sin conexión.

## 1. Requisitos

- Windows 10/11, 16 GB de RAM recomendados (con 8 GB se observaron fallas).
- [Python 3.13](https://www.python.org/) de 64 bits.
- [Node.js 24](https://nodejs.org/) con npm.
- [Ollama](https://ollama.com/) con soporte para `think: false`.

## 2. Modelos

Crea la carpeta `backend/modelos/` y coloca ahí:

| Archivo | Origen | SHA-256 |
|---|---|---|
| `Qwen3-4B-Q4_K_M.gguf` | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) | `7485fe6f…34fdf5` |
| `Qwen3-4B-Taller-QLoRA-v2-Q4_K_M.gguf` | Modelo adaptado (ver [`entrenamiento/`](../entrenamiento/)) | `9b0da1e5…a643b4` |
| `embeddings/multilingual-e5-small/` | [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (snapshot completo, incluido `modules.json`) | — |
| `tokenizadores/qwen3/tokenizer.json` | Tokenizador de Qwen3 (ver README del backend) | `93623af0…ced91` |

Las huellas completas están en [`backend/README.md`](../backend/README.md). Verifícalas con:

```powershell
Get-FileHash backend\modelos\Qwen3-4B-Q4_K_M.gguf -Algorithm SHA256
```

Los GGUF no se suben a GitHub (pesan más de 100 MB).

## 3. Registrar los modelos en Ollama

Desde `backend/modelos/`:

```powershell
"FROM ./Qwen3-4B-Q4_K_M.gguf" | Out-File -Encoding ascii Modelfile
ollama create didacta-qwen3-4b:base -f Modelfile
cd ..
ollama create didacta-qwen3-4b:qlora-v2 -f ollama/Modelfile.qlora-v2
ollama list
```

Usa exactamente esas etiquetas: el backend las busca por nombre.

## 4. Interfaz y servidor

```powershell
cd frontend
npm.cmd ci
npm.cmd run build
cd ..\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app
```

Abre <http://127.0.0.1:8000/>. Para comprobar el estado: <http://127.0.0.1:8000/api/estado>. Todos los componentes deben aparecer como disponibles.

## 5. Configuración

`backend/config.yaml` controla rutas, parámetros de inferencia y modos. Los dos interruptores importantes:

- `experimentos.habilitados: true` → activa la API del experimento (necesaria para el experimentador).
- `metricas.habilitadas: true` → registra tiempos y memoria en el uso normal.

Los cambios se aplican al reiniciar el servidor.
