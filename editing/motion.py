"""Recoloca os trechos de um render com alfa na linha do tempo aprovada."""
import math
import tempfile
from fractions import Fraction
from pathlib import Path

from .media import ff, sondar
from .overlays import validar_overlays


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


def aplicar_camada(video, camada, spec, destino):
    def dados(p):
        return next(v for v in sondar(p)["streams"] if v["codec_type"] == "video")

    grafo = grafo_camada(spec, dados(video), dados(camada))
    if destino.exists():
        raise ValueError(f"A composição já existe em {destino}.")
    destino.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino.parent) as tmp:
        script = Path(tmp)/"motion.ffscript"
        script.write_text(grafo, encoding="utf-8")
        imagem = Path(tmp)/"imagem.mp4"
        ff("-i", video, "-i", camada, "-/filter_complex", script, "-map", "[v]",
           "-c:v", "libx264", "-crf", "15", "-preset", "fast", "-pix_fmt", "yuv420p",
           "-fps_mode", "passthrough", imagem)
        if dados(imagem)["nb_frames"] != dados(video)["nb_frames"]:
            raise ValueError("A composição alterou o total de quadros da montagem.")
        imagem.rename(destino)
