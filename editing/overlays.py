from dataclasses import dataclass
import html
import math
from pathlib import Path
from typing import Any, Callable


TEMA_CSS_PATH = Path(__file__).resolve().parent / "templates" / "theme.css"
ACENTOS_VALIDOS = frozenset({"emerald", "blue", "amber", "slate"})
POSICOES_VALIDAS = frozenset({"top-left", "top-right", "bottom-left", "bottom-right"})


@dataclass(frozen=True)
class OverlayHandler:
    validate: Callable[[dict[str, Any], int], dict[str, Any]]
    render: Callable[[dict[str, Any], int, int], str]


def _validar_int_positivo(valor: Any, nome: str) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise ValueError(f"{nome} deve ser um inteiro positivo.")
    return valor


def _validar_numero(valor: Any, nome: str, *, positivo: bool = False, nao_negativo: bool = False) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        raise ValueError(f"{nome} deve ser um numero finito.")
    num = float(valor)
    if positivo and num <= 0:
        raise ValueError(f"{nome} deve ser maior que zero.")
    if nao_negativo and num < 0:
        raise ValueError(f"{nome} nao pode ser negativo.")
    return num


def _validar_texto(valor: Any, nome: str, *, obrigatorio: bool = True) -> str:
    if not isinstance(valor, str):
        raise ValueError(f"{nome} deve ser uma string.")
    if obrigatorio and not valor.strip():
        raise ValueError(f"{nome} nao pode ser vazio.")
    return valor


def _validar_texto_opcional(item: dict[str, Any], chave: str, contexto: str) -> str | None:
    if chave not in item or item[chave] is None:
        return None
    return _validar_texto(item[chave], f"{contexto}.{chave}", obrigatorio=True)


def _validar_acento(item: dict[str, Any], contexto: str, padrao: str) -> str:
    acento = item.get("accent", padrao)
    if acento is None:
        return padrao
    if not isinstance(acento, str) or acento not in ACENTOS_VALIDOS:
        permitidos = ", ".join(sorted(ACENTOS_VALIDOS))
        raise ValueError(f"{contexto}.accent invalido: {acento!r}. Use um de: {permitidos}.")
    return acento


def _animacao_entrada_saida(entrada: str, duracao: float) -> str:
    saida_delay = max(0.0, duracao - 0.45)
    return (
        f"animation: {entrada} 0.45s cubic-bezier(0.22, 1, 0.36, 1) both, "
        f"fadeOut 0.45s ease-in {saida_delay:.3f}s forwards;"
    )


def _validar_chapter_base(item: dict[str, Any], idx: int, *, com_subtitle: bool) -> dict[str, Any]:
    ctx = f"overlays[{idx}]"
    number = _validar_int_positivo(item.get("number"), f"{ctx}.number")
    total = _validar_int_positivo(item.get("total"), f"{ctx}.total")
    if number > total:
        raise ValueError(f"{ctx}.number ({number}) nao pode exceder total ({total}).")
    title = _validar_texto(item.get("title"), f"{ctx}.title")
    accent = _validar_acento(item, ctx, "emerald")
    resultado: dict[str, Any] = {
        "number": number,
        "total": total,
        "title": title,
        "accent": accent,
    }
    if com_subtitle:
        subtitle = _validar_texto_opcional(item, "subtitle", ctx)
        if subtitle is not None:
            resultado["subtitle"] = subtitle
    return resultado


def _validar_chapter_card(item: dict[str, Any], idx: int) -> dict[str, Any]:
    return _validar_chapter_base(item, idx, com_subtitle=True)


def _validar_chapter_pill(item: dict[str, Any], idx: int) -> dict[str, Any]:
    return _validar_chapter_base(item, idx, com_subtitle=False)


def _validar_url_pill(item: dict[str, Any], idx: int) -> dict[str, Any]:
    ctx = f"overlays[{idx}]"
    url = _validar_texto(item.get("url"), f"{ctx}.url")
    accent = _validar_acento(item, ctx, "emerald")
    position = item.get("position", "top-left")
    if position is None:
        position = "top-left"
    if not isinstance(position, str) or position not in POSICOES_VALIDAS:
        permitidas = ", ".join(sorted(POSICOES_VALIDAS))
        raise ValueError(f"{ctx}.position invalido: {position!r}. Use um de: {permitidas}.")
    resultado: dict[str, Any] = {
        "url": url,
        "accent": accent,
        "position": position,
    }
    badge = _validar_texto_opcional(item, "badge", ctx)
    if badge is not None:
        resultado["badge"] = badge
    highlight = _validar_texto_opcional(item, "highlight", ctx)
    if highlight is not None:
        resultado["highlight"] = highlight
    return resultado


def _validar_ui_zoom(item: dict[str, Any], idx: int) -> dict[str, Any]:
    ctx = f"overlays[{idx}]"
    ring = item.get("ring")
    if not isinstance(ring, dict):
        raise ValueError(f"{ctx}.ring deve ser um objeto com x, y, w e h.")
    ring_norm = {
        "x": _validar_numero(ring.get("x"), f"{ctx}.ring.x"),
        "y": _validar_numero(ring.get("y"), f"{ctx}.ring.y"),
        "w": _validar_numero(ring.get("w"), f"{ctx}.ring.w", positivo=True),
        "h": _validar_numero(ring.get("h"), f"{ctx}.ring.h", positivo=True),
    }
    resultado: dict[str, Any] = {
        "ring": ring_norm,
        "accent": _validar_acento(item, ctx, "blue"),
    }
    label = _validar_texto_opcional(item, "label", ctx)
    if label is not None:
        resultado["label"] = label
    badge = _validar_texto_opcional(item, "badge", ctx)
    if badge is not None:
        resultado["badge"] = badge
    return resultado


def _validar_progressive_list(item: dict[str, Any], idx: int) -> dict[str, Any]:
    ctx = f"overlays[{idx}]"
    title = _validar_texto(item.get("title"), f"{ctx}.title")
    raw_items = item.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError(f"{ctx}.items deve ser uma lista nao vazia.")
    itens_norm = []
    for j, entry in enumerate(raw_items):
        if not isinstance(entry, dict):
            raise ValueError(f"{ctx}.items[{j}] deve ser um objeto.")
        item_ctx = f"{ctx}.items[{j}]"
        item_norm: dict[str, Any] = {
            "label": _validar_texto(entry.get("label"), f"{item_ctx}.label"),
            "delay": _validar_numero(entry.get("delay"), f"{item_ctx}.delay", nao_negativo=True),
        }
        tag = _validar_texto_opcional(entry, "tag", item_ctx)
        if tag is not None:
            item_norm["tag"] = tag
        itens_norm.append(item_norm)
    resultado: dict[str, Any] = {
        "title": title,
        "items": itens_norm,
        "accent": _validar_acento(item, ctx, "emerald"),
    }
    badge = _validar_texto_opcional(item, "badge", ctx)
    if badge is not None:
        resultado["badge"] = badge
    return resultado


def _validar_comparison_card(item: dict[str, Any], idx: int) -> dict[str, Any]:
    ctx = f"overlays[{idx}]"
    raw_cols = item.get("columns")
    if not isinstance(raw_cols, list) or not raw_cols:
        raise ValueError(f"{ctx}.columns deve ser uma lista nao vazia.")
    cols_norm = []
    for j, col in enumerate(raw_cols):
        if not isinstance(col, dict):
            raise ValueError(f"{ctx}.columns[{j}] deve ser um objeto.")
        col_ctx = f"{ctx}.columns[{j}]"
        raw_points = col.get("points")
        if not isinstance(raw_points, list) or not raw_points:
            raise ValueError(f"{col_ctx}.points deve ser uma lista nao vazia.")
        points = [
            _validar_texto(point, f"{col_ctx}.points[{k}]")
            for k, point in enumerate(raw_points)
        ]
        col_norm: dict[str, Any] = {
            "heading": _validar_texto(col.get("heading"), f"{col_ctx}.heading"),
            "points": points,
            "accent": _validar_acento(col, col_ctx, "emerald"),
        }
        badge = _validar_texto_opcional(col, "badge", col_ctx)
        if badge is not None:
            col_norm["badge"] = badge
        cols_norm.append(col_norm)
    resultado: dict[str, Any] = {"columns": cols_norm}
    title = _validar_texto_opcional(item, "title", ctx)
    if title is not None:
        resultado["title"] = title
    return resultado


def _render_chapter_card(item: dict[str, Any], idx: int, track_index: int) -> str:
    accent = item["accent"]
    num_fmt = f"{item['number']:02d}"
    total_fmt = f"{item['total']:02d}"
    barras = "".join(
        '<span class="chapter-bar active"></span>' if i < item["number"] else '<span class="chapter-bar"></span>'
        for i in range(item["total"])
    )
    sub_html = f'<div class="sub">{html.escape(item["subtitle"])}</div>' if "subtitle" in item else ""
    anim = _animacao_entrada_saida("enterLeft", item["duration"])
    return (
        f'<div id="overlay-{idx}" class="clip card {accent} chapter-card" '
        f'data-start="{item["start"]:.3f}" data-duration="{item["duration"]:.3f}" '
        f'data-track-index="{track_index}" style="{anim}">'
        f'<div class="col chapter-card-index">'
        f'<div class="chapter-num">{num_fmt}</div>'
        f'<div class="chapter-total">/ {total_fmt}</div>'
        f"</div>"
        f'<div class="col">'
        f'<div class="chapter-progress">{barras}</div>'
        f'<div class="title">{html.escape(item["title"])}</div>'
        f"{sub_html}"
        f"</div>"
        f"</div>"
    )


def _render_chapter_pill(item: dict[str, Any], idx: int, track_index: int) -> str:
    accent = item["accent"]
    num_fmt = f"{item['number']:02d} / {item['total']:02d}"
    return (
        f'<div id="overlay-{idx}" class="clip chapter-pill {accent}" '
        f'data-start="{item["start"]:.3f}" data-duration="{item["duration"]:.3f}" '
        f'data-track-index="{track_index}">'
        f'<span class="chapter-pill-num">{num_fmt}</span>'
        f'<span class="chapter-pill-sep">&bull;</span>'
        f'<span class="chapter-pill-title">{html.escape(item["title"])}</span>'
        f"</div>"
    )


def _formatar_url_destacada(url: str, highlight: str | None) -> str:
    if highlight and highlight in url:
        antes, depois = url.split(highlight, 1)
        return (
            f"{html.escape(antes)}"
            f'<span class="url-pill-highlight">{html.escape(highlight)}</span>'
            f"{html.escape(depois)}"
        )
    return html.escape(url)


def _render_url_pill(item: dict[str, Any], idx: int, track_index: int) -> str:
    accent = item["accent"]
    pos_cls = f"pos-{item['position']}"
    entrada = "enterRight" if item["position"].endswith("right") else "enterLeft"
    anim = _animacao_entrada_saida(entrada, item["duration"])
    badge_html = (
        f'<span class="badge {accent}">{html.escape(item["badge"])}</span>'
        if "badge" in item
        else ""
    )
    url_html = _formatar_url_destacada(item["url"], item.get("highlight"))
    return (
        f'<div id="overlay-{idx}" class="clip card {accent} url-pill {pos_cls}" '
        f'data-start="{item["start"]:.3f}" data-duration="{item["duration"]:.3f}" '
        f'data-track-index="{track_index}" style="{anim}">'
        f"{badge_html}"
        f'<span class="mono url-pill-text">{url_html}</span>'
        f"</div>"
    )


def _render_ui_zoom(item: dict[str, Any], idx: int, track_index: int) -> str:
    accent = item["accent"]
    ring = item["ring"]
    ring_anim = _animacao_entrada_saida("ringPulse", item["duration"])
    ring_style = (
        f"left: {ring['x']:.1f}px; top: {ring['y']:.1f}px; "
        f"width: {ring['w']:.1f}px; height: {ring['h']:.1f}px; {ring_anim}"
    )
    ring_html = f'<div class="ui-ring {accent}" style="{ring_style}"></div>'
    card_html = ""
    if "label" in item or "badge" in item:
        badge_html = (
            f'<div><span class="badge {accent}">{html.escape(item["badge"])}</span></div>'
            if "badge" in item
            else ""
        )
        label_html = (
            f'<div class="title">{html.escape(item["label"])}</div>'
            if "label" in item
            else ""
        )
        card_anim = _animacao_entrada_saida("enterUp", item["duration"])
        card_html = (
            f'<div class="card {accent} ui-zoom-label" style="{card_anim}">'
            f'<div class="col">{badge_html}{label_html}</div>'
            f"</div>"
        )
    return (
        f'<div id="overlay-{idx}" class="clip ui-zoom-group" '
        f'data-start="{item["start"]:.3f}" data-duration="{item["duration"]:.3f}" '
        f'data-track-index="{track_index}">'
        f"{ring_html}{card_html}"
        f"</div>"
    )


def _render_progressive_list(item: dict[str, Any], idx: int, track_index: int) -> str:
    accent = item["accent"]
    anim = _animacao_entrada_saida("enterLeft", item["duration"])
    badge_html = (
        f'<div><span class="badge {accent}">{html.escape(item["badge"])}</span></div>'
        if "badge" in item
        else ""
    )
    itens_html = []
    for entry in item["items"]:
        tag_html = (
            f'<span class="progressive-list-tag">{html.escape(entry["tag"])}</span>'
            if "tag" in entry
            else ""
        )
        itens_html.append(
            f'<div class="progressive-list-item" '
            f'style="animation: enterUp 0.4s ease-out {entry["delay"]:.3f}s both;">'
            f'<span class="progressive-list-label">{html.escape(entry["label"])}</span>'
            f"{tag_html}"
            f"</div>"
        )
    return (
        f'<div id="overlay-{idx}" class="clip card {accent} progressive-list" '
        f'data-start="{item["start"]:.3f}" data-duration="{item["duration"]:.3f}" '
        f'data-track-index="{track_index}" style="{anim}">'
        f"{badge_html}"
        f'<div class="title">{html.escape(item["title"])}</div>'
        f'{"".join(itens_html)}'
        f"</div>"
    )


def _render_comparison_card(item: dict[str, Any], idx: int, track_index: int) -> str:
    anim = _animacao_entrada_saida("enterUp", item["duration"])
    title_html = (
        f'<div class="title">{html.escape(item["title"])}</div>'
        if "title" in item
        else ""
    )
    cols_html = []
    for col in item["columns"]:
        col_accent = col["accent"]
        badge_html = (
            f'<div><span class="badge {col_accent}">{html.escape(col["badge"])}</span></div>'
            if "badge" in col
            else ""
        )
        points_html = "".join(
            f"<li>{html.escape(point)}</li>" for point in col["points"]
        )
        cols_html.append(
            f'<div class="comparison-col {col_accent}">'
            f"{badge_html}"
            f'<div class="comparison-col-heading">{html.escape(col["heading"])}</div>'
            f'<ul class="comparison-points">{points_html}</ul>'
            f"</div>"
        )
    return (
        f'<div id="overlay-{idx}" class="clip card comparison-card" '
        f'data-start="{item["start"]:.3f}" data-duration="{item["duration"]:.3f}" '
        f'data-track-index="{track_index}" style="{anim}">'
        f"{title_html}"
        f'<div class="comparison-grid">{"".join(cols_html)}</div>'
        f"</div>"
    )


OVERLAY_REGISTRY: dict[str, OverlayHandler] = {
    "chapter-card": OverlayHandler(_validar_chapter_card, _render_chapter_card),
    "chapter-pill": OverlayHandler(_validar_chapter_pill, _render_chapter_pill),
    "url-pill": OverlayHandler(_validar_url_pill, _render_url_pill),
    "ui-zoom": OverlayHandler(_validar_ui_zoom, _render_ui_zoom),
    "progressive-list": OverlayHandler(_validar_progressive_list, _render_progressive_list),
    "comparison-card": OverlayHandler(_validar_comparison_card, _render_comparison_card),
}


def validar_overlays(spec: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("spec de overlays deve ser um objeto JSON/dict.")
    width = _validar_int_positivo(spec.get("width", 1920), "width")
    height = _validar_int_positivo(spec.get("height", 1080), "height")
    raw_overlays = spec.get("overlays")
    if not isinstance(raw_overlays, list):
        raise ValueError("spec.overlays deve ser uma lista.")

    overlays_norm: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_overlays):
        if not isinstance(item, dict):
            raise ValueError(f"overlays[{idx}] deve ser um objeto.")
        tipo = item.get("type")
        if not isinstance(tipo, str) or tipo not in OVERLAY_REGISTRY:
            suportados = ", ".join(sorted(OVERLAY_REGISTRY))
            raise ValueError(
                f"overlays[{idx}].type desconhecido: {tipo!r}. Tipos suportados: {suportados}."
            )
        start = _validar_numero(item.get("start"), f"overlays[{idx}].start", nao_negativo=True)
        duration = _validar_numero(item.get("duration"), f"overlays[{idx}].duration", positivo=True)
        campos = OVERLAY_REGISTRY[tipo].validate(item, idx)
        overlays_norm.append({"type": tipo, "start": start, "duration": duration, **campos})

    return {"width": width, "height": height, "overlays": overlays_norm}


def renderizar_clips_overlay(spec: dict[str, Any], track_index: int = 3) -> str:
    if isinstance(track_index, bool) or not isinstance(track_index, int) or track_index < 0:
        raise ValueError("track_index deve ser um inteiro nao negativo.")
    validado = validar_overlays(spec)
    clips = [
        OVERLAY_REGISTRY[item["type"]].render(item, idx, track_index)
        for idx, item in enumerate(validado["overlays"])
    ]
    return "\n".join(clips)


def carregar_tema_css(theme="default", *, montagem: Path | None = None) -> str:
    """Reserva os nomes compartilhados e limita o CSS local à revisão escolhida."""
    css = TEMA_CSS_PATH.read_text(encoding="utf-8")
    if theme == "default":
        return css
    pastas = [TEMA_CSS_PATH.parent / "themes"]
    if montagem is not None and not montagem.is_symlink():
        pastas.append(montagem / "graphics")
    temas = {}
    for pasta in pastas:
        if pasta.is_symlink():
            continue
        # A chave do JSON só seleciona um arquivo listado, nunca compõe um caminho.
        for arquivo in pasta.glob("*.css"):
            if not arquivo.is_symlink() and arquivo.is_file():
                temas.setdefault(arquivo.stem, arquivo)
    if not isinstance(theme, str) or theme not in temas:
        raise ValueError(f"Tema desconhecido. Escolha default, {', '.join(sorted(temas))}.")
    extra = temas[theme].read_text(encoding="utf-8")
    if "</style" in extra.casefold():
        raise ValueError("O tema CSS não pode encerrar o bloco de estilos do HTML.")
    return css + "\n" + extra


def _renderizar_legendas(legendas_cues: list[Any]) -> str:
    linhas = []
    for idx, cue in enumerate(legendas_cues):
        if not isinstance(cue, (list, tuple)) or len(cue) != 3:
            raise ValueError(f"legendas_cues[{idx}] deve ser uma tupla (inicio_ms, fim_ms, texto).")
        inicio_ms, fim_ms, texto = cue
        inicio = _validar_numero(inicio_ms, f"legendas_cues[{idx}][0]", nao_negativo=True)
        fim = _validar_numero(fim_ms, f"legendas_cues[{idx}][1]", positivo=True)
        if fim <= inicio:
            raise ValueError(f"legendas_cues[{idx}] deve ter fim maior que inicio.")
        txt = _validar_texto(texto, f"legendas_cues[{idx}][2]", obrigatorio=False)
        linhas.append(
            f'<div id="legenda-{idx}" class="clip legenda" '
            f'data-start="{inicio / 1000:.3f}" data-duration="{(fim - inicio) / 1000:.3f}" '
            f'data-track-index="2"><span>{html.escape(txt)}</span></div>'
        )
    return "\n".join(linhas)


def gerar_composicao_html(
    largura: int,
    altura: int,
    duracao: float,
    video_src: str | None = "montagem.mp4",
    legendas_cues: list[Any] | None = None,
    overlays_spec: dict[str, Any] | None = None,
    fundos: list[str] | None = None,
    *,
    montagem: Path | None = None,
) -> str:
    w = _validar_int_positivo(largura, "largura")
    h = _validar_int_positivo(altura, "altura")
    dur = _validar_numero(duracao, "duracao", positivo=True)
    # O HyperFrames arredonda o total para cima. 32/30 s escrito como 1.067
    # cria um quadro extra. Conserve a fração abaixo do limite do próximo quadro.
    tempo_raiz = (f"{math.floor(dur * 1_000_000)/1_000_000:.6f}"
                  if video_src is None else f"{dur:.3f}")
    tema_css = carregar_tema_css((overlays_spec or {}).get("theme", "default"), montagem=montagem)
    partes_tracks = list(fundos or [])
    if video_src is None:
        tema_css += "\nhtml, body, main { background: transparent; }"
    else:
        src = html.escape(_validar_texto(video_src, "video_src"), quote=True)
        partes_tracks = [
            f'    <video id="imagem" class="clip" src="{src}" data-start="0" data-duration="{dur:.3f}" '
            f'data-track-index="0" muted playsinline></video>',
            f'    <audio id="voz" class="clip" src="{src}" data-start="0" data-duration="{dur:.3f}" '
            f'data-track-index="1"></audio>',
        ]

    if legendas_cues:
        legendas_html = _renderizar_legendas(legendas_cues)
        if legendas_html:
            partes_tracks.append(
                "\n".join(f"    {linha}" for linha in legendas_html.splitlines())
            )

    if overlays_spec is not None:
        overlays_html = renderizar_clips_overlay(overlays_spec, track_index=3)
        if overlays_html:
            partes_tracks.append(
                "\n".join(f"    {linha}" for linha in overlays_html.splitlines())
            )

    corpo_tracks = "\n".join(partes_tracks)
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <title>Montagem</title>
  <style>
{tema_css}
main {{
  width: {w}px;
  height: {h}px;
}}
  </style>
</head>
<body>
  <main id="montagem" data-composition-id="montagem" data-no-timeline data-start="0" data-duration="{tempo_raiz}"
        data-width="{w}" data-height="{h}">
{corpo_tracks}
  </main>
</body>
</html>
"""
