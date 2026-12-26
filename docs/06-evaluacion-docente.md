# 06 · Evaluación docente

La calidad la evalúa un docente sin saber qué condición generó cada respuesta.

## 1. Generar el material

```powershell
pip install markdown
python evaluacion/generar_evaluacion.py datos/resultados/pc01_ryzen5-2600.csv salida_evaluacion
```

Usa la repetición 1 de las 60 respuestas y produce:

| Archivo | Para qué |
|---|---|
| `correspondencia_privada.csv` | Relaciona cada código (01–60) con su solicitud y condición. **No se entrega al docente.** |
| `cuadernillo.html` | Las 60 respuestas con formato, para leer o imprimir (se puede guardar como PDF). |
| `crear_formulario.gs` | Script que crea el Google Form automáticamente. |

El orden es aleatorio (semilla `20261221`) y nunca deja dos respuestas de la misma solicitud seguidas.

## 2. Crear el Google Form

1. Entra a <https://script.google.com> y crea un proyecto nuevo.
2. Pega el contenido de `crear_formulario.gs` y ejecuta la función `crearFormulario`.
3. Autoriza los permisos; el script entrega el enlace del formulario.

## 3. La rúbrica

Cada respuesta se puntúa de 0 a 4 en cuatro dimensiones:

| Dimensión | 4 | 3 | 2 | 1 | 0 |
|---|---|---|---|---|---|
| Exactitud curricular | Alineada y correcta | Imprecisiones menores | Errores relevantes con base correcta | Errores graves o desajuste curricular | Incorrecta o vacía |
| Cumplimiento | Todos los requisitos | Omite un aspecto menor | Parte sustancial | Muy pocos requisitos | No responde |
| Claridad | Clara y coherente | Defectos menores | Organización deficiente | Difícil de comprender | Incomprensible |
| Utilidad pedagógica | Utilizable con revisión habitual | Ajustes menores | Cambios importantes | Rehacer casi por completo | Inaplicable |

Además: si contiene información incorrecta, cuánto tiempo tomaría dejarla lista y comentarios opcionales.

## 4. Datos de la tesis

En [`evaluacion/`](../evaluacion/) están la correspondencia y los puntajes anonimizados del docente de la tesis (`puntajes_docente_1.csv`). Los comentarios escritos no se publican.
