import re
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

from app.configuracion.cargador import Configuracion, cargar


@contextmanager
def directorio_temporal():
    # Hereda la ACL del directorio temporal. Python 3.13+ aplica una ACL
    # distinta al modo 0o700 de tempfile en Windows.
    ruta = Path(gettempdir()) / f"didacta-pruebas-{uuid4()}"
    ruta.mkdir()
    try:
        yield ruta
    finally:
        def quitar_solo_lectura(operacion, archivo, error):
            if not isinstance(error, PermissionError):
                raise error
            Path(archivo).chmod(stat.S_IWRITE)
            operacion(archivo)

        shutil.rmtree(ruta, onexc=quitar_solo_lectura)


class Tokenizador:
    def __call__(self, texto, **opciones):
        return {"offset_mapping": [m.span() for m in re.finditer(r"\S+", texto)]}

    def encode(self, texto, **opciones):
        return texto.split()


def configuracion_temporal(directorio, *, embeddings=None, experimentos=False):
    directorio = Path(directorio)
    config = cargar().model_dump()
    config["base_datos"].update(ruta=directorio / "didacta.db", carpeta_documentos=directorio / "documentos")
    config["rag"].update(ruta_modelo_embeddings=embeddings or directorio / "modelos",
                         ruta_base_fragmentos=directorio / "rag" / "fragmentos.db",
                         ruta_indice=directorio / "rag" / "indice.faiss")
    config["experimentos"]["habilitados"] = experimentos
    return Configuracion.model_validate(config)
