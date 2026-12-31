"""Prévias estáticas da camada sobre quadros reais da montagem."""
from fractions import Fraction
from html import escape
from pathlib import Path
import shutil
import tempfile

from .approved_transitions import conferir_transicoes
from .beats import carregar_beats
from .framing import (composicao_entrega, conferir_originais, grafo_composicao,
                      zooms_montagem)
from .media import argumentos_composicao, assinatura, ff, ler
from .motion import _zoom, dados_video, grade_efeitos, grafo_camada, hyperframes
from .overlays import gerar_composicao_html
from .plan import revisao, tempo

RAIZ = Path(__file__).resolve().parents[1]


def _recompor_quadros(reg, spec, indices, base):
    """Extrai os novos enquadramentos com as máscaras e a câmera da montagem."""
    comp = composicao_entrega(reg, spec)
    conferir_originais(reg, comp, RAIZ)
    entradas, filtros, _ = grafo_composicao(reg["fonte"], comp, reg["mantidos"], RAIZ,
                                          transicoes=reg.get("transicoes", ()))
    selecao = "+".join(f"eq(n,{n})" for n in indices)
    filtros.append(f"[v]select='{selecao}'[provas]")
    ff(*entradas, *argumentos_composicao(base/"zoom.ffscript", filtros),
       "-map", "[provas]", "-fps_mode", "passthrough", "-frames:v", len(indices), base/"zoom-%d.png")
    quadros = {n: base/f"zoom-{i}.png" for i, n in enumerate(indices, 1)}
    if not all(p.is_file() for p in quadros.values()):
        raise ValueError("Não foi possível gerar todos os enquadramentos do zoom.")
    return quadros


def storyboard(args):
    pasta = args.pasta.resolve()
    reg = ler(pasta/"registro.json")
    video = pasta/"montagem.mp4"
    if assinatura(video) != reg["sha256_montagem"]:
        raise ValueError("A montagem de referência mudou.")
    spec = carregar_beats(pasta, reg, args.overlays, obrigatorio=True)
    media = dados_video(video)
    ref = grade_efeitos(media, spec)
    w, h = ref["width"], ref["height"]
    fps = Fraction(ref["avg_frame_rate"])
    curvas = zooms_montagem(reg.get("composicao"), reg["mantidos"], spec)
    pontos = {(ms*fps+999)//1000: escala for curva in curvas for ms, escala, *_ in curva[1:-1]}
    if spec["overlays"]:
        total = sum(round(x["duration"]*fps) for x in spec["overlays"])
        grafo_camada(spec, ref, dict(ref, nb_frames=total, pix_fmt="rgba"))
    elif not curvas:
        raise ValueError("Inclua pelo menos uma arte ou um zoom de tela no storyboard.")
    with tempfile.TemporaryDirectory(dir=pasta) as tmp:
        base = Path(tmp)
        projeto = base/"preview"
        projeto.mkdir()
        amostras, fundos, capturas = [], [], []
        for i, item in enumerate(spec["overlays"]):
            ini, n = round(item["start"]*fps), round(item["duration"]*fps)
            meio = n//2
            t = float((ini+meio)/fps)
            amostras.append(f"{t:.6f}")
            filtro = "null"
            if item.get("zoom"):
                # Mesmo ponto da rampa da composição final no quadro isolado.
                escala, x, y = item["zoom"]
                vw, vh = media["width"], media["height"]
                filtro = _zoom([escala, x*vw/w, y*vh/h], -meio, n-meio, fps, vw, vh)
            capturas.append((ini+meio, filtro))
            fundos.append(f'<img class="clip" src="{i}.png" data-start="{item["start"]}" '
                          f'data-duration="{item["duration"]}" data-track-index="0" '
                          f'style="position:absolute;inset:0;width:100%;height:100%">')
        html = ""
        if amostras:
            html = gerar_composicao_html(w, h, float(ref["duration"]), None, overlays_spec=spec,
                                         fundos=fundos, montagem=args.pasta)
        dados = [reg["sha256_montagem"], html, spec]
        if curvas:
            dados.append(curvas)
        if spec.get("screen_zooms"):
            # O fundo recomposto também depende das máscaras e fontes da revisão.
            dados.extend([reg["composicao"], reg["mantidos"], reg["fonte"].get("sha256"),
                          reg.get("sha256_visuais")])
        if reg.get("transicoes"):
            dados.append(reg["transicoes"])
        chave = revisao(dados)
        saida = pasta/"storyboards"/chave
        if saida.exists() and spec.get("screen_zooms") and reg.get("transicoes"):
            conferir_transicoes(reg["transicoes"], RAIZ, fps, reg["mantidos"])
        pacote = saida
        if not saida.exists():
            # A prévia inclui os zooms aprovados. Só as curvas da entrega exigem originais.
            quadros = {}
            if spec.get("screen_zooms"):
                indices = set(pontos)
                for n, _ in capturas:
                    if any(c[0][0]*fps <= n*1000 < c[-1][0]*fps for c in curvas):
                        indices.add(n)
                quadros = _recompor_quadros(reg, spec, sorted(indices), base)
            for i, (n, filtro) in enumerate(capturas):
                if n in quadros:
                    shutil.copyfile(quadros[n], projeto/f"{i}.png")
                else:
                    ff("-ss", f"{float(n/fps):.6f}", "-i", video, "-vf", filtro,
                       "-frames:v", 1, projeto/f"{i}.png")
            imagens = []
            if amostras:
                (projeto/"index.html").write_text(html, encoding="utf-8")
                fotos = base/"frames"
                hyperframes("snapshot", projeto, "--at", ",".join(amostras), "--no-end", "--keep",
                            "--output", fotos)
                imagens = sorted(fotos.glob("at-*s.png"), key=lambda p: float(p.stem[3:-1]))
                if len(imagens) != len(amostras):
                    raise ValueError("O HyperFrames não devolveu uma imagem por intervenção.")
            pacote = base/"storyboard"
            pacote.mkdir()
            for i, imagem in enumerate(imagens):
                imagem.rename(pacote/f"{i}.png")
            for n in pontos:
                prova = pacote/f"zoom-{n}.png"
                if n in quadros:
                    quadros[n].rename(prova)
                else:
                    ff("-ss", f"{float(n/fps):.6f}", "-i", video, "-frames:v", 1, prova)

        esperadas = [f"{i}.png" for i in range(len(capturas))] + [f"zoom-{n}.png" for n in pontos]
        for nome in esperadas:
            imagem = pacote/nome
            if not imagem.is_file() or not imagem.stat().st_size:
                raise ValueError(f"Storyboard incompleto. Imagem ausente ou vazia em {imagem}.")
        if pacote != saida:
            saida.parent.mkdir(exist_ok=True)
            pacote.rename(saida)

        cards = []
        for i, item in enumerate(spec["overlays"]):
            src = f"storyboards/{chave}/{i}.png"
            label = escape(item.get("title") or item.get("label") or item["type"])
            cards.append(f'<figure><a href="{src}"><img src="{src}" alt="{label}"></a>'
                         f'<figcaption><time>{tempo(round(item["start"]*1000))}</time> '
                         f'{label} · {item["duration"]} s</figcaption></figure>')
        for n, escala in pontos.items():
            src = f"storyboards/{chave}/zoom-{n}.png"
            cards.append(f'<figure><a href="{src}"><img src="{src}" alt="Zoom de tela"></a>'
                         f'<figcaption><time>{tempo(round(n*1000/fps))}</time> '
                         f'Zoom de tela · {escala:g}× · antes das artes</figcaption></figure>')
        doc = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Storyboard</title>
<style>body{background:#12151a;color:#eee;font:16px system-ui;margin:4vw}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(520px,100%),1fr));gap:30px}
figure{margin:0}img{width:100%;display:block;border-radius:8px}figcaption{padding:10px 0}
time{font:15px monospace;color:#8ce5bd;margin-right:10px}</style>
<h1>Storyboard</h1><p>Quadro central de cada intervenção · clique para ampliar</p><main>"""
        indice = base/"storyboard.html"
        indice.write_text(doc+"\n".join(cards)+"</main></html>", encoding="utf-8")
        indice.replace(pasta/"storyboard.html")
    print(pasta/"storyboard.html")
