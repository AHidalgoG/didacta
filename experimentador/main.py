from pathlib import Path

from experimentador.configuracion import cargar
from experimentador.interfaz import Experimentador


if __name__ == "__main__":
    ruta = Path(__file__).resolve().with_name("config.yaml")
    try:
        configuracion = cargar(ruta)
    except (ValueError, OSError) as exc:
        raise SystemExit(f"Error de configuración: {exc}") from exc
    Experimentador(ruta, configuracion).run()
