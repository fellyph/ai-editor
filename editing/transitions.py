"""Transições do canal sobre a imagem já cortada, sem alterar a linha do tempo."""
from math import ceil

from .approved_transitions import FPS_MOV, janela


# Prefixo do arquivo e duração dos MOVs com alfa a 60 fps, em milissegundos.
EFEITOS = {
    "barras": ("01-barras", 600),
    "colchetes": ("02-colchetes", 800),
    "pixels": ("03-pixels", 800),
    "assinatura": ("04-assinatura", 1400),
}
CORTE_LONGO_MS = 5000


def validar_opcoes(opcoes, duracao_ms):
    if not isinstance(opcoes, dict) or set(opcoes) - {"enabled", "long_cut_ms", "overrides"}:
        raise ValueError("Use enabled, long_cut_ms e overrides em channel_transitions.")
    ativo = opcoes.get("enabled", True)
    limite = opcoes.get("long_cut_ms", CORTE_LONGO_MS)
    trocas = opcoes.get("overrides", [])
    if type(ativo) is not bool or type(limite) is not int or limite < 1 or not isinstance(trocas, list):
        raise ValueError("channel_transitions requer enabled booleano, long_cut_ms positivo e overrides em lista.")
    vistos = set()
    for item in trocas:
        if not isinstance(item, dict) or set(item) != {"source_ms", "effect"}:
            raise ValueError("Cada item de overrides precisa de source_ms e effect.")
        ms = item["source_ms"]
        if type(ms) is not int or not 0 <= ms < duracao_ms or ms in vistos:
            raise ValueError("Use source_ms distintos e dentro da gravação em channel_transitions.")
        vistos.add(ms)
        if item["effect"] not in (*EFEITOS, "none"):
            raise ValueError("Use barras, colchetes, pixels, assinatura ou none em effect.")
    return opcoes


def selecionar(fatias, comp, dimensoes, raiz):
    """Escolhe uma animação por emenda visível, incluindo lacunas entre segmentos."""
    opcoes = comp.get("channel_transitions", {})
    if not opcoes.get("enabled", True):
        return []
    limite = opcoes.get("long_cut_ms", CORTE_LONGO_MS)
    escolhas = {x["source_ms"]: x["effect"] for x in opcoes.get("overrides", [])}
    formato = "16x9" if dimensoes[0] >= dimensoes[1] else "9x16"
    fps = comp["output"]["fps"] if comp else FPS_MOV
    assinatura = comp.get("signature") or {}
    livre = ceil(assinatura["duration_s"] * fps) if assinatura.get("enabled") else 0
    total = (fatias[-1]["m_end"] * fps + 999) // 1000
    candidatos = []
    for antes, depois in zip(fatias, fatias[1:]):
        fonte = depois["src_start"]
        if fonte in escolhas:
            prioridade, efeito = 0, escolhas.pop(fonte)
            if efeito == "none":
                continue
        elif antes["layout"] != "fullscreen_cam" and depois["layout"] == "fullscreen_cam":
            prioridade, efeito = 1, "barras"
        elif fonte - antes["src_end"] >= limite:
            prioridade, efeito = 2, "pixels"
        else:
            continue
        prefixo, duracao = EFEITOS[efeito]
        caminho = f"assets/transitions/{formato}/{prefixo}-{formato}.mov"
        # Um acervo parcial não reserva janelas para os efeitos automáticos ausentes.
        if prioridade and not (raiz/caminho).is_file():
            continue
        clipe = dict(source_ms=fonte, cut_ms=depois["m_start"], effect=efeito,
                     duration_ms=duracao, path=caminho)
        candidatos.append((prioridade, clipe))
    if escolhas:
        raise ValueError(f"source_ms {min(escolhas)} não inicia um trecho mantido ou segmento da montagem.")

    # Em janelas concorrentes, respeite primeiro a escolha explícita e depois a volta à câmera.
    ocupadas, selecionados = [], []
    for prioridade, clipe in sorted(candidatos, key=lambda x: x[0]):
        a, b = janela(clipe, fps)
        if a < livre or b > total or any(a < fim and b > inicio for inicio, fim in ocupadas):
            if prioridade == 0:
                raise ValueError(f"Sem espaço para a transição em {clipe['source_ms']} ms da fonte.")
            continue
        ocupadas.append((a, b))
        selecionados.append(clipe)
    return sorted(selecionados, key=lambda x: x["cut_ms"])
