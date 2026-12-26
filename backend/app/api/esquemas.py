from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Contexto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Solicitud = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32768)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContextoOpcional(Entrada):
    curso: Contexto | None = None
    asignatura: Contexto | None = None


class NuevaConversacion(ContextoOpcional):
    titulo: Titulo


class EditarConversacion(ContextoOpcional):
    titulo: Titulo | None = None

    @model_validator(mode="after")
    def validar_cambios(self):
        if not self.model_fields_set or ("titulo" in self.model_fields_set and self.titulo is None):
            raise ValueError("Indica cambios válidos. El título no admite null.")
        return self


class Mensaje(ContextoOpcional):
    id_conversacion: UUID
    mensaje: Solicitud


class Reintento(ContextoOpcional):
    id_conversacion: UUID


class Renombrar(Entrada):
    titulo: Titulo


class NuevoRecurso(Renombrar):
    id_mensaje: UUID


class Preferencias(Entrada):
    tema: Literal["claro", "oscuro"]


class Experimento(ContextoOpcional):
    id_solicitud: Contexto
    condicion: Literal["E01", "E02", "E03", "E04"]
    mensaje: Solicitud


class Fuente(BaseModel):
    id_documento: UUID
    nombre_archivo: str
    pagina: int
    fragmento: int
    id_fragmento: int
    texto: str
    similitud: float


class Conversacion(NuevaConversacion):
    id_conversacion: UUID
    fecha_creacion: str
    fecha_actualizacion: str


class MensajePersistido(BaseModel):
    id_mensaje: UUID
    id_conversacion: UUID
    id_mensaje_origen: UUID | None
    origen: Literal["docente", "llm"]
    estado: Literal["completado", "detenido", "error"]
    contenido: str
    fecha_creacion: str
    fuentes: list[Fuente]
    es_intento_actual: bool | None = None


class Recurso(BaseModel):
    id_recurso: UUID
    id_mensaje: UUID | None
    titulo: str
    contenido: str
    fecha_creacion: str
    fecha_actualizacion: str
    fuentes: list[Fuente]


class Documento(BaseModel):
    id_documento: UUID
    nombre_archivo: str
    tamano_archivo: int
    sha256: str
    estado: Literal["pendiente", "procesando", "disponible", "error"]
    mensaje_error: str | None
    fecha_carga: str
    fecha_indexacion: str | None
    tiempo_indexacion_s: float | None = None


class ErrorCarga(BaseModel):
    archivo: str | None
    estado_http: int
    codigo: str
    mensaje: str


class ResultadoCarga(BaseModel):
    documentos: list[Documento]
    errores: list[ErrorCarga]
