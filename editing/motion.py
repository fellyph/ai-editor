"""Recoloca os trechos de um render com alfa na linha do tempo aprovada."""
import math
import os
import tempfile
from fractions import Fraction
from pathlib import Path

from .framing import GRADE, GRADE_VERTICAL, PREVIA
from .media import assinatura, codificar, executar, ff, ler, salvar, sondar
from .overlays import gerar_composicao_html, validar_overlays
from .plan import revisao


def _zoom(zoom, inicio, fim, fps, largura, altura):
    if not isinstance(zoom, list) or len(zoom) != 3 or not all(
        type(n) in (float, int) and math.isfinite(n) for n in zoom
    ):
        raise ValueError("zoom deve conter [escala, centro_x, centro_y].")
    escala, x, y = zoom
    if not (1 < escala <= 3 and 0 <= x <= largura and 0 <= y <= altura):
        raise ValueError("Escala ou centro de zoom fora dos limites.")
    # Uma transformação subpixel evita o tremor do recorte em pixels inteiros.
    rampa = min(round(.7 * fps), (fim - inicio) // 2)
    if rampa < 1:
        raise ValueError("Zoom curto demais.")
    fase = f"clip(min(in-{inicio},{fim}-in)/{rampa},0,1)"
    fator = f"1+{(escala-1)/2:.10f}*(1-cos(PI*{fase}))"
    pontos = []
    for i, (a, b) in enumerate(((0, 0), (largura, 0), (0, altura), (largura, altura))):
        pontos.extend([f"x{i}='{x}+({a-x})/({fator})'", f"y{i}='{y}+({b-y})/({fator})'"])
    return ("perspective=eval=frame:interpolation=cubic:"
            f"enable='between(n,{inicio},{fim-1})':" + ":".join(pontos))


def grafo_camada(spec, base, camada, *, imagem="0:v:0", alfa="1:v:0", saida="v"):
    validado = validar_overlays(spec)
    fps = Fraction(base["avg_frame_rate"])
    w, h = validado["width"], validado["height"]
    if any((v["width"], v["height"]) != (w, h) or Fraction(v["avg_frame_rate"]) != fps
           for v in (base, camada)):
        raise ValueError("Resolução ou taxa de quadros incompatível.")
    if not camada["pix_fmt"].startswith(("yuva", "rgba", "gbrap", "argb", "bgra")):
        raise ValueError("O render dos efeitos precisa de um canal alfa.")
    # Os dois vídeos recebem a mesma unidade de tempo. O índice N na camada
    # compacta só avança durante os efeitos. Os intervalos são semiabertos.
    deslocamento = "N"
    anterior = acumulado = 0
    ativos, filtros = [], []
    for item, bruto in zip(validado["overlays"], spec["overlays"]):
        inicio = round(item["start"] * fps)
        duracao = round(item["duration"] * fps)
        fim = inicio + duracao
        if inicio < anterior or duracao < 1 or fim > int(base["nb_frames"]):
            raise ValueError("Sobreposição, ordem incorreta ou efeito fora da montagem.")
        if inicio > anterior:
            deslocamento += f"+{inicio-anterior}*gte(N,{acumulado})"
        ativos.append(f"between(n,{inicio},{fim-1})")
        if bruto.get("zoom") is not None:
            filtros.append(_zoom(bruto["zoom"], inicio, fim, fps, w, h))
        acumulado += duracao
        anterior = fim
    if not ativos or acumulado != int(camada["nb_frames"]):
        raise ValueError(f"A camada deve conter exatamente {acumulado} quadros.")
    tb = f"settb={fps.denominator}/{fps.numerator}"
    fundo = ",".join([tb, "setpts=N", *filtros])
    return (f"[{imagem}]{fundo}[base];\n"
            f"[{alfa}]{tb},setpts='{deslocamento}',format=yuva420p[fx];\n"
            f"[base][fx]overlay=enable='{'+'.join(ativos)}':eof_action=pass:repeatlast=0[{saida}]")


def aplicar_camada(video, camada, spec, destino, encoder="auto"):
    ref = dados_video(video)
    grafo = grafo_camada(spec, ref, dados_video(camada))
    if destino.exists():
        raise ValueError(f"A composição já existe em {destino}.")
    destino.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino.parent) as tmp:
        script = Path(tmp)/"motion.ffscript"
        script.write_text(grafo, encoding="utf-8")
        imagem = Path(tmp)/"imagem.mp4"
        codificar(imagem, encoder, "-i", video, "-i", camada, "-/filter_complex", script,
                  "-map", "[v]", "-fps_mode", "passthrough", crf=15)
        if dados_video(imagem)["nb_frames"] != ref["nb_frames"]:
            raise ValueError("A composição alterou o total de quadros da montagem.")
        imagem.rename(destino)


def hyperframes(*args):
    """Usa a mesma versão para a prévia e o render, sem instalar dependências Python."""
    cmd = [os.environ["HYPERFRAMES_BIN"]] if os.getenv("HYPERFRAMES_BIN") else [
        "npx", "--yes", "hyperframes@0.9.107"]
    return executar([*cmd, *args])


def dados_video(path):
    return next(s for s in sondar(path)["streams"] if s["codec_type"] == "video")


def _cache_mov(cache, chave, produzir, validar):
    """Só publica entradas validadas. Um MOV truncado não deve passar por um acerto."""
    mov = cache/f"{chave}.mov"
    meta = cache/f"{chave}.json"
    if mov.is_file() and meta.is_file():
        try:
            if ler(meta)["sha256"] == assinatura(mov):
                return mov, False
        except (ValueError, KeyError, TypeError):
            pass
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        path = Path(tmp)/"render.mov"
        produzir(path)
        validar(dados_video(path))
        salvar(path.with_suffix(".json"), {"sha256": assinatura(path)})
        path.replace(mov)
        path.with_suffix(".json").replace(meta)
    return mov, True


def grade_efeitos(ref, spec):
    """Conserva os quadros da prévia e usa a grade lógica para o desenho."""
    if (ref["width"], ref["height"]) == PREVIA and (spec["width"], spec["height"]) == GRADE:
        return dict(ref, width=GRADE[0], height=GRADE[1])
    return ref


def camada_incremental(pasta, video, spec, uhd=False):
    """Cacheia apenas os pixels animados. O deslocamento e o som ficam fora do MOV."""
    ref = dados_video(video)
    if uhd:
        ref = grade_efeitos(ref, spec)
    fps = Fraction(ref["avg_frame_rate"])
    w, h = ref["width"], ref["height"]
    if uhd and (w, h) not in (GRADE, GRADE_VERTICAL):
        raise ValueError("Use a grade 1920 × 1080 ou 1080 × 1920 para efeitos 4K.")
    resolucao = "portrait-4k" if (w, h) == GRADE_VERTICAL else "4k"
    escala = 2 if uhd else 1
    def validar_alfa(v, n):
        if (v["width"], v["height"]) != (w*escala, h*escala) or Fraction(v["avg_frame_rate"]) != fps:
            raise ValueError("Resolução ou taxa de quadros inválida na camada.")
        if not v["pix_fmt"].startswith(("yuva", "rgba", "gbrap", "argb", "bgra")) or int(v["nb_frames"]) != n:
            raise ValueError(f"O clipe deve ter canal alfa e exatamente {n} quadros.")

    total = sum(round(x["duration"]*fps) for x in spec["overlays"])
    grafo_camada(spec, ref, dict(ref, nb_frames=total, pix_fmt="rgba"))
    cache = pasta/"hyperframes"/"cache"
    cache.mkdir(parents=True, exist_ok=True)
    versao = hyperframes("--version").stdout.strip()
    clips = []
    novos = 0
    for item in spec["overlays"]:
        n = round(item["duration"]*fps)
        dur = float(n/fps)
        html = gerar_composicao_html(w, h, dur, video_src=None, montagem=pasta, overlays_spec=dict(
            spec, overlays=[dict(item, start=0, duration=dur)]))
        chave = revisao([html, versao, str(fps), escala, n])

        def render(destino):
            (destino.parent/"index.html").write_text(html, encoding="utf-8")
            hyperframes("render", destino.parent, "--fps", fps, "--format", "mov",
                        *(["--resolution", resolucao] if uhd else []), "--output", destino)

        mov, novo = _cache_mov(cache, chave, render, lambda v: validar_alfa(v, n))
        novos += novo
        clips.append(mov)

    def juntar(destino):
        lista = destino.parent/"concat.txt"
        lista.write_text("".join(f"file '../{p.name}'\n" for p in clips))
        ff("-f", "concat", "-safe", 0, "-i", lista, "-map", "0:v:0", "-c:v", "copy", destino)

    if len(clips) == 1:
        camada = clips[0]
    else:
        chave = revisao([p.name for p in clips])
        camada, _ = _cache_mov(cache, chave, juntar, lambda v: validar_alfa(v, total))
    print(f"Clipes renderizados: {novos}/{len(clips)}. Camada: {camada.resolve()}")
    return camada
