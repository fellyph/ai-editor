"""Operações locais com FFmpeg e whisper.cpp."""
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from .speech import FalhaWhisper, SessaoWhisper

ENCODERS = ("auto", "videotoolbox", "libx264")


def executar(args):
    result = subprocess.run(list(map(str, args)), capture_output=True, text=True)
    if result.returncode:
        if args[0] == "whisper-cli":
            raise FalhaWhisper(result.stderr)
        raise ValueError(f"{args[0]} falhou:\n{result.stderr[-2500:]}")
    return result


def ff(*args):
    return executar(["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-n", *args])


def sondar(path):
    return json.loads(executar(["ffprobe", "-v", "error", "-show_format",
                                "-show_streams", "-of", "json", path]).stdout)


def ler(path):
    return json.loads(path.read_text(encoding="utf-8"))


def salvar(path, objeto):
    path.write_text(json.dumps(objeto, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def assinatura(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def detectar_pausas(path, audio, minimo, limiar, duracao_ms=None):
    base = "aresample=async=1:first_pts=0"
    if duracao_ms is not None:
        base += f",apad=whole_dur={segundos(duracao_ms)}"
    log = ff("-i", path, "-map", f"0:{audio}", "-af",
             f"{base},silencedetect=n={limiar}dB:d={minimo}",
             "-f", "null", "-").stderr
    inicio = None
    pausas = []
    for tipo, valor in re.findall(r"silence_(start|end): ([-\d.eE+]+)", log):
        if tipo == "start":
            inicio = max(0, round(float(valor) * 1000))
        elif inicio is not None:
            pausas.append((inicio, round(float(valor) * 1000)))
            inicio = None
    return pausas


def transcrever(fonte, audio, tecnico, modelo, idioma, cpu=False, sessao=None, obter_pausas=None):
    wav = tecnico / "voz-16k.wav"
    ff("-i", fonte, "-map", f"0:{audio}", "-af", "aresample=async=1:first_pts=0",
       "-ar", 16000, "-ac", 1, "-c:a", "pcm_s16le", wav)
    if obter_pausas is not None:
        pausa = next((b for a, b in obter_pausas() if b <= 60000 and b-a >= 15000), None)
        if pausa is not None:
            with wave.open(str(wav), "rb") as src:
                if pausa*16 < src.getnframes():
                    sessao = sessao or SessaoWhisper()
                    sessao.reinicio_ms = pausa-2000
                    return _transcrever_partes(src, tecnico, modelo, idioma, cpu, sessao)
    return reconhecer(wav, tecnico / "whisper", modelo, idioma, cpu, sessao=sessao)


def _transcrever_partes(src, tecnico, modelo, idioma, cpu, sessao):
    """Reinicia o contexto com dois segundos de silêncio sem cortar o áudio."""
    palavras = []
    divisao = sessao.reinicio_ms*16
    with tempfile.TemporaryDirectory(dir=tecnico) as tmp:
        wav = Path(tmp)/"parte.wav"
        for i, (a, b) in enumerate(((0, divisao), (divisao, src.getnframes())), 1):
            with wave.open(str(wav), "wb") as trecho:
                trecho.setparams(src.getparams())
                trecho.setnframes(b-a)
                while src.tell() < b:
                    dados = src.readframes(min(b-src.tell(), 160000))
                    if not dados:
                        raise ValueError("Áudio truncado ao reiniciar a transcrição.")
                    trecho.writeframesraw(dados)
            parte = reconhecer(wav, tecnico/f"whisper-{i}", modelo, idioma, cpu, sessao=sessao)
            for p in parte:
                if 0 <= p["inicio_ms"]*16 < b-a:
                    palavras.append(dict(texto=p["texto"], inicio_ms=a//16+p["inicio_ms"],
                                         fim_ms=min(b//16, a//16+p["fim_ms"])))
    return palavras


def reconhecer(wav, prefixo, modelo, idioma, cpu, extras=(), *, sessao=None):
    opcoes = ["-m", modelo, "-l", idioma, "-f", wav, "-ml", 1, "-sow", "-ojf", "-of", prefixo, *extras]
    (sessao or SessaoWhisper()).executar(executar, opcoes, cpu)
    palavras = []
    for trecho in ler(prefixo.with_suffix(".json"))["transcription"]:
        if texto := trecho["text"].strip():
            palavras.append(dict(inicio_ms=trecho["offsets"]["from"],
                                 fim_ms=trecho["offsets"]["to"], texto=texto))
    return palavras


def segundos(ms):
    return f"{ms / 1000:.3f}"


def audio_editado(meta, trechos, itens, saida, graph):
    # Cada trecho conserva a taxa temporal do áudio original. As emendas recebem
    # fades de até 4 ms que não deslocam a linha do tempo.
    saidas = "".join(f"[src{i}]" for i in range(len(trechos)))
    tratamentos = ""
    if meta.get("reduzir_eco") is True:
        # Expansão suave antes das emendas, para reduzir a cauda entre frases
        # sem interromper a voz nem deslocar o áudio da captura de tela.
        tratamentos = (",highpass=f=70,equalizer=f=320:t=q:w=1:g=-1.5,"
                       "agate=threshold=0.009:ratio=1.8:range=0.32:attack=3:release=70:knee=4")
    for it in itens:
        if it["decisao"] == "atenuar":
            a, b = segundos(it["inicio_ms"]), segundos(it["fim_ms"])
            tratamentos += f",volume={it['ganho_db']}dB:enable='gte(t,{a})*lt(t,{b})'"
    filtros = [(f"[0:{meta['audio']}]aresample=48000:async=1:first_pts=0,"
                f"apad=whole_dur={segundos(meta['duracao_ms'])}{tratamentos},asplit={len(trechos)}{saidas}")]
    for i, (a, b) in enumerate(trechos):
        fade = min(4, (b-a)//2)
        cadeia = f"[src{i}]atrim=start={segundos(a)}:end={segundos(b)},asetpts=PTS-STARTPTS"
        if i and fade:
            cadeia += f",afade=t=in:d={segundos(fade)}"
        if i < len(trechos)-1 and fade:
            cadeia += f",afade=t=out:st={segundos(b-a-fade)}:d={segundos(fade)}"
        filtros.append(cadeia + f"[a{i}]")
    filtros.append("".join(f"[a{i}]" for i in range(len(trechos))) +
                   f"concat=n={len(trechos)}:v=0:a=1[a]")
    graph.write_text(";\n".join(filtros))
    ff("-i", meta["fonte"], "-/filter_complex", graph, "-map", "[a]", "-c:a", "flac", saida)


def _saida_pcm(audio):
    # O framehash inclui os tempos, a taxa, o layout de canais e os hashes
    # das amostras decodificadas. Nenhum PCM é gravado em disco.
    return ["-map", f"0:{audio}", "-c:a", "pcm_f32le", "-f", "framehash", "-hash", "sha256", "-"]


def assinatura_pcm(path):
    dados = ff("-i", path, *_saida_pcm("a:0")).stdout
    return hashlib.sha256(dados.encode()).hexdigest()


def medir(path, audio, alvo=-14, pico=-1.3, *, com_prova=False):
    filtro = f"loudnorm=I={alvo}:LRA=11:TP={pico}:print_format=json"
    saidas = _saida_pcm(audio) if com_prova else []
    resultado = ff("-i", path, "-map", f"0:{audio}", "-af", filtro, "-f", "null", "-", *saidas)
    log = resultado.stderr
    medida = json.loads(log[log.rindex("{"):log.rindex("}")+1])
    if com_prova:
        medida["sha256_pcm"] = hashlib.sha256(resultado.stdout.encode()).hexdigest()
    return medida


def normalizacao(medida, alvo, pico):
    campos = dict(measured_I="input_i", measured_LRA="input_lra", measured_TP="input_tp",
                  measured_thresh="input_thresh", offset="target_offset")
    if any(not math.isfinite(float(medida[k])) for k in campos.values()):
        return "anull"  # Silêncio ou áudio curto demais para medir loudness integrado.
    parametros = ":".join(f"{k}={medida[v]}" for k, v in campos.items())
    return f"loudnorm=I={alvo}:LRA=11:TP={pico}:linear=true:{parametros}"


def codificar(saida, encoder, *args, crf=18, preset="fast", apos_saida=()):
    """Publica somente uma tentativa completa. O FFmpeg pode listar VT sem acesso à GPU."""
    if encoder not in ENCODERS or saida.exists():
        raise ValueError(f"Encoder inválido ou destino já existente: {encoder}, {saida}")
    if encoder == "videotoolbox" or (encoder == "auto" and sys.platform == "darwin"):
        with tempfile.TemporaryDirectory(dir=saida.parent) as tmp:
            parcial = Path(tmp)/saida.name
            try:
                resultado = ff(*args, "-c:v", "h264_videotoolbox", "-q:v", 80 if crf == 18 else 84,
                               "-pix_fmt", "yuv420p", parcial, *apos_saida)
            except ValueError as exc:
                if encoder != "auto" or "videotoolbox" not in str(exc).lower():
                    raise
                print("VideoToolbox indisponível. Usando libx264.", file=sys.stderr)
            else:
                parcial.rename(saida)
                return resultado
    return ff(*args, "-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p",
              saida, *apos_saida)


def video_editado(meta, cortes, saida, graph, encoder="auto", *, transicoes=(), raiz=None):
    from .approved_transitions import FPS_MOV, conferir_transicoes, sobrepor

    if transicoes:
        duracao = meta["duracao_ms"] - sum(b-a for a, b in cortes)
        conferir_transicoes(transicoes, raiz, FPS_MOV, [(0, duracao)])
    filtro = "null"
    if cortes:
        retirar = "+".join(f"gte(t,{segundos(a)})*lt(t,{segundos(b)})" for a,b in cortes)
        deslocar = "+".join(f"gte(T,{segundos(b)})*{segundos(b-a)}" for a,b in cortes)
        filtro = f"select='not({retirar})',setpts='PTS-({deslocar})/TB'"
    entradas = ["-i", meta["fonte"]]
    filtros = [f"[0:{meta['video']}]{filtro}[v]"]
    imagem = sobrepor(entradas, filtros, "v", transicoes, raiz, meta["dimensoes"]) if transicoes else "v"
    graph.write_text(";\n".join(filtros))
    codificar(saida, encoder, *entradas, "-/filter_complex", graph, "-map", f"[{imagem}]",
              "-fps_mode", "vfr")


def normalizar_e_montar(video, audio, saida):
    alvo, pico = -14., -1.3
    for tentativa in range(2):
        medida = medir(audio, 0, alvo, pico)
        destino = saida.with_name(f"mix-{tentativa}{saida.suffix}")
        # loudnorm pode deslocar o último bloco parcial. O áudio editado é
        # contínuo, então derive os timestamps das amostras na taxa de saída.
        filtro = normalizacao(medida, alvo, pico) + ",aresample=48000,asetpts=N/SR/TB"
        entradas = (["-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy"]
                    if video else ["-i", audio, "-map", "0:a:0"])
        ff(*entradas,
           "-af", filtro, "-ar", 48000, "-c:a", "aac",
           "-b:a", "256k", "-movflags", "+faststart", destino)
        final = medir(destino, 1 if video else 0)
        lufs, tp = float(final["input_i"]), float(final["input_tp"])
        if tentativa or not math.isfinite(lufs) or (abs(lufs+14) <= .5 and tp <= -1):
            destino.rename(saida)
            return
        alvo = max(-20, min(-10, alvo + (-14 - lufs)))
        pico = max(-9, min(pico, pico - max(0, tp+1) - .2))


def argumentos_composicao(script, filtros):
    """Isole o fluxo esparso da tela, sem codificar arquivos intermediários."""
    # Em sequências com câmera cheia, o seletor da tela pode passar muito
    # tempo sem emitir quadros. Grafos conectados pelas saídas nomeadas
    # permitem que a composição avance enquanto o recorte procura o próximo.
    args = []
    inicio = 0
    if any("select='not(" in linha for linha in filtros):
        for i, linha in enumerate(filtros):
            if linha.endswith(("[v_scr_raw]", "[v_screen]")):
                parte = script.with_name(f"{script.stem}-{i}{script.suffix}")
                parte.write_text(";\n".join(filtros[inicio:i+1]), encoding="utf-8")
                args.extend(["-/filter_complex", parte])
                inicio = i+1
    script.write_text(";\n".join(filtros[inicio:]), encoding="utf-8")
    return [*args, "-/filter_complex", script]
