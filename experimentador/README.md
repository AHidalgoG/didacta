# Experimentador Didacta

Aplicación de terminal en Python y Textual para planificar ejecuciones de Didacta, registrar evidencia y preparar una evaluación ciega. El cliente utiliza la API local del backend para la inferencia, el RAG y la medición. Consulta [la especificación](EXPERIMENTADOR_SPEC.md) y [la preparación del backend](../backend-didacta/README.md).

## Instalación

Desde este directorio, en Windows, con Python 3.10 o posterior.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

En Linux o macOS usa `.venv/bin/python`. Una vez preparados los componentes, la aplicación usa exclusivamente la API HTTP de loopback y archivos locales.

## Preparar el backend

El diagnóstico requiere que `GET /api/estado` publique `experimentos.habilitados`. Si tu copia del backend aún no incluye ese campo, aplica [el parche del contrato](backend-estado-experimental.patch) desde el directorio del experimentador y reinicia el backend con su perfil experimental.

```powershell
$parche = (Resolve-Path .\backend-estado-experimental.patch).Path
git -C ..\backend-didacta apply --check $parche
git -C ..\backend-didacta apply $parche
```

1. Prepara Ollama, el modelo base y su tokenizer según el README del backend. Para E03 o E04 instala el GGUF adaptado y declara su etiqueta, cuantización y tokenizer en el perfil del backend. Para E02 o E04 prepara E5, habilita RAG y carga los PDF curriculares. Espera a que queden disponibles en la biblioteca.
2. Si también usas Didacta como docente, copia el YAML operativo del backend a un perfil experimental. En la copia activa `experimentos.habilitados: true` y asigna un puerto y rutas propios a `base_datos.ruta`, `base_datos.carpeta_documentos`, `rag.ruta_base_fragmentos` y `rag.ruta_indice`. Prepara el corpus en esa instancia. Mantén fijos los parámetros de inferencia, los documentos y los modelos durante el experimento. Usa una instancia dedicada de Ollama para evitar interferencias.
3. Desde `backend-didacta`, arranca la instancia con su entorno Python y el perfil elegido.

   ```powershell
   $env:DIDACTA_CONFIG = 'config.experimental.yaml'
   python -m app
   ```

4. En **Configuración** del experimentador guarda la URL de esa instancia, incluida la ruta `/api`. El valor de ejemplo es `http://127.0.0.1:8000/api`. El timeout del cliente debe dejar margen para la preparación, el RAG y la inferencia.

El perfil del experimentador contiene la conexión, los directorios y el identificador por defecto. Antes de iniciar o reanudar, el cliente verifica la habilitación experimental, la disponibilidad de Ollama, los modelos y los recursos aplicables a las condiciones elegidas. Para RAG comprueba además la biblioteca y su indexación. Una comprobación fallida bloquea el envío de solicitudes.

## Operación

| Sección | Operación |
| --- | --- |
| **Nuevo experimento** | Identifica el computador y selecciona un JSONL de `datasets/`. La interfaz valida el archivo, detecta cuántas consultas contiene y permite elegir entre una y todas. Marca condiciones y fija repeticiones. El resumen actualiza el total antes de pulsar **Iniciar**. |
| **Mis experimentos** | Selecciona un experimento y una unidad para consultar su respuesta completa y metadatos. Puedes reanudar experimentos locales pendientes, importar un JSON de intercambio, exportar JSON o CSV y generar rúbricas. |
| **Configuración** | Edita la URL, timeout, directorios y equipo por defecto. Las rutas relativas se resuelven desde `config.yaml`. La reanudación usa la conexión original y comprueba el equipo y el corpus registrados. |

La conexión a la URL configurada se muestra sobre las tres pestañas y se actualiza al abrir la aplicación, al guardar la configuración y cada 15 segundos. Abre **Diagnóstico** para consultar hardware, Ollama, modelos, RAG y el modo experimental. Al iniciar o reanudar se ejecuta una revisión nueva, aunque el diagnóstico esté cerrado. El panel de progreso aparece durante el lote y se oculta al terminar o pausar.

| Condición | Modelo | RAG |
| --- | --- | --- |
| E01 | Base | No |
| E02 | Base | Sí |
| E03 | Adaptado | No |
| E04 | Adaptado | Sí |

El plan usa las primeras N consultas en el orden del archivo. El orden del plan es repetición, solicitud y condición ascendente. Los pedidos se ejecutan uno a uno. El tiempo transcurrido suma el tiempo conocido de las solicitudes activas y terminadas, y la estimación de tiempo restante usa su promedio. Las duraciones perdidas por interrupción quedan vacías. **Pausar** y `Ctrl+Q` permiten que la solicitud activa termine y se guarde antes de detener el lote o cerrar. Si se pierde contacto después de iniciar un pedido, el registro se marca indeterminado y el POST se conserva como intento único. Al reanudar se avanza a la primera unidad todavía sin intento. El bloqueo del diario impide dos ejecuciones simultáneas del mismo experimento.

### Dataset

`datasets/piloto.jsonl` contiene dos solicitudes breves. Cada línea UTF-8 corresponde a una solicitud. Los campos `id_solicitud` y `mensaje` son obligatorios, y el identificador debe ser único dentro del dataset. `curso` y `asignatura` son opcionales.

```json
{"id_solicitud":"P01","mensaje":"Propón una actividad para representar fracciones equivalentes.","curso":"4° básico","asignatura":"Matemática"}
```

### Archivos y evaluación

Cada experimento guarda en `resultados/<UUID>/` un `manifiesto.json` con el nombre del dataset, las consultas seleccionadas y su SHA-256 canónico, el entorno y los parámetros del plan. La reanudación verifica la huella y reconstruye el plan a partir de esa copia, incluso si el archivo original cambia. `ejecuciones.jsonl` registra sesiones, inicios, resultados y cierres de forma incremental. Conserva el texto original, las opciones efectivas, las fuentes, las métricas del backend y los errores. Un motivo `length` se muestra como truncamiento. Las mediciones no disponibles quedan en `null`. Cada ejecución llama una vez al endpoint experimental, sin continuaciones.

Las exportaciones se escriben en `exportaciones/` dentro del experimento. El JSON versionado sirve para trasladar el experimento y consultarlo en otro equipo. Las copias importadas quedan disponibles para consulta y exportación. En el CSV hay una fila por unidad, incluidos los pendientes, y los campos anidados se codifican en JSON. Para abrirlo en hojas de cálculo, las celdas de texto que podrían interpretarse como fórmula reciben un apóstrofo inicial. El intercambio JSON conserva los originales.

**Preparar rúbricas** crea un subdirectorio para cada docente con `respuestas.json`, `rubrica.csv` e instrucciones. Incluye únicamente la repetición 1 de cada combinación planificada y señala las respuestas truncadas, incompletas o ausentes. Los dos docentes reciben los mismos códigos y orden aleatorio, sin equipo, condición, modelo, latencia ni fuentes estructuradas. El texto puede contener citas o pistas propias de la generación. Entrega solo la carpeta del docente correspondiente y conserva `correspondencia_privada.json` para relacionar las evaluaciones posteriormente. La rúbrica piloto adapta los cuatro criterios de la pauta previa de selección del LLM.

## Política de residencia

La ruta experimental del backend solicita la descarga previa de los modelos Didacta, genera con `keep_alive=0` y reporta su residencia. El recorrido usa la política de LLM en frío y carece de solicitudes separadas de calentamiento. En condiciones con RAG, E5 puede cargarse en la primera recuperación y quedar residente hasta una condición sin RAG. La respuesta registra si estaba residente antes y después. Al comparar tiempos, distingue los estados de E5 y conserva las advertencias. La limpieza de cachés internas de Ollama no está verificada. El calentamiento del benchmark previo de selección de modelos pertenece a otro protocolo.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Las pruebas automatizadas verifican la conexión y el diagnóstico, el resumen y la validación del dataset, la persistencia del subconjunto, el progreso durante la ejecución, la reanudación y las exportaciones. También cubren el registro ante interrupciones y la evaluación ciega. Usan un transporte HTTP controlado. El piloto optativo envía solo la primera solicitud del dataset, una vez por cada condición disponible, y usa un directorio temporal.

```powershell
$env:DIDACTA_PILOTO_REAL = 'http://127.0.0.1:8000/api'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v -k PilotoReal
```
