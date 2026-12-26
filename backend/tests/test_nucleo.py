import asyncio
import json
import unittest

import httpx
from pydantic import ValidationError

from app.configuracion.cargador import Configuracion, cargar
from app.constructor_prompt import construir
from app.errores import ErrorAplicacion
from app.llm.ollama import Ollama
from app.rag.embeddings import Embeddings, normalizar
from app.rag.fragmentacion import fragmentar
from tests.soporte import Tokenizador


class Flujo(httpx.AsyncByteStream):
    def __init__(self):
        self.cerrado = False

    async def __aiter__(self):
        yield b'{"message":{"content":"listo"},"done":false}\n'
        await asyncio.Future()

    async def aclose(self):
        self.cerrado = True


class Nucleo(unittest.TestCase):
    def test_configuracion_incompatible(self):
        datos = cargar().model_dump()
        datos["llm"]["url"] = "http://192.0.2.1:11434"
        with self.assertRaises(ValidationError):
            Configuracion.model_validate(datos)
        datos = cargar().model_dump()
        datos["rag"]["tamano_fragmento"] = 128
        with self.assertRaises(ValidationError):
            Configuracion.model_validate(datos)

    def test_prompt_fuentes_y_presupuesto(self):
        config = cargar().llm.model_copy(update={"ruta_tokenizador_base": None})
        pasaje = {"nombre_archivo": "curriculo.pdf", "pagina": 2, "fragmento": 1, "texto": "OA de referencia"}
        excesivo = {**pasaje, "fragmento": 2, "texto": "x" * 5000}
        mensajes, fuentes, presupuesto = construir("Diseña una guía.", {"curso": "4° básico"}, [],
                                                   [excesivo, pasaje], config)
        self.assertEqual(fuentes, [pasaje])
        self.assertEqual(presupuesto["metodo"], "bytes_utf8")
        self.assertIn("OA de referencia", mensajes[-1]["content"])
        self.assertNotIn("x" * 100, mensajes[-1]["content"])
        with self.assertRaises(ErrorAplicacion):
            construir("á" * 5000, {}, [], [], config)

    def test_el_tokenizador_local_conserva_pasajes_que_caben(self):
        from tokenizers import Tokenizer
        from tokenizers.models import WordLevel
        from tokenizers.pre_tokenizers import Whitespace
        from tests.soporte import directorio_temporal

        with directorio_temporal() as temporal:
            ruta = temporal / "tokenizer.json"
            tokenizer = Tokenizer(WordLevel({"[UNK]": 0, "fracciones": 1}, unk_token="[UNK]"))
            tokenizer.pre_tokenizer = Whitespace()
            tokenizer.save(str(ruta))
            config = cargar().llm.model_copy(update={"ruta_tokenizador_base": ruta})
            pasajes = [{"nombre_archivo": "curriculo.pdf", "pagina": pagina, "fragmento": 1,
                        "texto": ("fracciones " * 192).strip()} for pagina in range(1, 6)]
            mensajes, fuentes, presupuesto = construir("Crea una guía.", {}, [], pasajes, config)
            self.assertEqual(fuentes, pasajes)
            self.assertEqual(mensajes[-1]["content"].count("Pasajes curriculares:"), 1)
            self.assertEqual(presupuesto["metodo"], "tokenizador_local")
            self.assertLess(presupuesto["tokens_estimados"], presupuesto["limite_estimacion"])
            with self.assertRaises(ErrorAplicacion):
                construir("fracciones " * 3200, {}, [], [], config)

    def test_fragmentacion_y_vectores(self):
        texto = "  uno\n\n dos tres cuatro   cinco "
        self.assertEqual(list(fragmentar(texto, Tokenizador(), 3, 1)), ["uno dos tres", "tres cuatro cinco"])
        matriz = normalizar([[3, 4]], 2)
        self.assertEqual(str(matriz.dtype), "float32")
        self.assertAlmostEqual(float(matriz[0, 0]), 0.6)
        with self.assertRaises(ValueError):
            normalizar([[0, 0]], 2)

    def test_embeddings_informa_falta_de_memoria_y_libera_el_modelo(self):
        class ModeloAgotado:
            def encode(self, *args, **kwargs):
                raise RuntimeError("DefaultCPUAllocator: not enough memory")

        embeddings = Embeddings(cargar().rag)
        embeddings.modelo = ModeloAgotado()
        with self.assertRaises(ErrorAplicacion) as error:
            embeddings.codificar(["Fragmento"], "passage: ")
        self.assertEqual(error.exception.codigo, "memoria_embeddings_insuficiente")
        self.assertIsNone(embeddings.modelo)

    def test_ollama_configura_cpu_y_cierra_stream_al_cancelar(self):
        async def escenario():
            flujo = Flujo()
            cuerpos = []
            def atender(request):
                cuerpos.append(json.loads(request.content))
                return httpx.Response(200, stream=flujo)
            async with httpx.AsyncClient(transport=httpx.MockTransport(atender), base_url="http://127.0.0.1:11434") as cliente:
                config = cargar().llm
                motor = Ollama(config, cliente)
                cancelar = asyncio.Event()
                async for evento in motor.generar("modelo", [{"role": "user", "content": "hola"}], cancelar, "0"):
                    self.assertEqual(evento["message"]["content"], "listo")
                    cancelar.set()
                self.assertTrue(flujo.cerrado)
                self.assertEqual(cuerpos[0]["options"]["num_gpu"], 0)
                self.assertFalse(cuerpos[0]["think"])
        asyncio.run(escenario())

    def test_ollama_verifica_modelo_y_plantilla(self):
        async def escenario():
            config = cargar().llm
            detalle = {
                "template": "{%- for message in messages %}{{ message.content }}{% endfor %}",
                "details": {"format": "gguf", "quantization_level": "Q4_K_M"},
                "thinking": {"values": [True, False]},
                "model_info": {"qwen3.context_length": 4096}
            }

            def atender(request):
                if request.url.path == "/api/tags":
                    return httpx.Response(200, json={"models": [{"name": config.modelo_base, "digest": "modelo"}]})
                return httpx.Response(200, json=detalle)

            async with httpx.AsyncClient(transport=httpx.MockTransport(atender), base_url=config.url) as cliente:
                motor = Ollama(config, cliente)
                modelo = await motor.preparar("base")
                self.assertEqual(modelo["identificador"], "modelo")
                self.assertEqual(len(modelo["plantilla_sha256"]), 64)
                detalle["remote_host"] = "https://example.com"
                with self.assertRaisesRegex(ErrorAplicacion, "pesos locales"):
                    await motor.preparar("base")
        asyncio.run(escenario())
