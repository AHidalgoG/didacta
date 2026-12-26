"""Descarga los seis programas de estudio del MINEDUC usados como corpus de Didacta.

Uso (desde la raíz del repositorio):
    python datos/corpus/descargar_programas.py

Los PDF quedan en datos/corpus/pdf/. El script compara cada archivo con la huella
SHA-256 de la versión usada en la tesis. Si el MINEDUC publica una versión nueva, la
huella no coincidirá: el archivo se conserva, pero los resultados pueden variar.
Solo usa la biblioteca estándar de Python.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://www.curriculumnacional.cl/614/"

# nombre local, archivo en curriculumnacional.cl, SHA-256 de la versión usada en la tesis
PROGRAMAS = [
    ("ciencias_naturales_3_basico.pdf", "articles-20716_programa.pdf",
     "b7edc01ee7fbf38c47c9f36882b70358dcbce53961e869bed583ed4355f00693"),
    ("ciencias_naturales_4_basico.pdf", "articles-20717_programa.pdf",
     "cb0d9a42a9af9d51e5ffe8e137ef812c5888c521150f15d6e11fd76455a8bf90"),
    ("lenguaje_3_basico.pdf", "articles-18962_programa.pdf",
     "7bd76feaf11853e82f8fa74b6eaf131a05a3bc6b02ceb959077985dbbcafcae5"),
    ("lenguaje_4_basico.pdf", "articles-18963_programa.pdf",
     "f43fda4514d83faba51acc0789fcafce739a30897e57daa612a57ab368d05642"),
    ("matematicas_3_basico.pdf", "articles-18978_programa.pdf",
     "ec0fce3ad193c59eb0677199b3c609256095b3d9d4f675e175da6acd6735a3e4"),
    ("matematicas_4_basico.pdf", "articles-18979_programa.pdf",
     "f3e86fd77c42c0e435e8aa1d77e96097af75256df03a84541f51e25a0c3ee232"),
]


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def main() -> int:
    destino = Path(__file__).resolve().parent / "pdf"
    destino.mkdir(exist_ok=True)
    distintos = 0
    for nombre, remoto, huella in PROGRAMAS:
        ruta = destino / nombre
        if not ruta.exists():
            print(f"Descargando {nombre} ...")
            solicitud = urllib.request.Request(BASE + remoto, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(solicitud, timeout=120) as r:
                ruta.write_bytes(r.read())
        if sha256(ruta) == huella:
            print(f"  OK  {nombre}")
        else:
            distintos += 1
            print(f"  AVISO  {nombre}: la huella no coincide con la versión de la tesis.")
    print(f"\nListo. Archivos en: {destino}")
    if distintos:
        print(f"{distintos} archivo(s) difieren de la versión usada en la tesis.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
