from time import perf_counter


class Rendimiento:
    def __init__(self, inicio=None):
        self.inicio = perf_counter() if inicio is None else inicio
        self.rag_s = None
        self.ttft_s = None

    def delta(self):
        if self.ttft_s is None:
            self.ttft_s = perf_counter() - self.inicio

    def resultado(self, motor):
        def entero(clave):
            valor = motor.get(clave)
            return valor if type(valor) is int and valor >= 0 else None

        def segundos(clave):
            valor = entero(clave)
            return valor / 1e9 if valor is not None else None

        salida = entero("eval_count")
        duracion = segundos("eval_duration")
        return {
            "latencia_total_s": perf_counter() - self.inicio,
            "latencia_rag_s": self.rag_s,
            "ttft_visible_s": self.ttft_s,
            "tokens_entrada": entero("prompt_eval_count"),
            "tokens_salida": salida,
            "tokens_por_s": salida / duracion if salida is not None and duracion else None,
            "carga_modelo_s": segundos("load_duration"),
            "duracion_motor_s": segundos("total_duration"),
            "duracion_inferencia_s": duracion,
            "duracion_evaluacion_prompt_s": segundos("prompt_eval_duration"),
        }
