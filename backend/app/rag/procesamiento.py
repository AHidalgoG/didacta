from app.errores import ErrorAplicacion


def paginas_pdf(ruta):
    import pymupdf

    try:
        with pymupdf.open(ruta) as pdf:
            if not pdf.is_pdf or pdf.needs_pass:
                raise ValueError("El archivo no es un PDF legible sin contraseña.")
            for pagina in pdf:
                yield pagina.number + 1, pagina.get_text()
    except (RuntimeError, ValueError, OSError) as exc:
        raise ErrorAplicacion(422, "pdf_invalido", "El PDF es inválido, está dañado o requiere contraseña.") from exc
