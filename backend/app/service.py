import asyncio
import logging
from contextlib import aclosing
from dataclasses import dataclass, field
from time import perf_counter
from urllib.parse import urlsplit

from app.constructor_prompt import construir
from app.errores import ErrorAplicacion, inexistente, ocupado
from app.gestion_datos.conexion import identificador
from app.metricas.recursos import Muestreo
from app.metricas.rendimiento import Rendimiento

LOG = logging.getLogger(__name__)


@dataclass
class Generacion:
    id_mensaje: str
    id_conversacion: str | None = None
    id_origen: str | None = None
    cancelar: asyncio.Event = field(default_factory=asyncio.Event)
    eventos: asyncio.Queue = field(default_factory=asyncio.Queue)
    tarea: asyncio.Task | None = None
    finalizando: bool = False

    def emitir(self, tipo, **datos):
        if self.id_conversacion is not None:
            self.eventos.put_nowait({"tipo": tipo, **datos})


class Servicio:
    def __init__(self, config, repositorio, biblioteca, ollama):
        self.config = config
        self._repositorio = repositorio
        self._biblioteca = biblioteca
        self.ollama = ollama
        self.trabajo_pesado = asyncio.Lock()
        self.mutacion_conversacion = asyncio.Lock()
        self.activa = None
        self.cola_documentos = asyncio.Queue()
        self.indexador = None
        self.cerrando = False
        self.tiempos_indexacion = {}

    async def iniciar(self):
        await asyncio.to_thread(self._repositorio.inicializar)
        pendientes = await asyncio.to_thread(self._biblioteca.inicializar)
        for ident in pendientes:
            self.cola_documentos.put_nowait(ident)
        self.indexador = asyncio.create_task(self._indexar(), name="didacta-indexacion")

    async def cerrar(self):
        self.cerrando = True
        if self.activa is not None:
            sesion = self.activa
            sesion.cancelar.set()
            if sesion.tarea is not None:
                await sesion.tarea
        if self.indexador is not None:
            # Completa el PDF en curso. Los pendientes quedan registrados para el próximo arranque.
            self.cola_documentos.put_nowait(None)
            await self.indexador

    async def estado(self):
        rag = await asyncio.to_thread(self._biblioteca.estado)
        try:
            modelos = {modelo.get("name") for modelo in await self.ollama.modelos()}
            ollama = {"disponible": True, "base_instalado": self.config.llm.modelo_base in modelos,
                      "adaptado_instalado": self.config.llm.modelo_adaptado is not None
                      and self.config.llm.modelo_adaptado in modelos}
            ollama["modelo_activo_instalado"] = ollama[
                "base_instalado" if self.config.llm.version_activa == "base" else "adaptado_instalado"
            ]
        except ErrorAplicacion as exc:
            ollama = {"disponible": False, "error": exc.datos()}
        return {"backend": "disponible", "ollama": ollama, "rag": rag,
                "experimentos": {"habilitados": self.config.experimentos.habilitados},
                "trabajo_pesado_activo": self.trabajo_pesado.locked()}

    async def _indexar(self):
        while (ident := await self.cola_documentos.get()) is not None:
            async with self.trabajo_pesado:
                if self.cerrando:
                    return
                inicio = perf_counter()
                try:
                    await asyncio.to_thread(self._biblioteca.indexar, ident)
                except Exception:
                    LOG.exception("No se pudo finalizar un trabajo de indexación.")
                if self.config.metricas.habilitadas:
                    self.tiempos_indexacion[ident] = perf_counter() - inicio

    async def cargar_documentos(self, archivos):
        aceptados, errores = [], []
        for archivo, nombre in archivos:
            try:
                documento = await asyncio.to_thread(self._biblioteca.incorporar, archivo, nombre)
            except ErrorAplicacion as exc:
                errores.append({"archivo": nombre, "estado_http": exc.estado, **exc.datos()})
            else:
                aceptados.append(documento)
                self.cola_documentos.put_nowait(documento["id_documento"])
        if not aceptados and len(errores) == 1:
            error = errores[0]
            raise ErrorAplicacion(error["estado_http"], error["codigo"], error["mensaje"])
        return {"documentos": aceptados, "errores": errores}

    def limites_carga(self):
        datos = self.config.base_datos
        return datos.max_pdf_por_carga, datos.max_pdf_bytes

    def listar_documentos(self):
        return [self._con_tiempo_indexacion(doc) for doc in self._biblioteca.listar()]

    def ver_documento(self, ident):
        return self._con_tiempo_indexacion(self._biblioteca.ver(ident))

    def _con_tiempo_indexacion(self, documento):
        return {**documento, "tiempo_indexacion_s": self.tiempos_indexacion.get(documento["id_documento"])}

    async def borrar_documento(self, ident):
        if self.trabajo_pesado.locked():
            raise ocupado()
        async with self.trabajo_pesado:
            await asyncio.to_thread(self._biblioteca.borrar, ident)
            self.tiempos_indexacion.pop(ident, None)

    async def borrar_conversacion(self, ident):
        async with self.mutacion_conversacion:
            if self.activa and self.activa.id_conversacion == ident:
                raise ErrorAplicacion(409, "conversacion_activa", "Detén la generación antes de eliminar la conversación.")
            await asyncio.to_thread(self._repositorio.borrar_conversacion, ident)

    def lista_conversaciones(self):
        return self._repositorio.lista_conversaciones()

    def crear_conversacion(self, datos):
        return self._repositorio.crear_conversacion(datos)

    def actualizar_conversacion(self, ident, cambios):
        return self._repositorio.actualizar_conversacion(ident, cambios)

    def historial(self, ident):
        mensajes = self._repositorio.historial(ident)
        ultimos = {m["id_mensaje_origen"]: m["id_mensaje"] for m in mensajes if m["origen"] == "llm"}
        for mensaje in mensajes:
            if mensaje["origen"] == "llm":
                mensaje["es_intento_actual"] = ultimos[mensaje["id_mensaje_origen"]] == mensaje["id_mensaje"]
        return mensajes

    def listar_recursos(self):
        return self._repositorio.listar_recursos()

    def ver_recurso(self, ident):
        return self._repositorio.ver_recurso(ident)

    def crear_recurso(self, id_mensaje, titulo):
        return self._repositorio.crear_recurso(id_mensaje, titulo)

    def renombrar_recurso(self, ident, titulo):
        return self._repositorio.renombrar_recurso(ident, titulo)

    def borrar_recurso(self, ident):
        self._repositorio.borrar_recurso(ident)

    def preferencias(self, tema=None):
        return self._repositorio.preferencias(tema)

    async def _reservar(self, id_conversacion=None):
        if self.cerrando:
            raise ErrorAplicacion(503, "cierre_en_curso", "Didacta está cerrando.")
        if self.trabajo_pesado.locked():
            raise ocupado()
        await self.trabajo_pesado.acquire()
        self.activa = Generacion(identificador(), id_conversacion)
        return self.activa

    async def iniciar_docente(self, id_conversacion, datos, id_origen=None):
        inicio = perf_counter()
        async with self.mutacion_conversacion:
            sesion = await self._reservar(id_conversacion)
        try:
            modelo = await self.ollama.preparar(self.config.llm.version_activa)
            origen, mensaje, contexto, historial = await asyncio.to_thread(
                self._repositorio.preparar_turno, id_conversacion, datos, id_origen
            )
            sesion.id_origen = origen
            sesion.emitir("inicio", id_mensaje=sesion.id_mensaje, id_mensaje_docente=origen)
            sesion.tarea = asyncio.create_task(self._generar(
                sesion, modelo, mensaje, contexto, historial, self.config.rag.habilitado, inicio
            ), name="didacta-generacion")
        except BaseException:
            self._liberar()
            raise
        return sesion

    def cancelar(self, ident):
        if self.activa is None or self.activa.id_mensaje != ident:
            raise inexistente("La generación activa")
        if self.activa.finalizando:
            raise ErrorAplicacion(409, "generacion_finalizando", "La inferencia terminó y el resultado se está guardando.")
        self.activa.cancelar.set()
        return {"id_mensaje": ident, "estado": "cancelacion_solicitada"}

    async def experimentar(self, datos):
        if not self.config.experimentos.habilitados:
            raise inexistente("La ruta experimental")
        inicio = perf_counter()
        sesion = await self._reservar()
        try:
            condicion = datos["condicion"]
            version = "base" if condicion in ("E01", "E02") else "adaptada"
            modelo = await self.ollama.preparar(version)
            sesion.tarea = asyncio.create_task(self._generar(
                sesion, modelo, datos["mensaje"], datos, [], condicion in ("E02", "E04"), inicio, experimental=True
            ), name="didacta-experimento")
        except BaseException:
            self._liberar()
            raise
        try:
            resultado = await asyncio.shield(sesion.tarea)
        except asyncio.CancelledError:
            sesion.cancelar.set()
            raise
        return {"id_solicitud": datos["id_solicitud"], "condicion": condicion, **resultado}

    def _liberar(self):
        self.activa = None
        self.trabajo_pesado.release()

    async def _generar(self, sesion, modelo, mensaje, contexto, historial, usar_rag, inicio, experimental=False):
        reloj = Rendimiento(inicio)
        medir = self.config.metricas.habilitadas or experimental
        muestreo = Muestreo(self.config.metricas.intervalo_muestreo_s,
                           urlsplit(self.config.llm.url).port) if medir else None
        texto, recuperados, fuentes, advertencias = [], [], [], []
        estado, motivo, error, motor, presupuesto = "error", None, None, {}, None
        residentes = None
        residente_al_inferir = None
        embeddings_antes = self._biblioteca.embeddings_residentes()
        residencia = "0" if experimental else self.config.llm.residencia
        motor_respondio = False
        try:
            if muestreo is not None:
                try:
                    muestreo.iniciar()
                except RuntimeError:
                    muestreo = None
                    advertencias.append("muestreo_no_iniciado")
            if medir or experimental:
                try:
                    residentes = [m.get("name") for m in await self.ollama.residentes()]
                except ErrorAplicacion:
                    advertencias.append("residencia_ollama_no_disponible")
            if experimental:
                if not usar_rag:
                    self._biblioteca.liberar_embeddings()
                await self.ollama.descargar_residentes({self.config.llm.modelo_base, self.config.llm.modelo_adaptado})
                residente_al_inferir = False
            elif residentes is not None:
                residente_al_inferir = modelo["etiqueta"] in residentes
            if usar_rag and not sesion.cancelar.is_set():
                sesion.emitir("estado", estado="recuperando")
                inicio_rag = perf_counter()
                try:
                    recuperados = await asyncio.to_thread(self._biblioteca.recuperar, mensaje)
                finally:
                    reloj.rag_s = perf_counter() - inicio_rag
                if not recuperados and not sesion.cancelar.is_set():
                    if experimental:
                        raise ErrorAplicacion(409, "biblioteca_vacia", "La condición requiere una biblioteca con pasajes.")
                    advertencias.append("biblioteca_sin_fuentes")
                    sesion.emitir("estado", estado="sin_fuentes", mensaje="La biblioteca no tiene fuentes disponibles.")
            if not sesion.cancelar.is_set():
                mensajes, fuentes, presupuesto = await asyncio.to_thread(
                    construir, mensaje, contexto, historial, recuperados, self.config.llm, modelo["version"]
                )
                if presupuesto["metodo"] == "bytes_utf8":
                    advertencias.append("presupuesto_sin_tokenizador_local")
                if len(fuentes) < len(recuperados):
                    if experimental:
                        if not fuentes:
                            raise ErrorAplicacion(422, "contexto_rag_excedido",
                                                   "Los pasajes no caben en el contexto experimental.")
                    advertencias.append("pasajes_fuera_del_presupuesto")
            if not sesion.cancelar.is_set():
                sesion.emitir("estado", estado="generando")
                async with aclosing(self.ollama.generar(modelo["etiqueta"], mensajes, sesion.cancelar, residencia)) as flujo:
                    async for evento in flujo:
                        motor_respondio = True
                        delta = evento.get("message", {}).get("content", "")
                        if delta and not sesion.cancelar.is_set():
                            reloj.delta()
                            texto.append(delta)
                            sesion.emitir("delta", contenido=delta)
                        if evento.get("done") is True:
                            motor = evento
                            motivo = evento.get("done_reason")
                            limite = self.config.llm.ventana_contexto - self.config.llm.max_tokens
                            tokens_entrada = evento.get("prompt_eval_count")
                            if isinstance(tokens_entrada, int) and tokens_entrada > limite:
                                raise ErrorAplicacion(502, "contexto_efectivo_excedido",
                                                       "Ollama reportó un prompt fuera del presupuesto reservado.")
                            estado = "completado"
                            break
            if sesion.cancelar.is_set():
                estado, motivo = "detenido", "cancelado"
        except ErrorAplicacion as exc:
            if sesion.cancelar.is_set():
                estado, motivo = "detenido", "cancelado"
            else:
                estado, error = "error", exc.datos()
        except Exception:
            LOG.exception("Falló una operación del flujo de generación.")
            estado = "error"
            error = {"codigo": "fallo_generacion", "mensaje": "No se pudo completar la generación local."}
        finally:
            sesion.finalizando = True
            if estado == "error" and error is None:
                error = {"codigo": "inferencia_incompleta", "mensaje": "La inferencia no informó su finalización."}
            contenido = "".join(texto)
            if not motor_respondio:
                fuentes = []
            try:
                if sesion.id_conversacion is not None:
                    await asyncio.to_thread(self._repositorio.guardar_respuesta, sesion.id_mensaje,
                                            sesion.id_conversacion, sesion.id_origen, contenido, estado, fuentes)
            except Exception:
                LOG.exception("No se pudo persistir la respuesta.")
                estado = "error"
                error = {"codigo": "fallo_persistencia", "mensaje": "La respuesta no pudo guardarse en el historial."}
            metricas = reloj.resultado(motor) if medir else None
            try:
                if metricas is not None:
                    metricas["presupuesto_contexto"] = presupuesto
                    metricas["recursos"] = await asyncio.to_thread(muestreo.cerrar) if muestreo else None
                    metricas["modelo_residente_antes_preparacion"] = (
                        None if residentes is None else modelo["etiqueta"] in residentes
                    )
                    metricas["modelo_residente_al_inferir"] = residente_al_inferir
                    advertencias.extend((metricas["recursos"] or {}).get("incidencias", []))
            except Exception:
                LOG.warning("No se pudo finalizar la medición de recursos.")
                advertencias.append("muestreo_no_disponible")
            finally:
                self._liberar()
            terminal = {"id_mensaje": sesion.id_mensaje, "estado": estado, "motivo_finalizacion": motivo,
                        "fuentes": fuentes, "advertencias": advertencias, "error": error, "metricas": metricas}
            sesion.emitir("fin", **terminal)
        rag = self.config.rag
        configuracion_rag = ({
            "id": rag.configuracion, "modelo_embeddings": rag.modelo_embeddings,
            "huella_embeddings": self._biblioteca.huella_embeddings, "fragmentacion": "fija",
            "tamano_fragmento": rag.tamano_fragmento, "solapamiento": rag.solapamiento,
            "dimension": rag.dimension, "precision": "fp32", "dispositivo": "cpu",
            "similitud": "coseno", "top_k": rag.top_k, "batch_size": rag.batch_size,
            "hilos_embeddings": rag.hilos_embeddings, "hilos_faiss": rag.hilos_faiss,
        } if usar_rag else None)
        return {**terminal, "texto": contenido, "modelo": modelo,
                "parametros_inferencia": {**self.config.llm.opciones(), "think": self.config.llm.razonamiento,
                                          "keep_alive": residencia},
                "rag": {"habilitado": usar_rag, "configuracion": configuracion_rag,
                        "embeddings_residentes_antes": embeddings_antes,
                        "embeddings_residentes_despues": self._biblioteca.embeddings_residentes()},
                "fragmentos_recuperados": recuperados, "fragmentos_incluidos": fuentes}
