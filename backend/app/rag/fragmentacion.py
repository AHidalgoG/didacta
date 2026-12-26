def fragmentar(texto, tokenizador, tamano, solapamiento):
    texto = " ".join(texto.split())
    offsets = tokenizador(texto, add_special_tokens=False, return_offsets_mapping=True,
                          truncation=False, verbose=False)["offset_mapping"]
    inicio = 0
    while inicio < len(offsets):
        fin = min(inicio + tamano, len(offsets))
        while fin > inicio:
            pasaje = texto[offsets[inicio][0]:offsets[fin - 1][1]].strip()
            if len(tokenizador.encode(pasaje, add_special_tokens=False, truncation=False)) <= tamano:
                break
            fin -= 1
        if fin <= inicio:
            raise ValueError("No se pudo respetar el tamaño de fragmento.")
        if pasaje:
            yield pasaje
        if fin == len(offsets):
            break
        inicio = max(inicio + 1, fin - solapamiento)
