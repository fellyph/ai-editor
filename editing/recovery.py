"""Recuperação seletiva na primeira análise, sempre no relógio da fonte."""
import re
import tempfile
import wave
from pathlib import Path

from .media import reconhecer, salvar
from .speech import FalhaWhisper, SessaoWhisper


def _marcador(texto):
    return bool(re.match(r"^\s*(?:\[|\((?:music|música|aplaus|sil[eê]ncio))", texto, re.I))


def suspeitas(palavras, pausas, duracao):
    """Sinaliza inclusive o fim ausente. Silêncio conhecido não é indício de fala."""
    def ativo(a, b):
        return b-a-sum(max(0, min(b, y)-max(a, x)) for x, y in pausas)

    fim = 0
    inicio_marcador = None
    for p in palavras:
        a, b = p["inicio_ms"], p["fim_ms"]
        if _marcador(p["texto"]):
            if inicio_marcador is None:
                inicio_marcador = fim if a-fim >= 8000 else a
        else:
            if inicio_marcador is not None:
                if a-inicio_marcador >= 5000 and ativo(inicio_marcador, a) >= 2000:
                    yield inicio_marcador, a
                inicio_marcador = None
            elif a-fim >= 8000 and ativo(fim, a) >= 2000:
                yield fim, a
            if b-a >= 5000 and ativo(a, b) >= 2000:
                yield a, b
        fim = max(fim, b)
    a = fim if inicio_marcador is None else inicio_marcador
    if duracao-a >= (8000 if inicio_marcador is None else 5000) and ativo(a, duracao) >= 2000:
        yield a, duracao


def blocos(palavras, pausas, duracao):
    falhas = []
    for a, b in suspeitas(palavras, pausas, duracao):
        if falhas and a <= falhas[-1][1]:
            falhas[-1][1] = max(falhas[-1][1], b)
        else:
            falhas.append([a, b])
    for inicio, fim in falhas:
        # A pausa anterior dá contexto ao primeiro bloco. Só podemos propor
        # alterações a partir do início da falha.
        alvo = 8000 if fim-inicio > 27000 else 1500
        candidatos = [(x+y)//2 for x, y in pausas if 0 < inicio-(x+y)//2 <= alvo*2]
        leitura = min(candidatos, key=lambda t: abs(inicio-t-alvo), default=inicio)
        while fim-leitura > 27000:
            opcoes = [(min(1350, y-x)-abs((x+y)//2-leitura-21500)*.12, (x+y)//2)
                      for x, y in pausas if 15000 <= (x+y)//2-leitura <= 26500 and (x+y)//2 > inicio]
            limite = max(opcoes, default=(0, leitura+21000))[1]
            yield leitura, inicio, limite
            leitura = limite
            inicio = limite
        if inicio < fim:
            yield leitura, inicio, fim


def _ler_bloco(src, pasta, a, b, modelo, idioma, cpu, vocabulario, sessao):
    wav = pasta/"voz.wav"
    src.setpos(a*16)
    with wave.open(str(wav), "wb") as trecho:
        trecho.setparams(src.getparams())
        trecho.writeframes(src.readframes((b-a)*16))
    extras = ["-mc", "0", "-nf", "-bs", "2"]
    if vocabulario:
        extras.extend(["--prompt", vocabulario])
    saida = reconhecer(wav, pasta/"trecho", modelo, idioma, cpu, extras, sessao=sessao)
    return [dict(texto=p["texto"], inicio_ms=a+p["inicio_ms"], fim_ms=min(b, a+p["fim_ms"]))
            for p in saida if 0 <= p["inicio_ms"] < b-a]


def _agrupar_instantaneas(palavras):
    # Whisper pode separar tokens sem duração. Use o intervalo da palavra
    # contígua sem criar tempos artificiais ou atravessar uma pausa.
    resultado = []
    for p in palavras:
        if resultado and resultado[-1]["fim_ms"] == p["inicio_ms"] and (
                p["inicio_ms"] == p["fim_ms"] or
                resultado[-1]["inicio_ms"] == resultado[-1]["fim_ms"]):
            anterior = resultado.pop()
            espaco = "" if re.match(r"^[.,!?…]", p["texto"]) else " "
            p = dict(p, inicio_ms=anterior["inicio_ms"], texto=anterior["texto"]+espaco+p["texto"])
        resultado.append(p)
    return resultado


def recuperar(tecnico, palavras, pausas, duracao, modelo, idioma, cpu, vocabulario="", sessao=None):
    """Mantém o original em disco e gera propostas apenas na análise nova."""
    salvar(tecnico/"words-initial.json", palavras)
    sessao = sessao or SessaoWhisper()
    relatorio = []
    resultado = _agrupar_instantaneas(palavras)
    with wave.open(str(tecnico/"voz-16k.wav"), "rb") as src:
        if (src.getframerate(), src.getnchannels()) != (16000, 1):
            raise ValueError("A recuperação exige o WAV mono de 16 kHz.")
        for leitura, a, b in blocos(palavras, pausas, duracao):
            registro = dict(inicio_ms=a, fim_ms=b, leitura_ms=leitura, estado="revisar")
            relatorio.append(registro)
            if a*16 >= src.getnframes():
                continue
            try:
                with tempfile.TemporaryDirectory(dir=tecnico) as tmp:
                    novos = _ler_bloco(src, Path(tmp), leitura, b, modelo, idioma, cpu, vocabulario, sessao)
            except FalhaWhisper:
                raise
            except (ValueError, KeyError):
                registro["estado"] = "falha"
                continue
            # Um marcador longo pode atravessar blocos. Preservar as partes
            # vizinhas e não eliminar fala reconhecida se a tentativa for vazia.
            novos = [dict(p, inicio_ms=max(a, p["inicio_ms"])) for p in _agrupar_instantaneas(novos)
                     if p["inicio_ms"]+p["fim_ms"] >= 2*a]
            if (not novos or any(_marcador(x["texto"]) for x in novos)
                    or len(novos) * 1000 > (b-a)*7
                    or any(x["fim_ms"]-x["inicio_ms"] >= 5000 for x in novos)):
                continue
            if any(x["inicio_ms"] >= x["fim_ms"] or x["inicio_ms"] < prev
                   for x, prev in zip(novos, [a]+[p["fim_ms"] for p in novos[:-1]])):
                continue
            antes = [x for x in resultado if x["fim_ms"] <= a]
            depois = [x for x in resultado if x["inicio_ms"] >= b]
            for x in resultado:
                if x["inicio_ms"] < a < x["fim_ms"]:
                    antes.append(dict(x, fim_ms=a))
                if x["inicio_ms"] < b < x["fim_ms"]:
                    depois.insert(0, dict(x, inicio_ms=b))
            resultado = antes + novos + depois
            registro.update(estado="proposta", palavras=len(novos))
    salvar(tecnico/"recovery.json", relatorio)
    return resultado, relatorio
