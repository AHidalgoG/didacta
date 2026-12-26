"""Prueba optativa con Ollama, E5, FAISS, SQLite y HTTP reales."""
import ipaddress
import json
import os
import socket
import sys
import threading
import unittest
from contextlib import contextmanager
from time import monotonic, sleep

import httpx
import uvicorn

from app.configuracion.cargador import cargar
from app.main import crear_app
from tests.soporte import configuracion_temporal, directorio_temporal


@contextmanager
def solo_loopback():
    activo = True

    def auditar(evento, argumentos):
        if not activo:
            return
        if evento == "socket.connect":
            direccion = argumentos[1]
            host = direccion[0] if isinstance(direccion, tuple) else None
        elif evento in ("socket.getaddrinfo", "socket.gethostbyname"):
            host = argumentos[0]
        else:
            return
        if host is None or host == "localhost":
            return
        if isinstance(host, bytes):
            host = host.decode("ascii")
        try:
            es_local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            es_local = False
        if not es_local:
            raise OSError("La prueba solo permite conexiones Python a loopback.")

    sys.addaudithook(auditar)
    try:
        yield
    finally:
        activo = False


@contextmanager
def servidor_local(config):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        puerto = listener.getsockname()[1]
        servidor = uvicorn.Server(uvicorn.Config(crear_app(config), log_level="warning"))
        hilo = threading.Thread(target=servidor.run, kwargs={"sockets": [listener]})
        hilo.start()
        try:
            limite = monotonic() + 60
            while not servidor.started and hilo.is_alive() and monotonic() < limite:
                sleep(0.05)
            if not servidor.started:
                raise RuntimeError("No arrancó Uvicorn para la prueba real.")
            with httpx.Client(base_url=f"http://127.0.0.1:{puerto}/api", timeout=180, trust_env=False) as cliente:
                yield cliente
        finally:
            servidor.should_exit = True
            hilo.join(timeout=180)
            if hilo.is_alive():
                raise RuntimeError("Uvicorn no terminó al cerrar la prueba.")


def pdf_prueba():
    import pymupdf

    partes = (
        "Una fracción representa partes iguales de una unidad. El numerador indica cuántas se toman.",
        "El denominador indica cuántas partes iguales forman la unidad. Al sumar, conserva el denominador común.",
        "Dos fracciones son equivalentes si representan la misma parte del entero. Dibuja dos rectángulos.",
        "Para comparar fracciones de igual denominador, observa el numerador. Usa una recta numérica.",
        "La mitad y un cuarto permiten explicar el reparto de una manzana. Pide a la clase justificar el resultado.",
    )
    ampliacion = (
        " Propón una actividad con material concreto y una pregunta de salida que ayude a verificar el aprendizaje."
        " Usa ejemplos de la vida cotidiana, modela el procedimiento y revisa las respuestas en pares."
    )
    with pymupdf.open() as documento:
        for texto in partes:
            pagina = documento.new_page()
            pagina.insert_textbox(pagina.rect + (35, 35, -35, -35), texto + ampliacion * 4, fontsize=12)
        return documento.tobytes()


class OllamaReal(unittest.TestCase):
    def generar(self, cliente, ruta, datos, observar=None):
        eventos = []
        with cliente.stream("POST", ruta, json=datos) as respuesta:
            self.assertEqual(respuesta.status_code, 200, respuesta.read() if respuesta.status_code != 200 else "")
            for linea in respuesta.iter_lines():
                if linea:
                    evento = json.loads(linea)
                    eventos.append(evento)
                    if observar:
                        observar(eventos)
        self.assertEqual(eventos[0]["tipo"], "inicio")
        self.assertEqual(eventos[-1]["tipo"], "fin", eventos[-3:])
        return eventos[0], eventos[-1], [x["contenido"] for x in eventos if x["tipo"] == "delta"]

    @unittest.skipUnless(os.environ.get("DIDACTA_OLLAMA_REAL") == "1", "Requiere modelos locales y Ollama activo")
    def test_flujo_real_en_loopback(self):
        base = cargar()
        self.assertTrue(base.rag.ruta_modelo_embeddings.is_dir(), "Falta E5 preparado.")
        self.assertTrue(base.llm.ruta_tokenizador_base and base.llm.ruta_tokenizador_base.is_file(),
                        "Falta el tokenizer compatible con Qwen3.")
        with directorio_temporal() as temporal, solo_loopback():
            config = configuracion_temporal(temporal, embeddings=base.rag.ruta_modelo_embeddings, experimentos=True)
            config = config.model_copy(update={"metricas": config.metricas.model_copy(update={"habilitadas": True})})
            with servidor_local(config) as api, httpx.Client(base_url=base.llm.url, trust_env=False) as motor:
                estado = api.get("/estado").json()
                self.assertTrue(estado["ollama"]["base_instalado"], estado)
                carga = api.post("/documentos", files={"archivos": ("fracciones.pdf", pdf_prueba(), "application/pdf")})
                self.assertEqual(carga.status_code, 202, carga.text)
                id_doc = carga.json()["documentos"][0]["id_documento"]
                ruta_doc = f"/documentos/{id_doc}"
                limite = monotonic() + 120
                while (doc := api.get(ruta_doc).json())["estado"] in ("pendiente", "procesando"):
                    self.assertLess(monotonic(), limite, doc)
                    sleep(0.2)
                self.assertEqual(doc["estado"], "disponible", doc)
                self.assertGreater(doc["tiempo_indexacion_s"], 0)

                conversacion = api.post("/conversaciones", json={"titulo": "Fracciones", "curso": "4° básico"})
                self.assertEqual(conversacion.status_code, 201, conversacion.text)
                ident = conversacion.json()["id_conversacion"]
                historial = f"/conversaciones/{ident}/mensajes"
                observado = {}

                def comprobar_progresion(eventos):
                    if eventos[-1]["tipo"] != "delta" or observado:
                        return
                    residentes = motor.get("/api/ps").json()["models"]
                    observado.update(next(m for m in residentes if m["name"] == base.llm.modelo_base))
                    segundo = api.post("/mensajes", json={"id_conversacion": ident, "mensaje": "Solicitud concurrente."})
                    self.assertEqual(segundo.status_code, 409)
                    self.assertEqual(len(api.get(historial).json()), 1)

                inicio, fin, deltas = self.generar(
                    api, "/mensajes", {"id_conversacion": ident,
                                      "mensaje": "En una frase breve, explica qué representa una fracción."},
                    comprobar_progresion,
                )
                self.assertEqual(fin["estado"], "completado", fin)
                self.assertGreater(len(deltas), 1)
                self.assertEqual(observado["size_vram"], 0)
                self.assertEqual(observado["context_length"], base.llm.ventana_contexto)
                self.assertEqual(len(fin["fuentes"]), 5)
                self.assertEqual({f["id_documento"] for f in fin["fuentes"]}, {id_doc})
                metricas = fin["metricas"]
                self.assertGreater(metricas["ttft_visible_s"], 0)
                self.assertGreater(metricas["tokens_por_s"], 0)
                presupuesto = metricas["presupuesto_contexto"]
                self.assertEqual(presupuesto["metodo"], "tokenizador_local")
                self.assertLessEqual(metricas["tokens_entrada"],
                                     presupuesto["tokens_estimados"] + presupuesto["margen_plantilla_tokens"])
                self.assertGreater(metricas["recursos"]["pico_rss_bytes"] or 0, 0, metricas["recursos"])
                print(f"LLM real: {len(deltas)} deltas, {len(fin['fuentes'])} fuentes, "
                      f"prompt Ollama {metricas['tokens_entrada']} tokens, estimado {presupuesto['tokens_estimados']}, "
                      f"RSS {metricas['recursos']['pico_rss_bytes']} bytes.")

                cancelado = False

                def cancelar_primer_delta(eventos):
                    nonlocal cancelado
                    if eventos[-1]["tipo"] == "delta" and not cancelado:
                        r = api.post(f"/mensajes/{eventos[0]['id_mensaje']}/cancelar")
                        self.assertEqual(r.status_code, 202, r.text)
                        cancelado = True

                interrumpido, cierre, parcial = self.generar(api, "/mensajes", {
                    "id_conversacion": ident,
                    "mensaje": "Escribe cinco ejercicios de fracciones para el curso, con respuestas breves.",
                }, cancelar_primer_delta)
                self.assertTrue(cancelado)
                self.assertEqual(cierre["estado"], "detenido", cierre)
                self.assertTrue(parcial)
                self.assertEqual(api.get(historial).json()[-1]["contenido"], "".join(parcial))

                origen = interrumpido["id_mensaje_docente"]
                nuevo, fin_reintento, _ = self.generar(api, f"/mensajes/{origen}/reintentar", {"id_conversacion": ident})
                self.assertEqual(fin_reintento["estado"], "completado", fin_reintento)
                self.assertNotEqual(nuevo["id_mensaje"], interrumpido["id_mensaje"])
                turnos = api.get(historial).json()
                self.assertEqual(len(turnos), 5)
                self.assertEqual([m["es_intento_actual"] for m in turnos if m["id_mensaje_origen"] == origen],
                                 [False, True])

                recurso = api.post("/recursos", json={"titulo": "Guía", "id_mensaje": inicio["id_mensaje"]})
                self.assertEqual(recurso.status_code, 201, recurso.text)
                id_recurso = recurso.json()["id_recurso"]
                self.assertEqual(api.patch("/preferencias", json={"tema":"oscuro"}).status_code, 200)

                for condicion in ("E01", "E02"):
                    r = api.post("/experimentos/ejecutar", json={
                        "id_solicitud": condicion, "condicion": condicion,
                        "mensaje": "Define una fracción en una oración.",
                    })
                    self.assertEqual(r.status_code, 200, r.text)
                    caso = r.json()
                    self.assertEqual(caso["estado"], "completado", caso)
                    self.assertEqual(bool(caso["fuentes"]), condicion == "E02")
                self.assertEqual(api.get(historial).json(), turnos)
                self.assertEqual(api.delete(ruta_doc).status_code, 204)

            with servidor_local(config) as api:
                self.assertEqual(api.get(ruta_doc).status_code, 404)
                self.assertEqual(api.get("/documentos").json(), [])
                self.assertEqual(api.get(historial).json(), turnos)
                self.assertEqual(api.get("/preferencias").json(), {"tema": "oscuro"})
                self.assertEqual(api.get(f"/recursos/{id_recurso}").json()["fuentes"], fin["fuentes"])
                self.assertEqual(api.delete(f"/conversaciones/{ident}").status_code, 204)
                self.assertIsNone(api.get(f"/recursos/{id_recurso}").json()["id_mensaje"])

    @unittest.skipUnless(os.environ.get("DIDACTA_OLLAMA_ADAPTADO_REAL") == "1", "Requiere el GGUF adaptado en Ollama")
    def test_condiciones_adaptadas_en_loopback(self):
        base = cargar()
        self.assertTrue(base.llm.ruta_tokenizador_adaptado and base.llm.ruta_tokenizador_adaptado.is_file())
        with directorio_temporal() as temporal, solo_loopback():
            config = configuracion_temporal(temporal, embeddings=base.rag.ruta_modelo_embeddings, experimentos=True)
            with servidor_local(config) as api:
                estado = api.get("/estado").json()
                self.assertTrue(estado["ollama"]["base_instalado"], estado)
                self.assertTrue(estado["ollama"]["adaptado_instalado"], estado)

                for condicion in ("E03", "E04"):
                    with self.subTest(condicion=condicion):
                        if condicion == "E04":
                            carga = api.post("/documentos", files={
                                "archivos": ("fracciones.pdf", pdf_prueba(), "application/pdf"),
                            })
                            self.assertEqual(carga.status_code, 202, carga.text)
                            id_doc = carga.json()["documentos"][0]["id_documento"]
                            limite = monotonic() + 120
                            while (doc := api.get(f"/documentos/{id_doc}").json())["estado"] in ("pendiente", "procesando"):
                                self.assertLess(monotonic(), limite, doc)
                                sleep(0.2)
                            self.assertEqual(doc["estado"], "disponible", doc)

                        respuesta = api.post("/experimentos/ejecutar", json={
                            "condicion": condicion, "id_solicitud": f"integracion-{condicion}",
                            "mensaje": "Define una fracción en una sola oración breve.",
                        })
                        self.assertEqual(respuesta.status_code, 200, respuesta.text)
                        caso = respuesta.json()
                        self.assertEqual(caso["estado"], "completado", caso)
                        self.assertIsNone(caso["error"], caso)
                        self.assertEqual(caso["condicion"], condicion)
                        self.assertEqual(caso["modelo"]["etiqueta"], base.llm.modelo_adaptado)
                        self.assertEqual(caso["modelo"]["version"], "adaptada")
                        self.assertEqual(caso["modelo"]["cuantizacion"], "Q4_K_M")
                        self.assertTrue(caso["modelo"]["plantilla_sha256"])
                        self.assertEqual(caso["parametros_inferencia"], {
                            **base.llm.opciones(), "think": base.llm.razonamiento, "keep_alive": "0",
                        })
                        self.assertTrue(caso["texto"].strip(), caso)
                        self.assertNotIn("<think>", caso["texto"])
                        self.assertNotIn("</think>", caso["texto"])
                        self.assertIn(caso["motivo_finalizacion"], ("stop", "length"))

                        if condicion == "E03":
                            self.assertFalse(caso["rag"]["habilitado"])
                            self.assertFalse(caso["rag"]["embeddings_residentes_despues"])
                            self.assertEqual(caso["fragmentos_recuperados"], [])
                            self.assertEqual(caso["fragmentos_incluidos"], [])
                        else:
                            self.assertTrue(caso["rag"]["habilitado"])
                            self.assertEqual(caso["rag"]["configuracion"]["id"], "R01")
                            self.assertEqual(len(caso["fragmentos_recuperados"]), base.rag.top_k)
                            self.assertEqual(caso["fragmentos_incluidos"], caso["fragmentos_recuperados"])
                            self.assertEqual({f["id_documento"] for f in caso["fragmentos_incluidos"]}, {id_doc})

                        metricas = caso["metricas"]
                        presupuesto = metricas["presupuesto_contexto"]
                        self.assertEqual(presupuesto["metodo"], "tokenizador_local")
                        self.assertGreater(metricas["tokens_entrada"], 0)
                        self.assertLessEqual(metricas["tokens_entrada"],
                                             presupuesto["tokens_estimados"] + presupuesto["margen_plantilla_tokens"])
                        print(f"{condicion}: {caso['motivo_finalizacion']}, "
                              f"{len(caso['fragmentos_incluidos'])} pasajes incluidos, "
                              f"{metricas['tokens_entrada']} tokens de entrada ({presupuesto['tokens_estimados']} estimados).")
                self.assertEqual(api.get("/conversaciones").json(), [])
