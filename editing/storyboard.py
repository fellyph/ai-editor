"""Prévias estáticas da camada sobre quadros reais da montagem."""
from fractions import Fraction
from html import escape
from pathlib import Path
import tempfile

from .beats import carregar_beats
from .media import assinatura, ff, ler
from .motion import _zoom, dados_video, grade_efeitos, grafo_camada, hyperframes
from .overlays import gerar_composicao_html
from .plan import revisao, tempo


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
    total = sum(round(x["duration"]*fps) for x in spec["overlays"])
    grafo_camada(spec, ref, dict(ref, nb_frames=total, pix_fmt="rgba"))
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
            capturas.append((t, filtro))
            fundos.append(f'<img class="clip" src="{i}.png" data-start="{item["start"]}" '
                          f'data-duration="{item["duration"]}" data-track-index="0" '
                          f'style="position:absolute;inset:0;width:100%;height:100%">')
        html = gerar_composicao_html(w, h, float(ref["duration"]), None, overlays_spec=spec,
                                     fundos=fundos, montagem=args.pasta)
        chave = revisao([reg["sha256_montagem"], html, spec])
        saida = pasta/"storyboards"/chave
        if not saida.exists():
            for i, (t, filtro) in enumerate(capturas):
                ff("-ss", f"{t:.6f}", "-i", video, "-vf", filtro, "-frames:v", 1, projeto/f"{i}.png")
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
            saida.parent.mkdir(exist_ok=True)
            pacote.rename(saida)

        cards = []
        for i, item in enumerate(spec["overlays"]):
            src = f"storyboards/{chave}/{i}.png"
            label = escape(item.get("title") or item.get("label") or item["type"])
            cards.append(f'<figure><a href="{src}"><img src="{src}" alt="{label}"></a>'
                         f'<figcaption><time>{tempo(round(item["start"]*1000))}</time> '
                         f'{label} · {item["duration"]} s</figcaption></figure>')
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
