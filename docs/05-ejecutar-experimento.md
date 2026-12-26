# 05 · Ejecutar el experimento

## 1. Preparar el servidor

En `backend/config.yaml`:

```yaml
experimentos:
  habilitados: true
```

Reinicia el servidor y confirma en `/api/estado` que ambos modelos, E5 y los 6 documentos están disponibles.

## 2. Abrir el experimentador

```powershell
cd experimentador
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

En **Configuración**, verifica la URL `http://127.0.0.1:8000/api`.

## 3. Crear el experimento

En **Nuevo experimento**:

- **Computador:** un identificador sin datos personales (por ejemplo, `PC-01`).
- **Dataset:** `dataset_evaluacion_15.jsonl` (15 solicitudes: 5 por asignatura y 5 por tipo de tarea).
- **Condiciones:** E01, E02, E03 y E04.
- **Repeticiones:** 1 (en la tesis, PC-01 hizo 3 para comprobar la repetibilidad).

Cada ejecución tarda entre 20 segundos y 3 minutos según el equipo y la condición. Las 60 ejecuciones toman entre 45 minutos y 2 horas.

## 4. Condiciones de la tesis

- Equipos desconectados de Internet.
- Mismos modelos, documentos y parámetros en todos los equipos.
- No usar el computador para otras tareas durante el lote.

## 5. Exportar

En **Mis experimentos**, exporta a **CSV**. Ese archivo es la entrada de la evaluación docente ([06](06-evaluacion-docente.md)) y tiene el mismo formato que los de `datos/resultados/`.

Cada fila contiene el texto generado, las fuentes recuperadas y las métricas: tiempo hasta el primer texto, tiempo total, tokens por segundo, pico de memoria y motivo de término (`stop` o `length` si se truncó).

> El campo `pico_cpu_pct` se registra, pero en Windows produce valores por sobre el máximo teórico, por lo que no se usó en la tesis.
