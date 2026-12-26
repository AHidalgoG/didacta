# Especificación del experimentador Didacta

## Arquitectura y alcance

Aplicación local de Python con Textual. Se comunica por HTTP de loopback con `backend-didacta`. El backend conserva la construcción del prompt, inferencia, recuperación y medición. El experimentador planifica, verifica dependencias, conserva evidencias y prepara archivos para evaluación. Usa YAML, JSONL, JSON y CSV en el sistema de archivos.

## Módulos

| Ruta | Responsabilidad |
| --- | --- |
| `main.py` | Resolver la raíz, cargar configuración e iniciar Textual. |
| `experimentador/interfaz.py` | Nuevo experimento, Mis experimentos y Configuración. Selección, diagnóstico, controles y consulta. |
| `configuracion.py` | Validar y conservar URL local, timeouts, directorios e identificador por defecto. |
| `entorno.py` | Detectar SO, CPU, RAM, GPU cuando se pueda identificar y espacio libre. Contrastar condiciones y recursos con la API. |
| `cliente_api.py` | Consumir estado, catálogo documental y ejecución experimental. Conservar el JSON original y distinguir fallos HTTP y de transporte. |
| `dataset.py` | Validar solicitudes JSONL, construir una copia del dataset y ordenar el plan. |
| `ejecutor.py` | Ejecutar una solicitud por vez, registrar intentos, calcular progreso y respetar la pausa. |
| `resultados.py` | Manifiesto, diario JSONL duradero, bloqueo local, consulta, intercambio JSON y exportación CSV. |
| `evaluacion.py` | Seleccionar la repetición 1, generar lotes ciegos para dos docentes, rúbricas y correspondencia privada. |

## Flujo y contrato

1. Mantener las pestañas **Nuevo experimento**, **Mis experimentos** y **Configuración** con un indicador común de conexión. Actualizar el estado al iniciar la aplicación, al guardar la configuración y cada 15 segundos. Cargar y validar todo el JSONL al seleccionarlo y habilitar el rango de 1 a su número de consultas. Seleccionar las primeras N en orden de archivo. Mostrar equipo, dataset, consultas, condiciones, repeticiones y el producto de las tres cantidades que forman el plan. Ordenar el plan por repetición, solicitud y condición E01–E04. E01 usa base, E02 base con RAG, E03 adaptado y E04 adaptado con RAG.
2. Al desplegar **Diagnóstico**, detectar el hardware y consultar Ollama, modelos, RAG y habilitación experimental. Repetir la comprobación antes de iniciar o reanudar. Consultar `GET /api/estado` y, cuando el plan usa RAG, comprobar la biblioteca con `GET /api/documentos` si los recursos están disponibles. Bloquear la ejecución si falta un recurso aplicable, el backend está ocupado o `experimentos.habilitados` está ausente o es falso. Guardar el diagnóstico y la identidad del corpus. El [parche del backend](backend-estado-experimental.patch) publica ese indicador en el estado.
3. Guardar un manifiesto con el nombre del dataset, la configuración elegida, el entorno y las consultas seleccionadas. Calcular `dataset_sha256` sobre el JSON canónico de esa lista, con claves ordenadas y consultas en su orden original. Al abrir el manifiesto, verificar la huella y reconstruir el plan desde la copia persistida. Enviar exclusivamente `id_solicitud`, `condicion`, `mensaje`, `curso` y `asignatura` a `POST /api/experimentos/ejecutar`.
4. Registrar durablemente el inicio antes del POST y el resultado después. Mostrar el panel de progreso únicamente durante la ejecución, con el avance, el tiempo de orquestación acumulado, la ETA según las unidades terminales y las incidencias. Pausar entre solicitudes después de persistir la activa. Reanudar desde el diario. Si el cliente pierde la respuesta o se cierra tras registrar el inicio, marcar la unidad indeterminada y conservar el incidente sin reenviar el POST. El backend carece de reconciliación e idempotencia para esa solicitud. Un bloqueo del sistema operativo excluye ejecutores concurrentes sobre el mismo diario.
5. Conservar el JSON del backend, incluidos texto parcial, estado, motivo, parámetros efectivos, identidad de modelo, RAG, fuentes, métricas, advertencias y errores. Mostrar `length` como truncamiento. Cada solicitud usa una única generación. Comparar configuración efectiva por condición y huella del corpus para señalar cambios de reproducibilidad.
6. Consultar y transferir experimentos por JSON versionado con validación de identidad e integridad del diario. Exportar CSV para análisis. Los archivos importados pueden revisarse y exportarse localmente.
7. Preparar la repetición 1 de cada combinación planificada con códigos aleatorios y orden ciego. Ambos docentes reciben el mismo conjunto y una rúbrica editable por separado. La rúbrica piloto adapta la pauta previa de selección del LLM con cuatro criterios de 0 a 4: exactitud y adecuación, cumplimiento, claridad y organización, y utilidad pedagógica. Las respuestas vacías, fallidas, parciales o ausentes conservan su disponibilidad real. La correspondencia con la condición, equipo y ejecución queda en un archivo privado. El cegamiento elimina los metadatos y mantiene el texto original, que puede contener indicios inherentes.

## Residencia y separación de parámetros

El endpoint experimental actual carece de historial, ignora preferencias docentes y no implementa continuaciones. Las opciones de inferencia y RAG provienen del perfil configurado en la instancia del backend. Para aislar valores y datos docentes, ejecutar una instancia con perfil YAML y datos propios en otro puerto, y habilitar `experimentos.habilitados`. La aplicación configura solo el plan y la conexión.

El protocolo disponible en `BACKEND_SPEC.md` exige distinguir frío de carga residente. Se conserva la política del endpoint: descarga previa de los modelos Didacta y `keep_alive=0` para cada inferencia. Un calentamiento LLM previo no convierte estas observaciones en calientes. E5 se carga bajo demanda, puede quedar residente entre llamadas RAG y se libera antes de condiciones sin RAG. Se registran ambos estados de residencia y se recomienda compararlos al analizar latencias. La eliminación de cachés internas de Ollama no está verificada. El calentamiento del benchmark preliminar de selección de componentes corresponde a otro protocolo.

## Entrega y verificación

El dataset piloto sirve de referencia para pruebas del contrato HTTP, los archivos y las transiciones de la interfaz. Las pruebas con transporte controlado cubren la selección de consultas, el bloqueo previo a la ejecución y la reanudación con el dataset original modificado. El piloto de inferencia real se activa de forma explícita y es independiente de la validación experimental definitiva.
