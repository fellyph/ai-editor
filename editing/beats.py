"""Resolução dos tempos das intervenções na revisão aprovada."""
import re
from copy import deepcopy

from .framing import mapear_intervalo, zooms_montagem
from .media import ler
from .overlays import validar_overlays
from .paths import technical_dir
from .plan import revisao_projeto


def _tokens(texto):
    return re.findall(r"\w+", texto.casefold())


def localizar(texto, palavras):
    if not isinstance(texto, str) or not (alvo := _tokens(texto)):
        raise ValueError("anchor_text deve conter palavras.")
    termos = [(t, p["inicio_ms"]) for p in palavras for t in _tokens(p["texto"])]
    tokens = [t for t, _ in termos]
    inicios = [ms for i, (_, ms) in enumerate(termos) if tokens[i:i+len(alvo)] == alvo]
    if len(inicios) != 1:
        raise ValueError("anchor_text ausente ou ambíguo. Use uma frase única ou source_ms.")
    return inicios[0]


def resolver(spec, mantidos, palavras=None):
    """Mantém campos de cenas personalizadas, sem alterar a especificação de origem."""
    spec = deepcopy(spec)
    if not isinstance(spec, dict) or not isinstance(spec.get("overlays"), list):
        raise ValueError("Especificação de overlays inválida.")
    for i, item in enumerate(spec["overlays"]):
        if not isinstance(item, dict) or len({"source_ms", "anchor_text", "start"} & item.keys()) != 1:
            raise ValueError(f"overlays[{i}] exige exatamente um de start, source_ms ou anchor_text.")
        if "start" in item:
            continue
        ms = (localizar(item.pop("anchor_text"), palavras or []) if "anchor_text" in item
              else item.pop("source_ms"))
        if type(ms) is not int or ms < 0:
            raise ValueError(f"overlays[{i}].source_ms inválido.")
        tempos = mapear_intervalo(ms, ms+1, mantidos)
        if not tempos:
            raise ValueError(f"Âncora de overlays[{i}] fora dos trechos mantidos.")
        item["start"] = tempos[0][0]/1000
    normalizado = validar_overlays(spec)
    for key in ("width", "height"):
        spec.setdefault(key, normalizado[key])
    return spec


def carregar_beats(pasta, reg, arquivo=None, *, obrigatorio=False):
    path = arquivo or pasta/"overlays.json"
    if not arquivo and not obrigatorio and not path.exists():
        return None
    spec = ler(path)
    palavras = None
    if isinstance(spec, dict) and any(isinstance(i, dict) and "anchor_text" in i
                                      for i in spec.get("overlays") or []):
        tecnico = technical_dir(pasta.parent.parent)
        palavras = ler(tecnico/"transcricao.json")
        # A transcrição de trabalho pode ter sido revisada desde a montagem.
        if revisao_projeto(reg["fonte"], palavras, reg["decisoes"], reg.get("composicao"),
                           reg.get("transicoes")) != reg["revisao"]:
            raise ValueError("Transcrição diferente da aprovada. Use source_ms ou restaure a revisão.")
    resolvido = resolver(spec, reg["mantidos"], palavras)
    zooms_montagem(reg.get("composicao"), reg["mantidos"], resolvido)
    return resolvido


def efeitos_revisao(montagem, reg, video, arquivo=None):
    """Uma entrega antiga nunca herda o plano de efeitos de outra revisão."""
    if arquivo:
        return carregar_beats(montagem, reg, arquivo)
    if video.name == "montagem.mp4":
        return None
    snapshot = video.with_name("overlays.json")
    return carregar_beats(montagem, reg, snapshot) if snapshot.is_file() else None
