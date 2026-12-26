import asyncio
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import psutil

from .cliente_api import ErrorAPI


def hardware(carpeta):
    cpu = platform.processor() or platform.machine()
    gpu = None
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as clave:
                cpu = winreg.QueryValueEx(clave, "ProcessorNameString")[0].strip() or cpu
        except OSError:
            pass
        try:
            salida = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding = [Text.Encoding]::UTF8; (Get-CimInstance Win32_VideoController).Name"],
                encoding="utf-8", errors="replace", timeout=5, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            gpu = [linea.strip() for linea in salida.splitlines() if linea.strip()]
        except (OSError, subprocess.SubprocessError):
            pass
    elif (lspci := shutil.which("lspci")) is not None:
        try:
            salida = subprocess.check_output([lspci], encoding="utf-8", errors="replace", timeout=3)
            gpu = [linea for linea in salida.splitlines()
                   if any(clase in linea for clase in ("VGA compatible", "3D controller", "Display controller"))]
        except (OSError, subprocess.SubprocessError):
            pass
    memoria = psutil.virtual_memory()
    return {"sistema": platform.platform(), "equipo_detectado": platform.node(), "python": platform.python_version(),
            "cpu": cpu, "nucleos_fisicos": psutil.cpu_count(logical=False),
            "nucleos_logicos": psutil.cpu_count(), "gpu": gpu, "ram_total_bytes": memoria.total,
            "ram_disponible_bytes": memoria.available, "disco_libre_bytes": shutil.disk_usage(carpeta).free}


async def verificar(cliente, carpeta: Path, condiciones):
    carpeta.mkdir(parents=True, exist_ok=True)
    entorno = await asyncio.to_thread(hardware, carpeta)
    problemas = []
    corpus = []
    estado = None
    try:
        estado = await cliente.estado()
        habilitado = experimentos_habilitados(estado)
        if habilitado is None:
            problemas.append("El backend no informa la habilitación experimental. Actualiza el backend.")
        elif not habilitado:
            problemas.append("Activa experimentos.habilitados en el perfil del backend.")
        if estado.get("trabajo_pesado_activo"):
            problemas.append("El backend está ejecutando otro trabajo.")
        if not estado["ollama"].get("disponible"):
            problemas.append("Ollama no está disponible.")
        if set(condiciones) & {"E01", "E02"} and not estado["ollama"].get("base_instalado"):
            problemas.append("Falta el modelo base para E01/E02.")
        if set(condiciones) & {"E03", "E04"} and not estado["ollama"].get("adaptado_instalado"):
            problemas.append("Falta el modelo adaptado para E03/E04.")
        if set(condiciones) & {"E02", "E04"}:
            rag = estado["rag"]
            if not all(rag.get(c) for c in ("habilitado", "embeddings_preparados", "indice_en_memoria",
                                           "faiss_instalado", "disponibles")):
                problemas.append("RAG requiere E5 preparado, FAISS e índice con documentos disponibles.")
            else:
                documentos = await cliente.documentos()
                corpus = sorted(
                    [{"sha256": doc["sha256"], "nombre_archivo": doc["nombre_archivo"]}
                     for doc in documentos if doc["estado"] == "disponible"],
                    key=lambda doc: (doc["sha256"], doc["nombre_archivo"]),
                )
                if len(corpus) != rag["disponibles"] or any(
                    doc["estado"] in ("pendiente", "procesando") for doc in documentos
                ):
                    problemas.append("La biblioteca está cambiando. Espera a que termine la indexación.")
    except (ErrorAPI, ValueError, TypeError, KeyError) as exc:
        problemas.append(f"Verificación de la API: {exc}")
    return {"hardware": entorno, "estado_api": estado, "corpus": corpus, "problemas": problemas}


def experimentos_habilitados(estado):
    experimentos = (estado or {}).get("experimentos")
    valor = experimentos.get("habilitados") if isinstance(experimentos, dict) else None
    return valor if isinstance(valor, bool) else None
