import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RAIZ = Path(__file__).resolve().parents[2]


class Seccion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def url_local(valor):
    url = urlsplit(valor)
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or url.netloc != f"127.0.0.1:{url.port}" or url.path or url.query or url.fragment):
        raise ValueError("Se requiere HTTP en 127.0.0.1 con puerto explícito.")
    return valor


class Servidor(Seccion):
    host: Literal["127.0.0.1"] = "127.0.0.1"
    puerto: int = Field(8000, ge=1, le=65535)
    generaciones_simultaneas: Literal[1] = 1
    origenes: tuple[str, ...] = ()

    @field_validator("origenes")
    @classmethod
    def validar_origenes(cls, valores):
        return tuple(map(url_local, valores))


class LLM(Seccion):
    url: str
    modelo_base: str = Field(min_length=1)
    modelo_adaptado: str | None = Field(None, min_length=1)
    ruta_tokenizador_base: Path | None = None
    ruta_tokenizador_adaptado: Path | None = None
    version_activa: Literal["base", "adaptada"] = "base"
    cuantizacion_base: str = Field(min_length=1)
    cuantizacion_adaptada: str | None = Field(None, min_length=1)
    temperatura: float = Field(0, ge=0, le=2)
    semilla: int = Field(42, ge=0, le=2**31-1)
    ventana_contexto: int = Field(4096, ge=512)
    max_tokens: int = Field(768, ge=1)
    hilos: int = Field(6, ge=1)
    mapear_pesos: bool | None = None
    razonamiento: bool = False
    residencia: str = Field("5m", pattern=r"^(0|-1|[0-9]+(ms|s|m|h))$")
    timeout_s: float = Field(300, gt=0)
    margen_plantilla_tokens: int = Field(256, ge=64)

    @field_validator("url")
    @classmethod
    def validar_url(cls, valor):
        return url_local(valor)

    @model_validator(mode="after")
    def validar_modelos(self):
        if self.max_tokens + self.margen_plantilla_tokens >= self.ventana_contexto:
            raise ValueError("La ventana debe dejar espacio para el prompt.")
        if self.modelo_adaptado and (
            self.modelo_adaptado == self.modelo_base or not self.cuantizacion_adaptada
        ):
            raise ValueError("El modelo adaptado requiere etiqueta propia y cuantización declarada.")
        return self

    def opciones(self):
        opciones = dict(num_ctx=self.ventana_contexto, num_predict=self.max_tokens,
                        temperature=self.temperatura, seed=self.semilla, num_thread=self.hilos, num_gpu=0)
        if self.mapear_pesos is not None:
            opciones["use_mmap"] = self.mapear_pesos
        return opciones


class RAG(Seccion):
    habilitado: bool = True
    configuracion: str = Field(min_length=1)
    modelo_embeddings: str = Field(min_length=1)
    ruta_modelo_embeddings: Path
    tamano_fragmento: int = Field(ge=1, le=512)
    solapamiento: int = Field(ge=0)
    dimension: int = Field(ge=1)
    top_k: int = Field(ge=1)
    batch_size: int = Field(ge=1)
    hilos_embeddings: int = Field(ge=1)
    hilos_faiss: int = Field(ge=1)
    ruta_base_fragmentos: Path
    ruta_indice: Path

    @model_validator(mode="after")
    def validar_fragmentacion(self):
        if self.solapamiento >= self.tamano_fragmento:
            raise ValueError("El solapamiento debe ser menor que el fragmento.")
        if self.configuracion == "R01" and (
            self.modelo_embeddings, self.tamano_fragmento, self.solapamiento,
            self.dimension, self.top_k, self.batch_size
        ) != ("intfloat/multilingual-e5-small", 192, 32, 384, 5, 8):
            raise ValueError("Cambiar los parámetros de R01 requiere otro identificador.")
        return self


class Datos(Seccion):
    ruta: Path
    carpeta_documentos: Path
    max_pdf_bytes: int = Field(ge=1)
    max_pdf_por_carga: int = Field(ge=1, le=100)


class Metricas(Seccion):
    habilitadas: bool = False
    intervalo_muestreo_s: float = Field(0.02, ge=0.01)


class Experimentos(Seccion):
    habilitados: bool = False


class Configuracion(Seccion):
    servidor: Servidor
    llm: LLM
    rag: RAG
    base_datos: Datos
    metricas: Metricas = Metricas()
    experimentos: Experimentos = Experimentos()

    @model_validator(mode="after")
    def validar_rutas(self):
        archivos = (self.base_datos.ruta, self.rag.ruta_base_fragmentos, self.rag.ruta_indice)
        documentos, modelos = self.base_datos.carpeta_documentos, self.rag.ruta_modelo_embeddings
        if len(set(archivos)) != len(archivos) or any(p.is_dir() for p in archivos):
            raise ValueError("Bases e índice deben ser archivos distintos.")
        if documentos.is_relative_to(modelos) or modelos.is_relative_to(documentos):
            raise ValueError("Documentos y modelos deben estar separados.")
        if any(p.is_file() for p in (documentos, modelos)):
            raise ValueError("Documentos y modelos requieren directorios.")
        if any(p.is_relative_to(d) for p in archivos for d in (documentos, modelos)):
            raise ValueError("Bases e índice deben estar fuera de documentos y modelos.")
        return self


def cargar(ruta=None):
    ruta = Path(ruta or os.environ.get("DIDACTA_CONFIG", "config.yaml"))
    with (RAIZ / ruta).open(encoding="utf-8") as archivo:
        datos = yaml.safe_load(archivo)
    if isinstance(datos, dict):
        for nombre, claves in (("llm", ("ruta_tokenizador_base", "ruta_tokenizador_adaptado")),
                              ("base_datos", ("ruta", "carpeta_documentos")),
                              ("rag", ("ruta_modelo_embeddings", "ruta_base_fragmentos", "ruta_indice"))):
            seccion = datos.get(nombre)
            if isinstance(seccion, dict):
                for clave in claves:
                    if isinstance(seccion.get(clave), str):
                        seccion[clave] = (RAIZ / seccion[clave]).resolve()
    return Configuracion.model_validate(datos)
