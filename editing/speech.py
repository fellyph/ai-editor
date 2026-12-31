"""Seleção e instrumentação do backend de reconhecimento por análise."""
import re
import sys
from time import perf_counter


def _causa(log):
    # O carregamento normal do Metal também aparece antes de erros de arquivo.
    # Exigir uma mensagem específica de dispositivo ou alocação na mesma linha.
    if re.search(r"no space left|permission denied|no such file|failed to (?:open|write)", log, re.I):
        return "arquivo"
    if re.search(r"invalid model|bad magic", log, re.I):
        return "modelo"
    gpu = r"(?:metal|mtl\d|gpu|cuda|vulkan)"
    for linha in log.lower().splitlines():
        driver = re.match(rf"(?:ggml_\w*{gpu}\w*|whisper_backend_init_gpu):", linha)
        if (driver and re.search(r"failed to alloc|out of memory|allocation failed", linha)
                or re.search(rf"failed to allocate {gpu}|{gpu} (?:error: )?out of memory", linha)):
            return "memoria_gpu"
        if (driver and re.search(r"failed to (?:init|create .*device)|initialization failed", linha)
                or re.search(rf"failed to init(?:ialize)? {gpu}|{gpu} (?:initialization failed|unavailable)|"
                             r"no metal device", linha)):
            return "inicializacao_gpu"
    if re.search(r"failed to (?:load|initialize) .*model", log, re.I):
        return "modelo"
    return "execucao"


class FalhaWhisper(ValueError):
    def __init__(self, log):
        self.causa = _causa(log)
        self.backend = _backend(log)
        super().__init__(f"whisper-cli falhou ({self.causa}).")


def _backend(log):
    for nome in ("metal", "cuda", "vulkan"):
        if re.search(rf"using (?:(?:device|backend) )?{nome}", log, re.I):
            return nome
    if re.search(r"using (?:device )?MTL\d", log, re.I):
        return "metal"
    if re.search(r"no GPU found|use gpu\s*=\s*0|using CPU backend", log, re.I):
        return "cpu"
    return "desconhecido"


class SessaoWhisper:
    """Compartilhada apenas pela primeira passagem e as recuperações desta análise."""
    def __init__(self):
        self.tentativas = []
        self.motivo_cpu = None
        self.reinicio_ms = None

    def executar(self, comando, opcoes, cpu):
        if cpu:
            self.motivo_cpu = "solicitada"
        while True:
            usar_cpu = self.motivo_cpu is not None
            inicio = perf_counter()
            registro = dict(backend="cpu" if usar_cpu else "desconhecido")
            try:
                resposta = comando(["whisper-cli", *(["-ng"] if usar_cpu else []), *opcoes])
                if not usar_cpu:
                    registro["backend"] = _backend(resposta.stderr)
                    if registro["backend"] == "cpu":
                        self.motivo_cpu = "cpu_automatica"
                return
            except FalhaWhisper as erro:
                registro["falha"] = erro.causa
                if not usar_cpu:
                    registro["backend"] = erro.backend
                if usar_cpu or erro.causa not in ("memoria_gpu", "inicializacao_gpu"):
                    raise
                if registro["backend"] == "desconhecido":
                    registro["backend"] = "gpu"
                self.motivo_cpu = erro.causa
                print("GPU indisponível. Usando CPU nesta análise.", file=sys.stderr)
            finally:
                registro["duracao_s"] = round(perf_counter()-inicio, 4)
                self.tentativas.append(registro)

    def resumo(self):
        return dict(motivo_cpu=self.motivo_cpu, reinicio_ms=self.reinicio_ms,
                    total_tentativas=len(self.tentativas), tentativas=self.tentativas)
