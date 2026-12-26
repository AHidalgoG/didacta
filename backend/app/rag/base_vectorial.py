import os

from app.errores import ErrorAplicacion


class BaseVectorial:
    def __init__(self, config):
        self.config = config
        self.indice = None

    def _faiss(self):
        try:
            import faiss
        except ImportError as exc:
            raise ErrorAplicacion(503, "faiss_no_disponible", "Instala FAISS CPU para utilizar la biblioteca.") from exc
        faiss.omp_set_num_threads(self.config.hilos_faiss)
        return faiss

    def reconstruir(self, filas):
        faiss = self._faiss()
        self.indice = faiss.IndexIDMap2(faiss.IndexFlatIP(self.config.dimension))
        try:
            while lote := filas.fetchmany(256):
                self.agregar(lote)
            self.guardar()
        except Exception:
            self.indice = None
            raise

    def agregar(self, filas):
        import numpy as np

        vectores = np.stack([np.frombuffer(fila["vector"], dtype="<f4") for fila in filas])
        if vectores.shape[1] != self.config.dimension or not np.isfinite(vectores).all():
            raise ValueError("Vectores persistidos inválidos.")
        self.indice.add_with_ids(vectores.astype(np.float32, copy=False),
                                 np.array([fila["id_fragmento"] for fila in filas], dtype=np.int64))

    def quitar(self, ids):
        import numpy as np

        if ids and self.indice.remove_ids(np.asarray(ids, dtype=np.int64)) != len(ids):
            raise RuntimeError("El índice y SQLite no coinciden.")

    def buscar(self, vector):
        self._faiss()
        cantidad = min(self.config.top_k, self.indice.ntotal)
        if cantidad == 0:
            return []
        similitudes, ids = self.indice.search(vector, cantidad)
        return [(int(i), float(s)) for i, s in zip(ids[0], similitudes[0]) if i >= 0]

    def guardar(self):
        ruta = self.config.ruta_indice
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_name(ruta.name + ".tmp")
        # La API de archivos de FAISS usa rutas estrechas en Windows.
        self._faiss().serialize_index(self.indice).tofile(temporal)
        os.replace(temporal, ruta)
