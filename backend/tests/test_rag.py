import io
import json
import os
import sqlite3
import unittest
from importlib.util import find_spec
from pathlib import Path

from app.gestion_datos.conexion import conectar
from app.gestion_datos.repositorio import Repositorio
from app.rag.embeddings import normalizar
from app.rag.service import Biblioteca
from tests.soporte import Tokenizador, configuracion_temporal, directorio_temporal

DISPONIBLE = find_spec("faiss") is not None and find_spec("pymupdf") is not None


class EmbeddingsDePrueba:
    modelo = None
    tokenizador = Tokenizador()
    revision = "prueba"

    def huella(self):
        return self.revision

    def codificar(self, textos, prefijo):
        return normalizar([[1 if i == 0 else 0 for i in range(384)] for _ in textos], 384)


def pdf(texto):
    import pymupdf

    with pymupdf.open() as documento:
        documento.new_page()
        documento.new_page().insert_text((50, 50), texto)
        return io.BytesIO(documento.tobytes())


@unittest.skipUnless(DISPONIBLE, "Requiere FAISS y PyMuPDF")
class RAG(unittest.TestCase):
    def setUp(self):
        self.config = configuracion_temporal(self.enterContext(directorio_temporal()))
        self.repositorio = Repositorio(self.config.base_datos)
        self.repositorio.inicializar()
        self.embeddings = EmbeddingsDePrueba()
        self.biblioteca = self.iniciar()

    def iniciar(self):
        biblioteca = Biblioteca(self.config.rag, self.config.base_datos, self.embeddings)
        for ident in biblioteca.inicializar():
            biblioteca.indexar(ident)
        return biblioteca

    def incorporar(self, texto, nombre="material.pdf"):
        doc = self.biblioteca.incorporar(pdf(texto), nombre)
        self.biblioteca.indexar(doc["id_documento"])
        return doc["id_documento"]

    def test_recupera_pagina_fisica_y_elimina_tras_reinicio(self):
        primero = self.incorporar("Ejercicios de ciencias.")
        segundo = self.incorporar("Ejercicios de matematica.")
        fuentes = self.biblioteca.recuperar("Consulta")
        self.assertEqual({f["id_documento"] for f in fuentes}, {primero, segundo})
        self.assertEqual({f["pagina"] for f in fuentes}, {2})
        self.config.rag.ruta_indice.write_bytes(b"archivo corrupto")
        self.biblioteca = self.iniciar()
        self.assertEqual(len(self.biblioteca.recuperar("Consulta")), 2)
        self.biblioteca.borrar(primero)
        self.biblioteca = self.iniciar()
        self.assertEqual([f["id_documento"] for f in self.biblioteca.recuperar("Consulta")], [segundo])

    def test_reanuda_y_detecta_cambio_de_modelo_y_pdf(self):
        entrada = self.biblioteca.incorporar(pdf("Documento interrumpido"), "interrumpido.pdf")
        ident = entrada["id_documento"]
        with conectar(self.config.base_datos.ruta, escritura=True) as db:
            db.execute("UPDATE documentos SET estado='procesando' WHERE id_documento=?", (ident,))
        self.biblioteca = self.iniciar()
        fuente = self.biblioteca.recuperar("Consulta")[0]
        self.embeddings.revision = "prueba-revision-nueva"
        self.biblioteca = self.iniciar()
        self.assertNotEqual(self.biblioteca.recuperar("Consulta")[0]["id_fragmento"], fuente["id_fragmento"])
        (self.config.base_datos.carpeta_documentos / f"{ident}.pdf").write_bytes(b"alterado")
        self.biblioteca = self.iniciar()
        self.assertEqual(self.biblioteca.ver(ident)["estado"], "error")
        self.assertEqual(self.biblioteca.recuperar("Consulta"), [])

    def test_indice_no_publica_una_transaccion_fallida(self):
        anterior = self.incorporar("Disponible")
        entrada = self.biblioteca.incorporar(pdf("No debe publicarse"), "nuevo.pdf")
        guardar = self.biblioteca.vectorial.guardar
        def fallo():
            raise OSError("Fallo simulado de escritura.")
        self.biblioteca.vectorial.guardar = fallo
        with self.assertLogs("app.rag.service", level="ERROR"):
            self.biblioteca.indexar(entrada["id_documento"])
        self.biblioteca.vectorial.guardar = guardar
        self.assertEqual(self.biblioteca.ver(entrada["id_documento"])["estado"], "error")
        fuentes = self.biblioteca.recuperar("Consulta")
        self.assertEqual([f["id_documento"] for f in fuentes], [anterior])

    def test_pdf_sin_texto(self):
        ident = self.incorporar("")
        doc = self.biblioteca.ver(ident)
        self.assertEqual(doc["estado"], "error")
        self.assertIn("texto extraíble", doc["mensaje_error"])


@unittest.skipUnless(DISPONIBLE and os.environ.get("DIDACTA_REFERENCIA_R01"),
                     "Requiere corpus, modelo E5 e índice de referencia")
class RegresionR01(unittest.TestCase):
    def test_fragmentos_y_ranking(self):
        import faiss
        import numpy as np

        referencia = Path(os.environ["DIDACTA_REFERENCIA_R01"]).resolve()
        base = referencia / "datos/experimentos_rag/R01"
        consultas = Path(os.environ.get("DIDACTA_CONSULTAS_R01", referencia.parent))
        modelo = referencia / "modelos/embeddings/multilingual-e5-small"
        archivos = sorted((referencia / "datos/documentos").glob("*.pdf"))
        bancos = sorted(consultas.glob("consultas_rag_*.json"))
        self.assertTrue(archivos and bancos, "Falta el corpus o el banco de consultas.")
        indice = faiss.deserialize_index(np.fromfile(base / "indice_faiss/indice.faiss", dtype=np.uint8))
        with directorio_temporal() as temporal:
            config = configuracion_temporal(temporal, embeddings=modelo)
            Repositorio(config.base_datos).inicializar()
            biblioteca = Biblioteca(config.rag, config.base_datos)
            biblioteca.inicializar()
            for archivo in archivos:
                with archivo.open("rb") as entrada:
                    doc = biblioteca.incorporar(entrada, archivo.name)
                biblioteca.indexar(doc["id_documento"])
                estado = biblioteca.ver(doc["id_documento"])
                self.assertEqual(estado["estado"], "disponible", estado)
            consulta = """SELECT d.nombre_archivo, f.pagina, f.fragmento, f.texto, f.vector
                          FROM rag.fragmentos f JOIN documentos d USING(id_documento)
                          ORDER BY d.nombre_archivo, f.pagina, f.fragmento"""
            with biblioteca._conexion() as db:
                actuales = [tuple(r) for r in db.execute(consulta)]
            with sqlite3.connect((base / "documentos.sqlite").as_uri()+"?mode=ro", uri=True) as db:
                anteriores = list(db.execute(
                    "SELECT documento,pagina,fragmento,texto,vector FROM fragmentos ORDER BY documento,pagina,fragmento"
                ))
                por_id = {r[0]: r[1:] for r in db.execute("SELECT id,documento,pagina,fragmento,texto FROM fragmentos")}
            self.assertEqual([f[:4] for f in actuales], [f[:4] for f in anteriores])
            matriz = np.stack([np.frombuffer(f[4], dtype="<f4") for f in actuales])
            referencia_vectores = np.stack([np.frombuffer(f[4], dtype="<f4") for f in anteriores])
            np.testing.assert_allclose(np.linalg.norm(matriz, axis=1), 1, atol=1e-6)
            np.testing.assert_allclose(matriz, referencia_vectores, atol=1e-5)
            total, empates = 0, 0
            for banco in bancos:
                for caso in json.loads(banco.read_text(encoding="utf-8-sig")):
                    texto = caso["consulta"]
                    vector = biblioteca.embeddings.codificar([texto], "query: ")
                    valores, ids = indice.search(vector, 5)
                    esperados = [(por_id[int(i)], float(s)) for i, s in zip(ids[0], valores[0])]
                    encontrados = [((x["nombre_archivo"], x["pagina"], x["fragmento"], x["texto"]), x["similitud"])
                                   for x in biblioteca.recuperar(texto)]
                    total += 1
                    for (esperado, s1), (encontrado, s2) in zip(esperados, encontrados, strict=True):
                        self.assertAlmostEqual(s1, s2, delta=1e-5, msg=caso["id"])
                        if esperado != encontrado:
                            empates += 1
                            self.assertTrue(any(p == encontrado and abs(s1 - v) <= 1e-5 for p, v in esperados),
                                            msg=f"{banco.name} {caso['id']}: {esperado[:3]} != {encontrado[:3]}")
            print(f"R01: {len(actuales)} fragmentos, {total} consultas, {empates} posiciones permutadas por empates.")
