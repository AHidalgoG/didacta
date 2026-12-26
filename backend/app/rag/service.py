import hashlib
import json
import logging
import os
import re
from importlib.util import find_spec

from app.errores import ErrorAplicacion
from app.gestion_datos.conexion import ahora, conectar, identificador
from app.gestion_datos.repositorio import obtener, serializar
from .base_vectorial import BaseVectorial
from .embeddings import Embeddings, recurso_faltante
from .fragmentacion import fragmentar
from .procesamiento import paginas_pdf

LOG = logging.getLogger(__name__)
ARCHIVO_INTERNO = re.compile(r"[0-9a-f-]{36}\.(pdf|carga)")
FRAGMENTOS = """
CREATE TABLE IF NOT EXISTS fragmentos (
    id_fragmento INTEGER PRIMARY KEY AUTOINCREMENT,
    id_documento TEXT NOT NULL, pagina INTEGER NOT NULL, fragmento INTEGER NOT NULL,
    texto TEXT NOT NULL, vector BLOB NOT NULL,
    UNIQUE(id_documento, pagina, fragmento)
);
CREATE TABLE IF NOT EXISTS metadatos (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""


class Biblioteca:
    def __init__(self, config, datos, embeddings=None):
        self.config = config
        self.datos = datos
        self.embeddings = embeddings if embeddings is not None else Embeddings(config)
        self.vectorial = BaseVectorial(config)
        self.firma = None
        self.huella_embeddings = None
        self.error_embeddings = None
        self.error_indice = None

    def _conexion(self, escritura=False):
        return conectar(self.datos.ruta, self.config.ruta_base_fragmentos, escritura)

    def embeddings_residentes(self):
        return self.embeddings.modelo is not None

    def liberar_embeddings(self):
        self.embeddings.modelo = None

    def _ruta(self, documento):
        nombre = documento["ruta_archivo"]
        if nombre != documento["id_documento"] + ".pdf" or not ARCHIVO_INTERNO.fullmatch(nombre):
            raise ValueError("Nombre interno de PDF inválido.")
        ruta = self.datos.carpeta_documentos / nombre
        if ruta.is_symlink():
            raise ValueError("El PDF interno no puede ser un enlace simbólico.")
        return ruta

    def inicializar(self):
        self.config.ruta_base_fragmentos.parent.mkdir(parents=True, exist_ok=True)
        with conectar(self.config.ruta_base_fragmentos) as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.executescript(FRAGMENTOS)
        try:
            huella = self.embeddings.huella()
        except OSError:
            huella = None
            self.error_embeddings = "No se pudieron leer los archivos del modelo local."
            LOG.warning(self.error_embeddings)
        self.huella_embeddings = huella
        if huella is not None:
            opciones = self.config.model_dump(include={
                "configuracion", "modelo_embeddings", "tamano_fragmento", "solapamiento", "dimension"
            })
            self.firma = json.dumps({"artefacto": huella, "formato": 1, **opciones}, sort_keys=True)
        pendientes = []
        with self._conexion(escritura=True) as db:
            db.execute("UPDATE documentos SET estado='pendiente' WHERE estado='procesando'")
            documentos = list(db.execute("SELECT * FROM documentos"))
            for doc in documentos:
                try:
                    self._comprobar_pdf(doc)
                except ErrorAplicacion as exc:
                    db.execute("UPDATE documentos SET estado='error', mensaje_error=? WHERE id_documento=?",
                               (str(exc), doc["id_documento"]))
            db.execute("""DELETE FROM rag.fragmentos WHERE id_documento NOT IN
                          (SELECT id_documento FROM documentos WHERE estado='disponible')""")
            firma = db.execute("SELECT valor FROM rag.metadatos WHERE clave='firma'").fetchone()
            if self.firma is not None and (firma is None or firma[0] != self.firma):
                db.execute("DELETE FROM rag.fragmentos")
                db.execute("INSERT OR REPLACE INTO rag.metadatos VALUES ('firma',?)", (self.firma,))
            if self.firma is not None:
                reconstruir = [fila[0] for fila in db.execute(
                    """SELECT id_documento FROM documentos WHERE estado='disponible' AND id_documento NOT IN
                       (SELECT id_documento FROM rag.fragmentos) ORDER BY rowid"""
                )]
                db.executemany(
                    "UPDATE documentos SET estado='pendiente', fecha_indexacion=NULL WHERE id_documento=?",
                    [(ident,) for ident in reconstruir]
                )
            pendientes = [fila[0] for fila in db.execute(
                "SELECT id_documento FROM documentos WHERE estado='pendiente' ORDER BY rowid"
            )]
            nombres = {doc["ruta_archivo"] for doc in documentos}
        for archivo in self.datos.carpeta_documentos.iterdir():
            if ARCHIVO_INTERNO.fullmatch(archivo.name) and archivo.name not in nombres:
                try:
                    archivo.unlink()
                except OSError:
                    LOG.warning("No se pudo eliminar un archivo interno huérfano.")
        if self.firma is not None and find_spec("faiss") is not None:
            try:
                self._reconstruir()
            except (ErrorAplicacion, OSError, RuntimeError, ValueError):
                self.error_indice = "No se pudo reconstruir el índice FAISS desde SQLite."
                LOG.exception("Falló la reconstrucción del índice local.")
        return pendientes

    def _comprobar_pdf(self, documento):
        try:
            ruta = self._ruta(documento)
            with ruta.open("rb") as archivo:
                huella = hashlib.file_digest(archivo, "sha256").hexdigest()
        except (OSError, ValueError) as exc:
            raise ErrorAplicacion(422, "pdf_ausente", "No se puede leer el PDF local.") from exc
        if huella != documento["sha256"]:
            raise ErrorAplicacion(422, "pdf_modificado", "El PDF local cambió. Elimina y vuelve a cargar.")
        return ruta

    def _reconstruir(self):
        with self._conexion() as db:
            self.vectorial.reconstruir(db.execute(
                """SELECT f.id_fragmento, f.vector FROM rag.fragmentos f
                   JOIN documentos d USING(id_documento) WHERE d.estado='disponible' ORDER BY f.id_fragmento"""
            ))
        self.error_indice = None

    def listar(self):
        with conectar(self.datos.ruta) as db:
            return [serializar(fila) for fila in db.execute("SELECT * FROM documentos ORDER BY rowid DESC")]

    def documento(self, db, ident):
        return obtener(db, "SELECT * FROM documentos WHERE id_documento=?", (ident,), "El documento")

    def ver(self, ident):
        with conectar(self.datos.ruta) as db:
            return serializar(self.documento(db, ident))

    def incorporar(self, fuente, nombre):
        ident = identificador()
        nombre = (nombre or "documento.pdf").replace("\\", "/").rsplit("/", 1)[-1]
        if not nombre.lower().endswith(".pdf") or len(nombre) > 255 or any(ord(c) < 32 for c in nombre):
            raise ErrorAplicacion(422, "nombre_pdf_invalido", "El archivo debe tener un nombre PDF válido.")
        carpeta = self.datos.carpeta_documentos
        temporal, destino = carpeta / f"{ident}.carga", carpeta / f"{ident}.pdf"
        huella = hashlib.sha256()
        tamano = 0
        publicado = False
        try:
            with temporal.open("xb") as salida:
                while bloque := fuente.read(1024 * 1024):
                    if not tamano and b"%PDF-" not in bloque[:1024]:
                        raise ErrorAplicacion(422, "pdf_invalido", "El archivo no tiene cabecera PDF.")
                    tamano += len(bloque)
                    if tamano > self.datos.max_pdf_bytes:
                        raise ErrorAplicacion(413, "pdf_demasiado_grande", "El PDF excede el tamaño permitido.")
                    salida.write(bloque)
                    huella.update(bloque)
                if not tamano:
                    raise ErrorAplicacion(422, "pdf_vacio", "El PDF está vacío.")
                salida.flush()
                os.fsync(salida.fileno())
            with conectar(self.datos.ruta, escritura=True) as db:
                if db.execute("SELECT 1 FROM documentos WHERE sha256=?", (huella.hexdigest(),)).fetchone():
                    raise ErrorAplicacion(409, "pdf_duplicado", "El PDF ya está en la biblioteca.")
                os.replace(temporal, destino)
                db.execute("INSERT INTO documentos VALUES (?,?,?,?,?,'pendiente',NULL,?,NULL)",
                           (ident, nombre, destino.name, tamano, huella.hexdigest(), ahora()))
                registro = serializar(self.documento(db, ident))
            publicado = True
            return registro
        finally:
            temporal.unlink(missing_ok=True)
            if not publicado:
                destino.unlink(missing_ok=True)

    def indexar(self, ident):
        with conectar(self.datos.ruta, escritura=True) as db:
            doc = db.execute("SELECT * FROM documentos WHERE id_documento=? AND estado='pendiente'", (ident,)).fetchone()
            if doc is None:
                return
            db.execute("UPDATE documentos SET estado='procesando' WHERE id_documento=?", (ident,))
        try:
            if self.firma is None:
                raise recurso_faltante()
            if find_spec("pymupdf") is None:
                raise ErrorAplicacion(503, "pymupdf_no_disponible", "Instala PyMuPDF para procesar PDF.")
            if self.vectorial.indice is None:
                self._reconstruir()
            registros = []
            lote = []
            for pagina, texto in paginas_pdf(self._comprobar_pdf(doc)):
                pasajes = fragmentar(texto, self.embeddings.tokenizador, self.config.tamano_fragmento,
                                      self.config.solapamiento) if texto.strip() else ()
                for numero, pasaje in enumerate(pasajes, 1):
                    lote.append((pagina, numero, pasaje))
                    if len(lote) == self.config.batch_size:
                        registros.extend(self._vectores(ident, lote))
                        lote.clear()
            if lote:
                registros.extend(self._vectores(ident, lote))
            if not registros:
                raise ErrorAplicacion(422, "pdf_sin_texto", "El PDF no tiene texto extraíble. Usa una versión con texto.")
            with self._conexion(escritura=True) as db:
                db.executemany(
                    "INSERT INTO rag.fragmentos(id_documento,pagina,fragmento,texto,vector) VALUES (?,?,?,?,?)",
                    registros
                )
                filas = db.execute("SELECT id_fragmento,vector FROM rag.fragmentos WHERE id_documento=? ORDER BY id_fragmento",
                                   (ident,))
                while bloque := filas.fetchmany(256):
                    self.vectorial.agregar(bloque)
                self.vectorial.guardar()
                db.execute("UPDATE documentos SET estado='disponible', fecha_indexacion=? WHERE id_documento=?",
                           (ahora(), ident))
        except Exception as exc:
            self.vectorial.indice = None
            if not isinstance(exc, ErrorAplicacion):
                LOG.exception("Falló la indexación de un PDF.")
            mensaje = str(exc) if isinstance(exc, ErrorAplicacion) else "No se pudo indexar el PDF. Revisa los recursos locales."
            with conectar(self.datos.ruta, escritura=True) as db:
                db.execute("UPDATE documentos SET estado='error', mensaje_error=? WHERE id_documento=?", (mensaje, ident))

    def _vectores(self, ident, lote):
        vectores = self.embeddings.codificar([fila[2] for fila in lote], "passage: ")
        for (pagina, numero, texto), vector in zip(lote, vectores, strict=True):
            yield ident, pagina, numero, texto, vector.astype("<f4", copy=False).tobytes()

    def borrar(self, ident):
        try:
            with self._conexion(escritura=True) as db:
                doc = self.documento(db, ident)
                ruta = self._ruta(doc)
                ids = [fila[0] for fila in db.execute("SELECT id_fragmento FROM rag.fragmentos WHERE id_documento=?", (ident,))]
                db.execute("DELETE FROM rag.fragmentos WHERE id_documento=?", (ident,))
                db.execute("DELETE FROM documentos WHERE id_documento=?", (ident,))
                if ids and self.vectorial.indice is not None:
                    self.vectorial.quitar(ids)
                    self.vectorial.guardar()
        except Exception:
            # Si falló el commit tras modificar FAISS, se descarta la copia en memoria.
            self.vectorial.indice = None
            raise
        try:
            ruta.unlink(missing_ok=True)
        except OSError:
            LOG.warning("El PDF eliminado del catálogo requiere limpieza al reiniciar.")

    def recuperar(self, consulta):
        with conectar(self.datos.ruta) as db:
            disponible = db.execute("SELECT 1 FROM documentos WHERE estado='disponible' LIMIT 1").fetchone()
        if disponible is None:
            return []
        if self.firma is None:
            raise recurso_faltante()
        if self.vectorial.indice is None:
            self._reconstruir()
        encontrados = self.vectorial.buscar(self.embeddings.codificar([consulta], "query: "))
        if not encontrados:
            raise ErrorAplicacion(503, "indice_inconsistente", "La biblioteca requiere reconstruir el índice.")
        ids = [ident for ident, _ in encontrados]
        marcas = ",".join("?" for _ in ids)
        with self._conexion() as db:
            filas = {fila["id_fragmento"]: dict(fila) for fila in db.execute(
                f"""SELECT f.id_fragmento, f.id_documento, d.nombre_archivo, f.pagina, f.fragmento, f.texto
                    FROM rag.fragmentos f JOIN documentos d USING(id_documento)
                    WHERE d.estado='disponible' AND f.id_fragmento IN ({marcas})""", ids
            )}
        if len(filas) != len(ids):
            self.vectorial.indice = None
            raise ErrorAplicacion(503, "indice_inconsistente", "El índice y la biblioteca requieren reconciliación.")
        return [{**filas[ident], "similitud": similitud} for ident, similitud in encontrados]

    def estado(self):
        with conectar(self.datos.ruta) as db:
            disponibles = db.execute("SELECT COUNT(*) FROM documentos WHERE estado='disponible'").fetchone()[0]
        return {
            "habilitado": self.config.habilitado,
            "embeddings_preparados": self.firma is not None,
            "error_embeddings": self.error_embeddings,
            "embeddings_residentes": self.embeddings_residentes(),
            "faiss_instalado": find_spec("faiss") is not None,
            "pymupdf_instalado": find_spec("pymupdf") is not None,
            "indice_en_memoria": self.vectorial.indice is not None,
            "error_indice": self.error_indice,
            "disponibles": disponibles,
        }
