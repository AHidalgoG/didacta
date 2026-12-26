import csv
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from .configuracion import Configuracion, validar_computador
from .dataset import huella, planificar, validar_solicitudes


def ahora():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def json_texto(datos):
    return json.dumps(datos, ensure_ascii=False, allow_nan=False)


def escribir_json(ruta, datos):
    with ruta.open("x", encoding="utf-8") as archivo:
        archivo.write(json_texto(datos) + "\n")
        archivo.flush()
        os.fsync(archivo.fileno())


class Diario:
    def __init__(self, plan, eventos):
        self.plan = plan
        self.eventos = []
        self.resultados = {}
        self.activa = None
        self.segundos = 0
        self.medidas = 0
        self.incidencias = 0
        for evento in eventos:
            self.aplicar(evento)

    def aplicar(self, evento):
        if not isinstance(evento, dict) or not isinstance(evento.get("fecha"), str):
            raise ValueError("El diario contiene un evento inválido.")
        tipo = evento.get("tipo")
        siguiente = len(self.resultados)
        if tipo in ("inicio", "resultado"):
            if siguiente >= len(self.plan) or evento.get("unidad") != list(self.plan[siguiente].clave):
                raise ValueError("El diario contiene una unidad fuera de orden o duplicada.")
            if tipo == "inicio":
                if self.activa:
                    raise ValueError("El diario contiene un inicio duplicado.")
                self.activa = evento
            else:
                if not self.activa or evento.get("estado") not in ("completado", "error", "detenido", "indeterminado"):
                    raise ValueError("El diario contiene un resultado sin inicio o con estado inválido.")
                segundos = evento.get("duracion_cliente_s")
                if segundos is None and evento.get("estado") == "indeterminado":
                    pass
                elif type(segundos) in (int, float) and 0 <= segundos < float("inf"):
                    self.medidas += 1
                    self.segundos += segundos
                else:
                    raise ValueError("El diario contiene una duración inválida.")
                api = evento.get("respuesta_api")
                if api is not None and (
                    not isinstance(api, dict) or not isinstance(api.get("texto"), str)
                    or api.get("id_solicitud") != self.plan[siguiente].clave[0]
                    or api.get("condicion") != self.plan[siguiente].condicion
                    or api.get("estado") != evento["estado"]
                ):
                    raise ValueError("El resultado de la API no coincide con su unidad.")
                if api is None and evento["estado"] == "completado":
                    raise ValueError("Falta la respuesta de la ejecución completada.")
                self.resultados[self.plan[siguiente].clave] = evento
                self.activa = None
                self.incidencias += bool(es_incidencia(evento))
        elif tipo in ("pausa", "fin"):
            if self.activa or not isinstance(evento.get("motivo"), str):
                raise ValueError("El diario contiene un cierre inválido.")
            if tipo == "fin" and siguiente != len(self.plan):
                raise ValueError("El diario registra un cierre con unidades pendientes.")
        elif tipo != "sesion":
            raise ValueError("El diario contiene un tipo de evento desconocido.")
        self.eventos.append(evento)


def es_incidencia(evento):
    api = evento.get("respuesta_api") or {}
    return (evento.get("estado") != "completado" or evento.get("motivo_finalizacion") == "length"
            or evento.get("advertencias_cliente") or api.get("advertencias") or not api.get("texto"))


class Experimento:
    def __init__(self, carpeta):
        self.carpeta = carpeta
        self.manifiesto = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))
        self.plan = validar_manifiesto(self.manifiesto)
        self.ruta_diario = carpeta / "ejecuciones.jsonl"
        self.importado = (carpeta / ".importado").exists()

    @contextmanager
    def bloqueo(self):
        with (self.carpeta / ".bloqueo").open("a+b") as archivo:
            archivo.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(archivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise ValueError("Este experimento tiene otra operación activa.") from exc
            try:
                yield
            finally:
                if os.name == "nt":
                    archivo.seek(0)
                    msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)

    def leer(self, reparar=False):
        modo = "r+b" if reparar else "rb"
        with self.ruta_diario.open(modo) as archivo:
            eventos = []
            while linea := archivo.readline():
                if not linea.endswith(b"\n"):
                    if reparar:
                        archivo.truncate(archivo.tell() - len(linea))
                        archivo.flush()
                        os.fsync(archivo.fileno())
                    break
                eventos.append(json.loads(linea.decode("utf-8")))
        return Diario(self.plan, eventos)

    def registrar(self, diario, tipo, **datos):
        evento = {"tipo": tipo, "fecha": ahora(), **datos}
        linea = (json_texto(evento) + "\n").encode("utf-8")
        with self.ruta_diario.open("ab") as archivo:
            archivo.write(linea)
            archivo.flush()
            os.fsync(archivo.fileno())
        diario.aplicar(evento)
        return evento

    def exportar(self, ruta):
        escribir_json(ruta, {"version": 1, "manifiesto": self.manifiesto, "eventos": self.leer().eventos})

    def exportar_csv(self, ruta):
        campos = ("id_experimento", "computador", "id_solicitud", "condicion", "repeticion", "mensaje",
                  "curso", "asignatura", "estado", "motivo_finalizacion", "fecha_inicio", "fecha_resultado",
                  "duracion_cliente_s", "texto", "modelo", "parametros_inferencia", "rag", "metricas", "fuentes",
                  "fragmentos_recuperados", "fragmentos_incluidos", "advertencias", "error", "advertencias_cliente")
        diario = self.leer()
        with ruta.open("x", encoding="utf-8-sig", newline="") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=campos)
            escritor.writeheader()
            for unidad in self.plan:
                resultado = diario.resultados.get(unidad.clave, {})
                api = resultado.get("respuesta_api") or {}
                fila = {campo: api.get(campo) for campo in campos}
                fila.update(unidad.peticion, id_experimento=self.manifiesto["id_experimento"],
                            computador=self.manifiesto["computador"], repeticion=unidad.repeticion,
                            estado=resultado.get("estado") or (
                                "en_curso_o_interrumpida" if diario.activa and
                                diario.activa["unidad"] == list(unidad.clave) else "pendiente"),
                            motivo_finalizacion=resultado.get("motivo_finalizacion"),
                            fecha_inicio=resultado.get("fecha_inicio"), fecha_resultado=resultado.get("fecha"),
                            duracion_cliente_s=resultado.get("duracion_cliente_s"),
                            advertencias_cliente=resultado.get("advertencias_cliente"),
                            error=resultado.get("error_cliente") or api.get("error"))
                escritor.writerow({clave: celda(valor) for clave, valor in fila.items()})


def celda(valor):
    if isinstance(valor, (list, dict)):
        return json_texto(valor)
    if isinstance(valor, str) and valor.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + valor
    return valor


def validar_manifiesto(datos):
    try:
        ident = datos["id_experimento"]
        if datos["version"] != 1 or str(UUID(ident)) != ident or type(datos["entorno"]) is not dict:
            raise ValueError("Versión, identificador o entorno inválido.")
        if not all(isinstance(datos[campo], str) for campo in ("fecha_creacion", "dataset")):
            raise ValueError("Fecha de creación o dataset inválido.")
        if not isinstance(datos["entorno"]["hardware"], dict) or not isinstance(datos["entorno"]["corpus"], list):
            raise ValueError("El entorno del manifiesto es inválido.")
        validar_computador(datos["computador"])
        Configuracion(**datos["configuracion_cliente"])
        solicitudes = validar_solicitudes(datos["solicitudes"])
        if datos["dataset_sha256"] != huella(solicitudes):
            raise ValueError("La huella del dataset no coincide.")
        return planificar(solicitudes, datos["condiciones"], datos["repeticiones"])
    except (TypeError, KeyError, AttributeError) as exc:
        raise ValueError("El manifiesto está incompleto o es inválido.") from exc


def nuevo(directorio, *, computador, dataset, solicitudes, condiciones, repeticiones, configuracion, entorno):
    manifiesto = {"version": 1, "id_experimento": str(uuid4()), "fecha_creacion": ahora(),
                  "computador": validar_computador(computador), "dataset": dataset,
                  "dataset_sha256": huella(solicitudes), "solicitudes": solicitudes,
                  "condiciones": condiciones, "repeticiones": repeticiones,
                  "configuracion_cliente": configuracion, "entorno": entorno,
                  "protocolo": {"llm": "frio_segun_backend", "calentamiento": "sin_solicitudes_de_calentamiento",
                                "embeddings": "residencia_segun_backend", "continuaciones": False}}
    validar_manifiesto(manifiesto)
    return _crear(directorio, manifiesto, [])


def _crear(directorio, manifiesto, eventos, *, importado=False):
    directorio.mkdir(parents=True, exist_ok=True)
    carpeta = directorio / manifiesto["id_experimento"]
    temporal = directorio / f".{uuid4()}.tmp"
    temporal.mkdir()
    try:
        escribir_json(temporal / "manifiesto.json", manifiesto)
        with (temporal / "ejecuciones.jsonl").open("xb") as archivo:
            for evento in eventos:
                archivo.write((json_texto(evento) + "\n").encode("utf-8"))
            archivo.flush()
            os.fsync(archivo.fileno())
        if importado:
            (temporal / ".importado").touch()
        temporal.rename(carpeta)
    finally:
        if temporal.exists():
            for archivo in temporal.iterdir():
                archivo.unlink()
            temporal.rmdir()
    return Experimento(carpeta)


def importar(directorio: Path, ruta: Path):
    paquete = json.loads(ruta.read_text(encoding="utf-8-sig"))
    if not isinstance(paquete, dict) or paquete.get("version") != 1 or not isinstance(paquete.get("eventos"), list):
        raise ValueError("El archivo no es un intercambio de experimentos versión 1.")
    manifiesto = paquete.get("manifiesto")
    plan = validar_manifiesto(manifiesto)
    Diario(plan, paquete["eventos"])
    if (directorio / manifiesto["id_experimento"]).exists():
        raise ValueError("Ya existe un experimento con ese identificador.")
    return _crear(directorio, manifiesto, paquete["eventos"], importado=True)
