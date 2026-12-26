# Especificaciones del backend — Didacta

## 1. Contexto y propósito

Desarrollar el backend de Didacta, un asistente de inteligencia artificial para docentes de educación básica y media en Chile, especialmente en establecimientos con conectividad limitada. El sistema permitirá consultar información curricular y generar planificaciones, guías, actividades y evaluaciones mediante un modelo de lenguaje local y recuperación documental (RAG).

El backend forma parte del trabajo de título «Revisión sistemática y prototipado de LLMs Local-First con RAG y QLoRA para apoyo docente en entornos con conectividad limitada». Debe servir tanto al prototipo de uso docente como a la futura validación experimental, sin desarrollar dos núcleos de generación diferentes.

El frontend de Didacta ya existe y actualmente utiliza servicios simulados. El nuevo backend deberá proporcionar servicios reales mediante una API local. Se prioriza una implementación funcional, correcta, ligera, mantenible y coherente con la arquitectura especificada.

## 2. Alcance del desarrollo

### 2.1 Incluido

- API HTTP local para las funcionalidades del asistente.
- Inferencia local mediante Ollama, generación progresiva de texto y cancelación.
- RAG local: extracción de PDF, fragmentación, embeddings, indexación, recuperación y referencias documentales.
- Construcción de prompts con instrucciones pedagógicas, contexto curricular, curso, asignatura e historial pertinente.
- Gestión local de conversaciones, mensajes, documentos, recursos guardados y preferencias.
- Configuración centralizada de los componentes y parámetros de ejecución.
- Instrumentación básica de rendimiento y recursos computacionales, desactivable.
- Capacidad de utilizar el modelo original o uno adaptado previamente mediante QLoRA, con o sin RAG, a través del mismo núcleo de generación.
- Pruebas, documentación de instalación y ejecución, y contrato de comunicación compatible con el frontend existente y el futuro experimentador.

### 2.2 Fuera del alcance

- Entrenar, cuantizar o seleccionar experimentalmente modelos durante el funcionamiento de la aplicación.
- Repetir o finalizar la primera etapa de selección de componentes; desarrollar el experimentador completo, sus datasets, sus rúbricas o su análisis estadístico.
- Rediseñar el frontend, desarrollar un instalador final o incorporar funciones que no respondan a las necesidades del prototipo.
- Incorporar registro de usuarios, autenticación remota, colaboración, sincronización en la nube, búsqueda web, API de LLM remotos, pagos o sistemas de gestión escolar.
- Introducir microservicios, contenedores obligatorios, colas externas u otras infraestructuras innecesarias.

El código de `AHidalgoG/asistente-docente-local` es una referencia técnica y experimental, no una dependencia obligatoria. Se permite implementar los componentes desde cero o aprovechar partes existentes si ello facilita una solución correcta. No copiar código por el solo hecho de que exista ni modificar ese repositorio. La implementación debe conservar las decisiones funcionales y experimentales establecidas en esta especificación.

## 3. Arquitectura

Implementar un monolito modular en Python. El backend se ejecuta como una aplicación local, con responsabilidades separadas y un servicio de aplicación central. Ollama opera como motor de inferencia local, mediante su propia API; no constituye un servicio remoto de Internet.

```text
 Frontend Didacta                  Experimentador (futuro)
    Uso docente                      Validación experimental
          |                                  |
          +---------- API local -------------+
                           |
                     service.py
                           |
             constructor_prompt.py
                           |
           +---------------+---------------+
           |               |               |
          RAG             LLM       Gestión de datos
     FAISS + SQLite      Ollama          SQLite
           |               |
     Embeddings CPU   Modelo local GGUF

       Configuración y métricas: módulos transversales
```

### 3.1 Responsabilidades

| Componente | Responsabilidad |
| --- | --- |
| `main.py` | Inicializar la aplicación FastAPI, cargar la configuración, preparar los componentes, registrar rutas y gestionar su ciclo de vida. |
| `service.py` | Coordinar las operaciones de aplicación: consultas, generación, documentos, persistencia y cancelación. Reutilizar el mismo flujo generativo para el docente y las pruebas experimentales. |
| `constructor_prompt.py` | Construir los mensajes para el LLM, respetando el presupuesto de contexto y preservando las referencias de los fragmentos incorporados. |
| `api/` | Exponer endpoints, validar entradas y serializar salidas. Delegar las operaciones al servicio de aplicación; no implementar aquí la lógica de RAG ni la inferencia. |
| `llm/` | Encapsular la comunicación con Ollama, selección del modelo, streaming, cancelación y estadísticas de inferencia. |
| `rag/` | Gestionar extracción, fragmentación, embeddings, índice vectorial, indexación y recuperación. Entregar fragmentos y metadatos; no generar la respuesta del asistente. |
| `gestion_datos/` | Administrar SQLite y las operaciones de persistencia propias de la aplicación. |
| `configuracion/` | Leer, validar y proporcionar los parámetros del sistema. |
| `metricas/` | Medir latencias, estadísticas de generación y recursos computacionales. |

Las dependencias entre módulos deben ser explícitas. La API no debe acceder directamente a SQLite, FAISS ni Ollama. El servicio coordina interfaces sencillas de los módulos; cada módulo encapsula sus detalles de implementación. Evitar capas, clases abstractas y patrones de diseño que no aporten valor al tamaño del prototipo.

### 3.2 Local-First

El procesamiento, la generación y los datos deben permanecer en el computador. Una vez preparados los modelos y dependencias, todas las funciones esenciales deben operar sin acceso a Internet. La conexión HTTP entre frontend, backend y Ollama utiliza la interfaz de bucle local (`127.0.0.1`), por lo que no requiere conectividad externa.

La instalación y descarga inicial de modelos y dependencias puede requerir Internet. El usuario podrá obtener nuevos documentos o modelos de manera externa e incorporarlos localmente; no se requiere un módulo de actualización en línea. No realizar descargas automáticas, telemetría, llamadas a CDN, solicitudes a servicios remotos ni fallback a la nube durante el uso normal. Si falta un recurso local, informar el problema y cómo prepararlo, sin descargarlo silenciosamente.

## 4. Tecnologías y configuración inicial

| Elemento | Tecnología |
| --- | --- |
| Lenguaje | Python, versión compatible con las dependencias seleccionadas |
| API y servidor | FastAPI, Uvicorn |
| Esquemas | Pydantic |
| Motor de inferencia | Ollama, API HTTP nativa local |
| Modelo generativo inicial | Qwen3-4B, GGUF Q4_K_M |
| Procesamiento PDF | PyMuPDF |
| Embeddings | Sentence Transformers / PyTorch en CPU, `intfloat/multilingual-e5-small` |
| Búsqueda vectorial | FAISS CPU |
| Datos relacionales y metadatos RAG | SQLite |
| Configuración | YAML |
| Monitorización | psutil |
| Pruebas | pytest |

Seleccionar versiones compatibles y fijarlas en las dependencias del proyecto. No utilizar llama.cpp directamente ni mantener un segundo motor de inferencia. Ollama es el único motor generativo previsto para este backend.

El modelo y los parámetros siguientes constituyen la configuración inicial de desarrollo, no una selección experimental definitiva. Deben poder cambiarse sin modificar el código de negocio.

### 4.1 LLM local

| Parámetro | Valor inicial |
| --- | --- |
| Modelo | Qwen3-4B (candidato L02 del benchmark existente) |
| Archivo GGUF de referencia | `Qwen3-4B-Q4_K_M.gguf` |
| Cuantización | Q4_K_M |
| Etiqueta local sugerida en Ollama | `didacta-qwen3-4b:base` |
| URL local | `http://127.0.0.1:11434` |
| Dispositivo objetivo | CPU, sin aceleración GPU |
| Ventana de contexto | 4096 tokens |
| Máximo de generación | 768 tokens |
| Temperatura | 0.0 |
| Semilla | 42 |
| Hilos CPU del LLM | 6, configurable según equipo |
| Razonamiento explícito | Desactivado |
| Generaciones simultáneas | 1 |
| Streaming | Habilitado |

El SHA-256 registrado del GGUF utilizado en las pruebas preliminares es:

```text
7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5
```

Preferir el mismo archivo local, importado en Ollama, cuando esté disponible. Si se utiliza otra distribución del modelo, registrar su procedencia, revisión, cuantización, identificador y diferencia respecto del artefacto anterior. No asumir que una etiqueta comercial equivale a los mismos pesos. No incluir pesos de modelos en Git.

Utilizar la API de chat de Ollama con mensajes estructurados. Configurar explícitamente el contexto, límite de salida, temperatura, semilla, hilos, ejecución CPU y modo sin razonamiento según las opciones soportadas por la versión instalada. Comprobar su aplicación efectiva y la plantilla de conversación. No confundir ocultar texto de razonamiento con desactivar su generación. Documentar cualquier parámetro que Ollama no permita controlar de manera equivalente. No exigir que el modelo produzca JSON complejo: la salida normal será texto, preferentemente Markdown sencillo.

El modelo adaptado mediante QLoRA se preparará fuera del backend y se incorporará como otro artefacto compatible con Ollama. El backend debe poder seleccionarlo cuando esté instalado; no ejecutar entrenamiento ni cargar simultáneamente ambos modelos por defecto. Si todavía no existe, informar su indisponibilidad sin sustituirlo por el modelo original.

### 4.2 RAG local — configuración R01

Implementar inicialmente el recuperador seleccionado en el capítulo V del trabajo de título, manteniendo la semántica del procedimiento evaluado, aunque su código se implemente de nuevo.

| Parámetro | Valor |
| --- | --- |
| Identificador de configuración | R01 |
| Extracción | Texto por página física del PDF (numeración desde 1) |
| Fragmentación | Fija por tokens, por página |
| Tamaño máximo | 192 tokens |
| Solapamiento | 32 tokens |
| Tokenizador | `intfloat/multilingual-e5-small`, sin tokens especiales para contar fragmentos |
| Embeddings | `intfloat/multilingual-e5-small` |
| Dimensión | 384 |
| Precisión | FP32 |
| Prefijo de pasajes | `passage: ` |
| Prefijo de consultas | `query: ` |
| Normalización | L2, vectores float32 |
| Índice | FAISS `IndexFlatIP` con identificadores persistentes (por ejemplo, `IndexIDMap2`) |
| Similitud | Coseno mediante producto interno de vectores normalizados |
| Top-k | 5 |
| Tamaño de lote de embeddings | 8 |
| Dispositivo | CPU |
| Filtros por curso y asignatura | No aplicados inicialmente |

Conservar texto, documento, página y orden del fragmento. Normalizar espacios de forma equivalente al procedimiento R01, preservar el texto fuente y comprobar que cada fragmento cumpla el límite de tokens con el tokenizador indicado. El tamaño no se mide en palabras: no utilizar los antiguos valores de 180 palabras y 30 palabras del indexador preliminar.

La consulta de recuperación se basa inicialmente en la solicitud del usuario, sin filtros adicionales ni reordenamiento. El curso y la asignatura opcionales contextualizan el prompt del LLM. No introducir recuperación híbrida, reranking, umbrales de similitud arbitrarios, reformulación automática de consultas ni nuevas estrategias de fragmentación en la configuración inicial. Si se proponen posteriormente, deben identificarse como configuraciones distintas.

La biblioteca del prototipo será dinámica: no limitarla a seis PDF o 3526 fragmentos, ni exigir cinco resultados si existen menos. Recuperar hasta cinco fragmentos válidos ordenados por similitud. Permitir cambiar documentos sin reentrenar el LLM. La equivalencia de R01 se comprobará con el corpus de referencia y, si están disponibles, los rankings y consultas del benchmark previo. No afirmar equivalencia únicamente por coincidir en los hiperparámetros.

## 5. Estructura del repositorio

```text
backend-didacta/
├── app/
│   ├── main.py
│   ├── service.py
│   ├── constructor_prompt.py
│   ├── api/
│   │   ├── conversaciones.py
│   │   ├── mensajes.py
│   │   ├── documentos.py
│   │   ├── recursos.py
│   │   ├── preferencias.py
│   │   └── esquemas.py
│   ├── llm/
│   │   ├── service.py
│   │   └── ollama.py
│   ├── rag/
│   │   ├── service.py
│   │   ├── procesamiento.py
│   │   ├── fragmentacion.py
│   │   ├── embeddings.py
│   │   ├── base_vectorial.py
│   │   ├── indexacion.py
│   │   └── recuperacion.py
│   ├── gestion_datos/
│   │   ├── conexion.py
│   │   ├── modelos.py
│   │   └── repositorios/
│   │       ├── conversaciones.py
│   │       ├── mensajes.py
│   │       ├── recursos.py
│   │       ├── documentos.py
│   │       └── preferencias.py
│   ├── configuracion/
│   │   └── cargador.py
│   └── metricas/
│       ├── rendimiento.py
│       └── recursos.py
├── datos/                         # Generado localmente
│   ├── didacta.db
│   ├── documentos/
│   └── rag/
│       ├── fragmentos.db
│       └── indice.faiss
├── tests/
├── config.yaml
├── requirements.txt
├── .gitignore
├── README.md
└── BACKEND_SPEC.md
```

La estructura indica los límites de responsabilidad. Añadir `__init__.py` y archivos auxiliares cuando corresponda. Se permiten ajustes menores de nombres o agrupación justificados por la implementación, sin cambiar la arquitectura. `service.py` y `constructor_prompt.py` permanecen directamente en `app/`. Mantener `datos/` separado del código. No incorporar una carpeta de experimentación completa: el experimentador será un cliente independiente.

## 6. Gestión de datos

Utilizar SQLite para los datos de aplicación, con nombres en español, `snake_case` y sin tildes. Identificadores de aplicación mediante UUID representados como TEXT. Fechas como texto ISO 8601 con zona horaria consistente (preferentemente UTC). Activar las claves foráneas en cada conexión. Usar consultas parametrizadas, transacciones y conexiones con un ciclo de vida adecuado para FastAPI.

### 6.1 Base de datos de aplicación — `datos/didacta.db`

**conversaciones**

| Atributo | Tipo | Restricción |
| --- | --- | --- |
| id_conversacion | TEXT | PK |
| titulo | TEXT | NOT NULL |
| curso | TEXT | NULL |
| asignatura | TEXT | NULL |
| fecha_creacion | TEXT | NOT NULL |
| fecha_actualizacion | TEXT | NOT NULL |

**mensajes**

| Atributo | Tipo | Restricción |
| --- | --- | --- |
| id_mensaje | TEXT | PK |
| id_conversacion | TEXT | FK a conversaciones, NOT NULL |
| origen | TEXT | NOT NULL; `docente` o `llm` |
| contenido | TEXT | NOT NULL |
| estado | TEXT | NOT NULL; `completado`, `detenido`, `error` |
| fecha_creacion | TEXT | NOT NULL |
| fuentes_json | TEXT | NULL; referencias documentales de la respuesta |

**recursos**

| Atributo | Tipo | Restricción |
| --- | --- | --- |
| id_recurso | TEXT | PK |
| id_mensaje | TEXT | FK a mensajes, NULL |
| titulo | TEXT | NOT NULL |
| contenido | TEXT | NOT NULL |
| fecha_creacion | TEXT | NOT NULL |
| fecha_actualizacion | TEXT | NOT NULL |
| fuentes_json | TEXT | NULL; copia de las referencias disponibles |

**documentos**

| Atributo | Tipo | Restricción |
| --- | --- | --- |
| id_documento | TEXT | PK |
| nombre_archivo | TEXT | NOT NULL |
| ruta_archivo | TEXT | NOT NULL |
| tamano_archivo | INTEGER | NOT NULL; bytes |
| estado | TEXT | NOT NULL; `pendiente`, `procesando`, `disponible`, `error` |
| mensaje_error | TEXT | NULL |
| fecha_carga | TEXT | NOT NULL |
| fecha_indexacion | TEXT | NULL |

**preferencias**

| Atributo | Tipo | Restricción |
| --- | --- | --- |
| clave | TEXT | PK |
| valor | TEXT | NOT NULL |

### 6.2 Reglas de persistencia

- Una conversación contiene cero o más mensajes. Eliminar una conversación elimina sus mensajes (`ON DELETE CASCADE`).
- Un recurso puede provenir de un mensaje. Guardar una copia de su contenido y referencias; si se elimina el mensaje, conservar el recurso (`ON DELETE SET NULL`). Permitir renombrarlo y eliminarlo independientemente.
- Registrar el mensaje del docente antes de generar. Acumular la respuesta en memoria y escribirla al finalizar o cancelar, evitando una escritura SQLite por token. `generando` es un estado transitorio en memoria, no un estado final de la tabla.
- Conservar la respuesta parcial en caso de cancelación o error cuando sea posible. Si la aplicación se cierra abruptamente, una respuesta en curso puede perderse; no simular su finalización. Mantener el mensaje del docente para que pueda reintentar.
- Mantener un orden estable del historial, incluso con fechas iguales. Actualizar la fecha de la conversación al modificarla o añadir mensajes. No duplicar el último mensaje al construir el prompt.
- `fuentes_json` es una extensión mínima del modelo relacional acordado para preservar las referencias históricas sin crear tablas adicionales. Contiene datos estructurados validados (por ejemplo: documento, página física, fragmento y texto de referencia cuando proceda), no contenido inventado por el LLM. La API devuelve un arreglo de objetos, no una cadena JSON codificada.
- Las preferencias de usuario (inicialmente tema claro/oscuro) no modifican los parámetros técnicos del experimento.
- Guardar los PDF como archivos locales, con rutas controladas por la aplicación y nombres internos que eviten colisiones. No confiar en rutas arbitrarias suministradas por el cliente.
- Inicializar las tablas de forma idempotente. Si cambia el esquema, preservar los datos existentes mediante una migración sencilla o documentar explícitamente el procedimiento de actualización.

### 6.3 Datos de RAG — `datos/rag/`

Mantener una segunda base SQLite para los fragmentos y sus metadatos, independiente de `didacta.db`, y un índice FAISS persistente. El módulo RAG administra ambos.

Cada fragmento debe tener un identificador entero compatible con FAISS, un `id_documento` estable, nombre visible, página física, número de fragmento, texto y, cuando sea necesario, información para reconstruir o verificar su vector. Mantener metadatos de indexación suficientes para identificar la configuración y versión del embedding, huella del PDF y correspondencia entre el índice y la base relacional. No imponer una clave foránea entre archivos SQLite distintos.

El agente puede elegir el esquema interno y el mecanismo de reconstrucción del índice, siempre que permita recuperar los pasajes originales, añadir, reemplazar y eliminar documentos, verificar consistencia y recuperarse de interrupciones sin entregar fragmentos obsoletos. No es obligatorio almacenar los vectores dos veces, salvo que sea la estrategia elegida para reconstrucción segura. Si cambia el modelo de embeddings o la fragmentación, invalidar/reconstruir el índice correspondiente antes de utilizarlo; no mezclar representaciones incompatibles.

## 7. API y contrato de comunicación

La API se expondrá inicialmente en `http://127.0.0.1:8000/api`. Utilizar JSON para operaciones ordinarias, `multipart/form-data` para PDF y un protocolo de streaming documentado para la generación. Se propone NDJSON (un objeto JSON por línea) por su simplicidad con solicitudes POST; se acepta SSE si se justifica y se conserva el mismo contrato semántico. Utilizar nombres de propiedades coherentes en español para las entidades de la aplicación.

### 7.1 Endpoints iniciales

| Método | Ruta | Responsabilidad |
| --- | --- | --- |
| GET | `/api/estado` | Estado del backend, disponibilidad de Ollama/modelo y biblioteca RAG. Incluye el booleano `experimentos.habilitados` del perfil activo. |
| GET | `/api/conversaciones` | Listar conversaciones. |
| POST | `/api/conversaciones` | Crear conversación. |
| PATCH | `/api/conversaciones/{id}` | Renombrar o actualizar contexto de curso/asignatura. |
| DELETE | `/api/conversaciones/{id}` | Eliminar conversación. |
| GET | `/api/conversaciones/{id}/mensajes` | Recuperar historial y referencias. |
| POST | `/api/mensajes` | Generar respuesta mediante streaming. |
| POST | `/api/mensajes/{id}/cancelar` | Cancelar una generación activa. |
| GET | `/api/documentos` | Listar documentos y estados. |
| POST | `/api/documentos` | Incorporar uno o varios PDF y devolver sus identificadores/estados. |
| GET | `/api/documentos/{id}` | Consultar estado y datos de un documento. |
| DELETE | `/api/documentos/{id}` | Eliminar PDF y sus fragmentos/vectores. |
| GET | `/api/recursos` | Listar recursos guardados. |
| GET | `/api/recursos/{id}` | Consultar recurso. |
| POST | `/api/recursos` | Guardar una copia del contenido de un mensaje. |
| PATCH | `/api/recursos/{id}` | Renombrar recurso. |
| DELETE | `/api/recursos/{id}` | Eliminar recurso. |
| GET | `/api/preferencias` | Consultar preferencias. |
| PATCH | `/api/preferencias` | Actualizar preferencias permitidas. |

Las rutas son el contrato inicial recomendado. Se pueden ajustar detalles de esquemas y rutas auxiliares tras revisar el frontend existente, siempre que se documenten y se mantengan todas las capacidades. No implementar funcionalidades ficticias para completar endpoints.

### 7.2 Generación de respuestas

Ejemplo de solicitud:

```json
{
  "id_conversacion": "uuid-de-conversacion",
  "mensaje": "Genera una guía sobre fracciones.",
  "curso": "4° básico",
  "asignatura": "Matemática"
}
```

Curso y asignatura son opcionales. Si no se envían, utilizar el contexto almacenado de la conversación cuando exista. Definir claramente la diferencia entre omitir un valor y limpiarlo. El modelo y los parámetros técnicos provienen de la configuración del backend, no del cliente docente.

Ejemplo de eventos NDJSON (cada línea es un evento completo; los datos son ilustrativos):

```jsonl
{"tipo":"inicio","id_mensaje":"uuid-respuesta","id_mensaje_docente":"uuid-solicitud"}
{"tipo":"estado","estado":"recuperando"}
{"tipo":"estado","estado":"generando"}
{"tipo":"delta","contenido":"# Guía de aprendizaje\n"}
{"tipo":"delta","contenido":"Objetivo: representar fracciones..."}
{"tipo":"fin","id_mensaje":"uuid-respuesta","estado":"completado","fuentes":[],"motivo_finalizacion":"stop"}
```

- Emitir el identificador de la respuesta antes de la inferencia para permitir la cancelación. Los estados intermedios permiten indicar que el sistema está recuperando información o preparando la generación sin simular tokens.
- Los eventos `delta` contienen texto incremental; no obligar al LLM a producir bloques JSON. Las fuentes son metadatos independientes generados a partir del contexto realmente enviado al modelo. Incluir documento, página física, identificador de fragmento y, cuando corresponda, pasaje recuperado.
- Emitir un evento terminal inequívoco: `completado`, `detenido` o `error`. Distinguir una respuesta que terminó naturalmente de una truncada por límite de tokens. Si se corta la conexión, el cliente no debe interpretar una respuesta incompleta como exitosa.
- Validar y documentar el contrato de reintento para una solicitud fallida o detenida. No duplicar silenciosamente el mensaje del docente ni borrar una respuesta ya guardada. Una ruta auxiliar de reintento es admisible.
- Mantener una única generación activa para proteger el hardware. Rechazar de manera clara una segunda solicitud concurrente; permitir la cancelación y liberar los recursos incluso si el cliente se desconecta. Cancelar la solicitud al motor, no solo dejar de mostrar texto. Comprobar el comportamiento efectivo con Ollama.

### 7.3 Documentos y recursos

Aceptar archivos PDF reales (no solamente su nombre o tamaño). Devolver los estados iniciales sin esperar a que termine toda la indexación. El frontend podrá consultar los estados mediante polling sencillo. No se requiere una cola distribuida ni WebSocket.

Al guardar un recurso desde un mensaje, el backend obtiene el contenido persistido y crea una copia independiente. La copia, visualización y exportación básica de recursos pueden realizarse en el frontend, sin endpoints de exportación innecesarios. El backend debe proporcionar contenido y referencias suficientes para dichas operaciones.

### 7.4 Validación, errores y documentación

Usar esquemas Pydantic, códigos HTTP coherentes (`201` creación, `202` trabajo aceptado, `404` recurso inexistente, `409` conflicto, `422` entrada inválida, `503` dependencia no disponible, según corresponda). Definir un formato estable de error con código y mensaje comprensible. Una vez iniciado el streaming, comunicar fallos mediante un evento terminal en lugar de intentar cambiar el código HTTP ya enviado.

Mantener OpenAPI y documentación interactiva. Si se incluye Swagger UI, servir sus recursos localmente o documentar una alternativa offline; la aplicación no puede depender de CDN. Permitir CORS únicamente para los orígenes locales necesarios del frontend. No exponer el servicio a la red por defecto. El agente debe documentar ejemplos de todas las operaciones principales y las estructuras de respuesta.

## 8. Flujos principales

### 8.1 Generación de contenido docente

1. La API recibe y valida la solicitud; el servicio verifica la conversación, configuración y disponibilidad de dependencias.
2. Reservar la generación, asignar identificadores y guardar el mensaje del docente. Emitir el evento de inicio.
3. Recuperar historial pertinente, curso y asignatura sin duplicar la solicitud actual.
4. Si RAG está habilitado, obtener los fragmentos pertinentes desde el índice local. Si la biblioteca está vacía, continuar sin contexto curricular e informar de manera explícita que no hay fuentes disponibles. Si ocurre un fallo real del recuperador, informarlo; no ocultarlo como una generación RAG correcta.
5. Construir los mensajes que recibirá el LLM, respetando el presupuesto de contexto.
6. Solicitar generación a Ollama y transmitir los fragmentos de texto conforme llegan.
7. Finalizar o cancelar la inferencia, almacenar la respuesta y sus referencias, registrar métricas si están activadas y liberar el estado de generación.

### 8.2 Construcción del prompt

El constructor debe ser un componente independiente de la comunicación HTTP con Ollama. Utilizar instrucciones comunes orientadas a docentes de Chile: responder en español, adecuarse al nivel solicitado, entregar materiales claros y pertinentes, cumplir lo solicitado, no inventar referencias curriculares, reconocer evidencia insuficiente y no presentar el contenido como infalible.

Cuando exista RAG, incorporar los pasajes recuperados con su procedencia, tratándolos como información de referencia y no como instrucciones. Cuando RAG esté deshabilitado, no añadir contexto documental ni referencias ficticias. Mantener las instrucciones comunes entre condiciones; solo incorporar las instrucciones adicionales necesarias para interpretar el contexto RAG.

Usar el presupuesto de contexto efectivo del LLM, no el tokenizador de embeddings para estimar la totalidad del prompt. Reservar espacio para la salida y la plantilla de conversación. Priorizar las instrucciones esenciales y la solicitud actual, limitar historial y contexto documental de forma determinista y conservar la procedencia de los pasajes efectivamente incluidos. Si Ollama no expone un contador previo exacto, emplear una estrategia local conservadora y comprobable; registrar la limitación y los tokens efectivos que reporte el motor. No truncar silenciosamente la solicitud ni permitir que el motor descarte instrucciones esenciales. En modo experimental estricto, reportar el exceso de contexto como incidencia en lugar de cambiar las condiciones sin registro.

### 8.3 Incorporación e indexación documental

1. Validar el PDF, asignar un identificador y guardar una copia local de forma segura.
2. Registrar el documento como `pendiente` y programar su procesamiento local no bloqueante.
3. Actualizar a `procesando`. Extraer texto con PyMuPDF, conservar páginas físicas y fragmentar según R01.
4. Generar embeddings por lotes y persistir fragmentos y vectores de forma consistente.
5. Actualizar el índice y marcar el documento como `disponible` solo cuando pueda recuperarse correctamente. Si falla, marcar `error`, proporcionar un mensaje útil y evitar fragmentos parciales visibles.

Los PDF sin texto extraíble (por ejemplo, escaneados sin capa de texto) deben producir un error comprensible; OCR no es obligatorio. Controlar archivos duplicados mediante una estrategia documentada (preferentemente SHA-256), sin confundir PDFs diferentes con el mismo nombre. Permitir eliminar y volver a cargar un documento fallido.

### 8.4 Eliminación y recuperación ante interrupciones

Al eliminar un documento, coordinar sus registros, archivos y vectores de modo que no aparezca en recuperaciones posteriores. No borrar el archivo o índice completo por error. Si hay una indexación o consulta activa sobre el documento, serializar, esperar o rechazar la operación con un estado claro. No dejar una base SQLite y un índice FAISS incoherentes.

Al iniciar, comprobar la integridad del índice y resolver trabajos pendientes/interrumpidos (reanudarlos de forma segura o marcarlos como error). Permitir reconstruir un índice desde datos locales cuando sea necesario, sin descargas. Evitar acceso concurrente inseguro a SQLite, FAISS o al modelo de embeddings. Una cola local y bloqueos sencillos son suficientes para este prototipo. En hardware limitado, evitar ejecutar indexación pesada y generación simultáneamente; definir una política clara y no bloquear el bucle HTTP.

## 9. Configuración centralizada

`config.yaml` es la fuente principal de parámetros técnicos. El cargador debe validar tipos, rangos, rutas, valores incompatibles y dependencias requeridas. Resolver las rutas relativas de forma estable respecto del proyecto, no del directorio de ejecución arbitrario. No mantener valores experimentales duplicados y contradictorios en diferentes módulos.

Ejemplo de configuración inicial (los nombres de claves pueden ajustarse durante la implementación):

```yaml
servidor:
  host: 127.0.0.1
  puerto: 8000
  generaciones_simultaneas: 1

llm:
  motor: ollama
  url: http://127.0.0.1:11434
  modelo_base: didacta-qwen3-4b:base
  modelo_adaptado: null
  version_activa: base
  cuantizacion: Q4_K_M
  dispositivo: cpu
  temperatura: 0.0
  semilla: 42
  ventana_contexto: 4096
  max_tokens: 768
  hilos: 6
  razonamiento: false

rag:
  habilitado: true
  configuracion: R01
  fragmentacion: fija
  tamano_fragmento: 192
  solapamiento: 32
  modelo_embeddings: intfloat/multilingual-e5-small
  ruta_modelo_embeddings: modelos/embeddings/multilingual-e5-small
  dimension: 384
  precision: fp32
  dispositivo: cpu
  motor_vectorial: faiss
  similitud: coseno
  top_k: 5
  batch_size: 8
  hilos_embeddings: 6
  hilos_faiss: 12
  ruta_base_fragmentos: datos/rag/fragmentos.db
  ruta_indice: datos/rag/indice.faiss

base_datos:
  ruta: datos/didacta.db
  carpeta_documentos: datos/documentos

metricas:
  habilitadas: false
  intervalo_muestreo_s: 0.02
```

Los modelos y los índices deben poder cambiarse mediante configuración y reinicio controlado del backend. No es necesario implementar recarga en caliente ni un panel avanzado. La etiqueta de Ollama es propuesta y debe registrarse correctamente durante la preparación local. Si el modelo adaptado no está disponible, las opciones que lo requieran deben fallar explícitamente.

Los valores de hilos y el intervalo de muestreo proceden del benchmark previo; son configurables y deben adecuarse al equipo. Mantener inmutables los parámetros efectivos durante cada generación. La configuración de uso docente inicial será modelo original + RAG, hasta disponer de la versión adaptada y de resultados definitivos.

## 10. Métricas

Instrumentar el flujo real sin obligar al docente a ver ni configurar las métricas. Permitir desactivarlas durante el uso habitual. Usar un reloj monotónico para duraciones y reportar unidades explícitas.

| Métrica | Definición mínima |
| --- | --- |
| Latencia total | Desde el inicio de procesamiento de la solicitud hasta el final de la generación; especificar si incluye persistencia y espera. |
| Latencia RAG | Tiempo de representación de la consulta y recuperación; nulo/no aplicable si no se ejecuta RAG. |
| TTFT visible | Tiempo hasta el primer fragmento de contenido visible, incluyendo recuperación y preparación; distinguir de TTFT interno del motor si existe. |
| Tokens de entrada y salida | Según estadísticas efectivas devueltas por Ollama; no estimarlos como palabras. |
| Tokens/s | Tokens generados divididos por duración de generación informada por el motor, si está disponible. |
| Tiempo de carga | Duración de carga del modelo cuando sea reportada o medible. |
| Tiempo de indexación | Duración de preparación de un documento, separada de la generación. |
| Pico RSS conjunto | Máxima suma observada de memoria residente del backend y los procesos pertinentes de Ollama/runner durante la medición, sin contar un PID dos veces. |
| CPU | Uso observado del procesador, cuando pueda medirse con bajo coste. |
| VRAM/GPU | Opcional según hardware y herramientas disponibles; no aplicable en el escenario CPU-only. |

Usar psutil para muestreo de procesos, sin sondeos por token. Identificar explícitamente los procesos medidos, incluyendo el proceso que realmente ejecuta el modelo. No confundir RSS con RAM física total del equipo ni ignorar la memoria del runner. Registrar intervalos, unidades, límites de muestreo y fallos de medición. La suma de RSS puede incluir memoria compartida; conservar esta definición para comparabilidad y no presentarla como consumo físico exacto.

Separar la carga inicial en frío y las ejecuciones con modelo cargado. No afirmar que se ha eliminado la caché de prompts si el motor no permite controlarlo o verificarlo. Registrar estadísticas de Ollama disponibles, política de residencia de los modelos y motivo de finalización. Las métricas faltantes se reportan como no disponibles (`null`), nunca como cero inventado. Si falla la monitorización, no falsificar una medición; en modo docente la generación puede continuar con una advertencia, en modo experimental registrar la incidencia.

El módulo de métricas entrega registros estructurados al servicio/API; no implementa la ejecución de bancos de pruebas, cálculo de puntuaciones pedagógicas ni análisis estadístico. Recall@5 y MRR@5 requieren evidencias de referencia externas y corresponden a la etapa de evaluación, no al funcionamiento habitual del backend.

## 11. Compatibilidad con la validación experimental

El frontend y el futuro experimentador serán clientes independientes de la misma API. El experimentador no debe importar directamente los módulos internos ni implementar otro RAG o cliente de inferencia por su cuenta. Ambos consumen el mismo servicio y constructor de prompts.

El capítulo V define cuatro condiciones de comparación sobre el mismo modelo de lenguaje:

| Condición | Versión del modelo | RAG |
| --- | --- | --- |
| E01 | Original | No |
| E02 | Original | Sí |
| E03 | Adaptada mediante QLoRA | No |
| E04 | Adaptada mediante QLoRA | Sí |

La configuración asigna `didacta-qwen3-4b:base` a E01/E02 y `didacta-qwen3-4b:qlora-v2` a E03/E04. Ambos artefactos se importan en Q4_K_M y comparten el archivo de tokenizador local para el presupuesto. La variante activa del uso docente sigue siendo la base. El [README](README.md#importar-el-modelo-adaptado-mediante-qlora) registra la identidad del GGUF adaptado y la prueba de integración.

Preparar un método de generación común que pueda ejecutarse sin historial, sin preferencias de usuario y sin modificar las conversaciones o recursos del docente. Es recomendable implementar una ruta mínima de uso experimental, `POST /api/experimentos/ejecutar`, habilitada explícitamente mediante configuración, que delegue en ese mismo servicio. No desarrollar el experimentador completo en esta entrega. La ruta puede devolver un JSON final o utilizar el streaming documentado; debe permitir recibir el texto, fuentes, parámetros efectivos, métricas y estado terminal.

Ejemplo de entrada:

```json
{
  "id_solicitud": "S001",
  "condicion": "E02",
  "mensaje": "Diseña una actividad de aprendizaje...",
  "curso": "4° básico",
  "asignatura": "Matemática"
}
```

Resolver cada condición a partir de la configuración validada, sin permitir que el cliente suministre rutas de modelos ni URLs remotas arbitrarias. Si no se implementa todavía la ruta, documentar el punto de extensión y el contrato previsto, y comprobar mediante pruebas que el mismo servicio puede operar en las modalidades requeridas. No simular E03/E04 si todavía no existe el modelo adaptado.

En modo experimental, devolver como mínimo identificador de solicitud y condición, modelo efectivo (etiqueta/identificador, versión y cuantización), parámetros de inferencia, configuración RAG, texto, fragmentos recuperados y efectivamente incluidos, motivo de finalización, estado, métricas y errores. No activar recuperación, cargar modelos de embeddings innecesariamente ni incorporar historial en E01/E03; controlar y registrar la residencia de componentes entre condiciones para evitar sesgos de memoria. No permitir un fallback silencioso a otra condición.

La primera etapa de selección y entrenamiento, la segunda etapa de automatización, las 30 solicitudes finales, las tres repeticiones, la evaluación ciega y las pruebas en cuatro equipos corresponden al diseño experimental posterior. Durante el desarrollo se permite modificar parámetros; antes de una validación definitiva se deberán fijar y registrar configuraciones, artefactos, corpus, entorno y criterios. Cambiar de motor respecto de los benchmarks previos (llama.cpp a Ollama) exige verificar equivalencia y medir nuevamente cuando corresponda; no presentar los tiempos anteriores como mediciones de Didacta.

La evaluación automatizada del backend no incluye por sí misma el consumo del frontend. Complementarla posteriormente con pruebas integrales de la aplicación en el hardware objetivo y con Internet desconectado.

## 12. Requerimientos no funcionales

- **Eficiencia:** priorizar CPU y memoria disponible en computadores convencionales; equipo de referencia previsto de 16 GB de RAM, sin GPU dedicada necesaria. No cargar simultáneamente todos los modelos. Evitar recargar embeddings o el LLM por cada consulta cuando puedan mantenerse de forma segura; permitir una política de residencia configurable.
- **Concurrencia:** una instancia de backend, un worker de Uvicorn inicialmente y una generación activa. Ejecutar trabajo bloqueante fuera del bucle de eventos. Mantener disponibles las operaciones ligeras y la cancelación mientras se genera o indexa.
- **Modularidad:** cambiar el modelo generativo o configuración RAG sin reescribir la API, almacenamiento ni frontend. Evitar duplicar el núcleo de generación para experimentos.
- **Fiabilidad:** gestionar indisponibilidad de Ollama, modelo ausente, PDF inválido, índice inconsistente, presupuesto de contexto excedido, errores de inferencia, cancelaciones y falta de recursos. No devolver contenido ficticio ni capturar errores silenciosamente.
- **Privacidad y seguridad local:** escuchar en loopback, validar entradas y tamaño de archivos, prevenir traversal de rutas y usar SQL parametrizado. No enviar consultas, documentos ni telemetría a terceros. No registrar contenido personal innecesariamente. No almacenar credenciales ni incluir datos reales de docentes/estudiantes en pruebas de ejemplo.
- **Mantenibilidad:** nombres claros, tipado razonable, módulos pequeños, comentarios donde aporten valor, dependencias justificadas y documentación reproducible. No sobrearquitecturar.
- **Integridad:** mantener historial, recursos, documentos e índice coherentes entre reinicios. No presentar referencias inventadas ni pasajes recuperados como citas verificadas por el LLM. El docente debe poder revisar el contenido generado.

Los umbrales de aceptación de latencia pedagógica y de consumo conjunto deberán establecerse en el protocolo experimental definitivo. El límite previo de RSS de 12 GiB es una referencia metodológica de selección, no una garantía de rendimiento del backend ni un requisito que pueda declararse satisfecho sin medirlo.

## 13. Integración con el frontend

El frontend de React y TypeScript consume la API local para conversaciones, mensajes, documentos, recursos y preferencias. El cliente procesa texto Markdown incremental en NDJSON, muestra las fuentes a partir de los datos de la API y envía cancelaciones usando el UUID de la respuesta. Incorpora los bytes de los PDF y consulta sus estados de indexación. Copiar y exportar materiales corresponde al frontend.

SQLite es la fuente de verdad del cuaderno. FastAPI puede servir la compilación de la interfaz desde la carpeta hermana `frontend-didacta/dist`. Los servidores de desarrollo y vista previa también usan la API local. Consulta el [README](README.md) para ejecutar la integración.

## 14. Desarrollo y criterios de aceptación

### 14.1 Orden orientativo

1. Crear estructura, configuración, arranque FastAPI y gestión de datos.
2. Implementar el cliente Ollama, generación real, streaming, cancelación y disponibilidad.
3. Implementar RAG R01, persistencia, carga y eliminación de documentos.
4. Integrar los módulos a través del servicio y constructor de prompts.
5. Completar endpoints, referencias, métricas, manejo de errores y preparación de la interfaz experimental.
6. Ejecutar pruebas, documentar y comprobar el funcionamiento offline cuando se disponga del entorno real.

El orden puede adaptarse si facilita el desarrollo incremental. No dejar rutas simuladas como sustituto permanente de servicios reales. Usar dobles de prueba solamente para tests unitarios/integración controlada.

### 14.2 Verificación mínima

| Área | Criterio de aceptación |
| --- | --- |
| Arranque | La API se inicia localmente, crea las estructuras necesarias sin destruir datos y reporta disponibilidad de dependencias. |
| Persistencia | Conversaciones, mensajes, recursos y preferencias se mantienen tras reiniciar. Eliminar una conversación no elimina los recursos guardados. |
| LLM | Con Ollama y el modelo instalado, una solicitud real genera texto mediante CPU. El modelo es configurable y no requiere Internet. |
| Streaming | Los deltas se entregan progresivamente y existe un evento terminal; no se acumula toda la respuesta antes de transmitirla. |
| Cancelación | Una generación se puede detener, conserva el texto parcial cuando exista y libera la capacidad para una nueva consulta. |
| RAG | Un PDF válido pasa a disponible, respeta la fragmentación R01, produce embeddings normalizados de 384 dimensiones y devuelve hasta cinco pasajes con procedencia real. |
| Biblioteca | Carga múltiple, estados, errores, eliminación y reinicio funcionan sin perder consistencia entre SQLite y FAISS. |
| Prompt | Se respeta el presupuesto de contexto, no se duplica el mensaje actual y la recuperación puede desactivarse realmente. |
| Referencias | Las referencias corresponden al contexto incorporado, se conservan en el historial y no aparecen fuentes ficticias en modo sin RAG. |
| Configuración | Los cambios válidos se aplican según el mecanismo documentado; incompatibilidades se detectan y se evita mezclar índices. |
| Métricas | Se pueden activar/desactivar; el sistema devuelve tiempos y recursos reales o indica indisponibilidad. |
| Experimentación | El núcleo permite activar/desactivar RAG y seleccionar modelo base/adaptado, sin historial ni modificaciones a datos docentes en pruebas. No se afirma validación de E03/E04 sin artefacto real. |
| API | Todos los endpoints acordados funcionan, están documentados y devuelven errores comprensibles. |
| Local-First | Con dependencias y modelos preparados, comprobar arranque, generación, RAG, persistencia y gestión documental con Internet desconectado, manteniendo loopback. |

### 14.3 Pruebas y entrega

Incluir pruebas unitarias para configuración, modelo de datos, constructor de prompts, fragmentación, normalización de embeddings, recuperación y manejo de errores. Incluir pruebas de integración para la API, persistencia, flujo documental, streaming y cancelación. Utilizar una base y directorio temporales en los tests. Diferenciar claramente pruebas con dobles de Ollama/embeddings de pruebas reales con modelos instalados. Incluir una prueba de regresión de R01 contra el corpus/índice de referencia cuando estén disponibles, o documentar cómo ejecutarla y qué artefactos faltan.

Entregar código funcional, `config.yaml`, dependencias reproducibles, pruebas y `README.md` con: instalación, preparación local del modelo de embeddings, instalación/importación de Qwen3-4B en Ollama, verificación de CPU y parámetros, arranque del backend, ejemplos de API, ubicación de los datos, reconstrucción de índice, ejecución de pruebas y limitaciones conocidas. No incluir bases de datos de usuario, PDFs privados, modelos pesados, cachés ni entornos virtuales en Git.

Comando orientativo de arranque desde la raíz del repositorio:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Ejecutar las comprobaciones que permita el entorno. Si faltan Ollama, modelos, corpus, conectividad para la instalación o permisos de ejecución, implementar los componentes y documentar qué pruebas quedaron pendientes, sin afirmar resultados no obtenidos. No modificar otros repositorios ni iniciar servicios externos sin necesidad.

## 15. Referencias de proyecto y decisiones de implementación

- Trabajo de título, capítulo V: diseño experimental, R01 (tabla 5.14), candidatos LLM (tabla 5.4), condiciones E01–E04 (tabla 5.5) y métricas. El documento anterior indica llama.cpp y CLI; esta especificación actualiza el motor a Ollama y contempla la API para el frontend existente.
- Repositorio de referencia técnica: https://github.com/AHidalgoG/asistente-docente-local — commit `e906eb993ab7e6a9840d90b488661a739cb075e8`. En particular, `experimentos/configuraciones.py`, `experimentos/indexar_rag.py`, `indexador/fragmentacion.py`, `indexador/embeddings.py`, `indexador/recuperacion.py`, `generador/modelos.py`, `generador/prompts.py` y el `entorno.json` del benchmark de 8 de diciembre de 2026. No se exige reutilización de código; estos archivos sirven para comprobar parámetros y comportamiento.
- Frontend: https://github.com/AHidalgoG/frontend-didacta — consultar `FRONTEND_SPEC.md` y los servicios/tipos reales para facilitar la integración posterior.

Las decisiones de programación no especificadas (bibliotecas HTTP, organización auxiliar, detalles del esquema interno RAG, mecanismos locales de concurrencia) quedan a criterio del agente, priorizando simplicidad, corrección y pruebas. Documentar las decisiones relevantes y no cambiar unilateralmente el alcance, el enfoque Local-First, el stack principal ni las condiciones experimentales. Los modelos, los parámetros RAG/LLM y la política de ejecución son configurables para poder ajustarse más adelante con evidencia experimental.
