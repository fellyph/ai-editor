"""Exportação UHD em uma passagem com câmeras originais e camada HyperFrames 4K."""
from copy import deepcopy
from fractions import Fraction

from .approved_transitions import conferir_transicoes
from .framing import (GRADE, GRADE_VERTICAL, MARGEM_PIP, PREVIA, UHD, UHD_VERTICAL,
                      assinaturas_visuais, composicao_entrega, conferir_originais, grafo_composicao,
                      redimensionar_composicao, tamanho_montagem)
from .media import argumentos_composicao, assinatura, codificar, executar, ler, sondar
from .motion import grafo_camada
from .paths import DELIVERIES, LEGACY
from .plan import revisao
from .quality import DETECTOR, intervalos_pretos


def _usar_originais(reg, comp):
    # Uma tela já composta também ampliaria o retrato e a assinatura.
    return (tamanho_montagem(reg["composicao"]) != GRADE
            or bool(comp.get("screen_zooms") or reg.get("transicoes")))


def preparar_uhd(reg, spec):
    """Dimensiona apenas as coordenadas do destino. Recortes e rostos são da fonte."""
    origem = reg.get("composicao")
    if not origem or tamanho_montagem(origem) not in (PREVIA, GRADE, GRADE_VERTICAL):
        raise ValueError("A entrega UHD requer montagem em 854 × 480, 1920 × 1080 ou 1080 × 1920.")
    vertical = tamanho_montagem(origem) == GRADE_VERTICAL
    grade = GRADE_VERTICAL if vertical else GRADE
    if (spec["width"], spec["height"]) != grade:
        raise ValueError(f"Use a grade {grade[0]} × {grade[1]} em overlays.json para efeitos 4K.")
    destino = UHD_VERTICAL if vertical else UHD
    comp = redimensionar_composicao(composicao_entrega(reg, spec), destino)
    fx = deepcopy(spec)
    fx.pop("screen_zooms", None)
    fx.update(width=destino[0], height=destino[1])
    for item in fx["overlays"]:
        if item.get("zoom") is not None:
            escala, x, y = item["zoom"]
            item["zoom"] = [escala, 2*x, 2*y]
    # Só montagens antigas em 1080p usam a tela já assinada como fundo.
    sig = comp.get("signature")
    if not _usar_originais(reg, comp) and sig and sig["enabled"]:
        inicio = reg["mantidos"][0][0]
        primeira = next((s for s in comp["segments"] if s["start_ms"] <= inicio < s["end_ms"]), None)
        if not primeira or primeira["layout"] != "fullscreen_cam":
            sig["enabled"] = False
    return comp, fx


def chave_imagem(reg, visual, raiz, sha_camada, encoder):
    """Inclui as mídias externas que o hash da montagem não protege."""
    comp, _ = preparar_uhd(reg, visual)
    if _usar_originais(reg, comp):
        hashes = conferir_originais(reg, comp, raiz)
        meta = reg["fonte"]
        versao = ["uhd-originais-v1", meta["sha256"], meta["video"], reg["composicao"]["output"]]
        if comp.get("screen_zooms"):
            versao.append("screen-zooms-v1")
        if reg.get("transicoes"):
            conferir_transicoes(reg["transicoes"], raiz, comp["output"]["fps"], reg["mantidos"])
            versao.append(reg["transicoes"])
    else:
        hashes = assinaturas_visuais(comp, raiz)
        versao = "uhd-v1"
    return revisao([versao, reg["sha256_montagem"], reg["mantidos"], comp, hashes, sha_camada,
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
    if camada is None and (fx["overlays"] or not comp.get("screen_zooms")):
        raise ValueError("A entrega UHD sem camada exige zoom de tela e overlays vazios.")
    ref = next(s for s in sondar(base)["streams"] if s["codec_type"] == "video")
    tamanho = tamanho_montagem(reg["composicao"])
    if (ref["width"], ref["height"]) != tamanho or (
            Fraction(ref["avg_frame_rate"]) != comp["output"]["fps"]):
        raise ValueError("A montagem de referência não corresponde à composição.")
    # A prévia fornece apenas o relógio e a narração editada. A imagem é
    # recomposta dos originais com os cortes, as máscaras e a assinatura.
    fundo = None if _usar_originais(reg, comp) else base
    margem = round(MARGEM_PIP * fx["height"] / reg["composicao"]["output"]["height"])
    entradas, filtros, fps = grafo_composicao(
        reg["fonte"], comp, reg["mantidos"], raiz, fundo_aprovado=fundo, margem=margem,
        transicoes=reg.get("transicoes", ()))
    if camada is None:
        filtros.append("[v]null[uhd]")
    else:
        alfa = next(s for s in sondar(camada)["streams"] if s["codec_type"] == "video")
        idx = entradas.count("-i")
        entradas.extend(["-i", camada])
        filtros.append(grafo_camada(fx, dict(ref, width=fx["width"], height=fx["height"]), alfa,
                                    imagem="v", alfa=f"{idx}:v:0", saida="uhd"))
    idx_audio = 0
    if fundo is None or (audio and audio != base):
        idx_audio = entradas.count("-i")
        entradas.extend(["-vn", "-i", audio or base])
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
        *argumentos_composicao(script, filtros), "-map", "[uhd]", "-map", f"{idx_audio}:a:0", *legendas,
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
