import asyncio
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

from fastapi.testclient import TestClient

from app.errores import ErrorAplicacion
from app.main import crear_app
from tests.soporte import configuracion_temporal, directorio_temporal
from tests.test_rag import DISPONIBLE, EmbeddingsDePrueba, pdf


class MotorDePrueba:
    def __init__(self):
        self.evento = threading.Event()
        self.comportamiento = "normal"
        self.llamadas = []

    async def modelos(self):
        return [{"name": "didacta-qwen3-4b:base"}]

    async def preparar(self, version):
        if version == "adaptada":
            raise ErrorAplicacion(503, "modelo_no_configurado", "Falta el modelo adaptado.")
        return {"etiqueta": "didacta-qwen3-4b:base", "version": version, "identificador": "doble",
                "cuantizacion": "Q4_K_M"}

    async def residentes(self):
        return []

    async def descargar_residentes(self, _etiquetas):
        return None

    async def generar(self, etiqueta, mensajes, cancelar, residencia):
        self.llamadas.append((etiqueta, mensajes, residencia))
        yield {"message": {"content": "Material parcial"}}
        if self.comportamiento == "esperar":
            self.evento.set()
            await cancelar.wait()
            return
        if self.comportamiento == "error":
            raise ErrorAplicacion(502, "inferencia_interrumpida", "Error de prueba.")
        yield {"message": {"content": " terminado."}, "done": True, "done_reason": "stop",
               "prompt_eval_count": 90, "eval_count": 5, "eval_duration": 2_000_000_000}


def eventos(respuesta):
    assert respuesta.status_code == 200, respuesta.text
    return [json.loads(linea) for linea in respuesta.iter_lines()]


class API(unittest.TestCase):
    def setUp(self):
        self.temporal = self.enterContext(directorio_temporal())
        self.config = configuracion_temporal(self.temporal)
        self.motor = MotorDePrueba()
        self.app = crear_app(self.config, motor=self.motor)

    def conversacion(self, cliente):
        nueva = cliente.post("/api/conversaciones", json={"titulo": "Matemática", "curso": "4° básico"})
        self.assertEqual(nueva.status_code, 201, nueva.text)
        return nueva.json()["id_conversacion"]

    def test_crud_contexto_persistencia_y_recursos(self):
        with TestClient(self.app) as cliente:
            ident = self.conversacion(cliente)
            r = cliente.post("/api/mensajes", json={"id_conversacion": ident, "mensaje": "Prepara una guía."})
            lineas = eventos(r)
            self.assertEqual([e["tipo"] for e in lineas], ["inicio", "estado", "estado", "estado", "delta", "delta", "fin"])
            self.assertEqual(lineas[2]["estado"], "sin_fuentes")
            self.assertEqual(lineas[-1]["estado"], "completado")
            self.assertEqual(lineas[-1]["fuentes"], [])
            self.assertIn("4° básico", self.motor.llamadas[-1][1][-1]["content"])
            self.assertEqual(cliente.patch(f"/api/conversaciones/{ident}", json={"asignatura": "Matemática"}).status_code, 200)
            r = cliente.post("/api/mensajes", json={"id_conversacion": ident, "mensaje": "Ajústala.", "curso": None})
            eventos(r)
            mensajes = self.motor.llamadas[-1][1]
            self.assertNotIn("4° básico", mensajes[-1]["content"])
            self.assertIn("Matemática", mensajes[-1]["content"])
            self.assertEqual(sum("Ajústala." in m["content"] for m in mensajes), 1)
            id_respuesta = lineas[0]["id_mensaje"]
            guardado = cliente.post("/api/recursos", json={"id_mensaje": id_respuesta, "titulo": "Material"})
            self.assertEqual(guardado.status_code, 201, guardado.text)
            id_recurso = guardado.json()["id_recurso"]
            self.assertEqual(cliente.patch("/api/preferencias", json={"tema": "oscuro"}).status_code, 200)
        with TestClient(crear_app(self.config, motor=self.motor)) as cliente:
            ruta = f"/api/conversaciones/{ident}"
            historial = cliente.get(ruta + "/mensajes").json()
            self.assertEqual(len(historial), 4)
            self.assertEqual(historial[1]["id_mensaje_origen"], historial[0]["id_mensaje"])
            self.assertTrue(historial[1]["es_intento_actual"])
            self.assertEqual(cliente.delete(ruta).status_code, 204)
            recurso = cliente.get(f"/api/recursos/{id_recurso}").json()
            self.assertIsNone(recurso["id_mensaje"])
            self.assertEqual(recurso["contenido"], "Material parcial terminado.")
            self.assertEqual(cliente.get("/api/preferencias").json(), {"tema": "oscuro"})
            self.assertEqual(cliente.get(ruta + "/mensajes").status_code, 404)

    def test_reintento_limita_ultimo_turno_y_preserva_intentos(self):
        with TestClient(self.app) as cliente:
            ident = self.conversacion(cliente)
            self.motor.comportamiento = "error"
            consulta = {"id_conversacion": ident, "mensaje": "Primer mensaje"}
            primero = eventos(cliente.post("/api/mensajes", json=consulta))
            self.assertEqual(primero[-1]["estado"], "error")
            origen = primero[0]["id_mensaje_docente"]
            ruta = f"/api/mensajes/{origen}/reintentar"
            self.motor.comportamiento = "normal"
            segundo = eventos(cliente.post(ruta, json={"id_conversacion": ident}))
            self.assertEqual(segundo[-1]["estado"], "completado")
            self.assertNotEqual(primero[0]["id_mensaje"], segundo[0]["id_mensaje"])
            historial = cliente.get(f"/api/conversaciones/{ident}/mensajes").json()
            self.assertEqual([m["origen"] for m in historial], ["docente", "llm", "llm"])
            self.assertEqual(historial[1]["contenido"], "Material parcial")
            self.assertFalse(historial[1]["es_intento_actual"])
            self.assertTrue(historial[2]["es_intento_actual"])
            self.assertEqual(cliente.post(ruta, json={"id_conversacion": ident}).json()["error"]["codigo"], "turno_completado")
            eventos(cliente.post("/api/mensajes", json={**consulta, "mensaje": "Nuevo turno"}))
            self.assertEqual(cliente.post(ruta, json={"id_conversacion": ident}).json()["error"]["codigo"],
                             "reintento_fuera_de_turno")

    def test_cancelar_y_rechazar_generacion_concurrente(self):
        self.motor.comportamiento = "esperar"
        with TestClient(self.app) as cliente:
            ident = self.conversacion(cliente)
            datos = {"id_conversacion": ident, "mensaje": "Detén esta solicitud."}
            with ThreadPoolExecutor() as executor:
                pendiente = executor.submit(cliente.post, "/api/mensajes", json=datos)
                try:
                    self.assertTrue(self.motor.evento.wait(5))
                    sesion = self.app.state.servicio.activa
                    self.assertEqual(cliente.post("/api/mensajes", json=datos).status_code, 409)
                    self.assertEqual(cliente.delete(f"/api/conversaciones/{ident}").status_code, 409)
                finally:
                    sesion = self.app.state.servicio.activa
                    if sesion:
                        self.assertEqual(cliente.post(f"/api/mensajes/{sesion.id_mensaje}/cancelar").status_code, 202)
                fin = eventos(pendiente.result(5))[-1]
                self.assertEqual(fin["estado"], "detenido")
            guardados = cliente.get(f"/api/conversaciones/{ident}/mensajes").json()
            self.assertEqual(guardados[-1]["contenido"], "Material parcial")
            self.motor.comportamiento = "normal"
            self.assertEqual(eventos(cliente.post("/api/mensajes", json=datos))[-1]["estado"], "completado")

    def test_cierre_real_de_asgi_antes_del_evento_terminal(self):
        async def escenario():
            async with self.app.router.lifespan_context(self.app):
                servicio = self.app.state.servicio
                ident = servicio.crear_conversacion({"titulo": "Prueba", "curso": None, "asignatura": None})["id_conversacion"]
                self.motor.comportamiento = "esperar"
                datos = json.dumps({"id_conversacion": ident, "mensaje": "Consulta"}).encode()
                entradas = asyncio.Queue()
                entradas.put_nowait({"type": "http.request", "body": datos, "more_body": False})
                enviados = []
                async def enviar(mensaje):
                    if mensaje.get("body"):
                        evento = json.loads(mensaje["body"])
                        enviados.append(evento["tipo"])
                        if evento["tipo"] == "delta":
                            entradas.put_nowait({"type": "http.disconnect"})
                alcance = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "http_version": "1.1",
                           "scheme": "http", "method": "POST", "path": "/api/mensajes", "root_path": "",
                           "query_string": b"", "headers": [(b"content-type", b"application/json")],
                           "server": ("127.0.0.1", 8000), "client": ("127.0.0.1", 12345)}
                await asyncio.wait_for(self.app(alcance, entradas.get, enviar), 5)
                self.assertEqual(enviados[0], "inicio")
                self.assertIn("delta", enviados)
                self.assertNotIn("fin", enviados)
                guardado = servicio.historial(ident)[-1]
                self.assertEqual(guardado["estado"], "detenido")
                self.assertEqual(guardado["contenido"], "Material parcial")
                self.assertIsNone(self.app.state.servicio.activa)
        asyncio.run(escenario())

    def test_modo_experimental_y_validacion(self):
        caso = {"id_solicitud": "S1", "condicion": "E01", "mensaje": "Propón una actividad."}
        with TestClient(self.app) as cliente:
            estado = cliente.get("/api/estado")
            self.assertEqual(estado.status_code, 200)
            self.assertIs(estado.json()["experimentos"]["habilitados"], False)
            self.assertTrue(estado.json()["ollama"]["disponible"])
            self.assertEqual(cliente.post("/api/experimentos/ejecutar", json=caso).status_code, 404)
            self.assertEqual(cliente.post("/api/mensajes", json={"url": "http://example.com"}).status_code, 422)
            self.assertEqual(cliente.post("/api/conversaciones", json={"titulo": "Prueba"},
                                         headers={"Origin": "https://example.com"}).status_code, 403)
            self.assertEqual(cliente.get("/docs").status_code, 200)
        config = configuracion_temporal(self.temporal, experimentos=True)
        with TestClient(crear_app(config, motor=self.motor)) as cliente:
            estado = cliente.get("/api/estado")
            self.assertEqual(estado.status_code, 200)
            self.assertIs(estado.json()["experimentos"]["habilitados"], True)
            resultado = cliente.post("/api/experimentos/ejecutar", json=caso).json()
            self.assertEqual(resultado["estado"], "completado")
            self.assertFalse(resultado["rag"]["habilitado"])
            self.assertEqual(resultado["metricas"]["tokens_por_s"], 2.5)
            self.assertIsNone(resultado["metricas"]["latencia_rag_s"])
            self.assertEqual(cliente.get("/api/conversaciones").json(), [])
            self.assertEqual(cliente.post("/api/experimentos/ejecutar", json={**caso, "condicion": "E03"}).status_code, 503)
            sin_corpus = cliente.post("/api/experimentos/ejecutar", json={**caso, "condicion": "E02"}).json()
            self.assertEqual(sin_corpus["error"]["codigo"], "biblioteca_vacia")

    def test_documentos_multiples_y_validacion(self):
        with TestClient(self.app) as cliente:
            carga = cliente.post("/api/documentos", files=[
                ("archivos", ("mal.pdf", b"incorrecto", "application/pdf")),
                ("archivos", ("uno.pdf", b"%PDF-1.7\ncontenido", "application/pdf")),
            ])
            self.assertEqual(carga.status_code, 202, carga.text)
            datos = carga.json()
            self.assertEqual(datos["errores"][0]["codigo"], "pdf_invalido")
            documento = datos["documentos"][0]
            self.assertEqual(documento["estado"], "pendiente")
            self.assertNotIn("ruta_archivo", documento)
            self.assertEqual(cliente.get("/api/documentos/" + documento["id_documento"]).status_code, 200)
            repetido = cliente.post("/api/documentos", files=[
                ("archivos", ("otro.pdf", b"%PDF-1.7\ncontenido", "application/pdf")),
            ])
            self.assertEqual(repetido.status_code, 409)

    @unittest.skipUnless(DISPONIBLE, "Requiere FAISS y PyMuPDF")
    def test_pdf_disponible_fuentes_y_recurso_despues_de_borrar(self):
        api = crear_app(self.config, motor=self.motor, embeddings=EmbeddingsDePrueba())
        with TestClient(api) as cliente:
            carga = cliente.post("/api/documentos", files=[
                ("archivos", ("fuente.pdf", pdf("Objetivo curricular de matematica.").getvalue(), "application/pdf"))
            ])
            self.assertEqual(carga.status_code, 202, carga.text)
            documento = carga.json()["documentos"][0]["id_documento"]
            ruta_doc = "/api/documentos/" + documento
            limite = monotonic() + 10
            while (estado := cliente.get(ruta_doc).json())["estado"] in ("pendiente", "procesando"):
                self.assertLess(monotonic(), limite)
                sleep(0.02)
            self.assertEqual(estado["estado"], "disponible", estado)
            ident = self.conversacion(cliente)
            inicio, *_, fin = eventos(cliente.post(
                "/api/mensajes", json={"id_conversacion": ident, "mensaje": "Usa el objetivo curricular."}
            ))
            self.assertEqual(fin["estado"], "completado")
            self.assertEqual(fin["fuentes"][0]["id_documento"], documento)
            self.assertEqual(fin["fuentes"][0]["pagina"], 2)
            recurso = cliente.post("/api/recursos", json={"titulo": "Actividad", "id_mensaje": inicio["id_mensaje"]})
            self.assertEqual(recurso.status_code, 201)
            self.assertEqual(cliente.delete(ruta_doc).status_code, 204)
            self.assertEqual(cliente.get(ruta_doc).status_code, 404)
            nuevo = eventos(cliente.post(
                "/api/mensajes", json={"id_conversacion": ident, "mensaje": "Consulta nuevamente."}
            ))
            self.assertEqual(nuevo[-1]["fuentes"], [])
            guardado = cliente.get("/api/recursos/" + recurso.json()["id_recurso"]).json()
            self.assertEqual(guardado["fuentes"], fin["fuentes"])
