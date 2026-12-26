import hashlib
from importlib.util import find_spec

from app.errores import ErrorAplicacion


def recurso_faltante():
    return ErrorAplicacion(503, "embeddings_no_disponibles",
                           "Prepara el modelo local de embeddings y reinicia Didacta.")


def normalizar(vectores, dimension):
    import numpy as np

    matriz = np.asarray(vectores, dtype=np.float32, order="C")
    if matriz.ndim != 2 or matriz.shape[1] != dimension:
        raise ValueError("Dimensión de embeddings incompatible.")
    normas = np.linalg.norm(matriz, axis=1, keepdims=True)
    if not np.isfinite(normas).all() or (normas <= 0).any():
        raise ValueError("Se generaron vectores inválidos.")
    return np.ascontiguousarray(matriz / normas, dtype=np.float32)


class Embeddings:
    def __init__(self, config):
        self.config = config
        self.modelo = None

    def disponible(self):
        ruta = self.config.ruta_modelo_embeddings
        return ((ruta / "modules.json").is_file()
                and any(ruta.glob("*.safetensors"))
                and all(find_spec(lib) is not None for lib in ("sentence_transformers", "torch")))

    def huella(self):
        if not self.disponible():
            return None
        ruta = self.config.ruta_modelo_embeddings
        huella = hashlib.sha256()
        for archivo in sorted(ruta.rglob("*")):
            relativo = archivo.relative_to(ruta)
            if not archivo.is_file() or any(p.startswith(".") for p in relativo.parts):
                continue
            if archivo.suffix not in {".json", ".txt", ".model", ".safetensors", ".bin"}:
                continue
            with archivo.open("rb") as entrada:
                huella.update(relativo.as_posix().encode() + b"\0")
                huella.update(hashlib.file_digest(entrada, "sha256").digest())
        return huella.hexdigest()

    def cargar(self):
        if self.modelo is None:
            if not self.disponible():
                raise recurso_faltante()
            import os

            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
            import torch
            from sentence_transformers import SentenceTransformer

            torch.set_num_threads(self.config.hilos_embeddings)
            self.modelo = SentenceTransformer(str(self.config.ruta_modelo_embeddings),
                                              device="cpu", local_files_only=True, trust_remote_code=False)
            self.modelo.float()
        return self.modelo

    @property
    def tokenizador(self):
        return self.cargar().tokenizer

    def codificar(self, textos, prefijo):
        if prefijo == "query: ":
            tokenizer = self.tokenizador
            limite = self.cargar().max_seq_length
            cantidad = len(tokenizer.encode(prefijo + textos[0], truncation=False))
            if cantidad > limite:
                raise ErrorAplicacion(422, "consulta_rag_extensa",
                                       "La solicitud supera el límite del recuperador. Acorta la consulta.")
        try:
            matriz = self.cargar().encode(
                [prefijo + texto for texto in textos], batch_size=self.config.batch_size,
                show_progress_bar=False, convert_to_numpy=True, precision="float32", prompt=""
            )
        except (MemoryError, RuntimeError) as exc:
            detalle = str(exc).lower()
            if not isinstance(exc, MemoryError) and "not enough memory" not in detalle and "out of memory" not in detalle:
                raise
            self.modelo = None
            raise ErrorAplicacion(503, "memoria_embeddings_insuficiente",
                                   "No hay memoria suficiente para calcular los fragmentos. Libera memoria e inténtalo nuevamente.") from exc
        return normalizar(matriz, self.config.dimension)
