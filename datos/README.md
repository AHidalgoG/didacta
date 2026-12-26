# Datos

## `corpus/`

`descargar_programas.py` descarga los 6 programas de estudio del MINEDUC (Lenguaje, Matemática y Ciencias Naturales de 3.° y 4.° básico) desde curriculumnacional.cl y verifica que coincidan con la versión usada en la tesis. Los PDF no se incluyen en el repositorio.

```powershell
python datos/corpus/descargar_programas.py
```

## `resultados/`

CSV exportados por el experimentador, uno por equipo. Los nombres de los equipos se reemplazaron por PC-01 a PC-04.

| Archivo | Equipo | Ejecuciones |
|---|---|---|
| `pc01_ryzen5-2600.csv` | Torre, Ryzen 5 2600, 16 GB | 180 (3 repeticiones) |
| `pc02_i5-12400f.csv` | Torre, Core i5-12400F, 16 GB | 60 |
| `pc03_ryzen7-7730u.csv` | Portátil, Ryzen 7 7730U, 16 GB | 60 |
| `pc04_i5-1135g7_8gb.csv` | Portátil, Core i5-1135G7, 8 GB | 60 (31 con error) |

Las 15 solicitudes del experimento están en [`experimentador/datasets/dataset_evaluacion_15.jsonl`](../experimentador/datasets/dataset_evaluacion_15.jsonl).
