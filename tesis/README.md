# Tesis

| Carpeta | Contenido |
|---|---|
| `documento/` | Fuente LaTeX del documento (clase `memoria-icci`, biblatex ISO 690 con Biber) |
| `presentacion/` | Presentación de la defensa (Beamer, plantilla oficial ICCI) |

## Compilar

- **Documento:** subir la carpeta a Overleaf o compilar con `latexmk -pdf main.tex`.
- **Presentación:** `pdflatex presentacion_didacta.tex` dos veces (la segunda calcula la numeración "x de n").

> **Pendiente:** copiar en `documento/` la versión final exportada desde Overleaf (*Menu → Download → Source*).
