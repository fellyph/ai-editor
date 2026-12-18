"""Exportação UHD em uma passagem com câmeras originais e camada HyperFrames 4K."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from fractions import Fraction

from .framing import MARGEM_PIP, grafo_composicao
from .media import assinatura, codificar, executar, ler, sondar
from .motion import grafo_camada
from .paths import DELIVERIES, LEGACY
from .plan import revisao
from .quality import DETECTOR, intervalos_pretos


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


def chave_imagem(reg, visual, raiz, sha_camada, encoder):
    """Inclui as mídias externas que o hash da montagem não protege."""
    comp, _ = preparar_uhd(reg, visual)
    usados = {s.get("camera") for s in comp["segments"] if s["layout"] != "fullscreen_screen"}
    arquivos = {c["path"] for c in comp["cameras"] if c["id"] in usados}
    sig = comp.get("signature")
    if sig and sig["enabled"]:
        arquivos.add(sig["path"])
    caminhos = sorted(arquivos)
    with ThreadPoolExecutor(max_workers=2) as pool:
        hashes = dict(zip(caminhos, pool.map(assinatura, (raiz/path for path in caminhos))))
    return revisao(["uhd-v1", reg["sha256_montagem"], reg["mantidos"], comp, hashes, sha_camada,
                    visual, encoder, DETECTOR])


def imagem_verificada(pasta, chave, codigo):
    """Uma entrega antiga só serve se a imagem e o arquivo completo forem verificáveis."""
    registros = [p for nome in (DELIVERIES, LEGACY[DELIVERIES])
                 for p in (pasta/nome).glob("*/exportacao-4k.json")]
    for path in sorted(registros, key=lambda p: (p.parent.name != codigo, p)):
        if path.parent.name.startswith(".") or path.is_symlink() or path.parent.is_symlink():
            continue
        try:
            dados = ler(path)
            if not isinstance(dados, dict) or dados.get("imagem") != chave:
                continue
            video = path.with_name("final.mp4")
            if (video.is_file() and not video.is_symlink() and isinstance(dados.get("pretos"), list)
                    and assinatura(video) == dados["sha256_video"]):
                return video, dados
        except (ValueError, KeyError, OSError):
            continue
    return None


def renderizar_uhd(reg, spec, raiz, base, camada, final, idioma, script, encoder="auto", audio=None,
                   *, controle=None):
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
    idx_audio = 0
    if audio and audio != base:
        idx_audio = entradas.count("-i")
        entradas.extend(["-i", audio])
    filtros.append(grafo_camada(fx, dict(ref, width=3840, height=2160), alfa,
                                imagem="v", alfa=f"{idx}:v:0", saida="uhd"))
    script.write_text(";\n".join(filtros), encoding="utf-8")
    legendas = []
    if reg["legendas"]:
        idx_legendas = entradas.count("-i")
        entradas.extend(["-i", final.parent/"legendas.srt"])
        legendas = ["-map", f"{idx_legendas}:s:0", "-c:s", "mov_text", "-metadata:s:s:0",
                    f"language={idioma}", "-disposition:s:0", "default"]
    # O decodificador de retorno analisa os pacotes H.264 já codificados em paralelo.
    # O muxer MP4 recebe exatamente os mesmos pacotes, sem recodificação.
    monitor = ("-dec", "0:0", "-filter_complex", f"[dec:0]{DETECTOR}[qc]",
               "-map", "[qc]", "-fps_mode", "passthrough", "-f", "null", "-")
    resultado = codificar(
        final, encoder, "-progress", script.with_suffix(".progress"), *entradas,
        "-/filter_complex", script, "-map", "[uhd]", "-map", f"{idx_audio}:a:0", *legendas,
        "-c:a", "copy", "-r", fps, "-movflags", "+faststart", crf=16, preset="veryfast",
        apos_saida=monitor if controle is not None else ())
    if controle is not None:
        controle["pretos"] = intervalos_pretos(resultado.stderr)
    video = next(s for s in sondar(final)["streams"] if s["codec_type"] == "video")
    if video["nb_frames"] != ref["nb_frames"] or Fraction(video["avg_frame_rate"]) != fps:
        raise ValueError("A linha do tempo UHD difere da referência.")
    return comp


def pacotes_video(path):
    """Compara inclusive tempos e duração de cada pacote, independentemente do áudio."""
    dados = executar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_packets",
                      "-show_data_hash", "sha256", "-show_entries",
                      "packet=pts_time,dts_time,duration_time,data_hash", "-of", "csv=p=0", path]).stdout
    if "SHA256:" not in dados:
        raise ValueError("Não foi possível verificar os pacotes do vídeo UHD.")
    return dados
