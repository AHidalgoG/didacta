import asyncio
import hashlib
import json
import re

import httpx

from app.errores import ErrorAplicacion


def no_disponible():
    return ErrorAplicacion(503, "ollama_no_disponible", "Inicia Ollama en la dirección local configurada.")


def protocolo_invalido():
    return ErrorAplicacion(502, "ollama_respuesta_invalida", "Ollama devolvió una respuesta incompleta o inválida.")


class Ollama:
    def __init__(self, config, cliente):
        self.config = config
        self.cliente = cliente

    async def _json(self, metodo, ruta, datos=None, timeout=5):
        try:
            respuesta = await self.cliente.request(metodo, ruta, json=datos, timeout=timeout)
            respuesta.raise_for_status()
            resultado = respuesta.json()
            if not isinstance(resultado, dict):
                raise ValueError("Respuesta inválida")
            return resultado
        except httpx.TransportError as exc:
            raise no_disponible() from exc
        except (httpx.HTTPStatusError, ValueError) as exc:
            raise protocolo_invalido() from exc

    async def modelos(self):
        resultado = await self._json("GET", "/api/tags")
        modelos = resultado.get("models")
        if not isinstance(modelos, list):
            raise protocolo_invalido()
        return [m for m in modelos if isinstance(m, dict) and isinstance(m.get("name"), str)
                and not m.get("remote_host")]

    def etiqueta(self, version):
        return self.config.modelo_base if version == "base" else self.config.modelo_adaptado

    async def preparar(self, version):
        etiqueta = self.etiqueta(version)
        if not etiqueta:
            raise ErrorAplicacion(503, "modelo_no_configurado", "Configura e importa el modelo adaptado en Ollama.")
        entrada = next((m for m in await self.modelos() if m.get("name") == etiqueta), None)
        if entrada is None:
            raise ErrorAplicacion(503, "modelo_no_instalado", "Importa localmente el modelo solicitado en Ollama.")
        detalle = await self._json("POST", "/api/show", {"model": etiqueta})
        if entrada.get("remote_model") or detalle.get("remote_model") or detalle.get("remote_host"):
            raise ErrorAplicacion(503, "modelo_remoto", "Didacta requiere un modelo instalado con pesos locales.")
        plantilla = detalle.get("template")
        if not isinstance(plantilla, str) or not (
            ".Messages" in plantilla or ".Prompt" in plantilla
            or re.search(r"{%-?\s*for\s+\w+\s+in\s+messages\b", plantilla)
        ):
            raise ErrorAplicacion(503, "plantilla_no_verificada", "Revisa la plantilla de chat del modelo en Ollama.")
        razonamiento = detalle.get("thinking")
        controles = razonamiento.get("values") if isinstance(razonamiento, dict) else None
        if controles and self.config.razonamiento not in controles:
            raise ErrorAplicacion(503, "razonamiento_incompatible", "El modelo no admite el modo de razonamiento configurado.")
        detalles = detalle.get("details") or {}
        if detalles.get("format") != "gguf" or not entrada.get("digest"):
            raise ErrorAplicacion(503, "artefacto_no_verificado", "Ollama no identificó un artefacto GGUF local.")
        cuantizacion = detalles.get("quantization_level")
        esperada = self.config.cuantizacion_base if version == "base" else self.config.cuantizacion_adaptada
        if cuantizacion and cuantizacion != esperada:
            raise ErrorAplicacion(503, "cuantizacion_incompatible", "La cuantización instalada difiere de config.yaml.")
        limite_modelo = next((valor for clave, valor in (detalle.get("model_info") or {}).items()
                              if clave.endswith(".context_length") and isinstance(valor, int)), None)
        if limite_modelo and self.config.ventana_contexto > limite_modelo:
            raise ErrorAplicacion(503, "contexto_modelo_incompatible", "La ventana configurada excede el contexto del modelo.")
        return {"etiqueta": etiqueta, "version": version, "identificador": entrada.get("digest"),
                "cuantizacion": cuantizacion, "cuantizacion_configurada": esperada,
                "plantilla_sha256": hashlib.sha256(plantilla.encode()).hexdigest()}

    async def residentes(self):
        modelos = (await self._json("GET", "/api/ps")).get("models")
        if not isinstance(modelos, list):
            raise protocolo_invalido()
        return [modelo for modelo in modelos if isinstance(modelo, dict)]

    async def descargar_residentes(self, etiquetas):
        descargados = set()
        for modelo in await self.residentes():
            nombre = modelo.get("name") or modelo.get("model")
            if nombre in etiquetas:
                await self._json("POST", "/api/generate", {"model": nombre, "keep_alive": 0, "stream": False})
                descargados.add(nombre)
        if descargados and any((m.get("name") or m.get("model")) in descargados for m in await self.residentes()):
            raise ErrorAplicacion(503, "modelo_aun_residente", "Ollama todavía mantiene un modelo experimental cargado.")

    async def generar(self, etiqueta, mensajes, cancelar, residencia):
        cuerpo = dict(model=etiqueta, messages=mensajes, stream=True, think=self.config.razonamiento,
                      keep_alive=residencia, options=self.config.opciones())
        tarea_http = asyncio.create_task(self._leer(cuerpo), name="ollama-abrir")
        detener = asyncio.create_task(cancelar.wait(), name="ollama-cancelar")
        respuesta = None
        pendiente = tarea_http
        try:
            await asyncio.wait((pendiente, detener), return_when=asyncio.FIRST_COMPLETED)
            if detener.done():
                return
            respuesta = pendiente.result()
            lineas = respuesta.aiter_lines()
            while not cancelar.is_set():
                pendiente = asyncio.create_task(anext(lineas, None), name="ollama-leer")
                await asyncio.wait((pendiente, detener), return_when=asyncio.FIRST_COMPLETED)
                if detener.done():
                    return
                linea = pendiente.result()
                if linea is None:
                    raise protocolo_invalido()
                if not linea.strip():
                    continue
                evento = json.loads(linea)
                if not isinstance(evento, dict) or evento.get("error"):
                    raise protocolo_invalido()
                mensaje = evento.get("message", {})
                if not isinstance(mensaje, dict) or not isinstance(mensaje.get("content", ""), str):
                    raise protocolo_invalido()
                if mensaje.get("thinking") and not self.config.razonamiento:
                    raise ErrorAplicacion(502, "razonamiento_inesperado",
                                           "Ollama generó razonamiento explícito con el modo desactivado.")
                yield evento
                if evento.get("done") is True:
                    return
        except (httpx.HTTPError, ValueError) as exc:
            raise protocolo_invalido() from exc
        finally:
            pendiente.cancel()
            detener.cancel()
            await asyncio.gather(pendiente, detener, return_exceptions=True)
            if respuesta is None and tarea_http.done() and not tarea_http.cancelled() and tarea_http.exception() is None:
                respuesta = tarea_http.result()
            if respuesta is not None:
                await respuesta.aclose()

    async def _leer(self, cuerpo):
        solicitud = self.cliente.build_request("POST", "/api/chat", json=cuerpo)
        respuesta = await self.cliente.send(solicitud, stream=True)
        try:
            respuesta.raise_for_status()
        except httpx.HTTPError:
            await respuesta.aclose()
            raise
        return respuesta
