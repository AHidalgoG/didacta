from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

import yaml


@dataclass(frozen=True)
class Configuracion:
    url_api: str
    timeout_s: int
    computador: str
    datasets: str
    resultados: str

    def __post_init__(self):
        if not isinstance(self.url_api, str):
            raise ValueError("Indica una URL HTTP local de Didacta.")
        url = urlsplit(self.url_api)
        if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1", "localhost"}
                or url.username is not None or url.password is not None or url.query or url.fragment
                or url.path.rstrip("/") != "/api" or url.port == 0):
            raise ValueError("Indica una URL HTTP de loopback que termine en /api.")
        if type(self.timeout_s) is not int or not 1 <= self.timeout_s <= 86400:
            raise ValueError("La espera HTTP debe estar entre 1 y 86400 segundos.")
        if not isinstance(self.computador, str):
            raise ValueError("El identificador del computador debe ser texto.")
        if self.computador:
            validar_computador(self.computador)
        for carpeta in (self.datasets, self.resultados):
            if not isinstance(carpeta, str) or not carpeta.strip():
                raise ValueError("Indica directorios válidos para datasets y resultados.")


def validar_computador(valor):
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 120 or not valor.isprintable():
        raise ValueError("Indica un identificador de computador de hasta 120 caracteres.")
    return valor.strip()


def cargar(ruta: Path):
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
        return Configuracion(**datos)
    except (TypeError, yaml.YAMLError) as exc:
        raise ValueError("Revisa los campos de config.yaml.") from exc


def guardar(ruta: Path, config: Configuracion):
    temporal = ruta.with_suffix(".yaml.tmp")
    temporal.write_text(yaml.safe_dump(asdict(config), sort_keys=False, allow_unicode=True), encoding="utf-8")
    temporal.replace(ruta)
