# Backend de Didacta

API local para consultar el currículo chileno y generar material docente. FastAPI atiende en loopback. Ollama ejecuta Qwen3 en CPU, la biblioteca usa E5 y FAISS, y SQLite conserva los datos del docente y los datos de recuperación.

## Abrir el prototipo integrado

Mantén `backend-didacta` y `frontend-didacta` en el mismo directorio. Instala las dependencias y prepara Ollama, Qwen3 y E5 según las secciones siguientes. Desde el frontend, ejecuta `npm ci` y `npm run build` antes de iniciar o reiniciar FastAPI. Abre [Didacta](http://127.0.0.1:8000/). FastAPI sirve `frontend-didacta/dist` y la API bajo la misma dirección. La API también se puede ejecutar de forma independiente. Para desarrollo, consulta el [README del frontend](../frontend-didacta/README.md).

## Instalación y arranque

Usar Python 3.13 de 64 bits. Preparar el entorno desde la raíz del proyecto. La instalación inicial necesita acceso a los índices de paquetes o a un directorio con las ruedas correspondientes. Para desarrollo, instalar `requirements-dev.txt` en lugar del archivo de ejecución.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app
```

El lanzador lee la dirección y el puerto de `config.yaml` y usa un solo worker. Con los valores iniciales, `uvicorn app.main:app --host 127.0.0.1 --port 8000` es equivalente. Consultar `GET http://127.0.0.1:8000/api/estado` después de iniciar. Los recursos de referencia de la API están en `/docs` (operaciones desplegables) y `/openapi.json`. Ambos funcionan sin CDN. Para usar un archivo de configuración alternativo, establecer `DIDACTA_CONFIG` antes de iniciar. Las rutas relativas se resuelven desde la raíz del proyecto. Los cambios se aplican al reiniciar.

### Preparación local de esta estación

El entorno `.venv-runtime` usa Python 3.13 y reutiliza las dependencias CPU compatibles del entorno de referencia, junto con los paquetes HTTP y de prueba disponibles localmente. Se verificaron las versiones de 66 distribuciones sin consultar índices de paquetes. En `modelos/` están los dos GGUF de Didacta, `Qwen3-4B-Q4_K_M.gguf` y `Qwen3-4B-Taller-QLoRA-v2-Q4_K_M.gguf`. Cada archivo comparte un enlace duro NTFS con su blob en `.ollama-local/models/` para evitar duplicar los pesos. Git ignora ambas carpetas.

En esta estación, `.didacta-local/iniciar.ps1` prepara la instancia dedicada de Ollama en `127.0.0.1:11435`, verifica el modelo base y arranca la API en `127.0.0.1:8000`. Conserva la instancia de escritorio en su puerto original. La configuración local habilita la ruta experimental y mantiene el modelo base para el uso docente. Si el daemon dedicado ya está activo, también se puede iniciar solo el backend.

```powershell
$env:DIDACTA_CONFIG = '.didacta-local/config.yaml'
.\.venv-runtime\Scripts\python.exe -m app
```

### Preparar Ollama y Qwen3

1. Instalar Ollama con soporte para `think: false` en `/api/chat`. Usar una versión registrada y comprobarla con `ollama --version` y `GET http://127.0.0.1:11434/api/version`.
2. Desactivar las funciones de nube de Ollama en su configuración o con `OLLAMA_NO_CLOUD=1` en el entorno del daemon antes de iniciarlo. Mantener `OLLAMA_HOST=127.0.0.1:11434` y configurar `OLLAMA_NUM_PARALLEL=1` y `OLLAMA_MAX_LOADED_MODELS=1` en una instancia dedicada. Si la aplicación de escritorio ya administra ese puerto, aplicar los cambios y reiniciarla. Si se administra en consola, usar `ollama serve`.
3. Preferir `Qwen3-4B-Q4_K_M.gguf` del benchmark. Su SHA-256 es `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. Comprobarlo con `Get-FileHash -Algorithm SHA256`. Si se usa otro artefacto, registrar procedencia, revisión, hash, cuantización y diferencias.
4. Crear un `Modelfile` junto al GGUF con el contenido de abajo. Desde esa carpeta, ejecutar `ollama create didacta-qwen3-4b:base -f Modelfile`. Comprobar la plantilla con `ollama show --modelfile didacta-qwen3-4b:base` y conservar su identificación. Si el importador no asigna una plantilla de chat compatible con Qwen3, preparar la plantilla oficial del artefacto en el Modelfile antes de validar.

```text
FROM ./Qwen3-4B-Q4_K_M.gguf
```

El backend envía `num_gpu=0`, `num_ctx=4096`, `num_predict=768`, `temperature=0.0`, `seed=42`, `num_thread=6` y `think=false` según la configuración inicial. Antes de validar, comprobar durante una inferencia `ollama ps` y `GET /api/ps` de Ollama para observar CPU, memoria GPU y contexto efectivo. Revisar el diagnóstico del runner para los hilos, la plantilla y la ausencia de razonamiento explícito. Confirmar que los tokens informados por Ollama caben en el presupuesto y que una cancelación interrumpe el trabajo del runner y permite otra solicitud. El cliente cierra la conexión HTTP upstream incluso antes del primer fragmento. La equivalencia del motor y de la plantilla requiere comprobarse con el binario instalado.

Preparar también el `tokenizer.json` del modelo generativo. Para el GGUF original se verificó que el vocabulario ordinario y las 151.387 reglas BPE del tokenizer local de `Qwen3-Embedding-0.6B` coinciden con el GGUF Qwen3-4B. Se usa solamente su archivo de tokenizer, cuyo SHA-256 es `93623af029cdc69b87f2864d3b2cc2424fdf16684f15e139b5b9d08ec34ced91`. Guardarlo en `modelos/tokenizadores/qwen3/tokenizer.json` o configurar `llm.ruta_tokenizador_base`. Para otra variante, configurar un tokenizer compatible en `llm.ruta_tokenizador_adaptado`.

### Importar el modelo adaptado mediante QLoRA

El archivo `modelos/Qwen3-4B-Taller-QLoRA-v2-Q4_K_M.gguf` contiene los pesos fusionados de Qwen3-4B. Su SHA-256 es `9b0da1e54fe9bfaae2697451d8f36e662c18096182b946e8c09db59a3fa643b4`. El encabezado GGUF v3 declara `general.file_type=15` y `general.quantization_version=2`, con 216 tensores Q4_K, 37 Q6_K y 145 F32. Ollama 0.40.22 confirma `Q4_K_M`.

Desde la raíz del backend, usar el puerto de `llm.url` en la configuración que se cargará. En esta estación corresponde al puerto 11435.

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11435'
Get-FileHash modelos/Qwen3-4B-Taller-QLoRA-v2-Q4_K_M.gguf -Algorithm SHA256
ollama create didacta-qwen3-4b:qlora-v2 -f ollama/Modelfile.qlora-v2
ollama list
ollama show didacta-qwen3-4b:qlora-v2
```

Las dos configuraciones apuntan `llm.modelo_adaptado` a `didacta-qwen3-4b:qlora-v2` y declaran `Q4_K_M`. El modelo docente y E01/E02 conservan `didacta-qwen3-4b:base`. E03 y E04 usan el mismo tokenizador local que la base. Coinciden los IDs de las 151.643 entradas del vocabulario, los 26 tokens añadidos y las 151.387 reglas BPE del archivo local. Los GGUF comparten los IDs de inicio, fin y relleno. El GGUF adaptado declara normalización NFC. La comprobación del presupuesto se hizo con texto en español del PDF de prueba y las solicitudes de integración.

El importador usa la plantilla Jinja incluida en el GGUF adaptado. `/api/show` informa su SHA-256 `a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8`. El texto de la plantilla difiere del GGUF base. Ambas renderizaron el mismo encuadre en ejemplos de mensajes de Didacta con y sin historial, con `think=false`. El Modelfile fija `top_k=40` y `top_p=0.9` para reproducir los valores efectivos de la base, ya que el GGUF adaptado incluye sus propios valores de muestreo. La temperatura y el resto de las opciones de inferencia se aplican desde el backend.

En esta estación, `ollama create` informó un error de acceso al finalizar la escritura del manifiesto. La API confirmó que la etiqueta quedó registrada con el identificador `d69780fb10ed19172a6c68d24930fcfcffb5a2e60b34edc40b36d817440fbeb1` y los parámetros del Modelfile. El manifiesto de la base conservó su identificador.

La instancia dedicada usa `llm.mapear_pesos: true` y `LLAMA_ARG_REPACK=0` para reducir la memoria comprometida al cargar Qwen3 en paralelo con E5. Ambos modelos usan el mismo modo de carga en esta estación. Las opciones de generación y recuperación se conservan. Registrar este modo de carga al medir memoria o latencia. [Carga de modelos en Ollama 0.40.22](https://github.com/ollama/ollama/blob/v0.40.22/llm/llama_server.go#L642-L677), [opciones de llama-server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

Documentación de Ollama para la preparación y la comprobación. [Modo local y opciones del servidor](https://docs.ollama.com/faq), [importación de GGUF](https://docs.ollama.com/import), [API de chat](https://docs.ollama.com/api/chat), [controles de razonamiento](https://docs.ollama.com/capabilities/thinking), [modelos residentes](https://docs.ollama.com/api/ps).

### Preparar embeddings

Copiar el snapshot completo de `intfloat/multilingual-e5-small`, incluidos `modules.json`, los pesos, el tokenizador y la configuración de pooling, a `modelos/embeddings/multilingual-e5-small`. También se puede apuntar `rag.ruta_modelo_embeddings` a una copia local preparada. Para una preparación conectada, usar en un entorno de preparación `hf download intfloat/multilingual-e5-small --revision <commit> --local-dir modelos/embeddings/multilingual-e5-small`. Registrar el commit del snapshot. El backend calcula una huella local de tokenizer, configuración y pesos, carga el modelo en CPU bajo demanda y exige archivos locales.

## Contrato HTTP

Prefijo `http://127.0.0.1:8000/api`. Los identificadores HTTP son UUID y las fechas son ISO 8601 en UTC. Las operaciones ordinarias usan JSON. Un error HTTP incluye `{"error":{"codigo":"...","mensaje":"..."}}` y, si corresponde, campos de validación. Los conflictos ocupados devuelven `409`. Reintentar una operación de escritura únicamente si se conoce su resultado o tras consultar el estado.

| Operación | Solicitud de ejemplo | Respuesta |
| --- | --- | --- |
| `GET /estado` | Sin cuerpo | Disponibilidad de componentes, biblioteca, actividad y el booleano `experimentos.habilitados` del perfil activo. |
| `GET /conversaciones` | Sin cuerpo | Conversaciones ordenadas por actividad. |
| `POST /conversaciones` | `{"titulo":"Fracciones","curso":"4° básico","asignatura":"Matemática"}` | `201` y conversación. |
| `PATCH /conversaciones/{id}` | `{"titulo":"Fracciones equivalentes","asignatura":null}` | Conversación actualizada. |
| `DELETE /conversaciones/{id}` | Sin cuerpo | `204`. Conflicto si la conversación está generando. |
| `GET /conversaciones/{id}/mensajes` | Sin cuerpo | Historial ordenado, todos los intentos y sus fuentes. |
| `POST /mensajes` | `{"id_conversacion":"<UUID>","mensaje":"Crea una guía.","curso":"4° básico"}` | Flujo NDJSON. |
| `POST /mensajes/{id}/cancelar` | Sin cuerpo, con UUID de **respuesta** | `202`. Esperar `fin` o consultar el historial. |
| `POST /mensajes/{id}/reintentar` | `{"id_conversacion":"<UUID>"}`, con UUID del **mensaje docente** | Nuevo flujo NDJSON para el último turno si quedó detenido, falló o no tiene respuesta. |
| `GET /documentos` y `GET /documentos/{id}` | Sin cuerpo | Estados `pendiente`, `procesando`, `disponible` y `error`. Se pueden consultar durante la indexación. |
| `POST /documentos` | `curl.exe -F "archivos=@base.pdf" -F "archivos=@programa.pdf" http://127.0.0.1:8000/api/documentos` | `202` con `documentos` aceptados y `errores` por archivo. Con un rechazo único devuelve su código HTTP. Con rechazos múltiples sin aceptados devuelve `422`. |
| `DELETE /documentos/{id}` | Sin cuerpo | `204` o `409` durante trabajo pesado. |
| `GET /recursos` y `GET /recursos/{id}` | Sin cuerpo | Recursos con Markdown y fuentes. |
| `POST /recursos` | `{"id_mensaje":"<UUID de la respuesta>","titulo":"Mi guía"}` | `201` y copia de la respuesta persistida. |
| `PATCH /recursos/{id}` | `{"titulo":"Guía revisada"}` | Recurso actualizado. |
| `DELETE /recursos/{id}` | Sin cuerpo | `204`. |
| `GET /preferencias` | Sin cuerpo | `{"tema":"claro"}` por defecto. |
| `PATCH /preferencias` | `{"tema":"oscuro"}` | Preferencias persistidas. |
| `POST /experimentos/ejecutar` | `{"id_solicitud":"S001","condicion":"E02","mensaje":"Diseña una actividad.","curso":"4° básico"}` | JSON final experimental cuando se habilita. |

Curso y asignatura omitidos heredan el contexto guardado. En mensajes y reintentos, `null` borra el valor para esa generación y una cadena lo reemplaza para esa generación. Para cambiar la conversación se usa `PATCH /conversaciones/{id}`. En un reintento se reutiliza el texto docente y se vuelve a resolver el contexto con esa misma regla. Filtrar respuestas con `es_intento_actual: true` para mostrar el intento más reciente. El historial conserva los anteriores. La generación toma como contexto las parejas completas más recientes que caben.

### Streaming y fuentes

El cliente de navegador usa `fetch` con POST y lee el cuerpo `application/x-ndjson` con un decodificador UTF-8 incremental. Cada línea completa corresponde a un evento. Los estados y las fuentes llegan separados del Markdown.

```jsonl
{"tipo":"inicio","id_mensaje":"<UUID respuesta>","id_mensaje_docente":"<UUID docente>"}
{"tipo":"estado","estado":"recuperando"}
{"tipo":"estado","estado":"generando"}
{"tipo":"delta","contenido":"# Guía de aprendizaje\n"}
{"tipo":"fin","id_mensaje":"<UUID respuesta>","estado":"completado","motivo_finalizacion":"stop","fuentes":[],"advertencias":[],"error":null,"metricas":null}
```

Con biblioteca vacía se emite el estado `sin_fuentes` y se continúa. Una falla de recuperación finaliza con `error`. Un corte del stream sin `fin` se trata como interrupción. `motivo_finalizacion: "length"` identifica el límite de salida cuando Ollama lo reporta. Un evento `fin` indica `completado`, `detenido` o `error`. Si la persistencia falla, trae un error explícito. Una fuente contiene `id_documento`, `nombre_archivo`, `pagina`, `fragmento`, `id_fragmento`, `texto` y `similitud`. Son los pasajes incluidos en el prompt. La validez pedagógica de la respuesta se revisa por separado.

El presupuesto cuenta los tokens de cada mensaje con el tokenizer local del LLM, incluida la solicitud completa con los encabezados y pasajes curriculares. Reserva la salida y margen para el encuadre de roles y la plantilla. Si falta el archivo local, el backend mantiene la estimación conservadora por bytes UTF-8 y la informa como advertencia. Con métricas activas devuelve el método, la estimación y los tokens reportados por Ollama. R01 usa el tokenizador de E5 para fragmentar y verificar su propio presupuesto de consultas. Una consulta demasiado extensa se rechaza con un error identificable.

El frontend integrado adapta Markdown y eventos de estado, carga los bytes de los PDF y usa los UUID devueltos por la API. SQLite conserva el cuaderno. La copia y la exportación se realizan en el navegador. CORS habilita por defecto los orígenes de desarrollo `http://127.0.0.1:5173` y de vista previa `http://127.0.0.1:4173`.

### Experimentación y métricas

Activar `experimentos.habilitados` y reiniciar. E01 y E02 usan el modelo base. E03 y E04 usan el adaptado. E02 y E04 activan RAG y requieren una biblioteca disponible. El servicio devuelve solicitud y condición, texto, modelo y hash de plantilla, opciones aplicadas, configuración de recuperación, pasajes recuperados e incluidos, motivo, estado, métricas y errores. Los fallos de disponibilidad antes de ejecutar se entregan como errores HTTP. En modo experimental se solicita descarga de los modelos Didacta residentes, se usa `keep_alive=0`, se registra la residencia y se libera E5 al entrar a condiciones sin RAG. El motor puede aplicar cachés internas cuya eliminación no está verificada.

`metricas.habilitadas` activa la instrumentación docente y el tiempo por documento durante ese arranque. En experimentos se intenta medir siempre. Latencia total comprende la preparación de dependencias, recuperación, inferencia y persistencia, y termina antes de cerrar el muestreo. TTFT visible se mide hasta la primera emisión de un delta por el backend. El muestreo reporta segundos, bytes y porcentaje de CPU agregado (puede superar 100 %). El pico RSS conjunto exige observar backend, daemon del puerto configurado y runner. El pico parcial se reporta por separado. RSS puede contar memoria compartida y el muestreo solo considera los picos observados de esos procesos. Mediciones ausentes devuelven `null`. Los umbrales y comparaciones de latencia pertenecen a la validación experimental posterior.

## Datos locales y recuperación

- `datos/didacta.db` conserva el cuaderno y el catálogo de documentos. `datos/documentos/` guarda los PDF con nombre interno UUID. La huella SHA-256 impide duplicados de contenido y admite nombres repetidos. El límite inicial es 50 MiB por PDF y diez PDF por lote. Los PDF escaneados sin capa de texto requieren una versión con texto.
- `datos/rag/fragmentos.db` conserva texto, página física, orden, vectores e identidad del modelo. Las operaciones de publicación y eliminación hacen la transacción SQLite con la base de fragmentos adjunta y journal de rollback. FAISS se actualiza en serie y es reconstruible. Tras una interrupción se descarta la vista FAISS dudosa y se reconstruye desde los vectores de documentos disponibles. Los trabajos pendientes o interrumpidos se retoman. Si cambia la huella de la configuración o los pesos, se vuelven a preparar los documentos afectados.
- Para reconstruir FAISS, reiniciar el backend. El arranque genera una copia nueva desde SQLite incluso si `indice.faiss` falta o está corrupto. Conservar juntos `didacta.db`, `fragmentos.db` y los PDF si se hace una copia de seguridad con el proceso detenido. La configuración indica las rutas reales. El esquema actual es la primera versión. Una actualización futura del esquema requiere una migración explícita.
- Se admite un único proceso y una generación activa. La indexación pesada y la generación toman turnos exclusivos. La cola de PDF se reconstruye desde sus estados persistidos al iniciar. Durante RAG o indexación, las operaciones cortas y la cancelación siguen disponibles. Si se está calculando la consulta RAG, el backend espera ese paso local y cancela antes de abrir la inferencia.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Las pruebas también se pueden ejecutar con `python -m unittest discover -v`. Usan bases y carpetas temporales. `tests/test_api.py` y `tests/test_nucleo.py` usan dobles controlados de Ollama o del transporte HTTP. `tests/test_rag.py` prueba PDF y FAISS reales con embeddings de prueba, e incluye la regresión con E5, el corpus y el índice reales.

Para repetir la prueba integral con los modelos reales, iniciar Ollama, preparar E5 y el tokenizer, y establecer `DIDACTA_OLLAMA_REAL=1` antes de ejecutar `python -m unittest -v tests.test_ollama_real`. La prueba usa Uvicorn en un puerto local efímero, un cuaderno temporal y conexiones Python limitadas a loopback. Comprueba generación en CPU, streaming progresivo, cancelación, reintento, fuentes, persistencia, gestión documental, métricas y condiciones E01/E02. El runner debe ejecutarse en la misma máquina para comprobar su RSS conjunto.

Para comprobar E03 y E04 con el modelo instalado en la instancia dedicada, ejecutar la prueba de integración con un PDF sintético y bases temporales.

```powershell
$env:DIDACTA_CONFIG = '.didacta-local/config.yaml'
$env:DIDACTA_OLLAMA_ADAPTADO_REAL = '1'
.\.venv-runtime\Scripts\python.exe -m unittest -v tests.test_ollama_real.OllamaReal.test_condiciones_adaptadas_en_loopback
```

La prueba comprueba que ambas respuestas usan el GGUF adaptado, los parámetros configurados y el tokenizador local. E03 prescinde de recuperación y E04 incorpora los cinco pasajes de R01. La validación experimental definitiva queda pendiente.

Para activar esa regresión, establecer `DIDACTA_REFERENCIA_R01` a la carpeta de `asistente-docente-local` (referencia `e906eb993ab7e6a9840d90b488661a739cb075e8`) con sus seis PDF, E5 y el índice R01. Si los JSON `consultas_rag_*.json` están en una ubicación distinta del directorio padre, configurar `DIDACTA_CONSULTAS_R01`. Ejecutar `python -m unittest -v tests.test_rag`. La prueba coteja fragmentos completos, vectores y posiciones de los rankings, con tolerancia numérica para empates.

Para la prueba final offline, preparar ambos modelos, desconectar Internet manteniendo loopback y arrancar Ollama y Didacta. Probar carga de un PDF, una generación referenciada, otra detenida, un reintento, guardado de recurso y reinicio. Registrar versión de Ollama, identidad de cada GGUF, configuración efectiva y equipo, además de lo observado en el runner.

La integración añade una prueba del cliente web contra un servidor real con datos temporales. Consulta [las instrucciones de prueba del frontend](../frontend-didacta/README.md#pruebas).

### Verificaciones de esta entrega

- Pasaron 18 pruebas de la suite controlada con `pytest -q -p no:cacheprovider`. Las tres pruebas con artefactos reales se habilitan por separado.
- Pasó la regresión R01 con E5 y FAISS reales. Coincidieron los 3.526 fragmentos, los vectores dentro de la tolerancia numérica y el orden de los cinco resultados para las 30 consultas. La repetición se ejecutó con Ollama sin modelos residentes tras detectar presión de memoria en la ejecución concurrente. El backend informa explícitamente la falta de memoria si E5 no puede calcular los vectores.
- Se importó el GGUF original en Ollama 0.40.22. El runner informó seis hilos, una ventana de 4.096 tokens y cero capas enviadas a GPU. La prueba integral comprobó además memoria GPU cero y ausencia de truncamiento en los registros del runner.
- Pasó el recorrido real con Qwen3-4B, E5 y FAISS. Cubrió generación progresiva, cancelación con texto parcial, reintento del mismo turno, conflicto concurrente, persistencia después de reiniciar, carga e indexación de PDF, eliminación documental, conservación de las fuentes en un recurso y condiciones E01 y E02. El log del runner confirmó la cancelación de la tarea de inferencia.
- Pasó la prueba del GGUF adaptado por HTTP. E03 terminó con `stop`, cero pasajes y 112 tokens de entrada frente a 111 estimados. E04 terminó con `stop`, cinco pasajes de R01 y 1.351 tokens de entrada frente a 1.350 estimados. Los registros confirman una ventana de 4.096 tokens, seis hilos, ejecución en CPU y ausencia de truncamiento. Ambos casos devolvieron texto sin razonamiento explícito.
- Una respuesta real transmitió 302 deltas e incorporó cinco fuentes. El presupuesto estimó 1.361 tokens y Ollama informó 1.362. El pico RSS conjunto observado durante esa generación fue de 4.663.013.376 bytes.
- Se ejecutó el recorrido sin salida a Internet de los procesos bajo prueba. El cliente y el backend restringieron las conexiones Python a loopback. Ollama usó el modo sin nube, los proxies HTTP y HTTPS apuntaron a un puerto local sin servicio y el runner informó `--offline`. La prueba conservó la conectividad del resto del equipo.
- El arranque operativo en `127.0.0.1:8000` devolvió HTTP 200 en `/api/estado` y `/openapi.json`. La API informó el modelo base instalado, E5 preparado y el índice local inicializado.
