"""Verificação local de referências conhecidas. Nunca aprova uma revisão."""
import json
import shutil
import tempfile
from pathlib import Path

from .framing import _particionar_fatias
from .media import executar, ff, ler, salvar, segundos, sondar
from .paths import technical_dir
from .plan import validar
from .review import _previa


class ErroPrivacidade(ValueError):
    """Diagnóstico sem conteúdo ou caminhos da gravação."""


def geometria(meta, comp, mantidos):
    if not comp:
        raise ErroPrivacidade("Defina a composição antes da verificação.")
    largura, altura = meta["dimensoes"]
    sc = comp["screen_crop"] or dict(x=0, y=0, w=largura, h=altura)
    x, y, w, h = (sc[k] for k in ("x", "y", "w", "h"))
    if x+w > largura or y+h > altura or any(n % 2 for n in (x, y, w, h)):
        raise ErroPrivacidade("O recorte precisa ser par e ficar dentro da tela.")
    ow, oh = comp["output"]["width"], comp["output"]["height"]
    if w*oh != h*ow or meta.get("sar", "1:1") != "1:1":
        raise ErroPrivacidade("Confira manualmente a tela com barras ou pixels não quadrados.")
    mascaras = []
    for m in comp["blurs"]:
        r, s = m["x"]+m["w"], m["y"]+m["h"]
        if r > ow or s > oh:
            raise ErroPrivacidade("Desfoque fora da saída.")
        # Projetar só o interior de cada máscara em pixels do recorte nativo.
        mascaras.append([m["start_ms"], m["end_ms"], (m["x"]*w+ow-1)//ow,
                         (m["y"]*h+oh-1)//oh, r*w//ow, s*h//oh])
    janelas = [[f["src_start"], f["src_end"]]
               for f in _particionar_fatias(mantidos, comp["segments"])
               if f["layout"] != "fullscreen_cam"]
    if not janelas:
        raise ErroPrivacidade("Sem intervalos de tela para verificar.")
    return dict(source=[largura, altura], crop=[x, y, w, h], windows=janelas, masks=mascaras)


def _amostrar(video, crop, area, duracao, tmp):
    ms, x, y, w, h = (area[k] for k in ("ms", "x", "y", "w", "h"))
    if (any(type(n) is not int for n in (ms, x, y, w, h)) or not 0 <= ms < duracao
            or min(x, y) < 0 or w < 30 or h < 1 or x+w > crop[2] or y+h > crop[3]):
        raise ErroPrivacidade("Região de referência inválida.")
    with tempfile.TemporaryDirectory(dir=tmp) as pasta:
        frame = Path(pasta)/"area.gray"
        ff("-ss", segundos(ms), "-i", video, "-vf",
           f"format=gray,crop={w}:{h}:{x+crop[0]}:{y+crop[1]}", "-frames:v", 1, "-f", "rawvideo", frame)
        pixels = frame.read_bytes()
    if len(pixels) != w*h:
        raise ErroPrivacidade("Quadro de referência ausente.")
    def extremos(pontos):
        return max(pontos, key=pixels.__getitem__), min(pontos, key=pixels.__getitem__)

    pares = []
    for i in range(30):
        # Prefira o contorno horizontal das letras. Um extremo no topo e outro
        # no fundo também casariam com uma simples barra da interface.
        a, b = i*w//30, (i+1)*w//30
        claro, escuro = max((extremos(range(linha*w+a, linha*w+b)) for linha in range(h)),
                            key=lambda par: pixels[par[0]]-pixels[par[1]])
        if pixels[claro]-pixels[escuro] <= 40:
            pontos = [linha*w+col for linha in range(h) for col in range(a, b)]
            claro, escuro = extremos(pontos)
        contraste = pixels[claro]-pixels[escuro]
        if contraste > 40:
            pares.append([x+claro%w, claro//w, x+escuro%w, escuro//w, contraste])
    return pares


def validar_padroes(padroes, w, h):
    if not isinstance(padroes, list) or not padroes:
        raise ErroPrivacidade("Forneça referências visuais locais.")
    for i, padrao in enumerate(padroes):
        if not isinstance(padrao, list) or not 20 <= len(padrao) <= 30:
            raise ErroPrivacidade(f"Referência {i} insuficiente. Selecione uma região de alto contraste.")
        for par in padrao:
            if (not isinstance(par, list) or len(par) != 5 or any(type(n) is not int for n in par)
                    or not (0 <= par[0] < w and 0 <= par[2] < w and 0 <= par[1] < h
                            and 0 <= par[3] < h and 40 < par[4] <= 255)):
                raise ErroPrivacidade(f"Referência {i} fora dos limites.")


def conferir(work, meta, palavras, itens, comp, referencias):
    _, mantidos = validar(meta, palavras, itens, aprovar=True)
    config = geometria(meta, comp, mantidos)
    dados = ler(referencias)
    if not isinstance(dados, dict) or not any(k in dados for k in ("regions", "templates")):
        raise ErroPrivacidade("Forneça referências visuais locais em regions ou templates.")
    if not shutil.which("swiftc"):
        raise ErroPrivacidade("A inspeção visual exige macOS com Swift e AVFoundation.")
    video = _previa(meta, technical_dir(work))
    trilhas = [s for s in sondar(video)["streams"] if s["codec_type"] == "video"]
    if (len(trilhas) != 1 or not trilhas[0].get("nb_frames") or
            abs(float(trilhas[0]["duration"])*1000-meta["duracao_ms"]) > 250):
        raise ErroPrivacidade("Verifique a duração e os quadros da prévia.")
    with tempfile.TemporaryDirectory() as pasta:
        tmp = Path(pasta)
        padroes = dados.get("templates")
        if "regions" in dados:
            padroes = [_amostrar(video, config["crop"], a, meta["duracao_ms"], tmp)
                       for a in dados["regions"]]
        validar_padroes(padroes, *config["crop"][2:])
        salvar(tmp/"scan.json", dict(config, templates=padroes))
        executar(["swiftc", "-O", Path(__file__).with_suffix(".swift"), "-o", tmp/"scan"])
        resultado = json.loads(executar([tmp/"scan", tmp/"scan.json", video]).stdout)
    if (resultado["frames"] != int(trilhas[0]["nb_frames"]) or not resultado["visible"]
            or len(resultado["hits"]) != len(padroes)):
        raise ErroPrivacidade("Leitura incompleta da prévia.")
    resultado["ausentes"] = [i for i, n in enumerate(resultado["hits"]) if not n]
    return resultado


def resumo(resultado):
    linhas = [f"Quadros da prévia: {resultado['frames']} · tela visível: {resultado['visible']}"]
    for i in resultado["ausentes"]:
        linhas.append(f"Referência {i} sem ocorrência verificável.")
    for i, ms in resultado["alerts"]:
        linhas.append(f"Revisar referência {i} em {ms} ms da fonte.")
    if not resultado["ausentes"] and not resultado["alerts"]:
        linhas.append("Nenhum alerta para as referências fornecidas. Confira a saída visualmente.")
    return linhas
