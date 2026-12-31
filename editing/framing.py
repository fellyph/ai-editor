"""Validação de composição, enquadramento facial, desfoque localizado e montagem composta."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

from .approved_transitions import conferir_transicoes, janela, sobrepor
from .media import argumentos_composicao, assinatura, codificar, segundos, sondar
from .transitions import selecionar, validar_opcoes

LAYOUTS_VALIDOS = ("fullscreen_cam", "screen_pip", "fullscreen_screen")
CANTOS_PIP_VALIDOS = ("bottom_right", "top_right", "side_right")
MARGEM_PIP = 24
GRADE = (1920, 1080)
PREVIA = (854, 480)
UHD = (3840, 2160)
GRADE_VERTICAL = GRADE[::-1]
UHD_VERTICAL = UHD[::-1]


def _eh_int(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _par(n: int, minimo: int = 2) -> int:
    return max(minimo, n - (n % 2))


def _exigir_int(valor, nome: str, minimo: int | None = None, maximo: int | None = None) -> int:
    if not _eh_int(valor):
        raise ValueError(f"Campo '{nome}' deve ser inteiro (recebido: {valor!r}).")
    if minimo is not None and valor < minimo:
        raise ValueError(f"Campo '{nome}' deve ser >= {minimo} (recebido: {valor}).")
    if maximo is not None and valor > maximo:
        raise ValueError(f"Campo '{nome}' deve ser <= {maximo} (recebido: {valor}).")
    return valor


def _dimensoes_video(path: Path) -> tuple[int, int]:
    dados = sondar(path)
    for st in dados.get("streams", []):
        if st.get("codec_type") == "video":
            return int(st["width"]), int(st["height"])
    raise ValueError(f"Nenhuma faixa de vídeo encontrada em {path}.")


def validar_composicao(comp: dict, duracao_ms: int) -> dict:
    """Valida e normaliza a configuração de composition.json."""
    if not isinstance(comp, dict):
        raise ValueError("Composição deve ser um dicionário.")
    _exigir_int(duracao_ms, "duracao_ms", minimo=1)

    out_raw = comp.get("output") or {}
    if not isinstance(out_raw, dict):
        raise ValueError("Campo 'output' deve ser um dicionário.")
    out_w = _exigir_int(out_raw.get("width", 1920), "output.width", minimo=16)
    out_h = _exigir_int(out_raw.get("height", 1080), "output.height", minimo=16)
    out_fps = _exigir_int(out_raw.get("fps", 30), "output.fps", minimo=1, maximo=240)
    if out_w % 2 or out_h % 2:
        raise ValueError("output.width e output.height devem ser pares.")
    output = {"width": out_w, "height": out_h, "fps": out_fps}
    if "preview_height" in comp:
        if _exigir_int(comp["preview_height"], "preview_height") != PREVIA[1] or (out_w, out_h) != GRADE:
            raise ValueError("Use preview_height 480 com a grade de composição 1920 × 1080.")

    screen_crop = None
    if comp.get("screen_crop") is not None:
        sc = comp["screen_crop"]
        if not isinstance(sc, dict):
            raise ValueError("Campo 'screen_crop' deve ser um dicionário.")
        screen_crop = {
            "w": _exigir_int(sc.get("w"), "screen_crop.w", minimo=2),
            "h": _exigir_int(sc.get("h"), "screen_crop.h", minimo=2),
            "x": _exigir_int(sc.get("x"), "screen_crop.x", minimo=0),
            "y": _exigir_int(sc.get("y"), "screen_crop.y", minimo=0),
        }

    signature = None
    if comp.get("signature") is not None:
        sig = comp["signature"]
        if not isinstance(sig, dict):
            raise ValueError("Campo 'signature' deve ser um dicionário.")
        enabled = sig.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError("Campo 'signature.enabled' deve ser booleano.")
        sig_path = sig.get("path", "assets/channel-signature-fellyph-cintra.mov")
        if not isinstance(sig_path, str) or not sig_path.strip():
            raise ValueError("Campo 'signature.path' deve ser texto não vazio.")
        dur_s = sig.get("duration_s", 8.0)
        if isinstance(dur_s, bool) or not isinstance(dur_s, (int, float)) or dur_s <= 0:
            raise ValueError("Campo 'signature.duration_s' deve ser número > 0.")
        signature = {"path": sig_path.strip(), "duration_s": float(dur_s), "enabled": enabled}
        if "full_width_crop" in sig:
            rect = sig["full_width_crop"]
            if not isinstance(rect, dict):
                raise ValueError("signature.full_width_crop deve ser um retângulo.")
            crop = {k: _exigir_int(rect.get(k), f"signature.full_width_crop.{k}", minimo=minimum)
                    for k, minimum in (("x", 0), ("y", 0), ("w", 2), ("h", 2))}
            if crop["h"] * out_w > crop["w"] * out_h * 0.81:
                raise ValueError("A assinatura em largura total não cabe acima das legendas.")
            signature["full_width_crop"] = crop

    cams_raw = comp.get("cameras", [])
    if not isinstance(cams_raw, list):
        raise ValueError("Campo 'cameras' deve ser uma lista.")
    cameras = []
    cam_ids = set()
    for i, c in enumerate(cams_raw):
        if not isinstance(c, dict):
            raise ValueError(f"cameras[{i}] deve ser um dicionário.")
        cid = c.get("id")
        if not isinstance(cid, str) or not cid.strip():
            raise ValueError(f"cameras[{i}].id deve ser texto não vazio.")
        if cid in cam_ids:
            raise ValueError(f"ID de câmera duplicado: '{cid}'.")
        cam_ids.add(cid)
        cpath = c.get("path")
        if not isinstance(cpath, str) or not cpath.strip():
            raise ValueError(f"cameras[{i}].path deve ser texto não vazio.")
        offset_ms = _exigir_int(c.get("offset_ms", 0), f"cameras[{i}].offset_ms")
        fc = c.get("face_center")
        if fc is not None:
            if not isinstance(fc, (list, tuple)) or len(fc) != 2:
                raise ValueError(f"cameras[{i}].face_center deve ter [cx, cy] ou null.")
            fc = [
                _exigir_int(fc[0], f"cameras[{i}].face_center[0]", minimo=0),
                _exigir_int(fc[1], f"cameras[{i}].face_center[1]", minimo=0),
            ]
        cam_norm = dict(c)
        cam_norm.update(id=cid, path=cpath.strip(), offset_ms=offset_ms, face_center=fc)
        if "face_track_x" in c:
            track = c["face_track_x"]
            if not isinstance(track, list) or not track:
                raise ValueError(f"cameras[{i}].face_track_x deve listar pares [ms, x].")
            anterior = -1
            for ponto in track:
                if not isinstance(ponto, list) or len(ponto) != 2:
                    raise ValueError("Cada ponto de face_track_x deve conter [ms, x].")
                anterior = _exigir_int(ponto[0], "face_track_x.ms", anterior + 1, duracao_ms)
                _exigir_int(ponto[1], "face_track_x.x", minimo=0)
        cameras.append(cam_norm)

    default_pip_w = 420 if out_w >= 1920 else _par(max(64, int(out_w * 0.22)))
    default_pip_h = 560 if out_h >= 1080 else _par(max(64, int(out_h * 0.52)))
    default_pip_w = min(default_pip_w, out_w)
    default_pip_h = min(default_pip_h, out_h)

    segs_raw = comp.get("segments", [])
    if not isinstance(segs_raw, list):
        raise ValueError("Campo 'segments' deve ser uma lista.")
    segments = []
    for i, s in enumerate(segs_raw):
        if not isinstance(s, dict):
            raise ValueError(f"segments[{i}] deve ser um dicionário.")
        a = _exigir_int(s.get("start_ms"), f"segments[{i}].start_ms", minimo=0, maximo=duracao_ms)
        b = _exigir_int(s.get("end_ms"), f"segments[{i}].end_ms", minimo=0, maximo=duracao_ms)
        if a >= b:
            raise ValueError(f"segments[{i}] com intervalo inválido: {a}–{b}.")
        layout = s.get("layout")
        if layout not in LAYOUTS_VALIDOS:
            raise ValueError(f"segments[{i}].layout inválido: {layout!r}. Use {LAYOUTS_VALIDOS}.")
        cam_ref = s.get("camera")
        if layout in ("fullscreen_cam", "screen_pip"):
            if not isinstance(cam_ref, str) or cam_ref not in cam_ids:
                raise ValueError(f"segments[{i}].camera '{cam_ref}' não existe em cameras.")
        elif cam_ref is not None and (not isinstance(cam_ref, str) or cam_ref not in cam_ids):
            raise ValueError(f"segments[{i}].camera '{cam_ref}' não existe em cameras.")

        corner = s.get("pip_corner", "bottom_right")
        if corner not in CANTOS_PIP_VALIDOS:
            raise ValueError(f"segments[{i}].pip_corner inválido: {corner!r}.")
        ps = s.get("pip_size", [default_pip_w, default_pip_h])
        if not isinstance(ps, (list, tuple)) or len(ps) != 2:
            raise ValueError(f"segments[{i}].pip_size deve ser [w, h].")
        pw = _exigir_int(ps[0], f"segments[{i}].pip_size[0]", minimo=2, maximo=out_w)
        ph = _exigir_int(ps[1], f"segments[{i}].pip_size[1]", minimo=2, maximo=out_h)
        segments.append({
            "start_ms": a,
            "end_ms": b,
            "layout": layout,
            "camera": cam_ref,
            "pip_corner": corner,
            "pip_size": [_par(pw), _par(ph)],
        })
        if layout == "fullscreen_cam":
            # Inclua o enquadramento na revisão para distinguir montagens antigas com zoom.
            if s.get("framing", "fit") != "fit":
                raise ValueError(f"segments[{i}].framing deve ser 'fit' em tela cheia.")
            segments[-1]["framing"] = "fit"

    segments.sort(key=lambda x: x["start_ms"])
    for prev, curr in zip(segments, segments[1:]):
        if curr["start_ms"] < prev["end_ms"]:
            raise ValueError(
                f"Segmentos sobrepostos: {prev['start_ms']}–{prev['end_ms']} e "
                f"{curr['start_ms']}–{curr['end_ms']}."
            )

    blurs_raw = comp.get("blurs", [])
    if not isinstance(blurs_raw, list):
        raise ValueError("Campo 'blurs' deve ser uma lista.")
    blurs = []
    for i, bl in enumerate(blurs_raw):
        if not isinstance(bl, dict):
            raise ValueError(f"blurs[{i}] deve ser um dicionário.")
        a = _exigir_int(bl.get("start_ms"), f"blurs[{i}].start_ms", minimo=0, maximo=duracao_ms)
        b = _exigir_int(bl.get("end_ms"), f"blurs[{i}].end_ms", minimo=0, maximo=duracao_ms)
        if a >= b:
            raise ValueError(f"blurs[{i}] com intervalo inválido: {a}–{b}.")
        x = _exigir_int(bl.get("x"), f"blurs[{i}].x", minimo=0)
        y = _exigir_int(bl.get("y"), f"blurs[{i}].y", minimo=0)
        w = _exigir_int(bl.get("w"), f"blurs[{i}].w", minimo=1)
        h = _exigir_int(bl.get("h"), f"blurs[{i}].h", minimo=1)
        sigma = _exigir_int(bl.get("sigma", 20), f"blurs[{i}].sigma", minimo=1, maximo=200)
        reason = bl.get("reason", "")
        if not isinstance(reason, str):
            raise ValueError(f"blurs[{i}].reason deve ser texto.")
        blurs.append({
            "start_ms": a,
            "end_ms": b,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "sigma": sigma,
            "reason": reason,
        })

    trocas = comp.get("transitions_ms", [])
    if not isinstance(trocas, list):
        raise ValueError("transitions_ms deve ser uma lista de tempos na fonte.")
    for ms in trocas:
        _exigir_int(ms, "transitions_ms", minimo=0, maximo=duracao_ms-1)
    if trocas != sorted(set(trocas)):
        raise ValueError("transitions_ms deve estar em ordem e sem repetições.")
    zooms = comp.get("screen_zooms", [])
    _validar_zooms(zooms, duracao_ms)
    opcoes = validar_opcoes(comp.get("channel_transitions", {}), duracao_ms)
    return {
        **({"screen_zooms": zooms} if zooms else {}),
        **({"channel_transitions": opcoes} if opcoes else {}),
        **({"transitions_ms": trocas} if trocas else {}),
        **({"preview_height": PREVIA[1]} if "preview_height" in comp else {}),
        "output": output,
        "screen_crop": screen_crop,
        "signature": signature,
        "cameras": cameras,
        "segments": segments,
        "blurs": blurs,
    }


def tamanho_montagem(comp):
    if "preview_height" in comp:
        return PREVIA
    return comp["output"]["width"], comp["output"]["height"]


def redimensionar_composicao(comp, tamanho):
    """Projeta apenas pixels de saída. A máscara arredonda para fora na grade YUV 4:2:0."""
    destino = deepcopy(comp)
    destino.pop("preview_height", None)
    w, h = tamanho
    ow, oh = comp["output"]["width"], comp["output"]["height"]
    destino["output"].update(width=w, height=h)
    for seg in destino["segments"]:
        pw, ph = seg["pip_size"]
        seg["pip_size"] = [max(2, 2*round(pw*w/(2*ow))), max(2, 2*round(ph*h/(2*oh)))]
    for bl in destino["blurs"]:
        for eixo, lado, novo, antigo in (("x", "w", w, ow), ("y", "h", h, oh)):
            fim = bl[eixo] + bl[lado]
            if fim > antigo:
                raise ValueError("Desfoque fora da área de composição.")
            inicio = 2 * (bl[eixo]*novo // (2*antigo))
            bl[eixo] = inicio
            bl[lado] = 2 * ((fim*novo + 2*antigo-1) // (2*antigo)) - inicio
        bl["sigma"] = min(200, max(1, round(bl["sigma"]*h/oh)))
    return destino


def assinaturas_visuais(comp, raiz):
    """Protege a câmera e a assinatura que serão relidas depois da aprovação."""
    usados = {s["camera"] for s in comp["segments"] if s["layout"] != "fullscreen_screen"}
    arquivos = {c["path"] for c in comp["cameras"] if c["id"] in usados}
    sig = comp.get("signature")
    if sig and sig["enabled"]:
        arquivos.add(sig["path"])
    caminhos = sorted(arquivos)
    with ThreadPoolExecutor(max_workers=2) as pool:
        return dict(zip(caminhos, pool.map(assinatura, (raiz/path for path in caminhos))))


def conferir_originais(reg, comp, raiz):
    """Só recomponha a partir das mesmas gravações e artes da prévia."""
    meta = reg["fonte"]
    if not meta.get("fonte") or not meta.get("sha256"):
        raise ValueError("A montagem não registra a origem da tela para verificação.")
    try:
        if assinatura(Path(meta["fonte"])) != meta["sha256"]:
            raise ValueError("A gravação de origem mudou desde a análise.")
        hashes = assinaturas_visuais(comp, raiz)
    except OSError as exc:
        raise ValueError("Originais indisponíveis para recompor a tela. Confira gravações e artes.") from exc
    exige_hashes = ("preview_height" in reg["composicao"] or "sha256_visuais" in reg
                    or (hashes and (comp.get("screen_zooms") or reg.get("transicoes"))))
    if exige_hashes and hashes != reg.get("sha256_visuais"):
        raise ValueError("Uma câmera ou a assinatura mudou desde a prévia aprovada.")
    return hashes


def calcular_recorte_rosto(
    src_w: int,
    src_h: int,
    face_center: tuple[int, int] | None,
    crop_w: int,
    crop_h: int,
) -> tuple[int, int, int, int]:
    """Calcula (crop_w, crop_h, x, y) centralizado no rosto, limitado à origem e par."""
    _exigir_int(src_w, "src_w", minimo=2)
    _exigir_int(src_h, "src_h", minimo=2)
    _exigir_int(crop_w, "crop_w", minimo=2)
    _exigir_int(crop_h, "crop_h", minimo=2)

    cw = _par(min(src_w, crop_w))
    ch = _par(min(src_h, crop_h))
    if face_center is None:
        cx, cy = src_w // 2, src_h // 2
    else:
        cx, cy = int(face_center[0]), int(face_center[1])

    max_x = max(0, src_w - cw)
    max_y = max(0, src_h - ch)
    x = max(0, min(max_x, cx - cw // 2))
    y = max(0, min(max_y, cy - ch // 2))
    x -= x % 2
    y -= y % 2
    return cw, ch, x, y


def mapear_intervalo(
    inicio_ms: int,
    fim_ms: int,
    mantidos: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Mapeia um intervalo do tempo original para intervalos no tempo da montagem."""
    if inicio_ms >= fim_ms:
        return []
    resultado: list[tuple[int, int]] = []
    pos_montagem = 0
    for a, b in mantidos:
        ov_a = max(inicio_ms, a)
        ov_b = min(fim_ms, b)
        if ov_a < ov_b:
            ma = pos_montagem + (ov_a - a)
            mb = pos_montagem + (ov_b - a)
            if resultado and resultado[-1][1] == ma:
                resultado[-1] = (resultado[-1][0], mb)
            else:
                resultado.append((ma, mb))
        pos_montagem += b - a
    return resultado


def filtro_blurs(
    blurs: list[dict],
    entrada: str,
    saida: str,
    mantidos: list[tuple[int, int]] | None = None,
) -> list[str]:
    """Gera filtros FFmpeg de desfoque localizado (gblur) para a lista de blurs."""
    ent = entrada.strip("[]")
    sai = saida.strip("[]")
    ativos: list[tuple[dict, list[tuple[int, int]]]] = []
    for bl in blurs:
        if mantidos is not None:
            ivs = mapear_intervalo(bl["start_ms"], bl["end_ms"], mantidos)
        else:
            ivs = [(bl["start_ms"], bl["end_ms"])]
        if ivs:
            ativos.append((bl, ivs))

    if not ativos:
        return [] if ent == sai else [f"[{ent}]null[{sai}]"]

    linhas: list[str] = []
    atual = ent
    # Cada split seguido de overlay duplica os caminhos no grafo. Recortes
    # ativos em tempos distintos podem compartilhar o mesmo quadro de entrada.
    # Preserve a ordem dos desfoques simultâneos, inclusive no limite de between.
    inicio = 0
    for i, (bl, ivs) in enumerate(ativos):
        if i == inicio:
            fim = i + 1
            intervalos = list(ivs)
            while fim < len(ativos):
                novos = ativos[fim][1]
                if any(a <= d and c <= b for a, b in intervalos for c, d in novos):
                    break
                intervalos.extend(novos)
                fim += 1
            rois = "".join(f"[_blur_roi_{j}]" for j in range(i, fim))
            linhas.append(f"[{atual}]split={fim-i+1}[_blur_base_{i}]{rois}")
            atual = f"_blur_base_{i}"
            inicio = fim
        prox = sai if i == len(ativos) - 1 else f"_blur_out_{i}"
        roi = f"_blur_roi_{i}"
        borrado = f"_blur_g_{i}"
        x, y, w, h = bl["x"], bl["y"], bl["w"], bl["h"]
        sigma = bl.get("sigma", 20)
        condicao = "+".join(f"between(t,{segundos(a)},{segundos(b)})" for a, b in ivs)
        linhas.append(f"[{roi}]crop={w}:{h}:{x}:{y},gblur=sigma={sigma}:steps=3:enable='{condicao}'[{borrado}]")
        linhas.append(f"[{atual}][{borrado}]overlay={x}:{y}:enable='{condicao}'[{prox}]")
        atual = prox
    return linhas


def transicoes_em_quadros(comp, mantidos, transicoes=()):
    """Localiza as fusões após os cortes. Os limites de quadros são inclusivos."""
    fps = comp["output"]["fps"]
    n = max(2, round(fps * 0.2))
    total = (sum(b-a for a, b in mantidos)*fps + 999)//1000
    artes = [janela(clipe, fps) for clipe in transicoes]
    janelas = []
    for ms in comp.get("transitions_ms", []):
        trechos = mapear_intervalo(ms, ms+1, mantidos)
        if not trechos:
            continue
        inicio = (trechos[0][0]*fps + 999)//1000
        fim = inicio + n - 2
        if any(inicio < b and fim >= a for a, b in artes):
            continue
        if inicio >= n-1 and fim < total-1:
            if janelas and inicio <= janelas[-1][1]:
                raise ValueError("Transições sobrepostas após os cortes.")
            janelas.append((inicio, fim))
    return janelas


def _particionar_fatias(
    mantidos: list[tuple[int, int]],
    segments: list[dict],
) -> list[dict]:
    """Interseca trechos mantidos com segments, preenchendo lacunas como fullscreen_screen."""
    fatias: list[dict] = []
    pos_montagem = 0
    for ka, kb in mantidos:
        cursor = ka
        for seg in segments:
            if seg["end_ms"] <= cursor:
                continue
            if seg["start_ms"] >= kb:
                break
            if seg["start_ms"] > cursor:
                fim_lacuna = min(seg["start_ms"], kb)
                fatias.append({
                    "src_start": cursor,
                    "src_end": fim_lacuna,
                    "m_start": pos_montagem + (cursor - ka),
                    "m_end": pos_montagem + (fim_lacuna - ka),
                    "layout": "fullscreen_screen",
                    "camera": None,
                    "pip_corner": "bottom_right",
                    "pip_size": [420, 560],
                })
                cursor = fim_lacuna
            ov_a = max(cursor, seg["start_ms"])
            ov_b = min(kb, seg["end_ms"])
            if ov_a < ov_b:
                pip = seg.get("pip_size", [420, 560])
                fatias.append({
                    "src_start": ov_a,
                    "src_end": ov_b,
                    "m_start": pos_montagem + (ov_a - ka),
                    "m_end": pos_montagem + (ov_b - ka),
                    "layout": seg["layout"],
                    "camera": seg.get("camera"),
                    "pip_corner": seg.get("pip_corner", "bottom_right"),
                    "pip_size": pip,
                    "aspecto_pip": seg.get("aspecto_pip", pip),
                })
                cursor = ov_b
        if cursor < kb:
            fatias.append({
                "src_start": cursor,
                "src_end": kb,
                "m_start": pos_montagem + (cursor - ka),
                "m_end": pos_montagem + (kb - ka),
                "layout": "fullscreen_screen",
                "camera": None,
                "pip_corner": "bottom_right",
                "pip_size": [420, 560],
            })
        pos_montagem += kb - ka
    return fatias


def _validar_zooms(curvas, duracao_ms):
    if not isinstance(curvas, list):
        raise ValueError("screen_zooms deve ser uma lista.")
    anterior = -1
    for curva in curvas:
        if not isinstance(curva, list) or len(curva) < 3:
            raise ValueError("Cada zoom de tela precisa de entrada, destaque e saída.")
        for ponto in curva:
            if not isinstance(ponto, list) or len(ponto) != 4:
                raise ValueError("Use [ms, escala, âncora x, âncora y] em screen_zooms.")
            ms, escala, x, y = ponto
            anterior = _exigir_int(ms, "screen_zooms.ms", anterior+1, duracao_ms)
            if (not all(type(v) in (float, int) for v in (escala, x, y))
                    or not (1 <= escala <= 3 and 0 <= x <= 1 and 0 <= y <= 1)):
                raise ValueError("Escala ou âncora inválida em screen_zooms.")
        if curva[0][1] != 1 or curva[-1][1] != 1:
            raise ValueError("O zoom de tela deve começar e terminar em escala 1.")


def _planejar_zooms(comp, mantidos, spec):
    """Combina curvas da fonte e mapeia seus pontos para o relógio da montagem."""
    base = (comp or {}).get("screen_zooms", [])
    extras = (spec or {}).get("screen_zooms", [])
    if base == [] and extras == []:
        return [], []
    if not comp or not mantidos:
        raise ValueError("screen_zooms exige uma composição com tela.")
    for curvas in (base, extras):
        _validar_zooms(curvas, mantidos[-1][1])
    fonte = sorted(base + extras, key=lambda curva: curva[0][0])
    fps = comp.get("output", {}).get("fps", 30)
    fatias = _particionar_fatias(mantidos, comp.get("segments", []))
    montagem = []
    anterior = -1
    for curva in fonte:
        a, b = curva[0][0], curva[-1][0]
        if a <= anterior:
            raise ValueError("Zooms de tela sobrepostos na composição e na entrega.")
        anterior = b
        fatia = next((f for f in fatias if f["layout"] != "fullscreen_cam"
                      and f["src_start"] <= a and b <= f["src_end"]), None)
        if fatia is None:
            raise ValueError("Cada zoom de tela deve caber em um trecho de tela sem cortes.")
        delta = fatia["m_start"] - fatia["src_start"]
        pontos = [[ms+delta, escala, x, y] for ms, escala, x, y in curva]
        quadros = [(ms*fps+999)//1000 for ms, *_ in pontos]
        if any(j <= i for i, j in zip(quadros, quadros[1:])):
            raise ValueError("Dois pontos do zoom caem no mesmo quadro.")
        for item in (spec or {}).get("overlays", []):
            if item.get("zoom") is not None:
                inicio = round(item["start"]*fps)
                if inicio < quadros[-1] and quadros[0] < inicio + round(item["duration"]*fps):
                    raise ValueError("Zoom de tela sobreposto a um zoom da imagem inteira.")
        montagem.append(pontos)
    return fonte, montagem


def zooms_montagem(comp, mantidos, spec=None):
    """Curvas em milissegundos da montagem, para render, storyboard e inspeção."""
    return _planejar_zooms(comp, mantidos, spec)[1]


def composicao_entrega(reg, spec):
    """Preserva a composição aprovada. Os novos zooms ainda estão no tempo da fonte."""
    comp = reg.get("composicao")
    curvas, _ = _planejar_zooms(comp, reg["mantidos"], spec)
    return dict(comp, screen_zooms=curvas) if curvas else comp


def _zoom_tela(curva, fps, w, h, inicio):
    """Interpola o recorte sobre a tela protegida, antes de adicionar o retrato."""
    tempos = [(ms*fps+999)//1000 - inicio for ms, *_ in curva]

    def animar(valores):
        partes = [str(valores[0])]
        for a, b, v, u in zip(tempos, tempos[1:], valores, valores[1:]):
            if u != v:
                # perspective conta a entrada atual em "in". O primeiro quadro tem n=0 e in=1.
                partes.append(f"({(u-v)/2})*(1-cos(PI*clip((in-1-{a})/{b-a},0,1)))")
        return "(" + "+".join(partes) + ")"

    fator = animar([p[1] for p in curva])
    x = animar([p[2]*w for p in curva])
    y = animar([p[3]*h for p in curva])
    pontos = []
    for j, (a, b) in enumerate(((0, 0), (w, 0), (0, h), (w, h))):
        pontos.extend([f"x{j}='{x}+({a}-{x})/{fator}'", f"y{j}='{y}+({b}-{y})/{fator}'"])
    return ("perspective=eval=frame:interpolation=cubic:"
            f"enable='between(n,{tempos[0]},{tempos[-1]-1})':" + ":".join(pontos))


def planejar_transicoes(meta, comp, mantidos, raiz):
    """Resolve os MOVs antes da aprovação, ainda com todas as emendas da montagem."""
    fatias = _particionar_fatias(mantidos, comp["segments"] if comp else [])
    dimensoes = tamanho_montagem(comp) if comp else meta["dimensoes"]
    clipes = selecionar(fatias, comp or {}, dimensoes, raiz)
    if comp:
        transicoes_em_quadros(comp, mantidos, clipes)
        zooms_montagem(comp, mantidos)
    hashes = {}
    for clipe in clipes:
        nome = clipe["path"]
        if nome not in hashes:
            caminho = raiz.resolve()/nome
            if not caminho.is_file() or caminho.resolve() != caminho:
                raise ValueError(f"Arquivo de transição ausente ou vinculado: {nome}")
            video = next((s for s in sondar(caminho)["streams"] if s["codec_type"] == "video"), None)
            if (not video or not video["pix_fmt"].startswith(("yuva", "rgba", "gbrap", "argb", "bgra"))
                    or round(float(video["duration"])*1000) != clipe["duration_ms"]):
                raise ValueError(f"Confira a transparência e a duração da transição: {nome}")
            hashes[nome] = assinatura(caminho)
        clipe["sha256"] = hashes[nome]
    return clipes


def _resolver_caminho(caminho: str, raiz: Path) -> Path:
    p = Path(caminho)
    return p if p.is_absolute() else raiz / p


def _recorte_aspecto(src_w: int, src_h: int, alvo_w: int, alvo_h: int) -> tuple[int, int]:
    if src_w * alvo_h >= src_h * alvo_w:
        ch = src_h
        cw = int(src_h * alvo_w / alvo_h)
    else:
        cw = src_w
        ch = int(src_w * alvo_h / alvo_w)
    return _par(cw), _par(ch)


def _posicao_lateral(track, inicio, fim, largura, recorte):
    """Interpola o centro na linha do tempo da tela, inclusive após cortes."""
    pontos = [(ms - inicio, max(0, min(x - recorte // 2, largura - recorte)))
              for ms, x in track]
    # Inclua os dois pontos que delimitam a fatia para não reiniciar a posição.
    i = max((i for i, (t, _) in enumerate(pontos) if t <= 0), default=0)
    j = next((i for i, (t, _) in enumerate(pontos) if t >= fim - inicio), len(pontos)-1)

    def trecho(a, b):
        t0, x0 = pontos[a]
        t1, x1 = pontos[b]
        if a == b:
            return str(x0)
        if b == a + 1:
            return f"{x0}+({x1-x0})*clip((1000*t-({t0}))/{t1-t0},0,1)"
        meio = (a + b) // 2
        return f"if(lt(1000*t,{pontos[meio][0]}),{trecho(a, meio)},{trecho(meio, b)})"

    return f"'2*round(({trecho(i, j)})/2)'"


def montar_video_composto(
    meta: dict,
    comp: dict,
    cortes: list[tuple[int, int]],
    mantidos: list[tuple[int, int]],
    saida: Path,
    graph: Path,
    raiz: Path,
    encoder="auto",
    transicoes=None,
) -> None:
    """Monta o vídeo com recorte, desfoques, câmeras, transições e assinatura."""
    if transicoes is None:
        norm = validar_composicao(comp, meta["duracao_ms"])
        transicoes = planejar_transicoes(meta, norm, mantidos, raiz)
    entradas, filtros, fps = grafo_composicao(meta, comp, mantidos, raiz, transicoes=transicoes)
    codificar(saida, encoder, *entradas, *argumentos_composicao(graph, filtros),
              "-map", "[v]", "-r", fps)


def _seletor_tela(fatias, quadro):
    # Descarte apenas o fundo inteiramente substituído por câmera. Mantenha
    # os PTS originais para os recortes posteriores, inclusive após lacunas.
    # Deixe a tela avançar além do último PTS visível para esgotar os
    # filtros antes do EOF. O trim de cada fatia exclui essa margem.
    margem_eof = 5
    ocultos = [f"between(n,{quadro(f['m_start'])+margem_eof},{quadro(f['m_end'])-1})"
               for f in fatias if f["layout"] == "fullscreen_cam"
               and quadro(f["m_end"])-quadro(f["m_start"]) > margem_eof]
    return f"select='not({'+'.join(ocultos)})'," if 0 < len(ocultos) <= 64 else ""


def grafo_composicao(meta, comp, mantidos, raiz, *, fundo_aprovado=None, margem=MARGEM_PIP, transicoes=()):
    """Reutiliza a mesma sincronização e o enquadramento ao trocar a resolução de entrega."""
    if not mantidos:
        raise ValueError("A montagem precisa preservar pelo menos um trecho.")
    norm = validar_composicao(comp, meta["duracao_ms"])
    conferir_transicoes(transicoes, raiz, norm["output"]["fps"], mantidos)
    zooms = zooms_montagem(norm, mantidos)
    if zooms and fundo_aprovado is not None:
        raise ValueError("O zoom de tela exige a gravação original sem o retrato sobreposto.")
    previa = "preview_height" in norm
    if previa:
        grade = norm
        norm = redimensionar_composicao(grade, PREVIA)
        # A proporção do recorte nativo independe do arredondamento na prévia.
        for seg, original in zip(norm["segments"], grade["segments"]):
            seg["aspecto_pip"] = original["pip_size"]
        margem = 2*round(MARGEM_PIP*PREVIA[1]/(2*GRADE[1]))
    out_w = norm["output"]["width"]
    out_h = norm["output"]["height"]
    fps = norm["output"]["fps"]
    raiz = Path(raiz)

    def quadro(ms):
        # Primeiro quadro com timestamp >= ms, como nas condições de desfoque.
        return (ms * fps + 999) // 1000

    def ajustar_quadros(inicio, fim):
        # Arredondar os limites na montagem, nunca a duração isolada do clipe.
        n = quadro(fim) - quadro(inicio)
        return (f"setpts=PTS-STARTPTS,fps={fps}:eof_action=pass,"
                f"tpad=stop_mode=clone:stop=2,trim=end_frame={n}")

    cams_por_id = {c["id"]: c for c in norm["cameras"]}
    fatias = _particionar_fatias(mantidos, norm["segments"]) if norm["segments"] else []

    entradas: list = ["-i", fundo_aprovado or meta["fonte"]]
    otimizar = fundo_aprovado is not None or previa or (out_w, out_h) in (UHD, UHD_VERTICAL)
    if otimizar:
        # A tela recebe os cortes antes da divisão por layout. Unir trechos
        # contíguos reduz as ramificações sem mudar o relógio das câmeras.
        unidas = []
        for fatia in fatias:
            if unidas and fatia["layout"] == unidas[-1]["layout"] == "fullscreen_screen":
                unidas[-1]["m_end"] = fatia["m_end"]
            else:
                unidas.append(fatia)
        fatias = unidas
    fontes_cam = {}
    cam_dims: dict[str, tuple[int, int]] = {}
    fim_cam = {}
    saltos = 0
    for fatia in fatias:
        cid = fatia["camera"]
        if not cid:
            continue
        # Cada nova entrada mantém um decodificador e seus buffers. Limite o
        # número e reserve buscas adicionais para lacunas longas.
        saltar = (otimizar and cid in fim_cam and saltos < 4
                  and fatia["src_start"] - fim_cam[cid] >= 15000)
        if cid not in fontes_cam or saltar:
            cpath = _resolver_caminho(cams_por_id[cid]["path"], raiz)
            if not cpath.is_file():
                raise ValueError(f"Arquivo da câmera '{cid}' não encontrado: {cpath}")
            # As fatias estão em ordem. Evite decodificar minutos de câmera
            # 4K antes do primeiro uso de cada enquadramento.
            busca = max(0, fatia["src_start"] - cams_por_id[cid]["offset_ms"] - 1000)
            if saltar:
                # Desloque em segundos inteiros para preservar a fase dos PTS.
                anterior = fontes_cam[cid][1]
                busca = anterior + (busca-anterior)//1000*1000
                saltos += 1
            fontes_cam[cid] = (entradas.count("-i"), busca)
            entradas.extend(["-ss", segundos(busca), "-i", cpath])
        fim_cam[cid] = fatia["src_end"]
        fatia["entrada"] = fontes_cam[cid]
        if fatia["layout"] == "screen_pip" and cid not in cam_dims:
            cam_dims[cid] = _dimensoes_video(_resolver_caminho(cams_por_id[cid]["path"], raiz))

    sig = norm["signature"]
    sig_idx = None
    if sig and sig["enabled"]:
        sig_path = _resolver_caminho(sig["path"], raiz)
        if not sig_path.is_file():
            raise ValueError(f"Arquivo de assinatura não encontrado: {sig_path}")
        if rect := sig.get("full_width_crop"):
            sw, sh = _dimensoes_video(sig_path)
            if rect["x"] + rect["w"] > sw or rect["y"] + rect["h"] > sh:
                raise ValueError("signature.full_width_crop ultrapassa os limites da assinatura.")
        sig_idx = entradas.count("-i")
        entradas.extend(["-i", sig_path])

    filtros: list[str] = []
    precisa_tela = (not fatias) or any(f["layout"] != "fullscreen_cam" for f in fatias)

    selecionar = _seletor_tela(fatias, quadro) if precisa_tela and otimizar else ""
    if precisa_tela and fundo_aprovado is not None:
        filtros.append(f"[0:v:0]settb=1/{fps},setpts=N,{selecionar}"
                       f"scale={out_w}:{out_h}:flags=lanczos,setsar=1[v_screen]")
    elif precisa_tela:
        cadeia_tela: list[str] = []
        if norm["screen_crop"]:
            sc = norm["screen_crop"]
            cadeia_tela.append(f"crop={sc['w']}:{sc['h']}:{sc['x']}:{sc['y']}")
        cadeia_tela.extend([
            f"scale=w={out_w}:h={out_h}:force_original_aspect_ratio=decrease:flags=lanczos",
            f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:black",
            "setsar=1",
            "format=yuv420p",
        ])
        pos_tela = selecionar + ",".join(cadeia_tela)
        v_idx = meta["video"]
        # A tela e a fusão precisam começar no mesmo quadro. Ao zerar os
        # PTS de um corte fracionário, a próxima página pode aparecer um
        # quadro antes. Arredonde também as trocas no relógio da montagem.
        trechos_tela = []
        for a, b in mantidos:
            inicio = a
            for ms in norm.get("transitions_ms", []):
                if (ms-inicio)*fps >= 1000 and (b-ms)*fps >= 1000:
                    trechos_tela.append((inicio, ms))
                    inicio = ms
            trechos_tela.append((inicio, b))
        if len(trechos_tela) == 1:
            a, b = trechos_tela[0]
            filtros.append(
                f"[0:{v_idx}]trim=start={segundos(a)}:end={segundos(b)},"
                f"{ajustar_quadros(0, b-a)},{pos_tela}[v_scr_raw]"
            )
        else:
            split_pads = "".join(f"[t_in_{i}]" for i in range(len(trechos_tela)))
            filtros.append(f"[0:{v_idx}]split={len(trechos_tela)}{split_pads}")
            concat_in = []
            pos = 0
            for i, (a, b) in enumerate(trechos_tela):
                filtros.append(
                    f"[t_in_{i}]trim=start={segundos(a)}:end={segundos(b)},"
                    f"{ajustar_quadros(pos, pos+b-a)}[t_tr_{i}]"
                )
                pos += b-a
                concat_in.append(f"[t_tr_{i}]")
            filtros.append(
                "".join(concat_in)
                + f"concat=n={len(trechos_tela)}:v=1:a=0,settb=1/{fps},setpts=N,{pos_tela}[v_scr_raw]"
            )
        filtros.extend(filtro_blurs(norm["blurs"], "v_scr_raw", "v_screen", mantidos=mantidos))

    if not fatias:
        v_comp = "v_screen"
        if zooms:
            cadeia = ",".join(_zoom_tela(c, fps, out_w, out_h, 0) for c in zooms)
            filtros.append(f"[v_screen]{cadeia}[v_zoom]")
            v_comp = "v_zoom"
    else:
        usos_tela = [i for i, f in enumerate(fatias) if f["layout"] != "fullscreen_cam"]
        mapa_tela: dict[int, str] = {}
        if len(usos_tela) == 1:
            mapa_tela[usos_tela[0]] = "v_screen"
        elif len(usos_tela) > 1:
            pads = "".join(f"[v_scr_{i}]" for i in usos_tela)
            filtros.append(f"[v_screen]split={len(usos_tela)}{pads}")
            for i in usos_tela:
                mapa_tela[i] = f"v_scr_{i}"

        seg_pads: list[str] = []
        for i, f in enumerate(fatias):
            layout = f["layout"]
            unidade = "pts" if otimizar else "frame"
            recorte_tela = (f"trim=start_{unidade}={quadro(f['m_start'])}:"
                            f"end_{unidade}={quadro(f['m_end'])},setpts=PTS-STARTPTS")
            for curva in zooms:
                if f["m_start"] <= curva[0][0] < f["m_end"]:
                    recorte_tela += "," + _zoom_tela(curva, fps, out_w, out_h, quadro(f["m_start"]))
            if layout == "fullscreen_screen":
                pad_t = mapa_tela[i]
                filtros.append(f"[{pad_t}]{recorte_tela}[seg_{i}]")
            else:
                cam = cams_por_id[f["camera"]]
                cidx, busca = f["entrada"]
                origem = cam["offset_ms"] + busca
                cam_a = max(0, f["src_start"] - origem)
                cam_b = max(cam_a + 1, f["src_end"] - origem)
                ajuste = ajustar_quadros(f["m_start"], f["m_end"])

                if layout == "fullscreen_cam":
                    filtros.append(
                        f"[{cidx}:v]trim=start={segundos(cam_a)}:end={segundos(cam_b)},"
                        f"{ajuste},"
                        f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease:"
                        f"force_divisible_by=2:flags=lanczos,"
                        f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p[seg_{i}]"
                    )
                else:  # screen_pip
                    pw, ph = f["pip_size"]
                    pad_t = mapa_tela[i]
                    if f["pip_corner"] == "side_right":
                        # A interface inteira permanece visível ao lado do apresentador.
                        livre = _par(out_w - pw - 2*margem)
                        if livre < out_w // 2 or ph + 2*margem > out_h:
                            raise ValueError("Espaço insuficiente para a coluna da câmera.")
                        recorte_tela += (
                            f",scale={livre}:-2:flags=lanczos,setsar=1,"
                            f"pad={out_w}:{out_h}:0:(oh-ih)/2:color=0x141925"
                        )
                    filtros.append(f"[{pad_t}]{recorte_tela}[bg_{i}]")
                    cw_src, ch_src = cam_dims[f["camera"]]
                    fc = tuple(cam["face_center"]) if cam["face_center"] is not None else None
                    rw, rh = _recorte_aspecto(cw_src, ch_src, *f["aspecto_pip"])
                    cw, ch, cx, cy = calcular_recorte_rosto(cw_src, ch_src, fc, rw, rh)
                    if meta.get("rastreamento_facial", True) and cam.get("face_track_x"):
                        cx = _posicao_lateral(cam["face_track_x"], f["src_start"], f["src_end"], cw_src, cw)
                    filtros.append(
                        f"[{cidx}:v]trim=start={segundos(cam_a)}:end={segundos(cam_b)},"
                        f"{ajuste},"
                        f"crop={cw}:{ch}:{cx}:{cy},hflip,"
                        f"scale={pw}:{ph}:flags=lanczos,setsar=1,format=yuv420p[pip_{i}]"
                    )
                    ox = max(0, out_w - pw - margem)
                    oy = {"top_right": margem, "side_right": (out_h-ph)//2,
                          "bottom_right": max(0, out_h-ph-margem)}[f["pip_corner"]]
                    filtros.append(
                        f"[bg_{i}][pip_{i}]overlay={ox}:{oy}:eof_action=pass[seg_{i}]"
                    )
            seg_pads.append(f"[seg_{i}]")

        if len(seg_pads) == 1:
            v_comp = "seg_0"
        else:
            filtros.append("".join(seg_pads) + f"concat=n={len(seg_pads)}:v=1:a=0,settb=1/{fps},setpts=N[v_comp]")
            v_comp = "v_comp"

    # Em sequências de câmeras sobre uma faixa de áudio não há tela de fundo.
    # Nesse caso as máscaras protegem a imagem já montada, antes da assinatura.
    if not precisa_tela and meta.get("video") is None and norm["blurs"]:
        filtros.extend(filtro_blurs(norm["blurs"], v_comp, "v_cam_protegida", mantidos=mantidos))
        v_comp = "v_cam_protegida"

    # Misturar apenas na troca visual, depois dos desfoques e antes da assinatura.
    # Desativado, tmix pode devolver o quadro mais antigo da janela, com
    # PTS repetido. Mantenha uma via intacta e use a mistura só nas trocas.
    janelas = transicoes_em_quadros(norm, mantidos, transicoes)
    if janelas:
        condicao = "+".join(f"between(n,{a},{b})" for a,b in janelas)
        n = janelas[0][1] - janelas[0][0] + 2
        filtros.append(f"[{v_comp}]settb=1/{fps},setpts=N,split=2[v_base][v_aux]")
        # Pesos crescentes evitam o acumulador de pesos iguais do tmix, que
        # não acompanha a luminosidade enquanto o filtro está desativado.
        pesos = " ".join(f"{1+i*0.1/(n-1):.5f}" for i in range(n))
        filtros.append(f"[v_aux]tmix=frames={n}:weights='{pesos}':enable='{condicao}',setpts=N[v_fusao]")
        filtros.append(f"[v_base][v_fusao]blend=all_expr=B:enable='{condicao}'[v_mix]")
        v_comp = "v_mix"

    v_comp = sobrepor(entradas, filtros, v_comp, transicoes, raiz, (out_w, out_h), fps)

    if sig_idx is not None:
        dur_s = f"{sig['duration_s']:g}"
        if rect := sig.get("full_width_crop"):
            # Recorte nativo da arte com alfa, incluindo as margens da animação.
            filtros.append(
                f"[{sig_idx}:v]setpts=PTS-STARTPTS,"
                f"crop={rect['w']}:{rect['h']}:{rect['x']}:{rect['y']}:exact=1,"
                f"scale={out_w}:-2:flags=lanczos,format=rgba[_sig_art]"
            )
            fundo = v_comp
            posicao = "x=0:y='2*trunc((H*0.81-h)/2)'"
        else:
            filtros.append(f"[{sig_idx}:v]setpts=PTS-STARTPTS[_sig_anim]")
            filtros.append(f"[{v_comp}]split=2[_sig_bg][_sig_ref]")
            filtros.append(
                "[_sig_anim][_sig_ref]scale=w='2*trunc(min(rw*0.80,rh*16/9*0.80)/2)':"
                "h=-2:flags=lanczos,format=rgba[_sig_art]"
            )
            fundo = "_sig_bg"
            posicao = "x='2*trunc(W/240)':y='2*trunc((H*0.81-h*0.91)/2)'"
        filtros.append(
            f"[{fundo}][_sig_art]overlay={posicao}:"
            f"eof_action=pass:repeatlast=0:enable='lt(t,{dur_s})'[v]"
        )
    else:
        filtros.append(f"[{v_comp}]null[v]")

    return entradas, filtros, fps
