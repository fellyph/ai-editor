"""Exportação UHD em uma passagem com câmeras originais e camada HyperFrames 4K."""
from copy import deepcopy
from fractions import Fraction

from .framing import MARGEM_PIP, grafo_composicao
from .media import ff, sondar
from .motion import grafo_camada


def preparar_uhd(reg, spec):
    """Dimensiona apenas as coordenadas do destino. Recortes e rostos são da fonte."""
    comp = deepcopy(reg["composicao"])
    fx = deepcopy(spec)
    for obj in (comp["output"], fx):
        if (obj["width"], obj["height"]) != (1920, 1080):
            raise ValueError("A composição e os efeitos de referência devem ser Full HD.")
        obj.update(width=3840, height=2160)
    for seg in comp["segments"]:
        seg["pip_size"] = [2*x for x in seg["pip_size"]]
    for bl in comp["blurs"]:
        for campo in ("x", "y", "w", "h"):
            bl[campo] *= 2
        bl["sigma"] = min(200, 2*bl["sigma"])
    for item in fx["overlays"]:
        if item.get("zoom") is not None:
            escala, x, y = item["zoom"]
            item["zoom"] = [escala, 2*x, 2*y]
    # A assinatura já está na tela aprovada. Só precisamos renderizá-la
    # novamente quando a abertura é substituída pelo arquivo da câmera.
    sig = comp.get("signature")
    if sig and sig["enabled"]:
        inicio = reg["mantidos"][0][0]
        primeira = next((s for s in comp["segments"] if s["start_ms"] <= inicio < s["end_ms"]), None)
        if not primeira or primeira["layout"] != "fullscreen_cam":
            sig["enabled"] = False
    return comp, fx


def renderizar_uhd(reg, spec, raiz, base, camada, final, idioma, script):
    comp, fx = preparar_uhd(reg, spec)
    ref = next(s for s in sondar(base)["streams"] if s["codec_type"] == "video")
    alfa = next(s for s in sondar(camada)["streams"] if s["codec_type"] == "video")
    if (ref["width"], ref["height"]) != (1920, 1080) or (
            Fraction(ref["avg_frame_rate"]) != comp["output"]["fps"]):
        raise ValueError("A montagem de referência não corresponde à composição.")
    entradas, filtros, fps = grafo_composicao(
        reg["fonte"], comp, reg["mantidos"], raiz, fundo_aprovado=base, margem=2*MARGEM_PIP)
    idx = entradas.count("-i")
    entradas.extend(["-i", camada])
    filtros.append(grafo_camada(fx, dict(ref, width=3840, height=2160), alfa,
                                imagem="v", alfa=f"{idx}:v:0", saida="uhd"))
    script.write_text(";\n".join(filtros), encoding="utf-8")
    legendas = []
    if reg["legendas"]:
        entradas.extend(["-i", final.parent/"legendas.srt"])
        legendas = ["-map", f"{idx+1}:s:0", "-c:s", "mov_text", "-metadata:s:s:0",
                    f"language={idioma}", "-disposition:s:0", "default"]
    ff("-progress", script.with_suffix(".progress"), *entradas,
       "-/filter_complex", script, "-map", "[uhd]", "-map", "0:a:0", *legendas,
       "-c:a", "copy", "-c:v", "libx264", "-preset", "veryfast", "-crf", 16,
       "-pix_fmt", "yuv420p", "-r", fps, "-movflags", "+faststart", final)
    video = next(s for s in sondar(final)["streams"] if s["codec_type"] == "video")
    if video["nb_frames"] != ref["nb_frames"] or Fraction(video["avg_frame_rate"]) != fps:
        raise ValueError("A linha do tempo UHD difere da referência.")
    return comp
