import asyncio
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import (
    Button, Collapsible, Footer, Input, Label, ProgressBar, Select, SelectionList, Static, TabbedContent, TabPane,
    TextArea,
)

from .cliente_api import ClienteAPI, ErrorAPI
from .configuracion import Configuracion, guardar, validar_computador
from .dataset import CONDICIONES, cargar_dataset, validar_plan
from .ejecutor import Ejecutor
from .entorno import experimentos_habilitados, verificar
from .evaluacion import preparar_evaluacion
from .resultados import Experimento, importar, nuevo


def reloj(segundos):
    if segundos is None:
        return "—"
    minutos, segundos = divmod(int(segundos), 60)
    horas, minutos = divmod(minutos, 60)
    return f"{horas:02d}:{minutos:02d}:{segundos:02d}"


class Experimentador(App):
    TITLE = "Experimentador Didacta"
    BINDINGS = [Binding("ctrl+q", "quit", "Salir", priority=True)]
    CSS = """
    Screen { background: $surface; }
    TabbedContent { height: 1fr; }
    TabPane { padding: 0 2; }
    #backend { padding: 0 2; height: auto; background: $panel; }
    #diagnostico { margin: 0 2; border: none; padding: 0; }
    #diagnostico-scroll { height: auto; max-height: 9; }
    #entorno { height: auto; padding: 0 1; }
    VerticalScroll > Label { margin-top: 1; }
    #nuevo VerticalScroll { padding-top: 1; }
    #nuevo VerticalScroll > Label { margin-top: 0; }
    #nuevo Input, #dataset > SelectCurrent { height: 1; border: none; padding: 0 1; background: $panel; }
    #nuevo Input:focus, #dataset:focus > SelectCurrent { border: none; background: $boost; }
    #dataset { height: 1; }
    Horizontal { height: auto; }
    Horizontal > Button { margin-right: 1; width: 1fr; min-width: 12; }
    .campo { width: 1fr; height: auto; margin-right: 1; }
    #condiciones { height: 4; border: none; }
    #condiciones:focus { border: none; }
    #timeout { width: 20; }
    #plan { height: auto; padding: 0 1; background: $panel; }
    #acciones-plan { height: auto; align-horizontal: right; }
    #iniciar { width: auto; min-width: 14; }
    #progreso { height: auto; background: $panel; }
    #progreso.oculto { display: none; }
    #barra { margin: 0 2; }
    #avance, #mensaje { padding: 0 2; height: auto; }
    #mensaje { max-height: 3; }
    #actual { padding: 0 2; height: 1; }
    #incidencia { padding: 0 2; height: auto; max-height: 2; }
    #controles-ejecucion { height: 3; align-vertical: middle; }
    #avance { width: 1fr; }
    #pausar { width: auto; }
    #detalle { height: 14; }
    """

    def __init__(self, ruta_config, config):
        super().__init__()
        self.ruta_config = ruta_config
        self.config = config
        self.ejecutor = None
        self.ocupado = False
        self.salir_al_pausar = False
        self.experimento = None
        self.rutas = {}
        self.ruta_dataset_actual = None
        self.validando_dataset = False
        self.solicitudes_disponibles = []
        self.error_dataset = ""
        self.diagnostico_manual = None

    @property
    def carpeta_resultados(self):
        return self.ruta_config.parent / self.config.resultados

    @property
    def carpeta_datasets(self):
        return self.ruta_config.parent / self.config.datasets

    def compose(self) -> ComposeResult:
        yield Static("Backend · Comprobando…", id="backend", markup=False)
        with Collapsible(title="Diagnóstico", id="diagnostico"):
            with VerticalScroll(id="diagnostico-scroll"):
                yield Static("", id="entorno", markup=False)
        with TabbedContent():
            with TabPane("Nuevo experimento", id="nuevo"):
                with VerticalScroll():
                    yield Label("Identificador del computador")
                    yield Input(value=self.config.computador, placeholder="PC-01", id="computador", max_length=120)
                    yield Label("Dataset")
                    yield Select([], prompt="Selecciona un archivo JSONL", id="dataset")
                    with Horizontal():
                        with Vertical(classes="campo"):
                            yield Label("Consultas", id="limite-consultas")
                            yield Input(type="integer", id="consultas", disabled=True)
                        with Vertical(classes="campo"):
                            yield Label("Repeticiones")
                            yield Input("1", type="integer", id="repeticiones")
                    yield Label("Condiciones")
                    yield SelectionList(*[(f"{c} · {nombre}", c, c == "E01")
                                          for c, nombre in CONDICIONES.items()], id="condiciones")
                yield Static("", id="plan", markup=False)
                with Horizontal(id="acciones-plan"):
                    yield Button("Iniciar", id="iniciar", variant="primary", disabled=True)
            with TabPane("Mis experimentos", id="historial"):
                with VerticalScroll():
                    yield Label("Experimento")
                    yield Select([], prompt="Selecciona un experimento", id="experimentos")
                    yield Static("", id="resumen", markup=False)
                    with Horizontal():
                        yield Button("Actualizar", id="actualizar")
                        yield Button("Reanudar", id="reanudar", disabled=True)
                    yield Label("Solicitud, condición y repetición")
                    yield Select([], prompt="Selecciona una ejecución", id="unidad")
                    yield TextArea("", id="detalle", read_only=True)
                    with Horizontal():
                        yield Button("Exportar JSON", id="exportar_json")
                        yield Button("Exportar CSV", id="exportar_csv")
                        yield Button("Preparar rúbricas", id="evaluacion")
                    yield Label("Ruta del archivo JSON de intercambio")
                    yield Input(placeholder="Ruta de importación", id="ruta_importar")
                    yield Button("Importar", id="importar")
            with TabPane("Configuración", id="configuracion"):
                with VerticalScroll():
                    yield Label("URL local de la API")
                    yield Input(self.config.url_api, id="url_api")
                    yield Label("Espera HTTP en segundos")
                    yield Input(str(self.config.timeout_s), type="integer", id="timeout")
                    yield Label("Identificador de computador por defecto")
                    yield Input(self.config.computador, id="computador_defecto")
                    yield Label("Directorio de datasets")
                    yield Input(self.config.datasets, id="datasets")
                    yield Label("Directorio de resultados")
                    yield Input(self.config.resultados, id="resultados")
                    yield Button("Guardar configuración", id="guardar", variant="primary")
        yield Static("", id="mensaje", markup=False)
        with Vertical(id="progreso", classes="oculto"):
            yield Static("", id="actual", markup=False)
            yield ProgressBar(total=1, show_eta=False, id="barra")
            with Horizontal(id="controles-ejecucion"):
                yield Static("", id="avance", markup=False)
                yield Button("Pausar", id="pausar", disabled=True)
            yield Static("", id="incidencia", markup=False)
        yield Footer()

    def on_mount(self):
        self.cargar_listas()
        self.reloj_progreso = self.set_interval(0.3, self.actualizar_progreso, pause=True)
        self.comprobar_conexion()
        self.set_interval(15, self.comprobar_conexion)

    def texto(self, ident):
        return self.query_one(f"#{ident}", Input).value.strip()

    def informar(self, texto):
        self.query_one("#mensaje", Static).update(texto)

    def comprobar_conexion(self):
        self.run_worker(self.consultar_conexion(self.config), group="conexion", exclusive=True)

    async def consultar_conexion(self, config):
        try:
            async with ClienteAPI(config) as cliente:
                await cliente.estado()
        except ErrorAPI as exc:
            estado = f"Sin conexión · {exc}"
        else:
            estado = "Conectado"
        if config == self.config:
            self.query_one("#backend", Static).update(f"Backend · {estado} · {config.url_api}")

    def cargar_listas(self, ident=None):
        try:
            self.carpeta_datasets.mkdir(parents=True, exist_ok=True)
            self.carpeta_resultados.mkdir(parents=True, exist_ok=True)
            selector = self.query_one("#dataset", Select)
            archivos = sorted(self.carpeta_datasets.glob("*.jsonl"))
            previo = selector.value
            selector.set_options((ruta.name, ruta.name) for ruta in archivos)
            if previo in {ruta.name for ruta in archivos}:
                selector.value = previo
            elif archivos:
                selector.value = archivos[0].name
            self.validar_dataset()
            self.cargar_experimentos(ident)
        except (ValueError, OSError) as exc:
            self.informar(str(exc))

    def ruta_dataset(self):
        archivo = self.query_one("#dataset", Select).value
        return self.carpeta_datasets / archivo if isinstance(archivo, str) else None

    def validar_dataset(self):
        ruta = self.ruta_dataset()
        mismo_dataset = ruta == self.ruta_dataset_actual
        self.ruta_dataset_actual = ruta
        self.validando_dataset = True
        consultas = self.query_one("#consultas", Input)
        consultas.disabled = True
        if not mismo_dataset:
            consultas.value = ""
            self.query_one("#limite-consultas", Label).update("Consultas")
        self.actualizar_plan()
        self.run_worker(self.cargar_seleccion_dataset(ruta, mismo_dataset), group="dataset", exclusive=True)

    async def cargar_seleccion_dataset(self, ruta, mismo_dataset):
        solicitudes = []
        error = ""
        if ruta is not None:
            try:
                solicitudes = await asyncio.to_thread(cargar_dataset, ruta)
            except (ValueError, OSError) as exc:
                error = str(exc)
        if ruta != self.ruta_dataset():
            return
        self.validando_dataset = False
        self.solicitudes_disponibles = solicitudes
        self.error_dataset = error
        consultas = self.query_one("#consultas", Input)
        anterior = self.texto("consultas")
        maximo = len(solicitudes)
        consultas.disabled = self.ocupado or not maximo
        if not maximo:
            consultas.value = ""
        elif not mismo_dataset or not anterior:
            consultas.value = str(maximo)
        elif anterior.isdecimal() and len(anterior) <= len(str(maximo)) and 1 <= int(anterior) <= maximo:
            consultas.value = anterior
        else:
            consultas.value = str(maximo)
        self.query_one("#limite-consultas", Label).update(f"Consultas (1–{maximo})" if maximo else "Consultas")
        self.actualizar_plan()

    @on(Select.Changed, "#dataset")
    def cambiar_dataset(self, evento):
        if evento.value == evento.select.value and self.ruta_dataset() != self.ruta_dataset_actual:
            self.validar_dataset()

    @on(Input.Changed, "#computador, #consultas, #repeticiones")
    @on(SelectionList.SelectedChanged, "#condiciones")
    def actualizar_plan(self):
        equipo = self.texto("computador")
        cantidad = self.texto("consultas")
        repeticiones = self.texto("repeticiones")
        condiciones = self.query_one("#condiciones", SelectionList).selected
        ruta = self.ruta_dataset()
        total = "—"
        try:
            _, consultas, repeticiones_validas = self.seleccion_plan()
            total = str(consultas * len(condiciones) * repeticiones_validas)
            validar_computador(equipo)
            problema = ""
        except ValueError as exc:
            problema = f"\n{exc}"
        self.query_one("#iniciar", Button).disabled = self.ocupado or bool(problema)
        self.query_one("#plan", Static).update(
            f"Equipo {equipo or '—'} · Dataset {ruta.name if ruta else '—'} · Consultas {cantidad or '—'}\n"
            f"Condiciones {', '.join(sorted(condiciones)) or '—'} · Repeticiones {repeticiones or '—'} · "
            f"Total {total}{problema}"
        )

    def seleccion_plan(self):
        ruta = self.ruta_dataset()
        maximo = len(self.solicitudes_disponibles)
        cantidad = self.texto("consultas")
        repeticiones = self.texto("repeticiones")
        if ruta is None:
            raise ValueError("Selecciona un dataset.")
        if self.validando_dataset or ruta != self.ruta_dataset_actual:
            raise ValueError("Validando dataset…")
        if self.error_dataset:
            raise ValueError(self.error_dataset)
        if (not cantidad.isdecimal() or len(cantidad) > len(str(maximo))
                or not 1 <= int(cantidad) <= maximo):
            raise ValueError(f"Selecciona entre 1 y {maximo} consultas.")
        condiciones = self.query_one("#condiciones", SelectionList).selected
        if not repeticiones.isdecimal() or len(repeticiones) > 4:
            raise ValueError("Las repeticiones deben estar entre 1 y 1000.")
        validar_plan(condiciones, int(repeticiones))
        return ruta, int(cantidad), int(repeticiones)

    def cargar_experimentos(self, ident=None):
        selector = self.query_one("#experimentos", Select)
        previo = selector.value if ident is None else ident
        opciones = []
        self.rutas = {}
        for ruta in self.carpeta_resultados.iterdir():
            if ruta.name.startswith(".") or not (ruta / "manifiesto.json").is_file():
                continue
            self.rutas[ruta.name] = ruta
            try:
                exp = Experimento(ruta)
                m = exp.manifiesto
                titulo = f"{m['fecha_creacion'][:16]} · {m['computador']} · {m['dataset']} · {ruta.name[:8]}"
            except (ValueError, OSError, TypeError, KeyError):
                titulo = f"Manifiesto inválido · {ruta.name}"
            opciones.append((titulo, ruta.name))
        selector.set_options(sorted(opciones, reverse=True))
        if previo in self.rutas:
            selector.value = previo

    @on(Select.Changed, "#experimentos")
    def seleccionar_experimento(self, evento):
        if evento.value != evento.select.value:
            return
        self.experimento = None
        selector = self.query_one("#unidad", Select)
        selector.clear()
        selector.set_options([])
        self.query_one("#detalle", TextArea).load_text("")
        resumen = self.query_one("#resumen", Static)
        reanudar = self.query_one("#reanudar", Button)
        reanudar.disabled = True
        if evento.value not in self.rutas:
            resumen.update("")
            return
        try:
            experimento = Experimento(self.rutas[evento.value])
            diario = experimento.leer()
            self.experimento = experimento
            total = len(diario.plan)
            hechos = len(diario.resultados)
            reanudar.disabled = self.ocupado or hechos == total or experimento.importado
            ultimo = next((evento["motivo"] for evento in reversed(diario.eventos)
                           if evento["tipo"] in ("fin", "pausa")), "sin cierre registrado")
            origen = " · Importado" if experimento.importado else ""
            resumen.update(f"{hechos}/{total} registradas · {diario.incidencias} incidencias · {ultimo}{origen}")
            opciones = [("Manifiesto y entorno", -1)]
            for i, unidad in enumerate(diario.plan):
                resultado = diario.resultados.get(unidad.clave, {})
                estado = resultado.get("estado", "pendiente")
                if resultado.get("motivo_finalizacion") == "length":
                    estado += " · truncada"
                if diario.activa and diario.activa["unidad"] == list(unidad.clave):
                    estado = "en curso o interrumpida"
                opciones.append((f"{unidad.clave[0]} · {unidad.condicion} · R{unidad.repeticion} · {estado}", i))
            selector.set_options(opciones)
            selector.value = -1
        except (ValueError, OSError, TypeError, KeyError) as exc:
            resumen.update(f"No se pudo leer el experimento. {exc}")

    @on(Select.Changed, "#unidad")
    def seleccionar_unidad(self, evento):
        if evento.value != evento.select.value or self.experimento is None or not isinstance(evento.value, int):
            return
        detalle = self.query_one("#detalle", TextArea)
        try:
            if evento.value == -1:
                detalle.load_text(json.dumps(self.experimento.manifiesto, indent=2, ensure_ascii=False))
                return
            unidad = self.experimento.plan[evento.value]
            diario = self.experimento.leer()
            resultado = diario.resultados.get(unidad.clave)
            texto = "Sin resultado registrado."
            if resultado is not None:
                respuesta = resultado.get("respuesta_api") or {}
                metadatos = {**resultado, "respuesta_api": {k: v for k, v in respuesta.items() if k != "texto"}}
                texto = (respuesta.get("texto") or "Sin texto de respuesta.") + "\n\n"
                texto += json.dumps(metadatos, indent=2, ensure_ascii=False)
            detalle.load_text(unidad.solicitud["mensaje"] + "\n\n" + texto)
        except (ValueError, OSError, IndexError) as exc:
            detalle.load_text(str(exc))

    def controles(self, ocupado):
        self.ocupado = ocupado
        for ident in ("reanudar", "guardar", "importar", "actualizar"):
            self.query_one(f"#{ident}", Button).disabled = ocupado
        for ident in ("computador", "dataset", "repeticiones", "condiciones"):
            self.query_one(f"#{ident}").disabled = ocupado
        self.query_one("#consultas", Input).disabled = (
            ocupado or self.validando_dataset or not self.solicitudes_disponibles
        )
        self.actualizar_plan()
        if not ocupado:
            reanudar = self.query_one("#reanudar", Button)
            exp = self.experimento
            try:
                reanudar.disabled = exp is None or exp.importado or len(exp.leer().resultados) >= len(exp.plan)
            except (OSError, ValueError):
                reanudar.disabled = True

    def actualizar_progreso(self):
        if self.ejecutor is None:
            return
        hechos, total, transcurrido, eta, incidencias = self.ejecutor.progreso()
        if total:
            self.query_one("#barra", ProgressBar).update(total=total, progress=hechos)
            texto = f"{hechos}/{total} · Transcurrido {reloj(transcurrido)} · Restante {reloj(eta)} · Incidencias {incidencias}"
            self.query_one("#avance", Static).update(texto)
        unidad = self.ejecutor.en_curso
        self.query_one("#actual", Static).update(
            f"En curso: {unidad.clave[0]} · {unidad.condicion} · repetición {unidad.repeticion}" if unidad else ""
        )
        self.query_one("#incidencia", Static).update(self.ejecutor.ultima_incidencia)

    @on(Collapsible.Expanded, "#diagnostico")
    def abrir_diagnostico(self):
        if self.ocupado:
            return
        self.query_one("#entorno", Static).update("Comprobando hardware y recursos…")
        condiciones = self.query_one("#condiciones", SelectionList).selected
        self.diagnostico_manual = self.run_worker(
            self.consultar_diagnostico(self.config, condiciones), group="diagnostico", exclusive=True,
        )

    async def consultar_diagnostico(self, config, condiciones):
        try:
            async with ClienteAPI(config) as cliente:
                diagnostico = await verificar(cliente, self.carpeta_resultados, condiciones)
        except OSError as exc:
            self.query_one("#entorno", Static).update(f"No se pudo comprobar el entorno. {exc}")
            return
        self.mostrar_diagnostico(diagnostico, config, condiciones)

    def mostrar_diagnostico(self, diagnostico, config, condiciones):
        hw = diagnostico["hardware"]
        gpu = ", ".join(hw["gpu"]) if hw["gpu"] else "sin identificación"
        estado = diagnostico["estado_api"] or {}
        ollama = estado.get("ollama", {})
        rag = estado.get("rag", {})

        def respuesta(valor):
            if valor is None:
                return "sin confirmar"
            return "sí" if valor else "no"

        memoria = f"{hw['ram_total_bytes'] / 2**30:.1f} GiB"
        disco = hw.get("disco_libre_bytes")
        espacio = f" · {disco / 2**30:.1f} GiB libres en disco" if disco is not None else ""
        lineas = [
            f"{config.url_api} · Condiciones {', '.join(sorted(condiciones)) or 'sin selección'}",
            f"{hw['sistema']} · {hw['cpu']} · {hw['nucleos_logicos']} hilos · {memoria} RAM{espacio}",
            f"GPU: {gpu}",
            f"Ollama disponible: {respuesta(ollama.get('disponible'))} · "
            f"Modelo base: {respuesta(ollama.get('base_instalado'))} · "
            f"Modelo adaptado: {respuesta(ollama.get('adaptado_instalado'))}",
            f"RAG habilitado: {respuesta(rag.get('habilitado'))} · "
            f"E5 preparado: {respuesta(rag.get('embeddings_preparados'))} · "
            f"FAISS: {respuesta(rag.get('faiss_instalado'))} · "
            f"Índice: {respuesta(rag.get('indice_en_memoria'))} · Documentos: {rag.get('disponibles', '—')}",
            f"Experimentos habilitados: {respuesta(experimentos_habilitados(estado))}",
        ]
        lineas.extend(diagnostico["problemas"] or ["Requisitos verificados para la selección."])
        self.query_one("#entorno", Static).update("\n".join(lineas))

    async def trabajo(self, accion, experimento=None):
        try:
            if experimento is not None:
                condiciones = experimento.manifiesto["condiciones"]
                config = Configuracion(**experimento.manifiesto["configuracion_cliente"])
            else:
                condiciones = self.query_one("#condiciones", SelectionList).selected
                config = self.config
                computador = validar_computador(self.texto("computador"))
                ruta, cantidad, repeticiones = self.seleccion_plan()
                solicitudes = await asyncio.to_thread(cargar_dataset, ruta)
                if solicitudes != self.solicitudes_disponibles:
                    raise ValueError("El dataset cambió. Revisa el plan actualizado antes de iniciar.")
                solicitudes = solicitudes[:cantidad]
            self.informar("Verificando entorno y recursos del backend…")
            async with ClienteAPI(config) as cliente:
                diagnostico = await verificar(cliente, self.carpeta_resultados, condiciones)
                self.mostrar_diagnostico(diagnostico, config, condiciones)
                if diagnostico["problemas"]:
                    self.informar("\n".join(diagnostico["problemas"]))
                    return
                if self.salir_al_pausar:
                    return
                if accion == "iniciar":
                    experimento = nuevo(self.carpeta_resultados, computador=computador, dataset=ruta.name,
                                        solicitudes=solicitudes, condiciones=condiciones, repeticiones=repeticiones,
                                        configuracion=asdict(config), entorno=diagnostico)
                self.ejecutor = Ejecutor()
                self.query_one("#barra", ProgressBar).update(total=len(experimento.plan), progress=0)
                self.query_one("#actual", Static).update("")
                self.query_one("#avance", Static).update("Preparando ejecución…")
                self.query_one("#incidencia", Static).update("")
                self.query_one("#progreso", Vertical).remove_class("oculto")
                self.reloj_progreso.resume()
                self.query_one("#pausar", Button).disabled = False
                self.informar("Experimento en ejecución.")
                self.informar(await self.ejecutor.ejecutar(experimento, cliente, diagnostico))
        except (ValueError, OSError) as exc:
            self.informar(str(exc))
        finally:
            self.reloj_progreso.pause()
            self.query_one("#pausar", Button).disabled = True
            self.query_one("#progreso", Vertical).add_class("oculto")
            self.ejecutor = None
            self.controles(False)
            self.cargar_listas(experimento.carpeta.name if experimento else None)
            if self.salir_al_pausar:
                self.exit()

    @on(Button.Pressed)
    def operar(self, evento):
        accion = evento.button.id
        try:
            if accion in ("iniciar", "reanudar"):
                if not self.ocupado:
                    if self.diagnostico_manual:
                        self.diagnostico_manual.cancel()
                    self.controles(True)
                    self.run_worker(self.trabajo(accion, self.experimento if accion == "reanudar" else None))
            elif accion == "pausar":
                self.solicitar_pausa()
            elif accion == "actualizar":
                self.cargar_listas()
            elif accion == "guardar":
                config = Configuracion(self.texto("url_api"), int(self.texto("timeout") or 0),
                                       self.texto("computador_defecto"), self.texto("datasets"), self.texto("resultados"))
                guardar(self.ruta_config, config)
                self.config = config
                self.query_one("#backend", Static).update(f"Backend · Comprobando… · {config.url_api}")
                self.comprobar_conexion()
                if not self.query_one("#diagnostico", Collapsible).collapsed:
                    self.abrir_diagnostico()
                self.query_one("#computador", Input).value = config.computador
                self.cargar_listas()
                self.informar("Configuración guardada.")
            elif accion == "importar":
                entrada = self.texto("ruta_importar")
                if not entrada:
                    raise ValueError("Indica la ruta del archivo de intercambio.")
                ruta = self.ruta_config.parent / Path(entrada).expanduser()
                exp = importar(self.carpeta_resultados, ruta)
                self.cargar_listas(exp.carpeta.name)
                self.informar("Experimento importado.")
            elif accion in ("exportar_json", "exportar_csv", "evaluacion"):
                self.exportar(accion)
        except (ValueError, OSError) as exc:
            self.informar(str(exc))

    def exportar(self, accion):
        exp = self.experimento
        if exp is None:
            raise ValueError("Selecciona un experimento.")
        sello = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        base = f"{exp.carpeta.name[:8]}_{sello}"
        destino = exp.carpeta / "exportaciones"
        destino.mkdir(exist_ok=True)
        if accion == "exportar_json":
            ruta = destino / f"{base}.json"
            exp.exportar(ruta)
        elif accion == "exportar_csv":
            ruta = destino / f"{base}.csv"
            exp.exportar_csv(ruta)
        else:
            ruta = destino / f"evaluacion_{base}"
            preparar_evaluacion(exp, ruta)
        self.informar(f"Guardado en {ruta}")

    def solicitar_pausa(self):
        if self.ejecutor:
            self.ejecutor.pausar.set()
            self.query_one("#pausar", Button).disabled = True
            self.informar("Pausa solicitada. Se guardará la ejecución en curso antes de pausar.")

    def action_quit(self):
        if self.ocupado:
            self.salir_al_pausar = True
            self.solicitar_pausa()
        else:
            self.exit()
