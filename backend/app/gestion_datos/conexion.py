import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4


def ahora():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def identificador():
    return str(uuid4())


@contextmanager
def conectar(ruta, adjunta=None, escritura=False):
    conexion = sqlite3.connect(ruta, timeout=5)
    try:
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA foreign_keys=ON")
        conexion.execute("PRAGMA synchronous=FULL")
        if adjunta is not None:
            conexion.execute("ATTACH DATABASE ? AS rag", (str(adjunta),))
            conexion.execute("PRAGMA rag.synchronous=FULL")
        if escritura:
            conexion.execute("BEGIN IMMEDIATE")
        with conexion:
            yield conexion
    finally:
        conexion.close()
