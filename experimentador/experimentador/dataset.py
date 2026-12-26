import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


CONDICIONES = {
    "E01": "Base",
    "E02": "Base + RAG",
    "E03": "Adaptado",
    "E04": "Adaptado + RAG",
}


def validar_solicitudes(solicitudes):
    if not isinstance(solicitudes, list) or not solicitudes:
        raise ValueError("El dataset debe incluir al menos una solicitud.")
    ids = set()
    salida = []
    limites = {"id_solicitud": 120, "mensaje": 32768, "curso": 120, "asignatura": 120}
    for numero, solicitud in enumerate(solicitudes, 1):
        if not isinstance(solicitud, dict) or solicitud.keys() - limites.keys():
            raise ValueError(f"Solicitud {numero}: campos inválidos.")
        normalizada = {}
        for campo, limite in limites.items():
            valor = solicitud.get(campo)
            if valor is None and campo in ("curso", "asignatura"):
                continue
            if not isinstance(valor, str) or not 1 <= len(valor.strip()) <= limite:
                raise ValueError(f"Solicitud {numero}: {campo} inválido.")
            valor = valor.strip()
            valor.encode("utf-8")
            normalizada[campo] = valor
        ident = normalizada["id_solicitud"]
        if ident in ids:
            raise ValueError(f"Identificador repetido: {ident}")
        ids.add(ident)
        salida.append(normalizada)
    return salida


def cargar_dataset(ruta: Path):
    try:
        lineas = ruta.read_text(encoding="utf-8-sig").split("\n")
        return validar_solicitudes([json.loads(linea) for linea in lineas if linea.strip()])
    except (ValueError, UnicodeError) as exc:
        raise ValueError(f"{ruta.name}: {exc}") from exc


def huella(solicitudes):
    canonico = json.dumps(solicitudes, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Unidad:
    solicitud: dict
    condicion: str
    repeticion: int

    @property
    def clave(self):
        return self.solicitud["id_solicitud"], self.condicion, self.repeticion

    @property
    def peticion(self):
        return {**self.solicitud, "condicion": self.condicion}


def validar_plan(condiciones, repeticiones):
    if (not isinstance(condiciones, list) or not condiciones
            or any(c not in CONDICIONES for c in condiciones) or len(set(condiciones)) != len(condiciones)):
        raise ValueError("Selecciona al menos una condición válida.")
    if type(repeticiones) is not int or not 1 <= repeticiones <= 1000:
        raise ValueError("Las repeticiones deben estar entre 1 y 1000.")


def planificar(solicitudes, condiciones, repeticiones):
    validar_plan(condiciones, repeticiones)
    return [Unidad(s, c, r) for r in range(1, repeticiones + 1)
            for s in solicitudes for c in sorted(condiciones)]
