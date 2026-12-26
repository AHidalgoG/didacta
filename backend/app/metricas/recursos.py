from threading import Event, Thread
from time import monotonic

import psutil


class Muestreo:
    def __init__(self, intervalo, puerto):
        self.intervalo = intervalo
        self.puerto = puerto
        self.detener = Event()
        self.pico = None
        self.pico_cpu = None
        self.pids = {}
        self.muestras = 0
        self.muestras_con_runner = 0
        self.pico_con_runner = None
        self.incidencias = set()
        self.hilo = Thread(target=self._muestrear, daemon=True)

    def iniciar(self):
        self.hilo.start()

    def cerrar(self):
        self.detener.set()
        self.hilo.join()
        return {"pico_rss_bytes": self.pico_con_runner,
                "pico_rss_observado_bytes": self.pico, "pico_cpu_pct": self.pico_cpu,
                "procesos": [{"pid": pid, "rol": rol} for pid, rol in sorted(self.pids.items())],
                "intervalo_muestreo_s": self.intervalo, "muestras": self.muestras,
                "muestras_con_runner": self.muestras_con_runner,
                "incidencias": sorted(self.incidencias)}

    def _procesos(self):
        backend = psutil.Process()
        procesos = {backend.pid: (backend, "backend")}
        try:
            conexion = next((c for c in psutil.net_connections(kind="tcp")
                             if c.pid and c.status == psutil.CONN_LISTEN
                             and c.laddr.port == self.puerto and c.laddr.ip in ("127.0.0.1", "0.0.0.0")), None)
            if conexion is None:
                self.incidencias.add("daemon_ollama_no_identificado")
                return procesos
            daemon = psutil.Process(conexion.pid)
            if daemon.name().lower().removesuffix(".exe") != "ollama":
                self.incidencias.add("daemon_ollama_no_identificado")
                return procesos
            procesos[daemon.pid] = (daemon, "ollama")
            for hijo in daemon.children(recursive=True):
                try:
                    nombre = hijo.name().lower().replace("-", "_")
                    if "runner" in hijo.cmdline()[1:] or "runner" in nombre or "llama_server" in nombre:
                        procesos[hijo.pid] = (hijo, "runner")
                except (psutil.Error, OSError):
                    continue
        except (psutil.Error, OSError):
            self.incidencias.add("daemon_ollama_no_identificado")
        return procesos

    def _muestrear(self):
        procesos = {}
        siguiente = 0.0
        cpu_anterior = None
        while not self.detener.is_set():
            try:
                instante = monotonic()
                if instante >= siguiente:
                    procesos = self._procesos()
                    siguiente = instante + 0.2
                rss, segundos_cpu = 0, 0.0
                activos = {}
                for pid, (proceso, rol) in procesos.items():
                    try:
                        with proceso.oneshot():
                            rss += proceso.memory_info().rss
                            tiempos = proceso.cpu_times()
                            segundos_cpu += tiempos.user + tiempos.system
                        activos[pid] = rol
                    except (psutil.Error, OSError):
                        self.incidencias.add("proceso_no_medible")
                if "backend" in activos.values():
                    self.muestras += 1
                    self.pids.update(activos)
                    self.pico = max(self.pico or 0, rss)
                    if "runner" in activos.values() and "ollama" in activos.values():
                        self.muestras_con_runner += 1
                        self.pico_con_runner = max(self.pico_con_runner or 0, rss)
                    if cpu_anterior and cpu_anterior[0] == activos and instante > cpu_anterior[1]:
                        diferencia = segundos_cpu - cpu_anterior[2]
                        if diferencia >= 0:
                            pct = 100 * diferencia / (instante - cpu_anterior[1])
                            self.pico_cpu = max(self.pico_cpu or 0, pct)
                    cpu_anterior = activos, instante, segundos_cpu
            except (psutil.Error, OSError):
                self.incidencias.add("error_de_muestreo")
            self.detener.wait(self.intervalo)
        if not self.muestras_con_runner:
            self.incidencias.add("conjunto_ollama_runner_no_observado")
