import asyncio
import csv
import json
import os
import unittest
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from textual.widgets import Button, Collapsible, Input, Select, SelectionList, Static, TabbedContent, TextArea

from experimentador.cliente_api import ClienteAPI, ErrorAPI
from experimentador.configuracion import Configuracion, guardar
from experimentador.dataset import cargar_dataset, huella
from experimentador.ejecutor import Ejecutor
from experimentador.entorno import verificar
from experimentador.evaluacion import preparar_evaluacion
from experimentador.interfaz import Experimentador
from experimentador.resultados import Experimento, importar, nuevo


RAIZ = Path(__file__).resolve().parents[1]
DATASET = RAIZ / "datasets" / "piloto.jsonl"
ESTADO = {"backend": "disponible", "ollama": {"disponible": True, "base_instalado": True,
                                              "adaptado_instalado": False},
          "rag": {"disponibles": 0}, "experimentos": {"habilitados": True}, "trabajo_pesado_activo": False}
DIAGNOSTICO = {"hardware": {}, "corpus": [], "problemas": []}
CONFIG = Configuracion("http://127.0.0.1:8000/api", 900, "PC-01", "datasets", "resultados")


def crear(carpeta, *, solicitudes=None, condiciones=None, repeticiones=1, diagnostico=None, config=CONFIG):
    return nuevo(carpeta, computador="PC-01", dataset=DATASET.name,
                 solicitudes=solicitudes or cargar_dataset(DATASET), condiciones=condiciones or ["E01"],
                 repeticiones=repeticiones, configuracion=asdict(config), entorno=diagnostico or DIAGNOSTICO)


def respuesta(cuerpo, *, estado="completado", motivo="stop", texto="Actividad breve"):
    return {"id_solicitud": cuerpo["id_solicitud"], "condicion": cuerpo["condicion"],
            "estado": estado, "motivo_finalizacion": motivo, "texto": texto,
            "modelo": {"identificador": "digest-test"}, "parametros_inferencia": {"keep_alive": "0"},
            "rag": {"configuracion": None}, "metricas": {"ttft_s": None}, "fuentes": []}


class ExperimentadorTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raiz = Path(temp.name)

    async def test_pausa_reanudacion_exportacion_y_rubricas(self):
        exp = crear(self.raiz, condiciones=["E02", "E01"], repeticiones=2)
        ejecutor = Ejecutor()
        solicitudes = []

        def responder(request):
            self.assertEqual(request.url.path, "/api/experimentos/ejecutar")
            cuerpo = json.loads(request.content)
            self.assertEqual(set(cuerpo), {"id_solicitud", "condicion", "mensaje", "curso", "asignatura"})
            solicitudes.append(cuerpo)
            if len(solicitudes) == 1:
                ejecutor.pausar.set()
                return httpx.Response(200, json=respuesta(cuerpo, motivo="length", texto="Texto truncado"))
            return httpx.Response(200, json=respuesta(cuerpo, texto=f"Salida {len(solicitudes)}"))

        async with ClienteAPI(CONFIG, httpx.MockTransport(responder)) as cliente:
            self.assertIn("pausado", await ejecutor.ejecutar(exp, cliente, DIAGNOSTICO))
            self.assertEqual(len(exp.leer().resultados), 1)
            self.assertIn("finalizado", await Ejecutor().ejecutar(exp, cliente, DIAGNOSTICO))
        self.assertEqual(len(solicitudes), 8)
        self.assertEqual([(s["id_solicitud"], s["condicion"]) for s in solicitudes],
                         [(u.clave[0], u.condicion) for u in exp.plan])
        self.assertEqual(exp.leer().incidencias, 1)
        csv_ruta = self.raiz / "salida.csv"
        exp.exportar_csv(csv_ruta)
        with csv_ruta.open(encoding="utf-8-sig", newline="") as archivo:
            filas = list(csv.DictReader(archivo))
        self.assertEqual(filas[0]["motivo_finalizacion"], "length")
        self.assertEqual(filas[0]["texto"], "Texto truncado")
        paquete = self.raiz / "exportado.json"
        exp.exportar(paquete)
        copia = importar(self.raiz / "importaciones", paquete)
        self.assertEqual(copia.leer().eventos, exp.leer().eventos)
        async with ClienteAPI(CONFIG, httpx.MockTransport(responder)) as cliente:
            with self.assertRaisesRegex(ValueError, "importado"):
                await Ejecutor().ejecutar(copia, cliente, DIAGNOSTICO)
        with self.assertRaisesRegex(ValueError, "Ya existe"):
            importar(self.raiz / "importaciones", paquete)

        evaluacion = self.raiz / "evaluacion"
        preparar_evaluacion(exp, evaluacion)
        primera = (evaluacion / "docente_1" / "respuestas.json").read_bytes()
        self.assertEqual(primera, (evaluacion / "docente_2" / "respuestas.json").read_bytes())
        filas = json.loads(primera)
        self.assertEqual(len(filas), 4)
        self.assertEqual({fila["respuesta"] for fila in filas},
                         {"Texto truncado", "Salida 2", "Salida 3", "Salida 4"})
        self.assertTrue(all("condicion" not in fila and "computador" not in fila for fila in filas))
        self.assertTrue(all(clave[2] == 1 for clave in json.loads(
            (evaluacion / "correspondencia_privada.json").read_bytes())["codigos"].values()))

    async def test_recuperar_inicio_huerfano_y_descartar_registro_parcial(self):
        exp = crear(self.raiz)
        with exp.bloqueo():
            diario = exp.leer()
            exp.registrar(diario, "inicio", unidad=list(exp.plan[0].clave))
            with self.assertRaisesRegex(ValueError, "activa"):
                with exp.bloqueo():
                    self.fail("Se adquirió un bloqueo concurrente.")
            with exp.ruta_diario.open("ab") as archivo:
                archivo.write(b'{"tipo":"resultado","respu')
        recibidas = []

        def responder(request):
            cuerpo = json.loads(request.content)
            recibidas.append(cuerpo["id_solicitud"])
            return httpx.Response(200, json=respuesta(cuerpo))

        async with ClienteAPI(CONFIG, httpx.MockTransport(responder)) as cliente:
            await Ejecutor().ejecutar(exp, cliente, DIAGNOSTICO)
        self.assertEqual(recibidas, [exp.plan[1].clave[0]])
        perdida = exp.leer().resultados[exp.plan[0].clave]
        self.assertEqual(perdida["estado"], "indeterminado")
        self.assertIsNone(perdida["duracion_cliente_s"])
        self.assertIsNone(perdida["respuesta_api"])

    async def test_error_transporte_pausa_y_fallo_preserva_texto(self):
        exp = crear(self.raiz, repeticiones=2)
        llamadas = 0

        def responder(request):
            nonlocal llamadas
            llamadas += 1
            if llamadas == 1:
                raise httpx.ReadTimeout("plazo", request=request)
            return httpx.Response(200, json=respuesta(json.loads(request.content), estado="error",
                                                     motivo=None, texto="Texto parcial"))

        async with ClienteAPI(CONFIG, httpx.MockTransport(responder)) as cliente:
            await Ejecutor().ejecutar(exp, cliente, DIAGNOSTICO)
            self.assertEqual(llamadas, 1)
            await Ejecutor().ejecutar(exp, cliente, DIAGNOSTICO)
        valores = list(exp.leer().resultados.values())
        self.assertEqual(valores[0]["estado"], "indeterminado")
        self.assertTrue(valores[0]["error_cliente"]["incierto"])
        self.assertEqual(valores[1]["respuesta_api"]["texto"], "Texto parcial")
        self.assertEqual(valores[1]["estado"], "error")
        self.assertEqual(llamadas, 4)

    async def test_preflight_bloquea_modelos_y_corpus_incompletos(self):
        async with ClienteAPI(CONFIG, httpx.MockTransport(lambda _: httpx.Response(200, json=ESTADO))) as cliente:
            diagnostico = await verificar(cliente, self.raiz, ["E01", "E04"])
        self.assertTrue(diagnostico["hardware"]["cpu"])
        self.assertTrue(any("adaptado" in p for p in diagnostico["problemas"]))
        self.assertTrue(any("FAISS" in p for p in diagnostico["problemas"]))

    async def test_preflight_exige_habilitacion_explicita_del_backend(self):
        for habilitacion, esperado in ((None, "no informa"), (False, "Activa"), (True, None)):
            with self.subTest(habilitacion=habilitacion):
                estado = {k: v for k, v in ESTADO.items() if k != "experimentos"}
                if habilitacion is not None:
                    estado["experimentos"] = {"habilitados": habilitacion}
                async with ClienteAPI(CONFIG, httpx.MockTransport(
                    lambda _: httpx.Response(200, json=estado)
                )) as cliente:
                    diagnostico = await verificar(cliente, self.raiz, ["E01"])
                if esperado:
                    self.assertIn(esperado, diagnostico["problemas"][0])
                else:
                    self.assertEqual(diagnostico["problemas"], [])

    async def test_registra_cambios_del_perfil_y_pausa(self):
        exp = crear(self.raiz, repeticiones=2)
        llamadas = 0

        def responder(request):
            nonlocal llamadas
            llamadas += 1
            resultado = respuesta(json.loads(request.content))
            resultado["modelo"]["identificador"] = f"digest-{llamadas}"
            return httpx.Response(200, json=resultado)

        async with ClienteAPI(CONFIG, httpx.MockTransport(responder)) as cliente:
            self.assertIn("configuracion_efectiva_distinta", await Ejecutor().ejecutar(exp, cliente, DIAGNOSTICO))
        self.assertEqual(llamadas, 2)
        diario = exp.leer()
        self.assertEqual(diario.resultados[exp.plan[1].clave]["respuesta_api"]["modelo"]["identificador"], "digest-2")
        self.assertEqual(diario.incidencias, 1)

    async def test_distingue_rechazo_http_de_contrato_invalido(self):
        unidad = crear(self.raiz).plan[0]
        rechazo = httpx.Response(404, json={"error": {"codigo": "no_encontrado", "mensaje": "Ruta desactivada"}})
        async with ClienteAPI(CONFIG, httpx.MockTransport(lambda _: rechazo)) as cliente:
            with self.assertRaises(ErrorAPI) as contexto:
                await cliente.ejecutar(unidad)
        self.assertEqual(contexto.exception.datos["estado_http"], 404)
        self.assertFalse(contexto.exception.datos["incierto"])
        async with ClienteAPI(CONFIG, httpx.MockTransport(lambda _: httpx.Response(200, json={}))) as cliente:
            with self.assertRaises(ErrorAPI) as contexto:
                await cliente.ejecutar(unidad)
        self.assertTrue(contexto.exception.datos["incierto"])

    def test_config_y_dataset_invalidos(self):
        with self.assertRaises(ValueError):
            Configuracion("http://example.org/api", 900, "", "datasets", "resultados")
        ruta = self.raiz / "incorrecto.jsonl"
        ruta.write_bytes(DATASET.read_bytes() * 2)
        with self.assertRaisesRegex(ValueError, "repetido"):
            cargar_dataset(ruta)

    def test_manifiesto_rechaza_consultas_alteradas(self):
        exp = crear(self.raiz, solicitudes=cargar_dataset(DATASET)[:1])
        exp.manifiesto["solicitudes"][0]["mensaje"] = "Texto alterado"
        (exp.carpeta / "manifiesto.json").write_text(json.dumps(exp.manifiesto), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "huella"):
            Experimento(exp.carpeta)

    async def test_textual_inicia_y_permite_consultar_la_ejecucion(self):
        ruta = self.raiz / "config.yaml"
        guardar(ruta, CONFIG)
        datasets = self.raiz / "datasets"
        datasets.mkdir()
        ruta_dataset = datasets / DATASET.name
        ruta_dataset.write_bytes(DATASET.read_bytes())
        (datasets / "roto.jsonl").write_text("JSON inválido", encoding="utf-8")
        primera = cargar_dataset(ruta_dataset)[:1]
        solicitudes = []
        recibida, responder_primera = asyncio.Event(), asyncio.Event()
        habilitado = True
        conectado = True

        async def responder(request):
            if request.method == "GET":
                if not conectado:
                    raise httpx.ConnectError("Sin conexión", request=request)
                return httpx.Response(200, json={**ESTADO, "experimentos": {"habilitados": habilitado}})
            cuerpo = json.loads(request.content)
            solicitudes.append(cuerpo)
            if len(solicitudes) == 1:
                recibida.set()
                await responder_primera.wait()
            return httpx.Response(200, json=respuesta(cuerpo))

        app = Experimentador(ruta, CONFIG)
        with patch("experimentador.interfaz.ClienteAPI", side_effect=lambda config: ClienteAPI(
            config, httpx.MockTransport(responder)
        )), patch("experimentador.entorno.hardware", return_value={
            "sistema": "Windows", "cpu": "CPU de prueba", "nucleos_logicos": 4, "ram_total_bytes": 2**33, "gpu": None,
        }):
            async with app.run_test(size=(80, 24)) as piloto:
                async def terminar_trabajo():
                    await asyncio.wait_for(app.workers.wait_for_complete(), 5)
                    await piloto.pause()

                def contenido(ident):
                    return str(app.query_one(ident, Static).content)

                await terminar_trabajo()
                self.assertIn("Conectado", contenido("#backend"))
                selector = app.query_one("#dataset", Select)
                self.assertEqual(selector.value, DATASET.name)
                self.assertEqual(app.query_one("#consultas", Input).value, "2")
                self.assertTrue(app.query_one("#progreso").has_class("oculto"))
                selector.value = "roto.jsonl"
                await piloto.pause()
                await terminar_trabajo()
                self.assertIn("roto.jsonl", contenido("#plan"))
                self.assertTrue(app.query_one("#consultas", Input).disabled)
                self.assertTrue(app.query_one("#iniciar", Button).disabled)
                selector.value = DATASET.name
                await piloto.pause()
                await terminar_trabajo()
                app.query_one("#consultas", Input).value = "3"
                await piloto.pause()
                self.assertTrue(app.query_one("#iniciar", Button).disabled)
                app.query_one("#consultas", Input).value = "1"
                app.query_one("#repeticiones", Input).value = "2"
                condiciones = app.query_one("#condiciones", SelectionList)
                condiciones.select("E03")
                await piloto.pause()
                self.assertIn("Total 4", contenido("#plan"))
                condiciones.deselect("E03")
                await piloto.pause()
                self.assertIn("Total 2", contenido("#plan"))
                diagnostico = app.query_one("#diagnostico", Collapsible)
                self.assertTrue(diagnostico.collapsed)
                diagnostico.collapsed = False
                await piloto.pause()
                await terminar_trabajo()
                self.assertIn("CPU de prueba", contenido("#entorno"))
                self.assertIn("Experimentos habilitados: sí", contenido("#entorno"))
                diagnostico.collapsed = True
                await piloto.pause()

                habilitado = False
                await piloto.click("#iniciar")
                await terminar_trabajo()
                self.assertEqual(solicitudes, [])
                self.assertEqual(list((self.raiz / "resultados").iterdir()), [])
                self.assertIn("Activa experimentos", contenido("#mensaje"))
                self.assertTrue(app.query_one("#progreso").has_class("oculto"))

                habilitado = True
                await piloto.click("#iniciar")
                await asyncio.wait_for(recibida.wait(), 5)
                self.assertFalse(app.query_one("#progreso").has_class("oculto"))
                await piloto.click("#pausar")
                responder_primera.set()
                await terminar_trabajo()
                self.assertIn("pausado", contenido("#mensaje"))
                self.assertTrue(app.query_one("#progreso").has_class("oculto"))
                exp = app.experimento
                self.assertEqual(exp.manifiesto["solicitudes"], primera)
                self.assertEqual(exp.manifiesto["dataset_sha256"], huella(primera))

                app.query_one(TabbedContent).active = "historial"
                ruta_dataset.write_text('{"id_solicitud":"otro","mensaje":"Otro texto"}\n', encoding="utf-8")
                await piloto.pause()
                habilitado = False
                await piloto.click("#reanudar")
                await terminar_trabajo()
                self.assertEqual(len(solicitudes), 1)
                self.assertIn("Activa experimentos", contenido("#mensaje"))

                habilitado = True
                await piloto.click("#reanudar")
                await terminar_trabajo()
                self.assertIn("finalizado", contenido("#mensaje"))
                self.assertEqual(len(app.experimento.leer().resultados), 2)
                self.assertEqual([s["id_solicitud"] for s in solicitudes], [primera[0]["id_solicitud"]] * 2)
                selector = app.query_one("#unidad", Select)
                selector.value = 0
                await piloto.pause()
                self.assertIn("Actividad breve", app.query_one("#detalle", TextArea).text)
                conectado = False
                app.comprobar_conexion()
                await terminar_trabajo()
                self.assertIn("Sin conexión", contenido("#backend"))


@unittest.skipUnless(os.environ.get("DIDACTA_PILOTO_REAL"), "Configura DIDACTA_PILOTO_REAL para usar el backend local.")
class PilotoRealTest(unittest.IsolatedAsyncioTestCase):
    async def test_modelos_reales_disponibles(self):
        config = Configuracion(os.environ["DIDACTA_PILOTO_REAL"], 900, "PILOTO-LOCAL", "datasets", "resultados")
        with TemporaryDirectory() as temporal:
            carpeta = Path(temporal)
            async with ClienteAPI(config) as cliente:
                general = await verificar(cliente, carpeta, [])
                self.assertFalse(general["problemas"], "\n".join(general["problemas"]))
                condiciones = []
                for condicion in ("E01", "E02", "E03", "E04"):
                    diagnostico = await verificar(cliente, carpeta, [condicion])
                    if diagnostico["problemas"]:
                        print(f"{condicion} pendiente: {' '.join(diagnostico['problemas'])}")
                    else:
                        condiciones.append(condicion)
                self.assertTrue(condiciones, "El entorno no dispone de modelos para el piloto.")
                diagnostico = await verificar(cliente, carpeta, condiciones)
                exp = crear(carpeta, solicitudes=cargar_dataset(DATASET)[:1], condiciones=condiciones,
                            config=config, diagnostico=diagnostico)
                await Ejecutor().ejecutar(exp, cliente, diagnostico)
                diario = exp.leer()
                self.assertEqual(len(diario.resultados), len(condiciones))
                for resultado in diario.resultados.values():
                    self.assertEqual(resultado["estado"], "completado", resultado)
                    api = resultado["respuesta_api"]
                    self.assertTrue(api["texto"])
                    self.assertIsInstance(api["metricas"], dict)
                    self.assertEqual(str(api["parametros_inferencia"]["keep_alive"]), "0")
                    self.assertTrue(api["modelo"]["identificador"])
                    self.assertEqual(bool(api["fuentes"]), api["condicion"] in ("E02", "E04"))
                    print(api["condicion"], api["modelo"]["etiqueta"], resultado["motivo_finalizacion"])
